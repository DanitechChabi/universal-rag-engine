# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ouverture du document original (scénario de recette 7, docs/API.md §2), et image d'une de ses pages (ADR-0133).

Les droits sont **revérifiés** au moment de l'ouverture (clés d'accès recalculées) ;
un document absent, supprimé ou non autorisé donne la même réponse 404, pour ne
pas révéler son existence. Le fichier est relu dans la source (jamais une copie
conservée par la RAG) et servi dans un bac à sable (CSP ``sandbox``).
"""

from __future__ import annotations

import base64
import dataclasses
import shutil
import tempfile
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi import Path as InAddress
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from sqlalchemy import text
from starlette.background import BackgroundTask
from urag_connectors_base import ConnectorError, DocumentRef, NotFoundError
from urag_core import library, page_words, premieres_questions
from urag_core.audit import record
from urag_core.extraction import EXTRACTORS
from urag_core.jobs import ASKED, enqueue
from urag_core.page_image import PageImage, PageImageError, can_draw, page_image, scanned_words
from urag_core.permissions import AccessScope, late_check
from urag_core.sources import open_connector, personal_sql
from urag_core.versions import list_versions, visible_document

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["documents"])

# Types affichés dans le navigateur ; tout le reste est proposé au téléchargement.
INLINE = {"application/pdf", "image/png", "image/jpeg", "text/plain"}
SANDBOX_CSP = "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; object-src 'self'"

# Pages dessinées en même temps, et pages scannées relues : au-delà, la demande attend son tour, puis renonce.
# Jamais plus de dix demandes à la fois, fichier compris : les questions gardent toujours de quoi répondre.
DRAWING, READING = threading.BoundedSemaphore(2), threading.BoundedSemaphore(1)
PAGES = threading.BoundedSemaphore(10)
DRAWING_WAIT_S = 15.0
NO_PAGE = {
    "absent": (404, "document.page_not_found", "Ce document n'a pas de page à ce numéro"),
    "protected": (422, "document.page_protected", "Ce document est protégé par un mot de passe"),
    "unreadable": (422, "document.page_unreadable", "Cette page ne peut pas être affichée"),
    "slow": (503, "document.page_slow", "Cette page est trop longue à dessiner : ouvrez le document"),
    "busy": (503, "document.page_busy", "Ragoria prépare déjà d'autres pages : réessayez dans un instant"),
    "format": (415, "document.no_page_image", "Ce type de document n'a pas de page à montrer"),
}


def searchable(conn, state: AppState, user: CurrentUser, document_id: uuid.UUID):
    """Les droits de la personne et le document, s'il est de ceux que ses recherches trouvent ; sinon 404."""
    scope = AccessScope.for_user(conn, user.org_id, user.user_id)
    doc = visible_document(conn, scope, document_id, None)
    if doc is not None and state.settings.late_access_check and not late_check(conn, scope, [doc.id]):
        doc = None
    if doc is None:
        raise problem(404, "document.not_found", "Document introuvable")
    return scope, doc


