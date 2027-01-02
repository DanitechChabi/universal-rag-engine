# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Recherche hybride filtrée (ADR-0007, docs/SECURITY.md §2.3).

1. Canal dense : Qdrant, filtré par organisation + clés d'accès.
2. Canal lexical : plein texte PostgreSQL + références exactes, sur
   ``searchable_chunks`` filtré par les mêmes clés.
3. Fusion par rang réciproque (RRF). Un document dont le sens se calcule encore n'est connu que par ses mots : leur
   rang compte pour les deux canaux (ADR-0145).
4. Relecture des passages retenus dans ``searchable_chunks`` : revérifie version
   courante, suppression et droits (un retard de Qdrant ne peut qu'exclure).
5. Revérification auprès de la source (droits effectifs) quand elle le permet.
6. Passages en double retirés (ADR-0083) : un même texte présent dans plusieurs documents
   n'occupe qu'une place, et le passage gardé indique les autres documents qui le contiennent.
7. Reclassement facultatif des premiers candidats autorisés (ADR-0021) ; sommaires et index
   placés après les passages de contenu.

Admission : ``Retriever.admit()`` limite le nombre de recherches simultanées par processus. Les
suivantes attendent **avant** d'ouvrir une connexion à la base, puis sont refusées
(``SearchBusy``) au-delà du délai d'attente : en surcharge, le service ralentit puis refuse
proprement au lieu d'épuiser les connexions ou la mémoire (docs/reports/PHASE7.md).
"""

from __future__ import annotations

import dataclasses
import re
import threading
import unicodedata
import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlalchemy import Connection, text

from ..embeddings import Encoder
from ..extraction import detect_language, passage_warning
from ..jobs import meaning_coming
from ..permissions import AccessScope, late_check
from ..storage import VectorStore
from .periodes import sub_queries

RRF_K = 60
PER_DOCUMENT = 5  # candidats propres à chaque document désigné (plusieurs documents joints)
_REFERENCE = re.compile(r"\b(?=[\w./-]*\d)(?=[\w./-]*[a-zA-Z])[\w][\w./-]{3,}\b|\b\d[\d ./-]{4,}\d\b")


@dataclass(frozen=True)
class SearchFilters:
    source_ids: tuple[uuid.UUID, ...] = ()
    doc_classes: tuple[str, ...] = ()
    # Question posée sur des documents précis (pièce jointe, ADR-0041) : restreint, n'élargit jamais.
    document_ids: tuple[uuid.UUID, ...] = ()


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID
    title: str
    source_id: uuid.UUID
    source_name: str
    text: str
    page_start: int | None
    page_end: int | None
    section_path: tuple[str, ...]
    source_version: str | None
    score: float
    channels: tuple[str, ...] = field(default_factory=tuple)
    suspicious: str | None = None  # raison, si le passage contient des consignes adressées à une IA
    context: str | None = None  # titre et date du document (ADR-0021)
    navigational: bool = False  # sommaire, table des matières, index : placé après le contenu
    warning: str | None = None  # document illisible ou incomplet (§8.2), à signaler avec le passage
    # Autres documents contenant le même passage (ADR-0083), déjà autorisés : (identifiant, titre).
    also_in: tuple[tuple[uuid.UUID, str], ...] = ()
    extension: str | None = None  # « .pdf » : sa page peut être montrée (ADR-0133)


def rrf(
    rankings: dict[str, list[uuid.UUID]], k: int = RRF_K, by_words: Collection[uuid.UUID] = ()
) -> list[tuple[uuid.UUID, float, tuple[str, ...]]]:
    """Fusion déterministe : somme de 1 / (k + rang) sur les canaux. ``by_words`` : passages que le canal du sens ne
    peut pas encore trouver ; le rang de leurs mots en tient lieu."""
    scores: dict[uuid.UUID, float] = {}
    channels: dict[uuid.UUID, list[str]] = {}
    for name, ids in rankings.items():
        for rank, cid in enumerate(ids, start=1):
            weight = 2.0 if cid in by_words else 1.0
            scores[cid] = scores.get(cid, 0.0) + weight / (k + rank)
            channels.setdefault(cid, []).append(name)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], str(kv[0])))
    return [(cid, score, tuple(channels[cid])) for cid, score in ordered]


# Mots outils des questions (français, anglais) : websearch_to_tsquery relie tous les mots par ET, si bien
# qu'une question naturelle (« Quel est le montant… », « Combien de jours… ») exigeait « quel » ou
# « combien » dans le passage et ne trouvait presque jamais rien par le canal plein texte.
_QUERY_STOP_WORDS = """
    quel quelle quels quelles qui que quoi qu combien comment pourquoi quand où ou est sont été etre être
    était avoir ai as avez ont il ils elle elles on je tu nous vous le la les un une des du de au aux et en
    dans pour par sur sous avec sans ce cet cette ces se sa son ses leur leurs mon ma mes ton ta tes notre
    nos votre vos lui eux ne pas plus peut peux peuvent pouvez faut doit dois doivent fait faire dit dire
    donc alors aussi tout tous toute toutes très bien ici voici voilà moi toi svp plait plaît merci bonjour
    donne donner dis explique expliquer rappelle rappeler voudrais aimerais savoir connaître connaitre
    what which who whom whose when where why how is are was were be been the an of to in on for and or
    with does do did can could should would will there this that these those it its my your our their me
    you we they about please tell give"""
_QUERY_STOP = frozenset(_QUERY_STOP_WORDS.split())
_QUERY_WORD = re.compile(r"[^\W_]+")


def lexical_query(query: str) -> str:
    """Requête du canal plein texte : les mots significatifs de la question reliés par « or ».

    Les passages qui contiennent le plus de ces mots restent devant (``ts_rank_cd``) ; la fusion avec le
    canal dense fait le reste. Une recherche entre guillemets garde la syntaxe d'origine (expression exacte).
    """
    if '"' in query:
        return query
    words = [
        w
        for w in dict.fromkeys(_QUERY_WORD.findall(query.lower()))
        if w not in _QUERY_STOP and (len(w) >= 3 or w.isdigit())
    ]
    return " or ".join(words) if words else query


def references_in(query: str) -> list[str]:
    """Références exactes probables : numéros de dossier, de contrat, montants."""
    return list(dict.fromkeys(m.group(0).strip() for m in _REFERENCE.finditer(query)))[:5]


def cover(passages: list[Passage], groups: list[list[uuid.UUID]]) -> list[Passage]:
    """Place en tête, après le premier passage, le meilleur passage encore présent de chaque groupe
    (période citée, document désigné).

    Appliqué après le contrôle des droits et le reclassement : seuls des passages déjà autorisés
    sont déplacés, aucun n'est ajouté.
    """
    if not passages:
        return passages
    present = {p.chunk_id: p for p in passages}
    best = [next((cid for cid in ids if cid in present), None) for ids in groups]
    pinned = [present[cid] for cid in dict.fromkeys(b for b in best if b is not None)]
    seen: set[uuid.UUID] = set()
    out = []
    for p in [passages[0], *pinned, *passages[1:]]:
        if p.chunk_id not in seen:
            seen.add(p.chunk_id)
            out.append(p)
    return out


# Doublons (ADR-0083) : même texte à la casse, aux accents, à la ponctuation et aux espaces près, ou
# presque même texte (mots communs ≥ 90 %, longueurs voisines). En dessous de 12 mots, seul le texte
# identique compte : deux titres courts peuvent se ressembler sans dire la même chose.
DUPLICATE_SHARE = 0.9
DUPLICATE_MIN_WORDS = 12


def _words(text_: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text_).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def same_passage(a: list[str], b: list[str]) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < DUPLICATE_MIN_WORDS or min(len(a), len(b)) < DUPLICATE_SHARE * max(len(a), len(b)):
        return False
    sa, sb = set(a), set(b)
    return len(sa & sb) >= DUPLICATE_SHARE * len(sa | sb)


def deduplicate(passages: list[Passage], across_documents: bool = True) -> list[Passage]:
    """Garde, dans l'ordre, le premier de chaque groupe de passages identiques (ADR-0083).

    Un double dans le même document (pied de page, clause répétée) est simplement retiré. Un double dans
    un autre document est retiré et ce document est noté dans ``also_in`` du passage gardé : la réponse
    peut dire que l'information figure dans plusieurs documents. Avec ``across_documents=False``
    (comparaison de documents désignés), seuls les doubles d'un même document sont retirés.
    N'opère que sur des passages déjà autorisés : rien n'est ajouté, aucun droit n'est élargi.
    """
    kept: list[tuple[Passage, list[str]]] = []
    for p in passages:
        words = _words(p.text)
        twin = next(
            (
                i
                for i, (k, kw) in enumerate(kept)
                if (across_documents or k.document_id == p.document_id) and same_passage(kw, words)
            ),
            None,
        )
        if twin is None:
            kept.append((p, words))
            continue
        k, kw = kept[twin]
        if p.document_id != k.document_id and all(d != p.document_id for d, _ in k.also_in):
            kept[twin] = (dataclasses.replace(k, also_in=(*k.also_in, (p.document_id, p.title))), kw)
    return [k for k, _ in kept]


class SearchBusy(RuntimeError):
    """Trop de recherches en cours : réessayer plus tard."""


class Retriever:
    def __init__(
        self,
        vectors: VectorStore,
        encoder: Encoder,
        collection: str,
        late_check: bool = True,
        reranker=None,
        rerank_candidates: int = 10,
        concurrency: int = 4,
        queue_timeout: float = 60.0,
        split_periods: bool = True,
    ) -> None:
        self.vectors = vectors
        self.encoder = encoder
        self.collection = collection
        self.late_check = late_check  # revérification auprès des sources qui le permettent
        self.reranker = reranker  # reclassement des premiers candidats (ADR-0021), facultatif
        self.rerank_candidates = rerank_candidates
        self._slots = threading.BoundedSemaphore(max(1, concurrency))
        self.queue_timeout = queue_timeout
        self.split_periods = split_periods  # une sous-requête par période citée (ADR-0044)

    @contextmanager
    def admit(self) -> Iterator[None]:
        """Place réservée pour une recherche ; à prendre avant d'ouvrir la connexion à la base."""
        if not self._slots.acquire(timeout=self.queue_timeout):
            raise SearchBusy("trop de recherches en cours")
        try:
            yield
        finally:
            self._slots.release()

    def dense(
        self, scope: AccessScope, query: str, limit: int, filters: SearchFilters, vector: list[float] | None = None
    ) -> list[uuid.UUID]:
        vector = vector if vector is not None else self.encoder.encode([query])[0]
        hits = self.vectors.search(
            self.collection,
            scope.org_id,
            vector,
            scope.keys,
            limit,
            source_ids=filters.source_ids or None,
            doc_classes=filters.doc_classes or None,
            document_ids=filters.document_ids or None,
        )
        return [h.id for h in hits]

    @staticmethod
    def lexical(
        conn: Connection, scope: AccessScope, query: str, limit: int, filters: SearchFilters
    ) -> list[uuid.UUID]:
        if not scope.keys:
            return []
        config = "english" if detect_language(query) == "en" else "urag_fr"
        params = {
            "keys": list(scope.keys),
            "q": lexical_query(query),
            "lim": limit,
            "src": [str(s) for s in filters.source_ids] or None,
            "cls": list(filters.doc_classes) or None,
            "docs": [str(d) for d in filters.document_ids] or None,
        }
        common = """urag_doc_visible(access_keys, deny_keys, CAST(:keys AS text[]))
                    AND (CAST(:src AS uuid[]) IS NULL OR source_id = ANY(CAST(:src AS uuid[])))
                    AND (CAST(:cls AS text[]) IS NULL OR doc_class = ANY(CAST(:cls AS text[])))
                    AND (CAST(:docs AS uuid[]) IS NULL OR document_id = ANY(CAST(:docs AS uuid[])))"""
        rows = (
            conn.execute(
                text(f"""
            SELECT id FROM searchable_chunks
            WHERE {common} AND tsv @@ websearch_to_tsquery('{config}', :q)
            ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('{config}', :q)) DESC, id
            LIMIT :lim"""),
                params,
            )
            .scalars()
            .all()
        )
        exact: list[uuid.UUID] = []
        for i, ref in enumerate(references_in(query)):
            params[f"r{i}"] = f"%{ref}%"
            exact += (
                conn.execute(
                    text(f"""
                SELECT id FROM searchable_chunks WHERE {common} AND text ILIKE :r{i}
                ORDER BY id LIMIT :lim"""),
                    params,
                )
                .scalars()
                .all()
            )
        # Les correspondances exactes passent devant.
        return list(dict.fromkeys([*exact, *rows]))[:limit]

    @staticmethod
    def load(
        conn: Connection, scope: AccessScope, ranked: list[tuple[uuid.UUID, float, tuple[str, ...]]]
    ) -> list[Passage]:
        """Relit les passages en revérifiant les droits ; conserve l'ordre de la fusion."""
        if not ranked or not scope.keys:
            return []
        rows = conn.execute(
            text("""
            SELECT c.id, c.document_id, c.version_id, c.title, c.source_id, s.name AS source_name, c.text,
                   c.page_start, c.page_end, c.section_path, d.source_version, c.suspicious_reason, v.context,
                   c.kind = 'navigation' AS navigational, v.warnings, d.extension
            FROM searchable_chunks c
            JOIN sources s ON s.id = c.source_id
            JOIN documents d ON d.id = c.document_id
            JOIN document_versions v ON v.id = c.version_id
            WHERE c.id = ANY(CAST(:ids AS uuid[]))
              AND urag_doc_visible(c.access_keys, c.deny_keys, CAST(:keys AS text[]))"""),
            {"ids": [str(cid) for cid, _, _ in ranked], "keys": list(scope.keys)},
        ).all()
        by_id = {r.id: r for r in rows}
        passages = []
        for cid, score, channels in ranked:
            r = by_id.get(cid)
            if r is None:
                continue  # supprimé, ancienne version, droits retirés : exclu
            passages.append(
                Passage(
                    r.id,
                    r.document_id,
                    r.version_id,
                    r.title,
                    r.source_id,
                    r.source_name,
                    r.text,
                    r.page_start,
                    r.page_end,
                    tuple(r.section_path or ()),
                    r.source_version,
                    score,
                    channels,
                    r.suspicious_reason,
                    r.context,
                    r.navigational,
                    passage_warning(r.warnings, r.page_start, r.page_end),
                    extension=r.extension,
                )
            )
        return passages

    def whole(
        self, conn: Connection, scope: AccessScope, document_ids: tuple[uuid.UUID, ...], max_chars: int
    ) -> list[Passage]:
        """Documents désignés lus en entier, dans l'ordre, s'ils tiennent dans ``max_chars`` (ADR-0089) ; sinon
        une liste vide (la recherche prend le relais). Mêmes droits qu'une recherche, revérifiés à la source."""
        if not document_ids or not scope.keys:
            return []
        rows = conn.execute(
            text("""SELECT id, length(text) AS n, document_id, ordinal FROM searchable_chunks
                    WHERE document_id = ANY(CAST(:docs AS uuid[]))
                      AND urag_doc_visible(access_keys, deny_keys, CAST(:keys AS text[]))
                    ORDER BY document_id, ordinal LIMIT 400"""),
            {"docs": [str(d) for d in document_ids], "keys": list(scope.keys)},
        ).all()
        if not rows or sum(r.n for r in rows) > max_chars:
            return []
        order = {d: i for i, d in enumerate(document_ids)}
        rows = sorted(rows, key=lambda r: (order.get(r.document_id, 0), r.ordinal))
        passages = self.load(conn, scope, [(r.id, 1.0, ("entier",)) for r in rows])
        if self.late_check and passages:
            allowed = late_check(conn, scope, list(dict.fromkeys(p.document_id for p in passages)))
            passages = [p for p in passages if p.document_id in allowed]
        return passages

    def around(self, conn: Connection, scope: AccessScope, passages: list[Passage]) -> list[Passage]:
        """Chaque passage entouré de celui qui le précède et de celui qui le suit dans son document (deuxième
        lecture, ADR-0089) : la réponse est souvent de l'autre côté d'une coupure. Mêmes droits qu'une recherche."""
        if not passages or not scope.keys:
            return []
        rows = conn.execute(
            text("""SELECT o.id AS centre, v.id FROM searchable_chunks o
                    JOIN searchable_chunks v ON v.version_id = o.version_id AND abs(v.ordinal - o.ordinal) <= 1
                    WHERE o.id = ANY(CAST(:ids AS uuid[]))
                      AND urag_doc_visible(v.access_keys, v.deny_keys, CAST(:keys AS text[]))
                    ORDER BY array_position(CAST(:ids AS uuid[]), o.id), v.ordinal"""),
            {"ids": [str(p.chunk_id) for p in passages], "keys": list(scope.keys)},
        ).all()
        ids = list(dict.fromkeys(r.id for r in rows))
        return self.load(conn, scope, [(i, 1.0, ("voisin",)) for i in ids])

    def search(
        self,
        conn: Connection,
        scope: AccessScope,
        query: str,
        limit: int = 10,
        candidates: int = 30,
        filters: SearchFilters | None = None,
        first: uuid.UUID | None = None,
    ) -> list[Passage]:
        """``first`` : passage dont on sait déjà qu'il répond (question proposée, ADR-0148) ; il passe devant, et les
        droits lui sont vérifiés comme aux autres."""
        filters = filters or SearchFilters()
        if not scope.keys or not query.strip():
            return []
        vector = self.encoder.encode([query])[0]
        rankings = {
            "dense": self.dense(scope, query, candidates, filters, vector),
            "lexical": self.lexical(conn, scope, query, candidates, filters),
        }
        # Chaque groupe (période citée, document désigné) doit être représenté dans le résultat
        # (ADR-0044) : ses propres listes entrent dans la fusion, et son meilleur passage garde une place.
        groups: list[list[uuid.UUID]] = []
        for i, sub in enumerate(sub_queries(query) if self.split_periods else []):
            own = {
                f"dense:p{i}": self.dense(scope, sub, candidates, filters),
                f"lexical:p{i}": self.lexical(conn, scope, sub, candidates, filters),
            }
            rankings |= own
            groups.append([cid for cid, _, _ in rrf(own)])
        if len(filters.document_ids) > 1:
            for i, doc in enumerate(filters.document_ids):
                only = dataclasses.replace(filters, document_ids=(doc,))
                own = {
                    f"dense:d{i}": self.dense(scope, query, PER_DOCUMENT, only, vector),
                    f"lexical:d{i}": self.lexical(conn, scope, query, PER_DOCUMENT, only),
                }
                rankings |= own
                groups.append([cid for cid, _, _ in rrf(own)])
        ranked = rrf(rankings, by_words=self._by_words(conn, rankings))
        if groups:
            head = {cid for cid, _, _ in ranked[:candidates]}
            extra = {ids[0] for ids in groups if ids and ids[0] not in head}
            ranked = ranked[:candidates] + [x for x in ranked[candidates:] if x[0] in extra]
        if filters.document_ids and len(ranked) < limit:
            known = {cid for cid, _, _ in ranked}
            more = self._through(conn, scope, filters.document_ids, limit)
            ranked += [(cid, 0.0, ("parcours",)) for cid in more if cid not in known]
        if first is not None:
            ranked = [(first, 1.0, ("question",)), *(x for x in ranked if x[0] != first)]
        passages = self.load(conn, scope, ranked[: candidates + len(groups)])
        if self.late_check and passages:
            allowed = late_check(conn, scope, list(dict.fromkeys(p.document_id for p in passages)))
            passages = [p for p in passages if p.document_id in allowed]
        # Avant le reclassement : un double ne coûte ni calcul ni place parmi les passages transmis.
        passages = deduplicate(passages, across_documents=len(filters.document_ids) <= 1)
        if self.reranker is not None and len(passages) > 1:
            passages = self.rerank(query, passages)
        if groups:
            passages = cover(passages, groups)
        # Sommaires et index : utiles pour s'orienter, jamais devant un passage de contenu.
        passages = [p for p in passages if not p.navigational] + [p for p in passages if p.navigational]
        if first is not None:
            passages.sort(key=lambda p: p.chunk_id != first)
        return passages[:limit]

    @staticmethod
    def _by_words(conn: Connection, rankings: dict[str, list[uuid.UUID]]) -> set[uuid.UUID]:
        """Parmi les passages trouvés, ceux qu'aucune recherche par le sens ne pouvait trouver : leur document vient
        d'être lu, et son sens se calcule encore. Sans cela, ils passeraient derrière des passages seulement voisins."""
        by_meaning = {cid for name, ids in rankings.items() if name.startswith("dense") for cid in ids}
        found = {cid for ids in rankings.values() for cid in ids} - by_meaning
        if not found:
            return set()
        return set(
            conn.execute(
                text(f"""SELECT c.id FROM chunks c
                         WHERE c.id = ANY(CAST(:ids AS uuid[])) AND {meaning_coming("c.version_id")}"""),
                {"ids": [str(cid) for cid in found]},
            ).scalars()
        )

    @staticmethod
    def _through(
        conn: Connection, scope: AccessScope, document_ids: tuple[uuid.UUID, ...], limit: int
    ) -> list[uuid.UUID]:
        """Document désigné, tout juste lu, dont aucun mot n'est dans la question (« de quoi parle-t-il ? ») : son
        début, puis des passages pris régulièrement jusqu'à la fin. Une fois son sens calculé, c'est inutile."""
        return list(
            conn.execute(
                text(f"""
                WITH p AS (
                    SELECT id, document_id, ordinal,
                           row_number() OVER (PARTITION BY document_id ORDER BY ordinal) AS n,
                           count(*) OVER (PARTITION BY document_id) AS total
                    FROM searchable_chunks
                    WHERE document_id = ANY(CAST(:docs AS uuid[])) AND kind <> 'navigation'
                      AND urag_doc_visible(access_keys, deny_keys, CAST(:keys AS text[]))
                      AND {meaning_coming("version_id")})
                SELECT id FROM p WHERE n <= 3 OR n % greatest(total / :lim, 1) = 0
                ORDER BY n > 3, document_id, ordinal LIMIT :lim"""),
                {"docs": [str(d) for d in document_ids], "keys": list(scope.keys), "lim": limit},
            ).scalars()
        )

    def rerank(self, query: str, passages: list[Passage]) -> list[Passage]:
        """Reclasse les premiers candidats ; appelé après le filtrage des droits, jamais avant."""
        head, tail = passages[: self.rerank_candidates], passages[self.rerank_candidates :]
        scores = self.reranker.scores(query, [f"{p.context}\n{p.text}" if p.context else p.text for p in head])
        ranked = sorted(zip(scores, range(len(head)), head, strict=True), key=lambda x: (-x[0], x[1]))
        return [dataclasses.replace(p, score=s, channels=(*p.channels, "rerank")) for s, _, p in ranked] + tail
