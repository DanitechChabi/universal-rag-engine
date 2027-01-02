# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Bibliothèque publique (ADR-0106) : de vrais documents pour essayer Ragoria sans rien confier.

Une vingtaine de textes officiels ou sous licence libre, choisis pour leur utilité (droit des affaires OHADA, travail,
marchés publics, numérique, banque, économie). Le catalogue est livré avec Ragoria ; les fichiers sont téléchargés du
dépôt public d'Archivexa, à la demande, et refusés si leur empreinte diffère.

- Rien n'est téléchargé sans un geste d'un administrateur (ou une démonstration publique).
- Le dossier est fixé par l'installation (``URAG_LIBRARY_DIR``). Sans lui, la bibliothèque n'existe pas.
- Chaque question proposée porte la page où se trouve la réponse, relevée dans le texte et retrouvée par la recherche.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from functools import lru_cache
from itertools import chain, count
from pathlib import Path
from urllib.parse import quote

import httpx
from sqlalchemy import Connection, text
from urag_connectors_base import TransientError
from urag_connectors_base.bibliotheque import library_dir

from .jobs import enqueue

log = logging.getLogger("urag.library")

SETTING = "bibliotheque"
JOB = "fetch_library"
SPACE = "Bibliothèque"
DESCRIPTION = "Textes officiels et documents sous licence libre, pour essayer Ragoria"
TRANSPORT: httpx.BaseTransport | None = None  # remplacé par les essais : jamais le vrai dépôt
ATTEMPTS = 12  # réseau absent : essais espacés jusqu'à une heure


@lru_cache(maxsize=1)
def catalogue() -> dict:
    return json.loads(Path(__file__).with_name("bibliotheque.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def by_name() -> dict[str, dict]:
    return {d["fichier"]: d for d in catalogue()["documents"]}


def written_questions(filename: str | None) -> list[dict] | None:
    """Les questions écrites à la main pour un texte du catalogue, et où se trouve leur réponse. ``None`` : un autre."""
    known = by_name().get(filename or "")
    return None if known is None else [{"text": q["texte"], "place": q.get("lieu")} for q in known["questions"]]


def available() -> bool:
    return library_dir() is not None


def installed(conn: Connection, org_id: uuid.UUID) -> dict | None:
    """Bibliothèque en place : ``source_id``, ``space_id``, ``version``. ``None`` si absente ou retirée."""
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}
    ).scalar_one_or_none()
    if not isinstance(value, dict) or not value.get("source_id"):
        return None
    alive = conn.execute(
        text("SELECT 1 FROM sources WHERE org_id = :o AND id = CAST(:s AS uuid)"),
        {"o": org_id, "s": value["source_id"]},
    ).first()
    return value if alive else None