@router.get("/documents/{document_id}/versions")
def document_versions(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Versions de contenu d'un document (ADR-0061), pour « Comparer avec la version précédente ».

    Mêmes droits que la recherche : document actuel visible ; une réindexation n'est pas une version."""
    with state.db.org(user.org_id) as conn:
        _, doc = searchable(conn, state, user, document_id)
        versions = list_versions(conn, doc.id, doc.current_version_id)
    return {
        "document_id": str(doc.id),
        "title": doc.title,
        "items": [{"id": str(v.id), "label": v.label, "date": v.date, "current": v.current} for v in versions],
    }


@router.get("/documents/{document_id}/questions")
def document_questions(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Ce qu'on peut encore demander à un document cité (ADR-0148). Mêmes droits que la recherche."""
    with state.db.org(user.org_id) as conn:
        _, doc = searchable(conn, state, user, document_id)
        row = conn.execute(
            text("""SELECT d.title, d.filename, d.source_id, d.current_version_id, v.questions
                    FROM documents d LEFT JOIN document_versions v ON v.id = d.current_version_id WHERE d.id = :d"""),
            {"d": doc.id},
        ).one()
        here = library.installed(conn, user.org_id)
        items = None
        if here is not None and str(row.source_id) == str(here["source_id"]):
            items = library.written_questions(row.filename)
        if items is None:
            items = premieres_questions.offered(conn, [row]).get(row.current_version_id, [])
    return {"items": items}


@router.get("/documents/{document_id}/open")
def open_document(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    return open_for(state, user.org_id, user.user_id, document_id)


@router.get("/documents/{document_id}/pages/{number}")
def document_page(
    document_id: uuid.UUID,
    number: int = InAddress(ge=1, le=100_000),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Une page telle qu'elle est, en image, avec la place de ses mots : l'interface y surligne la preuve (ADR-0133).

    Mêmes droits que l'ouverture, revérifiés. Le fichier est relu dans sa source et l'image n'est pas gardée."""
    drawn = _page_work(state, user, document_id, DRAWING, lambda path: _drawn(state, user, document_id, number, path))
    with state.db.org(user.org_id) as conn:
        record(
            conn, user.org_id, "document.page", actor=user.user_id, target_type="document", target_id=str(document_id),
            details={"page": number},
        )  # fmt: skip
    return JSONResponse(
        {
            "page": drawn.page,
            "pages": drawn.pages,
            "width": drawn.width,
            "height": drawn.height,
            "words": drawn.words,
            "image": "data:image/webp;base64," + base64.b64encode(drawn.image).decode(),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/documents/{document_id}/pages/{number}/words")
def scanned_page_words(
    document_id: uuid.UUID,
    number: int = InAddress(ge=1, le=100_000),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """La place des mots d'une page scannée, relue sur cette machine quand quelqu'un regarde la preuve (ADR-0133).

    Demandée seulement si la lecture ne l'a pas gardée (ADR-0147) : document lu par une version d'avant. Elle l'est
    alors, pour la fois suivante."""
    engine = state.settings.ocr_engine
    if engine == "none":
        raise problem(*NO_PAGE["format"])

    def reread(path: Path) -> list[list]:
        words = scanned_words(path, number, engine)
        with state.db.org(user.org_id) as conn:
            page_words.remember(conn, document_id, page_words.digest_of(path), number, words)
        return words

    words = _page_work(state, user, document_id, READING, reread)
    return JSONResponse({"page": number, "words": words}, headers={"Cache-Control": "no-store"})


def _drawn(state: AppState, user: CurrentUser, document_id: uuid.UUID, number: int, path: Path) -> PageImage:
    """La page, et la place de ses mots : celle du fichier, ou pour un scan celle que sa lecture a gardée (ADR-0147)."""
    drawn = page_image(path, number)
    if drawn.words:
        return drawn
    with state.db.org(user.org_id) as conn:
        words = page_words.kept(conn, document_id, number)
    return dataclasses.replace(drawn, words=page_words.of_file(words, path))


def _page_work(state: AppState, user: CurrentUser, document_id: uuid.UUID, turn: threading.Semaphore, work_on):
    """Fait travailler le programme à part sur le fichier, relu dans sa source avec les droits de la personne."""
    if not PAGES.acquire(blocking=False):
        raise problem(*NO_PAGE["busy"])
    try:
        return _work_on_page(state, user, document_id, turn, work_on)
    finally:
        PAGES.release()


def _work_on_page(state: AppState, user: CurrentUser, document_id: uuid.UUID, turn: threading.Semaphore, work_on):
    doc, connector = _granted(state, user.org_id, user.user_id, document_id)
    if f".{doc.extension}" in EXTRACTORS and not can_draw(doc.extension):  # Word, Excel, texte : source pas jointe
        raise problem(*NO_PAGE["format"])
    work = _workspace(state)
    try:
        with _refusals(), connector:
            fetched = connector.fetch_content(DocumentRef(doc.external_id, doc.source_version), work)
        if not can_draw(fetched.path.suffix):
            raise problem(*NO_PAGE["format"])
        if not turn.acquire(timeout=DRAWING_WAIT_S):
            raise problem(*NO_PAGE["busy"])
        try:
            return work_on(fetched.path)
        except PageImageError as e:
            raise problem(*NO_PAGE.get(e.reason, NO_PAGE["unreadable"])) from None
        finally:
            turn.release()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _workspace(state: AppState) -> Path:
    state.settings.tmp_dir.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="urag-open-", dir=state.settings.tmp_dir))


@contextmanager
def _refusals() -> Iterator[None]:
    """Les refus de la source deviennent ceux de l'API."""
    try:
        yield
    except NotFoundError:
        raise problem(404, "document.not_found", "Document introuvable") from None
    except ConnectorError:
        raise problem(502, "source.unavailable", "La source du document est indisponible") from None


def _granted(
    state: AppState,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    sources: list[uuid.UUID] | None = None,
    details: dict | None = None,
):
    """Le document et le connecteur de sa source, droits de ``user_id`` revérifiés. Absent, supprimé ou interdit :
    même 404, et une trace dans le journal."""
    with state.db.org(org_id) as conn:
        scope = AccessScope.for_user(conn, org_id, user_id)
        doc = conn.execute(
            text("""
            SELECT d.id, d.external_id, d.source_version, d.title, d.filename, d.extension, d.mime_type,
                   s.id AS source_id, s.kind::text AS kind, s.config, s.secret_id
            FROM documents d JOIN sources s ON s.id = d.source_id
            WHERE d.id = :i AND d.deleted_at IS NULL AND d.acl_status = 'complete'
              AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
              AND (CAST(:src AS uuid[]) IS NULL OR d.source_id = ANY(CAST(:src AS uuid[])))"""),
            {
                "i": document_id,
                "keys": list(scope.keys),
                "src": [str(x) for x in sources] if sources is not None else None,
            },
        ).first()
        if doc is not None and state.settings.late_access_check and not late_check(conn, scope, [doc.id]):
            doc = None  # droit retiré dans la source depuis la dernière synchronisation
        if doc is None:
            record(
                conn,
                org_id,
                "document.open_denied",
                actor=user_id,
                target_type="document",
                target_id=str(document_id),
                details=details or {},
            )
        try:
            connector = (
                open_connector(conn, org_id, doc.source_id, doc.kind, doc.config, doc.secret_id) if doc else None
            )
        except ConnectorError:  # dossier retiré, identifiants refusés… : la source ne permet plus d'ouvrir
            raise problem(
                502, "document.source_unavailable", "La source de ce document ne répond pas : réessayez plus tard"
            ) from None
    if doc is None or connector is None:
        raise problem(404, "document.not_found", "Document introuvable")
    return doc, connector


def open_for(
    state: AppState,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    sources: list[uuid.UUID] | None = None,
    details: dict | None = None,
):
    """Ouvre un document avec les droits de ``user_id``, revérifiés ; ``sources`` restreint encore (clé d'API,
    ADR-0084). Absent, supprimé ou interdit : même 404."""
    doc, connector = _granted(state, org_id, user_id, document_id, sources, details)
    ref = DocumentRef(doc.external_id, doc.source_version)
    work = _workspace(state)
    try:
        with _refusals(), connector:
            link = connector.external_link(ref)
            fetched = None if link else connector.fetch_content(ref, work)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise

    with state.db.org(org_id) as conn:
        record(
            conn, org_id, "document.open", actor=user_id, target_type="document", target_id=str(doc.id),
            details=details or {},
        )  # fmt: skip
    if link:
        shutil.rmtree(work, ignore_errors=True)
        return RedirectResponse(link, status_code=303)

    mime = fetched.mime_type or doc.mime_type or "application/octet-stream"
    filename = doc.filename or f"{doc.title}{fetched.path.suffix}"
    return FileResponse(
        fetched.path,
        media_type=mime,
        filename=filename,
        content_disposition_type="inline" if mime in INLINE else "attachment",
        headers={"Content-Security-Policy": SANDBOX_CSP, "Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, work, ignore_errors=True),
    )


# ------------------------------------------------------------------ administration des documents
# Métadonnées et état d'indexation seulement : jamais le contenu (docs/API.md §2).

DOC_COLUMNS = """
    d.id, d.title, d.filename, d.extension, d.status::text AS status, d.status_detail,
    d.acl_status::text AS acl_status, cardinality(d.access_keys) AS access_key_count,
    cardinality(d.deny_keys) AS deny_key_count, d.excluded, d.source_modified_at, d.source_version,
    d.updated_at, s.id AS source_id, s.name AS source, v.chunk_count"""


# Sources personnelles (« Mes documents », Drive, boîte mail, Nextcloud) : jamais montrées à
# l'administration, sauf à leur propriétaire (revue de sécurité, décembre 2026). Paramètre :me = utilisateur courant.
NOT_OTHERS_PERSONAL = f"""NOT EXISTS (
    SELECT 1 FROM sources ps WHERE ps.id = d.source_id
      AND {personal_sql("ps")}
      AND coalesce(ps.config->>'owner_user_id', '') <> :me)"""


def _doc_item(r) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "filename": r.filename,
        "extension": r.extension,
        "status": r.status,
        "status_detail": r.status_detail,
        "acl_status": r.acl_status,
        "access_key_count": r.access_key_count,
        "deny_key_count": r.deny_key_count,
        "excluded": r.excluded,
        "source_modified_at": r.source_modified_at,
        "source_version": r.source_version,
        "updated_at": r.updated_at,
        "source_id": str(r.source_id),
        "source": r.source,
        "chunk_count": r.chunk_count,
    }


@router.get("/documents")
def list_documents(
    status: str | None = None,
    source_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int = 500,
    offset: int = 0,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    limit, offset = max(1, min(limit, 500)), max(0, offset)
    where = f"""d.deleted_at IS NULL AND {NOT_OTHERS_PERSONAL} AND (CAST(:st AS text) IS NULL OR d.status::text = :st)
               AND (CAST(:src AS uuid) IS NULL OR d.source_id = :src)
               AND (CAST(:q AS text) IS NULL
                    OR d.title ILIKE :like ESCAPE '\\' OR d.filename ILIKE :like ESCAPE '\\')"""
    params = {
        "me": str(user.user_id),
        "st": status,
        "src": str(source_id) if source_id else None,
        "q": q or None,
        # Recherche littérale : « % » et « _ » saisis ne sont pas des jokers SQL.
        "like": "%" + (q or "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",
    }
    with state.db.org(user.org_id) as conn:
        total = conn.execute(text(f"SELECT count(*) FROM documents d WHERE {where}"), params).scalar_one()
        rows = conn.execute(
            text(f"""
            SELECT {DOC_COLUMNS}
            FROM documents d JOIN sources s ON s.id = d.source_id
            LEFT JOIN document_versions v ON v.id = d.current_version_id
            WHERE {where} ORDER BY d.title, d.id LIMIT :lim OFFSET :off"""),
            {**params, "lim": limit, "off": offset},
        ).all()
        counts = dict(
            conn.execute(
                text(
                    "SELECT status::text, count(*) FROM documents d"
                    f" WHERE deleted_at IS NULL AND {NOT_OTHERS_PERSONAL} GROUP BY status"
                ),
                {"me": str(user.user_id)},
            ).all()
        )
    return {"items": [_doc_item(r) for r in rows], "total": total, "by_status": counts}


def _document_or_404(conn, document_id: uuid.UUID, user_id: uuid.UUID):
    row = conn.execute(
        text(f"""
        SELECT {DOC_COLUMNS}, d.acl_snapshot, d.acl_synced_at, d.metadata, d.location, d.author, d.doc_class,
               d.mime_type, d.size_bytes, d.current_version_id
        FROM documents d JOIN sources s ON s.id = d.source_id
        LEFT JOIN document_versions v ON v.id = d.current_version_id
        WHERE d.id = :i AND d.deleted_at IS NULL AND {NOT_OTHERS_PERSONAL}"""),
        {"i": document_id, "me": str(user_id)},
    ).first()
    if row is None:
        raise problem(404, "document.not_found", "Document introuvable")
    return row


@router.get("/documents/{document_id}")
def document_detail(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        r = _document_or_404(conn, document_id, user.user_id)
        versions = conn.execute(
            text("""
            SELECT id, source_version, status::text AS status, chunk_count, page_count, language, extractor,
                   ocr_engine, ocr_min_confidence, warnings, error, created_at, indexed_at, superseded_at,
                   pipeline_version, context
            FROM document_versions WHERE document_id = :i ORDER BY created_at DESC LIMIT 20"""),
            {"i": document_id},
        ).all()
    snapshot = r.acl_snapshot or {}
    return _doc_item(r) | {
        "mime_type": r.mime_type,
        "size_bytes": r.size_bytes,
        "author": r.author,
        "doc_class": r.doc_class,
        "location": r.location,
        "metadata": r.metadata,
        "access": {
            "status": r.acl_status,
            "keys": r.access_key_count,
            "deny_keys": r.deny_key_count,
            "reason": snapshot.get("reason"),
            "synced_at": r.acl_synced_at,
        },
        "versions": [
            {
                "id": str(v.id),
                "current": v.id == r.current_version_id,
                "source_version": v.source_version,
                "status": v.status,
                "chunk_count": v.chunk_count,
                "page_count": v.page_count,
                "language": v.language,
                "extractor": v.extractor,
                "ocr_engine": v.ocr_engine,
                "ocr_min_confidence": v.ocr_min_confidence,
                "warnings": v.warnings,
                "error": v.error,
                "created_at": v.created_at,
                "indexed_at": v.indexed_at,
                "superseded_at": v.superseded_at,
                "pipeline_version": v.pipeline_version,
                "context": v.context,
            }
            for v in versions
        ],
    }


@router.post("/documents/{document_id}/reindex", status_code=202)
def reindex(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Relance le traitement ; un contenu identique déjà indexé avec le même traitement reste inchangé."""
    with state.db.org(user.org_id) as conn:
        _document_or_404(conn, document_id, user.user_id)
        job_id = enqueue(
            conn,
            user.org_id,
            "ingest_document",
            {"document_id": str(document_id)},
            dedup_key=f"ingest:{document_id}",
            priority=ASKED,
        )
        record(
            conn,
            user.org_id,
            "document.reindex",
            actor=user.user_id,
            target_type="document",
            target_id=str(document_id),
        )
    return {"job_id": job_id, "already_queued": job_id is None}


@router.post("/documents/{document_id}/exclude", status_code=204)
def exclude(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Retiré des recherches et des réponses immédiatement ; l'index est conservé (réintégration rapide)."""
    _set_excluded(state, user, document_id, True)


@router.post("/documents/{document_id}/include", status_code=204)
def include(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    _set_excluded(state, user, document_id, False)


def _set_excluded(state: AppState, user: CurrentUser, document_id: uuid.UUID, excluded: bool) -> None:
    with state.db.org(user.org_id) as conn:
        doc = _document_or_404(conn, document_id, user.user_id)
        conn.execute(
            text("UPDATE documents SET excluded = :e, updated_at = now() WHERE id = :i"),
            {"e": excluded, "i": document_id},
        )
        if not excluded and doc.current_version_id is None:  # retiré de l'index : on le réindexe
            conn.execute(text("UPDATE documents SET status = 'pending' WHERE id = :i"), {"i": document_id})
            enqueue(
                conn,
                user.org_id,
                "ingest_document",
                {"document_id": str(document_id)},
                dedup_key=f"ingest:{document_id}",
                priority=ASKED,
            )
        record(
            conn,
            user.org_id,
            "document.exclude" if excluded else "document.include",
            actor=user.user_id,
            target_type="document",
            target_id=str(document_id),
        )


@router.delete("/documents/{document_id}/index", status_code=204)
def remove_from_index(
    document_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Retire le document de l'index (fragments et vecteurs supprimés) et l'exclut des synchronisations
    suivantes. **Le document original n'est jamais touché** dans sa source."""
    with state.db.org(user.org_id) as conn:
        _document_or_404(conn, document_id, user.user_id)
        conn.execute(
            text("""UPDATE documents SET excluded = true, current_version_id = NULL, status = 'excluded',
                    status_detail = 'retiré de l''index par un administrateur', updated_at = now() WHERE id = :i"""),
            {"i": document_id},
        )
        conn.execute(text("DELETE FROM document_versions WHERE document_id = :i"), {"i": document_id})
        collection = state.ingestion.profile(conn).collection
        record(
            conn,
            user.org_id,
            "document.remove_from_index",
            actor=user.user_id,
            target_type="document",
            target_id=str(document_id),
        )
    state.vectors.delete_where(collection, user.org_id, "document_id", document_id)
