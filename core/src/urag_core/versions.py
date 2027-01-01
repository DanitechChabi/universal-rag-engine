# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Comparaison de deux versions d'un document (ADR-0061, docs/ANALYSES.md §4).

Le relevé des changements est établi par le serveur, de façon déterministe : le modèle ne fait
qu'expliquer un relevé qu'il ne peut ni allonger ni contredire. Les deux versions sont lues dans
la table ``chunks`` (les passages d'une version remplacée y restent), avec les droits du document
actuel : une personne qui ne voit plus le document ne voit aucune de ses versions.
"""

from __future__ import annotations

import dataclasses
import difflib
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .permissions import AccessScope, late_check
from .retrieval import Passage, SearchFilters, passage_warning

MAX_CHANGES = 12  # modifications transmises au modèle (les plus importantes), toutes comptées
MAX_PASSAGES = 16  # passages envoyés, des deux versions
MAX_CHUNKS = 1500  # passages lus par version : au-delà, la comparaison porte sur le début du document
EXCERPT = 300  # caractères d'un changement montré à l'utilisateur (relevé gardé sous 16 Kio)

_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
_SPACES = re.compile(r"\s+")
_BULLET = re.compile(r"^[-*•·]\s*")
# Numéro de version lisible fourni par la source (« 3 », « v2.1 ») ; sinon, la date d'indexation.
# Les identifiants techniques (taille et date du fichier, empreintes) ne sont jamais montrés.
_HUMAN_VERSION = re.compile(r"[vV]?\d{1,4}(?:\.\d{1,4}){0,3}")


@dataclass(frozen=True)
class Version:
    id: uuid.UUID
    label: str  # version de la source (« v3 ») ou date d'indexation
    date: datetime
    current: bool


@dataclass(frozen=True)
class Change:
    kind: str  # ajout, retrait, modification
    before: str
    after: str
    old: tuple[int, ...] = ()  # indices des passages de l'ancienne version d'où vient le texte
    new: tuple[int, ...] = ()

    @property
    def weight(self) -> int:
        return len(self.before) + len(self.after)


@dataclass(frozen=True)
class Comparison:
    document_id: uuid.UUID
    title: str
    old: Version | None  # None : une seule version, rien à comparer
    new: Version
    changes: list[Change] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)  # envoyés au modèle, numérotés à partir de 1
    refs: list[tuple[tuple[int, ...], tuple[int, ...]]] = field(default_factory=list)  # rangs [n] par changement
    truncated: bool = False
    excluded: list[uuid.UUID] = field(default_factory=list)  # passages suspects écartés (jamais envoyés)

    def summary(self) -> dict:
        """Relevé montré à l'utilisateur et gardé avec la réponse (``messages.analysis``)."""
        count = {k: sum(c.kind == k for c in self.changes) for k in ("ajout", "retrait", "modification")}
        shown = sorted(important(self.changes), key=self.changes.index)
        return {
            "type": "versions",
            "document": {"id": str(self.document_id), "title": self.title},
            "ancienne": _version(self.old),
            "actuelle": _version(self.new),
            "ajouts": count["ajout"],
            "retraits": count["retrait"],
            "modifications": count["modification"],
            "changements": [{"type": c.kind, "avant": c.before[:EXCERPT], "apres": c.after[:EXCERPT]} for c in shown],
            **({"tronque": True} if self.truncated else {}),
        }


def _version(v: Version | None) -> dict | None:
    if v is None:
        return None
    return {"id": str(v.id), "label": v.label, "date": v.date.isoformat()}


def _key(sentence: str) -> str:
    return _SPACES.sub(" ", sentence).strip().casefold()


def sentences(passages: list[Passage]) -> list[tuple[str, int]]:
    """Phrases du texte, dans l'ordre, avec l'indice du passage d'origine.

    Les passages se chevauchent (fin du précédent répétée en tête du suivant) : une phrase identique
    à l'une des toutes dernières lues est ignorée, pour ne pas compter deux fois le chevauchement.
    """
    out: list[tuple[str, int]] = []
    recent: list[str] = []
    for i, p in enumerate(passages):
        for raw in _SENTENCE.split(p.text):
            sentence = _SPACES.sub(" ", _BULLET.sub("", raw.strip())).strip()
            key = sentence.casefold()
            if len(key) < 2 or key in recent:
                continue
            out.append((sentence, i))
            recent = [*recent[-5:], key]
    return out


def diff_versions(old: list[Passage], new: list[Passage]) -> list[Change]:
    """Relevé des changements, phrase par phrase, dans l'ordre du document."""
    a, b = sentences(old), sentences(new)
    matcher = difflib.SequenceMatcher(None, [_key(s) for s, _ in a], [_key(s) for s, _ in b], autojunk=False)
    changes = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            continue
        before, after = a[i1:i2], b[j1:j2]
        kind = {"insert": "ajout", "delete": "retrait"}.get(op, "modification")
        changes.append(
            Change(
                kind,
                " ".join(s for s, _ in before),
                " ".join(s for s, _ in after),
                tuple(dict.fromkeys(i for _, i in before)),
                tuple(dict.fromkeys(i for _, i in after)),
            )
        )
    return changes


def important(changes: list[Change], n: int = MAX_CHANGES) -> list[Change]:
    """Les ``n`` changements les plus étendus (ordre stable à poids égal)."""
    return sorted(changes, key=lambda c: -c.weight)[:n]


# --- Lecture en base ---------------------------------------------------------------------------------

_VISIBLE = """
    SELECT d.id, d.title, d.source_id, d.current_version_id, d.source_version
    FROM documents d
    WHERE d.id = :d AND d.deleted_at IS NULL AND NOT d.excluded AND d.acl_status = 'complete'
      AND d.status IN ('indexed', 'indexed_with_warning')
      AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
      AND (CAST(:src AS uuid[]) IS NULL OR d.source_id = ANY(CAST(:src AS uuid[])))
      AND (CAST(:cls AS text[]) IS NULL OR d.doc_class = ANY(CAST(:cls AS text[])))"""


def visible_document(conn: Connection, scope: AccessScope, document_id: uuid.UUID, filters: SearchFilters | None):
    """Document actuel, s'il est visible avec ces droits et ces filtres (périmètre d'agent) ; sinon ``None``."""
    if not scope.keys:
        return None
    filters = filters or SearchFilters()
    return conn.execute(
        text(_VISIBLE),
        {
            "d": document_id,
            "keys": list(scope.keys),
            "src": [str(s) for s in filters.source_ids] or None,
            "cls": list(filters.doc_classes) or None,
        },
    ).first()


def list_versions(conn: Connection, document_id: uuid.UUID, current_id: uuid.UUID) -> list[Version]:
    """Versions de contenu du document, la plus récente d'abord, la version actuelle en tête.

    Une réindexation (même contenu, traitement plus récent) n'est pas une nouvelle version : une seule
    version par empreinte, et aucune autre version de même contenu que la version actuelle.
    """
    rows = conn.execute(
        text("""
        SELECT v.id, v.sha256, v.source_version, v.created_at
        FROM document_versions v
        WHERE v.document_id = :d AND v.status IN ('indexed', 'indexed_with_warning')
          AND EXISTS (SELECT 1 FROM chunks c WHERE c.version_id = v.id)
        ORDER BY (v.id = :cur) DESC, v.created_at DESC, v.id"""),
        {"d": document_id, "cur": current_id},
    ).all()
    seen: set[bytes] = set()
    versions = []
    for r in rows:
        digest = bytes(r.sha256)
        if digest in seen:
            continue
        if not versions and r.id != current_id:
            return []  # version actuelle sans passages : rien de comparable
        seen.add(digest)
        human = r.source_version and _HUMAN_VERSION.fullmatch(r.source_version.strip())
        label = f"version {r.source_version.strip().lstrip('vV')}" if human else f"du {r.created_at:%d/%m/%Y à %H:%M}"
        versions.append(Version(r.id, label, r.created_at, r.id == current_id))
    return versions


def version_counts(conn: Connection, document_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Nombre de versions de contenu de chaque document (pour proposer « Comparer avec la version précédente »)."""
    if not document_ids:
        return {}
    rows = conn.execute(
        text("""
        SELECT v.document_id, count(DISTINCT v.sha256) AS n
        FROM document_versions v
        WHERE v.document_id = ANY(CAST(:ids AS uuid[])) AND v.status IN ('indexed', 'indexed_with_warning')
          AND EXISTS (SELECT 1 FROM chunks c WHERE c.version_id = v.id)
        GROUP BY v.document_id"""),
        {"ids": [str(d) for d in dict.fromkeys(document_ids)]},
    ).all()
    return {r.document_id: r.n for r in rows}


def version_passages(conn: Connection, version_id: uuid.UUID, doc, tag: str) -> tuple[list[Passage], bool]:
    """Passages de contenu d'une version, dans l'ordre (sommaires exclus) ; ``tag`` précède le contexte."""
    rows = conn.execute(
        text("""
        SELECT c.id, c.text, c.page_start, c.page_end, c.section_path, c.suspicious_reason, v.context,
               v.warnings, s.name AS source_name
        FROM chunks c
        JOIN document_versions v ON v.id = c.version_id
        JOIN sources s ON s.id = :src
        WHERE c.version_id = :v AND c.document_id = :d AND c.kind <> 'navigation'
        ORDER BY c.ordinal
        LIMIT :lim"""),
        {"v": version_id, "d": doc.id, "src": doc.source_id, "lim": MAX_CHUNKS + 1},
    ).all()
    passages = [
        Passage(
            r.id,
            doc.id,
            version_id,
            doc.title,
            doc.source_id,
            r.source_name,
            r.text,
            r.page_start,
            r.page_end,
            tuple(r.section_path or ()),
            None,
            0.0,
            ("versions",),
            r.suspicious_reason,
            f"{tag} — {r.context}" if r.context else tag,
            False,
            passage_warning(r.warnings, r.page_start, r.page_end),
        )
        for r in rows[:MAX_CHUNKS]
    ]
    return passages, len(rows) > MAX_CHUNKS


def compare(
    conn: Connection,
    scope: AccessScope,
    filters: SearchFilters | None,
    base_version_id: uuid.UUID | None = None,
    check_source: bool = False,
) -> Comparison | str:
    """Compare la version actuelle du document désigné à une version antérieure.

    Renvoie un message d'erreur (texte) si la demande ne peut pas aboutir : aucun ou plusieurs
    documents, document invisible, version antérieure inconnue.
    """
    ids = filters.document_ids if filters else ()
    if len(ids) != 1:
        return "Choisissez un document (et un seul) pour comparer ses versions."
    doc = visible_document(conn, scope, ids[0], filters)
    if doc is None or (check_source and doc.id not in late_check(conn, scope, [doc.id])):
        return "Document introuvable ou inaccessible."
    versions = list_versions(conn, doc.id, doc.current_version_id)
    if not versions:
        return "Ce document n'est pas encore indexé : réessayez dans un instant."
    current, older = versions[0], versions[1:]
    if base_version_id is not None:
        older = [v for v in older if v.id == base_version_id]
        if not older:
            return "Version antérieure introuvable pour ce document."
    if not older:
        return Comparison(doc.id, doc.title, None, current)
    base = older[0]
    when = {v.id: f"{v.date:%d/%m/%Y}" for v in (base, current)}
    old, cut_old = version_passages(conn, base.id, doc, f"VERSION ANTÉRIEURE ({base.label}, {when[base.id]})")
    new, cut_new = version_passages(conn, current.id, doc, f"VERSION ACTUELLE ({current.label}, {when[current.id]})")
    # Passages contenant des consignes adressées à une IA : retirés des deux côtés, jamais transmis.
    excluded = [p.chunk_id for p in (*old, *new) if p.suspicious]
    old = [p for p in old if not p.suspicious]
    new = [p for p in new if not p.suspicious]
    changes = diff_versions(old, new)
    # Passages des changements retenus, des deux versions, dans l'ordre du document.
    chosen: dict[tuple[str, int], int] = {}
    refs: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
    sent: list[Passage] = []
    for c in sorted(important(changes), key=changes.index):
        ranks: tuple[list[int], list[int]] = ([], [])
        for side, indices, source in ((0, c.old, old), (1, c.new, new)):
            for i in indices:
                key = ("ab"[side], i)
                if key not in chosen and len(sent) < MAX_PASSAGES:
                    sent.append(source[i])
                    chosen[key] = len(sent)
                if key in chosen:
                    ranks[side].append(chosen[key])
        refs.append((tuple(ranks[0]), tuple(ranks[1])))
    return Comparison(
        doc.id,
        doc.title,
        base,
        current,
        changes,
        [dataclasses.replace(p, score=1.0) for p in sent],
        refs,
        cut_old or cut_new,
        excluded,
    )
