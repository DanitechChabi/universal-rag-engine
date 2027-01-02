# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Documents que l'on peut questionner, et bibliothèque publique pour essayer (ADR-0106).

``GET /me/readable`` répond à la première question d'un nouveau compte : « sur quoi puis-je interroger Ragoria ? ».
Seuls figurent les documents que la personne a le droit de lire, dans les mêmes conditions que la recherche : ce qui est
listé ici se questionne, ce qui ne l'est pas n'existe pas pour elle.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import text
from urag_connectors_base.bibliotheque import library_dir
from urag_core import library, premieres_questions
from urag_core.audit import record
from urag_core.permissions import AccessScope

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["documents à questionner"])

PER_SPACE = 30
VISIBLE = """d.deleted_at IS NULL AND NOT d.excluded AND d.acl_status = 'complete'
             AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))"""


@router.get("/me/readable")
def readable(
    per_space: int = Query(default=PER_SPACE, ge=1, le=100),
    q: str = Query(default="", max_length=100),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Documents lus que la personne peut questionner, par espace ; ``q`` cherche dans les titres, accents ignorés.

    ``total`` compte tout ce qu'elle peut questionner, recherche ou non. ``preparing`` : la bibliothèque publique,
    ouverte à cette personne, arrive encore."""
    with state.db.org(user.org_id) as conn:
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        here = library.installed(conn, user.org_id)
        if not scope.keys:
            return {"total": 0, "reading": 0, "preparing": None, "spaces": []}
        preparing = None
        if here is not None and f"sp:{here['space_id']}" in scope.keys:
            now = library.status(conn, user.org_id)
            if now["state"] not in ("prete", "echec"):
                preparing = {k: now[k] for k in ("state", "ready", "documents")}
        words = [w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for w in q.split()]
        rows = conn.execute(
            text(f"""
            WITH mine AS (
                SELECT d.id, d.title, d.filename, d.extension, d.source_id, d.current_version_id, s.space_id,
                       coalesce(d.source_modified_at, d.created_at) AS dated
                FROM documents d JOIN sources s ON s.id = d.source_id
                WHERE {VISIBLE} AND d.status::text IN ('indexed', 'indexed_with_warning')),
            found AS (
                SELECT * FROM mine WHERE NOT EXISTS (
                    SELECT 1 FROM unnest(CAST(:words AS text[])) w
                    WHERE unaccent(coalesce(title, filename, '')) NOT ILIKE '%' || unaccent(w) || '%' ESCAPE '\\')),
            ranked AS (
                SELECT *, row_number() OVER (PARTITION BY space_id ORDER BY dated DESC, id) AS place,
                       count(*) OVER (PARTITION BY space_id) AS total FROM found)
            SELECT r.*, v.page_count AS pages, v.questions, sp.name, sp.kind::text AS kind
            FROM ranked r JOIN spaces sp ON sp.id = r.space_id
            LEFT JOIN document_versions v ON v.id = r.current_version_id
            WHERE r.place <= :n ORDER BY sp.kind = 'personnel' DESC, lower(sp.name), sp.id, r.place"""),
            {"keys": list(scope.keys), "n": per_space, "words": words},
        ).all()
        source = (
            str(here["source_id"]) if here is not None else None
        )  # la bibliothèque a ses questions, écrites à la main
        offered = premieres_questions.offered(conn, [r for r in rows if str(r.source_id) != source])
        counts = conn.execute(
            text(f"""SELECT count(*) FILTER (WHERE d.status::text IN ('indexed', 'indexed_with_warning')) AS total,
                            count(*) FILTER (WHERE d.status::text IN ('pending', 'processing')) AS reading
                     FROM documents d WHERE {VISIBLE}"""),
            {"keys": list(scope.keys)},
        ).one()
    themes = {x["id"]: x["nom"] for x in library.catalogue()["themes"]}
    order = {d["fichier"]: i for i, d in enumerate(library.catalogue()["documents"])}
    spaces: dict[str, dict] = {}
    counted: set[uuid.UUID] = set()
    for r in rows:
        public = str(r.source_id) == source
        space = spaces.setdefault(  # dépôt, Drive, boîte mail : pour la personne, ce sont « ses documents »
            "personnel" if r.kind == "personnel" else str(r.space_id),
            {
                "id": str(r.space_id),
                "name": "Mes documents" if r.kind == "personnel" else r.name,
                "kind": r.kind,
                "library": public,
                "total": 0,
                "documents": [],
            },
        )
        if r.space_id not in counted:
            counted.add(r.space_id)
            space["total"] += r.total
        item = {
            "id": str(r.id), "title": r.title, "extension": r.extension, "pages": r.pages, "date": r.dated,
            "questions": offered.get(r.current_version_id, []),
        }  # fmt: skip
        known = library.by_name().get(r.filename or "") if public else None
        if known:
            item.update(
                date=None, year=known["annee"], theme=themes.get(known["theme"]), publisher=known["editeur"],
                licence=known["licence"], source=known["source"], order=order[known["fichier"]],
                questions=library.written_questions(r.filename),
            )  # fmt: skip
        space["documents"].append(item)
    for space in spaces.values():
        if space["library"]:  # ordre du catalogue : par thème, du plus utile au plus spécialisé
            space["documents"].sort(key=lambda d: d.pop("order", len(order)))
    return {
        "total": counts.total,
        "reading": counts.reading,
        "preparing": preparing,
        "spaces": list(spaces.values()),
    }


@router.get("/library", dependencies=[Depends(desktop_only)])
def library_status(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        return library.status(conn, user.org_id)


@router.post("/library", status_code=202, dependencies=[Depends(desktop_only)])
def install_library(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """Prépare la bibliothèque, visible de la seule personne qui la demande ; un administrateur l'ouvre ensuite à
    d'autres comme n'importe quel espace. Après un échec, le même geste relance le téléchargement."""
    if not library.available():
        raise problem(422, "library.unavailable", "Cette installation n'a pas de dossier pour la bibliothèque")
    with state.db.org(user.org_id) as conn:
        before = library.installed(conn, user.org_id)
        here = library.install(conn, user.org_id, "user", user.user_id, user.user_id)
        if before is not None and library.status(conn, user.org_id)["state"] in ("echec", "reseau"):
            library.retry(conn, user.org_id, here["source_id"])
        if before is None:
            record(conn, user.org_id, "library.install", actor=user.user_id, target_type="space",
                   target_id=here["space_id"])  # fmt: skip
        return library.status(conn, user.org_id)


@router.delete("/library", status_code=204, dependencies=[Depends(desktop_only)])
def remove_library(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """Retire la bibliothèque : ses documents, son espace et ses fichiers. Les autres documents ne changent pas."""
    with state.db.org(user.org_id) as conn:
        collection = state.ingestion.profile(conn).collection
        source_id = library.remove(conn, user.org_id, user.user_id)
        if source_id is None:
            raise problem(404, "library.absent", "La bibliothèque n'est pas installée")
        record(conn, user.org_id, "library.remove", actor=user.user_id)
        elsewhere = conn.execute(text("SELECT * FROM urag_local_roots_elsewhere(:o)"), {"o": user.org_id}).scalars()
        shared = str(library_dir()) in set(elsewhere)
    state.vectors.delete_where(collection, user.org_id, "source_id", uuid.UUID(source_id))
    if not shared:  # une autre organisation du serveur peut s'en servir
        library.erase()
    return Response(status_code=204)