def _remember(conn: Connection, org_id: uuid.UUID, value: dict, actor: uuid.UUID | None) -> None:
    conn.execute(
        text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                updated_by = EXCLUDED.updated_by"""),
        {"o": org_id, "k": SETTING, "v": json.dumps(value), "u": actor},
    )


def touched(conn: Connection, org_id: uuid.UUID) -> bool:
    """La bibliothèque a déjà été installée une fois, même si un administrateur l'a retirée depuis."""
    return (
        conn.execute(text("SELECT 1 FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}).first()
        is not None
    )


def request(conn: Connection, org_id: uuid.UUID, source_id: str) -> None:
    enqueue(
        conn, org_id, JOB, {"source_id": source_id}, dedup_key=f"library:{source_id}", priority=15,
        max_attempts=ATTEMPTS,
    )  # fmt: skip


def retry(conn: Connection, org_id: uuid.UUID, source_id: str) -> None:
    """Nouvel essai tout de suite, après un échec ou pendant l'attente entre deux essais."""
    waiting = conn.execute(
        text("""UPDATE jobs SET run_after = now() WHERE org_id = :o AND kind = :k AND status = 'queued'
                AND payload->>'source_id' = :s"""),
        {"o": org_id, "k": JOB, "s": source_id},
    ).rowcount
    if not waiting:
        request(conn, org_id, source_id)


def _config(folder: Path) -> str:
    return json.dumps({"roots": [str(folder)], "only_names": sorted(by_name())})


def refresh(conn: Connection, org_id: uuid.UUID, actor: uuid.UUID | None = None) -> dict | None:
    """Suit le catalogue livré avec une nouvelle version de Ragoria, sans toucher aux accès. Rend la bibliothèque
    mise à jour, ou ``None`` s'il n'y avait rien à faire."""
    here, folder, version = installed(conn, org_id), library_dir(), catalogue()["version"]
    if here is None or folder is None or here.get("version") == version:
        return None
    conn.execute(
        text("UPDATE sources SET config = CAST(:c AS jsonb), updated_at = now() WHERE id = CAST(:s AS uuid)"),
        {"c": _config(folder), "s": here["source_id"]},
    )
    here = {**here, "version": version}
    _remember(conn, org_id, here, actor)
    request(conn, org_id, here["source_id"])
    return here


def install(
    conn: Connection, org_id: uuid.UUID, principal_type: str, principal_id: uuid.UUID, actor: uuid.UUID | None = None
) -> dict:
    """Crée l'espace et sa source, l'ouvre à une personne ou à un groupe, et demande le téléchargement. Rejoué,
    n'ajoute que l'accès manquant."""
    folder = library_dir()
    if folder is None:
        raise RuntimeError("cette installation n'a pas de dossier pour la bibliothèque (URAG_LIBRARY_DIR)")
    here = installed(conn, org_id)
    if here is None:
        taken = set(
            conn.execute(text("SELECT lower(name) FROM spaces WHERE org_id = :o"), {"o": org_id}).scalars()
        )  # un espace de l'organisation porte déjà ce nom : jamais réutilisé
        names = chain((SPACE,), (f"{SPACE} publique {i}" for i in count(1)))
        name = next(n for n in names if n.lower() not in taken)
        space = conn.execute(
            text("INSERT INTO spaces (org_id, name, description) VALUES (:o, :n, :d) RETURNING id"),
            {"o": org_id, "n": name, "d": DESCRIPTION},
        ).scalar_one()
        source = conn.execute(
            text("""INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
                    VALUES (:o, :sp, 'local_files', :n, CAST(:c AS jsonb), true) RETURNING id"""),
            {"o": org_id, "sp": space, "n": SPACE, "c": _config(folder)},
        ).scalar_one()
        here = {"version": catalogue()["version"], "source_id": str(source), "space_id": str(space)}
        _remember(conn, org_id, here, actor)
        request(conn, org_id, here["source_id"])
    else:
        here = refresh(conn, org_id, actor) or here
    conn.execute(
        text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                VALUES (:o, CAST(:s AS uuid), CAST(:t AS principal_kind), :p) ON CONFLICT DO NOTHING"""),
        {"o": org_id, "s": here["space_id"], "t": principal_type, "p": principal_id},
    )
    return here


def remove(conn: Connection, org_id: uuid.UUID, actor: uuid.UUID | None = None) -> str | None:
    """Retire la source, ses documents et l'espace s'il ne contient rien d'autre. Rend l'identifiant de la source,
    dont les vecteurs restent à effacer par l'appelant."""
    here = installed(conn, org_id)
    if here is None:
        return None
    conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": here["source_id"]})
    conn.execute(
        text("""DELETE FROM jobs WHERE kind IN ('ingest_document', 'understand_document') AND payload->>'document_id' IN
                (SELECT id::text FROM documents WHERE source_id = CAST(:s AS uuid))"""),
        {"s": here["source_id"]},
    )
    conn.execute(text("DELETE FROM sources WHERE id = CAST(:s AS uuid)"), {"s": here["source_id"]})
    conn.execute(
        text("""DELETE FROM spaces sp WHERE sp.id = CAST(:s AS uuid)
                AND NOT EXISTS (SELECT 1 FROM sources x WHERE x.space_id = sp.id)"""),
        {"s": here["space_id"]},
    )
    _remember(conn, org_id, {"version": here.get("version"), "retiree": True}, actor)
    return here["source_id"]


# ---------------------------------------------------------------------------------------------- fichiers


def _sound(path: Path, doc: dict) -> bool:
    try:
        if path.stat().st_size != doc["octets"]:
            return False
        return hashlib.sha256(path.read_bytes()).hexdigest() == doc["sha256"]
    except OSError:
        return False


def fetch(folder: Path | None = None) -> int:
    """Télécharge ce qui manque, les petits fichiers d'abord ; rend le nombre de fichiers reçus. Un fichier dont
    l'empreinte diffère n'est jamais gardé. Tout échec est signalé à la fin : ce qui est arrivé sert déjà."""
    folder = folder or library_dir()
    if folder is None:
        raise RuntimeError("cette installation n'a pas de dossier pour la bibliothèque (URAG_LIBRARY_DIR)")
    folder.mkdir(parents=True, exist_ok=True)
    base = catalogue()["depot"]
    todo = [d for d in sorted(by_name().values(), key=lambda d: d["octets"]) if not _sound(folder / d["fichier"], d)]
    got, problems = 0, []
    with httpx.Client(
        transport=TRANSPORT, follow_redirects=True, timeout=httpx.Timeout(20, read=60),
        headers={"User-Agent": "Ragoria"},
    ) as client:  # fmt: skip
        for doc in todo:
            part = folder / f"{doc['fichier']}.part"
            try:
                digest, size = hashlib.sha256(), 0
                with client.stream("GET", base + quote(doc["fichier"])) as r, part.open("wb") as out:
                    r.raise_for_status()
                    for block in r.iter_bytes(1 << 18):
                        size += len(block)
                        if size > doc["octets"]:
                            break
                        digest.update(block)
                        out.write(block)
                if size != doc["octets"] or digest.hexdigest() != doc["sha256"]:
                    raise ValueError("empreinte différente de celle du catalogue")
                part.replace(folder / doc["fichier"])
                got += 1
            except (httpx.HTTPError, ValueError, OSError) as e:
                problems.append(f"{doc['fichier']} : {e or type(e).__name__}")
            finally:
                part.unlink(missing_ok=True)
    log.info("bibliothèque : %s fichier(s) reçu(s), %s en échec", got, len(problems))
    if problems:
        raise Incomplete(got, f"{len(problems)} document(s) de la bibliothèque non reçu(s) ; {problems[0]}")
    return got


class Incomplete(TransientError):
    def __init__(self, got: int, message: str) -> None:
        super().__init__(message)
        self.got = got


def lost(conn: Connection, org_id: uuid.UUID, source_id: str) -> bool:
    """Des documents déjà lus n'ont plus leur fichier (sauvegarde restaurée ailleurs, dossier vidé). Une lecture du
    dossier les retirerait : les fichiers sont redemandés d'abord."""
    here, folder = installed(conn, org_id), library_dir()
    if here is None or here["source_id"] != source_id or folder is None:
        return False
    read = conn.execute(
        text("SELECT filename FROM documents WHERE source_id = CAST(:s AS uuid) AND deleted_at IS NULL"),
        {"s": source_id},
    ).scalars()
    return any(name in by_name() and not (folder / name).is_file() for name in read)


def erase(folder: Path | None = None) -> None:
    """Efface les fichiers du catalogue, et eux seuls."""
    folder = folder or library_dir()
    for name in by_name() if folder else ():
        try:
            (folder / name).unlink(missing_ok=True)
        except OSError:
            log.warning("fichier de la bibliothèque non effacé", exc_info=True)


def status(conn: Connection, org_id: uuid.UUID) -> dict:
    """Où en est la bibliothèque, en clair, pour l'écran."""
    docs = catalogue()["documents"]
    out = {
        "available": available(), "documents": len(docs), "size_bytes": sum(d["octets"] for d in docs),
        "state": "absente", "ready": 0, "space_id": None,
    }  # fmt: skip
    here = installed(conn, org_id)
    if here is None:
        return out
    row = conn.execute(
        text("""SELECT count(*) FILTER (WHERE status::text IN ('indexed', 'indexed_with_warning')) AS ready,
                       count(*) FILTER (WHERE status::text IN ('pending', 'processing')) AS reading
                FROM documents WHERE source_id = CAST(:s AS uuid) AND deleted_at IS NULL"""),
        {"s": here["source_id"]},
    ).one()
    job = conn.execute(
        text("""SELECT status::text AS status, attempts FROM jobs WHERE kind = :k AND payload->>'source_id' = :s
                ORDER BY id DESC LIMIT 1"""),
        {"k": JOB, "s": here["source_id"]},
    ).first()
    out.update(ready=row.ready, space_id=here["space_id"])
    if job is not None and job.status == "failed":
        out["state"] = "echec"
    elif job is not None and job.status in ("queued", "running"):
        again = job.attempts > (0 if job.status == "queued" else 1)  # un premier essai n'a pas tout reçu
        out["state"] = "reseau" if again else "telechargement"
    elif row.reading or (row.ready == 0 and job is not None):
        out["state"] = "lecture"
    else:
        out["state"] = "prete"
    return out
