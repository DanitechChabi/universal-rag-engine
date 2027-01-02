# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Recherche, chat (SSE) et conversations (docs/API.md §2 et §3)."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core import site_images
from urag_core.agents import (
    NO_SOURCE,
    VISIBLE,
    agent_sources,
    effective_sources,
    member_space_ids,
    sources_of_spaces,
    visible_agent,
)
from urag_core.audit import record
from urag_core.citations import pages_label
from urag_core.extraction import passage_warning
from urag_core.page_image import has_page
from urag_core.permissions import AccessScope
from urag_core.rag import AgentProfile, web_citation
from urag_core.retrieval import SearchBusy, SearchFilters
from urag_core.versions import version_counts

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

logger = logging.getLogger("urag.api")
# Un relais placé devant le serveur (Cloudflare) réécrit les pages : « [email protected] » à la place d'un courriel.
UNTOUCHED = "no-store, no-transform"

router = APIRouter(tags=["recherche"])


class Filters(BaseModel):
    source_ids: list[uuid.UUID] = Field(default_factory=list)
    doc_classes: list[str] = Field(default_factory=list)
    # Pièces jointes de la question (ADR-0041) ; les droits de l'utilisateur s'appliquent toujours.
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    # Espaces (ADR-0060) : réservés à leurs membres ; restreignent, n'élargissent jamais.
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)

    def to_core(self) -> SearchFilters:
        return SearchFilters(tuple(self.source_ids), tuple(self.doc_classes), tuple(self.document_ids))


def scoped_filters(conn, user: CurrentUser, filters: Filters, agent_scope: set[uuid.UUID] | None) -> SearchFilters:
    """Filtres effectifs : sources demandées, sources des espaces demandés et périmètre de l'agent,
    croisés (ADR-0060 §1.2). Un espace dont on n'est pas membre est refusé comme s'il n'existait pas."""
    requested: set[uuid.UUID] | None = set(filters.source_ids) or None
    if filters.space_ids:
        spaces = set(filters.space_ids)
        if user.has(*DOC_ADMIN):
            known = set(
                conn.execute(
                    text("""SELECT id FROM spaces WHERE id = ANY(CAST(:s AS uuid[]))
                            AND (kind <> 'personnel' OR id = ANY(CAST(:m AS uuid[])))"""),
                    {"s": [str(x) for x in spaces], "m": [str(x) for x in member_space_ids(conn, user.user_id)]},
                ).scalars()
            )
        else:
            known = spaces & member_space_ids(conn, user.user_id)
        if spaces - known:
            raise problem(404, "space.not_found", "Espace introuvable")
        in_spaces = sources_of_spaces(conn, spaces)
        requested = in_spaces if requested is None else requested & in_spaces
    sources = effective_sources(agent_scope, requested)
    return SearchFilters(
        sources if sources is not None else (), tuple(filters.doc_classes), tuple(filters.document_ids)
    )


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)
    filters: Filters = Field(default_factory=Filters)


@router.post("/search")
def search(body: SearchIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    try:
        with state.retriever.admit(), state.db.org(user.org_id) as conn:
            scope = AccessScope.for_user(conn, user.org_id, user.user_id)
            passages = state.retriever.search(
                conn,
                scope,
                body.query,
                limit=body.limit,
                candidates=state.settings.retrieval_candidates,
                filters=scoped_filters(conn, user, body.filters, None),
            )
            record(conn, user.org_id, "search.query", actor=user.user_id, details={"results": len(passages)})
    except SearchBusy:
        raise problem(503, "search.busy", "Serveur occupé : réessayez dans un instant") from None
    return {
        "items": [
            {
                "chunk_id": str(p.chunk_id),
                "document_id": str(p.document_id),
                "title": p.title,
                "source": p.source_name,
                "pages": pages_label(p),
                "section": list(p.section_path),
                "excerpt": p.text[:600],
                "score": round(p.score, 5),
                "suspect": p.suspicious,
                "warning": p.warning,
                "channels": list(p.channels),
            }
            for p in passages
        ]
    }


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    model_id: str | None = None
    filters: Filters = Field(default_factory=Filters)
    # Analyse multi-documents (§8.5) : forme de la réponse et passages plus nombreux.
    # Analyses avancées (ADR-0061) : recherche approfondie, contradictions, versions d'un document.
    task: (
        Literal[
            "synthese",
            "comparaison",
            "chronologie",
            "extraction",
            "discussion",
            "approfondie",
            "contradictions",
            "versions",
            # « Comprendre un papier » (ADR-0090) : explication en mots simples du document joint.
            "papier",
            # Productions (ADR-0086) : le fichier se télécharge ensuite (GET …/messages/{id}/fichier).
            "redaction",
            "tableur",
            "presentation",
            "site",
            "code",
        ]
        | None
    ) = None
    # Comparaison de versions : version antérieure choisie (par défaut, la précédente).
    base_version_id: uuid.UUID | None = None
    # Agent (ADR-0060) : pour une conversation existante, c'est l'agent de la conversation qui compte.
    agent_id: uuid.UUID | None = None
    # Recherche web si les documents ne suffisent pas (ADR-0056) : appliquée seulement si l'organisation l'autorise.
    web: bool = False
    # Code ou site (ADR-0100) : exemples techniques cherchés sur Internet avant d'écrire, si l'organisation l'autorise.
    examples: bool = False


MASKED = "Réponse masquée : un document qu'elle cite ne vous est plus accessible."


def _pages(start: int | None, end: int | None) -> str:
    if start is None:
        return ""
    return f"page {start}" if end in (None, start) else f"pages {start}-{end}"


def _note_failure(state: AppState, user: CurrentUser, data: dict) -> None:
    """Question restée sans réponse parce que l'IA n'a pas répondu : sa cause, en un code, au journal (ADR-0136)."""
    if data.get("code") != "ai.unavailable":
        return
    try:
        with state.db.org(user.org_id) as conn:
            record(conn, user.org_id, "ai.failed", actor=user.user_id, outcome="failure",
                   details={"motif": data.get("motif") or "autre"})  # fmt: skip
    except Exception:  # noqa: BLE001 - la personne lit quand même pourquoi l'IA n'a pas répondu
        logger.warning("échec de l'IA non noté au journal")


def _sse(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/chat")
def chat(body: ChatIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    notices: list[dict] = []
    agent: AgentProfile | None = None
    model_id = body.model_id
    with state.db.org(user.org_id) as conn:
        agent_id = body.agent_id
        if body.conversation_id is not None:
            conv = conn.execute(
                text("SELECT user_id, agent_id FROM conversations WHERE id = :c AND deleted_at IS NULL"),
                {"c": body.conversation_id},
            ).first()
            if conv is None or conv.user_id != user.user_id:
                raise problem(404, "conversation.not_found", "Conversation introuvable")
            agent_id = conv.agent_id  # la conversation garde son agent, quoi que demande l'interface
        scope: set[uuid.UUID] | None = None
        if agent_id is not None:
            row = visible_agent(conn, user.user_id, agent_id)
            if row is None:
                notices.append(
                    {
                        "code": "agent.unavailable",
                        "message": "Cet agent n'est plus disponible : l'assistant général répond.",
                    }
                )
            else:
                agent = AgentProfile(row.id, row.name, row.instructions)
                scope = agent_sources(conn, row.id)
                model_id = model_id or (str(row.model_id) if row.model_id else None)
        filters = scoped_filters(conn, user, body.filters, scope)
        if filters.source_ids == (NO_SOURCE,):
            notices.append(
                {
                    "code": "scope.empty",
                    "message": "Rien à chercher : le périmètre choisi ne contient aucune source"
                    + (f" de l'agent « {agent.name} »." if agent else "."),
                }
            )
    events = state.rag.answer(
        user.org_id,
        user.user_id,
        body.question,
        body.conversation_id,
        filters,
        model_id,
        task=body.task,
        web=body.web,
        agent=agent,
        base_version_id=body.base_version_id,
        examples=body.examples,
    )

    def stream():
        for n in notices:
            yield _sse("notice", n)
        try:
            for e in events:
                if e.name == "error":
                    _note_failure(state, user, e.data)
                yield _sse(e.name, e.data)
        except Exception:  # noqa: BLE001 - base ou index indisponible en cours de route : le flux se termine proprement
            logger.exception("réponse interrompue par une erreur interne")
            yield _sse(
                "error",
                {
                    "code": "server.error",
                    "detail": "Une erreur interne a interrompu la réponse. Réessayez dans un instant.",
                },
            )

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations")
def conversations(
    q: str | None = Query(default=None, max_length=200),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Ses conversations ; ``q`` : recherche littérale dans les titres et dans ses propres questions
    (jamais dans les réponses, qui peuvent reprendre un document devenu inaccessible)."""
    like = "%" + (q or "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text(f"""SELECT c.id, c.title, c.updated_at, a.id AS agent_id, a.name AS agent_name,
                           a.icon AS agent_icon, a.color AS agent_color
                    FROM conversations c
                    LEFT JOIN agents a ON a.id = c.agent_id AND {VISIBLE}
                    WHERE c.user_id = :u AND c.deleted_at IS NULL
                      AND c.api_key_id IS NULL  -- conversations des clés d'API (ADR-0084) : hors historique
                      AND (CAST(:q AS text) IS NULL
                           OR c.title ILIKE :like ESCAPE '\\'
                           OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.role = 'user'
                                      AND m.content ILIKE :like ESCAPE '\\'))
                    ORDER BY c.updated_at DESC LIMIT 200"""),
            {"u": user.user_id, "q": q.strip() if q and q.strip() else None, "like": like},
        ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "title": r.title,
                "updated_at": r.updated_at,
                "agent": _agent_chip(r.agent_id, r.agent_name, r.agent_icon, r.agent_color),
            }
            for r in rows
        ]
    }


def _agent_chip(agent_id, name, icon, color) -> dict | None:
    return {"id": str(agent_id), "name": name, "icon": icon, "color": color} if agent_id else None


class ConversationPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


def _own_conversation(conn, conversation_id: uuid.UUID, user: CurrentUser):
    conv = conn.execute(
        text("SELECT id, title, user_id FROM conversations WHERE id = :c AND deleted_at IS NULL"),
        {"c": conversation_id},
    ).first()
    if conv is None or conv.user_id != user.user_id:
        raise problem(404, "conversation.not_found", "Conversation introuvable")
    return conv


@router.get("/conversations/{conversation_id}/export")
def export_conversation(
    conversation_id: uuid.UUID,
    format: Literal["pdf", "docx", "md"] = "pdf",  # noqa: A002 - nom du paramètre public (docs/API.md)
    message_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Export de la conversation, ou d'une seule réponse (``message_id``) avec sa question (§8.4, §10.4)."""
    from ..export import FORMATS, filename

    view = conversation_view(state, user, conversation_id)
    if message_id is not None:
        ids = [m["id"] for m in view["messages"]]
        if str(message_id) not in ids:
            raise problem(404, "message.not_found", "Réponse introuvable")
        i = ids.index(str(message_id))
        start = i - 1 if i > 0 and view["messages"][i - 1]["role"] == "user" else i
        view = {**view, "messages": view["messages"][start : i + 1]}
    with state.db.org(user.org_id) as conn:
        who = conn.execute(
            text("""SELECT u.display_name, o.name FROM users u JOIN organizations o ON o.id = u.org_id
                    WHERE u.id = :u"""),
            {"u": user.user_id},
        ).one()
        record(
            conn,
            user.org_id,
            "conversation.export",
            actor=user.user_id,
            target_type="conversation",
            target_id=str(conversation_id),
            details={"format": format, "reponse_seule": message_id is not None},
        )
    build, media_type, ext = FORMATS[format]
    content = build(view, who.name, who.display_name)
    name = filename(view["title"], ext)
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"export.{ext}\"; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )


def _production(state: AppState, user: CurrentUser, conversation_id: uuid.UUID, message_id: uuid.UUID,
                action: str | None, details: dict):  # fmt: skip
    """Réponse ``message_id`` prête à devenir un fichier ou un aperçu, avec les droits d'aujourd'hui ; audit de
    ``action`` (``None`` : lecture sans suite, rien à tracer)."""
    from ..livrables import material

    view = conversation_view(state, user, conversation_id)
    with state.db.org(user.org_id) as conn:
        who = conn.execute(
            text("""SELECT u.display_name, o.name FROM users u JOIN organizations o ON o.id = u.org_id
                    WHERE u.id = :u"""),
            {"u": user.user_id},
        ).one()
        found = material(view, str(message_id), who.name, who.display_name)
        if found is None:
            masked = any(m["id"] == str(message_id) and m.get("masked") for m in view["messages"])
            if masked:
                raise problem(409, "message.masked", MASKED)
            raise problem(404, "message.not_found", "Réponse introuvable")
        if refs := set(re.findall(r"\bimages/(p-[0-9a-f]{12})\.webp", found.answer)):
            found.images = site_images.source(site_images.content(conn, user.user_id, refs))
        if action is None:
            return found
        record(
            conn,
            user.org_id,
            action,
            actor=user.user_id,
            target_type="conversation",
            target_id=str(conversation_id),
            details={**details, "message": str(message_id), "forme": found.forme or None},
        )
    return found


# Page web vue dans l'application : isolée (aucun script, aucune requête, origine opaque), encadrable par
# l'application seulement.
PREVIEW_PAGE_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; frame-ancestors 'self'; sandbox"
)


@router.get("/conversations/{conversation_id}/messages/{message_id}/apercu")
def production_preview(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    vue: Literal["classeur", "diapositives", "page", "code", "document"] | None = None,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Aperçu d'une production dans l'application (ADR-0087) : le contenu du fichier, en données, sans
    téléchargement ; mêmes droits que le fichier. Par défaut, la vue de la forme demandée."""
    from ..livrables import DEFAULT_VIEW, preview

    found = _production(state, user, conversation_id, message_id, "conversation.preview", {"vue": vue})
    chosen = vue or DEFAULT_VIEW.get(found.forme, "document")
    return JSONResponse(preview(found, chosen), headers={"Cache-Control": "no-store"})


def _recolored(found, couleurs: str | None):
    from ..livrables import parse_colors

    try:
        found.colors = parse_colors(couleurs)
    except ValueError as e:
        raise problem(422, "code.colors", "Couleurs illisibles") from e
    return found


@router.get("/conversations/{conversation_id}/messages/{message_id}/execution")
def production_run(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    couleurs: str | None = Query(default=None, max_length=1000),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Résultat du code d'une réponse (ADR-0088), comme un artefact : la page HTML (avec ses feuilles de style
    et scripts de la même réponse) ou le SVG et le JavaScript, exécutés dans le cadre de l'aperçu. Origine
    opaque, aucun réseau, aucun formulaire ni fenêtre : le code ne voit ni la session ni les données."""
    from ..livrables import RUN_CSP, runnable_page

    found = _recolored(_production(state, user, conversation_id, message_id, "conversation.run", {}), couleurs)
    page = runnable_page(found)
    if page is None:
        raise problem(
            422, "code.not_runnable", "Ce code ne s'exécute pas dans un navigateur (HTML, CSS, JavaScript, SVG)"
        )
    return Response(
        page,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": "inline",
            "Content-Security-Policy": RUN_CSP,
            "Cache-Control": UNTOUCHED,
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


@router.get("/conversations/{conversation_id}/messages/{message_id}/fichier")
def production_file(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    format: Literal["xlsx", "pptx", "html", "html-relecture", "zip", "docx"],  # noqa: A002 - paramètre public
    apercu: bool = False,
    couleurs: str | None = Query(default=None, max_length=1000),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Fichier d'une réponse (ADR-0086) : classeur, présentation, page web (à publier ou de relecture), code
    ou texte rédigé, fabriqué maintenant à partir de la réponse telle que la personne a le droit de la voir.
    ``apercu`` (page web seulement, ADR-0087) : affichée dans l'application, isolée, au lieu d'être téléchargée.
    ``couleurs`` (code et site, ADR-0100) : palette essayée dans l'aperçu, « r,v,b:r,v,b;… »."""
    from ..livrables import FORMATS, filename

    if apercu and not format.startswith("html"):
        raise problem(422, "preview.unsupported", "Seule la page web s'affiche telle quelle dans l'application")
    found = _production(
        state, user, conversation_id, message_id,
        "conversation.preview" if apercu else "conversation.production", {"format": format},
    )  # fmt: skip
    found = _recolored(found, couleurs)
    build, media_type = FORMATS[format]
    content = build(found)
    name = filename(found, format)
    ext = name.rsplit(".", 1)[-1]
    if apercu:
        return Response(
            content,
            media_type=media_type,
            headers={
                "Content-Disposition": "inline",
                "Content-Security-Policy": PREVIEW_PAGE_CSP,
                "Cache-Control": UNTOUCHED,
                "X-Content-Type-Options": "nosniff",
            },
        )
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"production.{ext}\"; filename*=UTF-8''{quote(name)}",
            "Cache-Control": UNTOUCHED,
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/conversations/{conversation_id}", status_code=204)
def rename_conversation(
    conversation_id: uuid.UUID,
    body: ConversationPatch,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        _own_conversation(conn, conversation_id, user)
        conn.execute(
            text("UPDATE conversations SET title = :t WHERE id = :c"), {"t": body.title.strip(), "c": conversation_id}
        )


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Suppression réelle : messages et citations effacés (cascade) ; l'audit garde la trace de l'action."""
    with state.db.org(user.org_id) as conn:
        _own_conversation(conn, conversation_id, user)
        conn.execute(text("DELETE FROM conversations WHERE id = :c"), {"c": conversation_id})
        record(
            conn,
            user.org_id,
            "conversation.delete",
            actor=user.user_id,
            target_type="conversation",
            target_id=str(conversation_id),
        )


class RewindIn(BaseModel):
    # Réponse dont la question est à reprendre ; absente : la dernière question.
    answer_id: uuid.UUID | None = None


@router.post("/conversations/{conversation_id}/rewind")
def rewind_conversation(
    conversation_id: uuid.UUID,
    body: RewindIn | None = None,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """« Modifier » ou « Réessayer » : retire une question et tout ce qui la suit (réponses, citations).

    Par défaut la dernière question ; avec `answer_id`, la question à laquelle cette réponse répond,
    n'importe où dans la conversation. Renvoie la question retirée ; la question suivante (modifiée,
    ou la même) repart de l'historique antérieur. Suppression réelle ; l'audit garde la trace.
    """
    answer_id = body.answer_id if body else None
    with state.db.org(user.org_id) as conn:
        _own_conversation(conn, conversation_id, user)
        bound = None
        if answer_id is not None:
            bound = conn.execute(
                text("""SELECT created_at FROM messages
                        WHERE id = :a AND conversation_id = :c AND role = 'assistant'"""),
                {"a": answer_id, "c": conversation_id},
            ).scalar()
            if bound is None:
                raise problem(404, "message.not_found", "Réponse introuvable dans cette conversation")
        last = conn.execute(
            text("""SELECT created_at, content FROM messages WHERE conversation_id = :c AND role = 'user'
                      AND (CAST(:b AS timestamptz) IS NULL OR created_at <= CAST(:b AS timestamptz))
                    ORDER BY created_at DESC, id DESC LIMIT 1"""),
            {"c": conversation_id, "b": bound},
        ).first()
        if last is None:
            raise problem(404, "message.not_found", "Aucune question à reprendre")
        removed = conn.execute(
            text("DELETE FROM messages WHERE conversation_id = :c AND created_at >= :t"),
            {"c": conversation_id, "t": last.created_at},
        ).rowcount
        record(
            conn,
            user.org_id,
            "conversation.rewind",
            actor=user.user_id,
            target_type="conversation",
            target_id=str(conversation_id),
            details={"messages_removed": removed, "from_answer": answer_id is not None},
        )
    return {"question": last.content}


@router.get("/conversations/{conversation_id}")
def conversation(
    conversation_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    return conversation_view(state, user, conversation_id)


def conversation_view(state: AppState, user: CurrentUser, conversation_id: uuid.UUID) -> dict:
    """Conversation telle que l'utilisateur a le droit de la voir maintenant (lecture et export)."""
    with state.db.org(user.org_id) as conn:
        conv = _own_conversation(conn, conversation_id, user)
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        messages = conn.execute(
            text("""SELECT id, role::text AS role, content, insufficient, created_at, locality::text AS locality,
                           feedback, attached_documents, web_sources, analysis, actions, ai_masking
                    FROM messages WHERE conversation_id = :c
                    ORDER BY created_at, id"""),
            {"c": conversation_id},
        ).all()
        # Pièces jointes (ADR-0041) : titre seulement si le document est encore accessible.
        attached_ids = sorted({str(d) for m in messages for d in m.attached_documents})
        attached = {
            str(r.id): r
            for r in conn.execute(
                text("""SELECT d.id, d.title, (urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
                                AND d.acl_status = 'complete' AND d.deleted_at IS NULL AND NOT d.excluded) AS ok
                        FROM documents d WHERE d.id = ANY(CAST(:ids AS uuid[]))"""),
                {"keys": list(scope.keys), "ids": attached_ids},
            )
        }
        cites = conn.execute(
            text("""
            SELECT c.message_id, c.rank, c.document_id, c.version_id, c.page_start, c.page_end, c.excerpt, c.also_in,
                   d.title, d.extension,
                   d.source_modified_at, s.name AS source_name, v.warnings,
                   (urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[])) AND d.acl_status = 'complete'
                    AND d.deleted_at IS NULL) AS accessible
            FROM citations c JOIN documents d ON d.id = c.document_id JOIN sources s ON s.id = d.source_id
            LEFT JOIN document_versions v ON v.id = c.version_id
            WHERE c.message_id = ANY(CAST(:ids AS uuid[])) ORDER BY c.rank"""),
            {"keys": list(scope.keys), "ids": [str(m.id) for m in messages]},
        ).all()
        counts = version_counts(conn, [c.document_id for c in cites if c.accessible])
        # « Aussi dans » (ADR-0083) : titres relus avec les droits actuels du lecteur ; un document
        # devenu inaccessible disparaît simplement de la liste.
        twin_ids = sorted({str(d) for c in cites if c.accessible for d in (c.also_in or ())})
        twins = (
            {
                r.id: r.title
                for r in conn.execute(
                    text("""SELECT d.id, d.title FROM documents d WHERE d.id = ANY(CAST(:ids AS uuid[]))
                        AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
                        AND d.acl_status = 'complete' AND d.deleted_at IS NULL"""),
                    {"keys": list(scope.keys), "ids": twin_ids},
                )
            }
            if twin_ids
            else {}
        )
        # Relevé d'une comparaison de versions : montré seulement si le document est encore accessible.
        compared = {
            m.id: m.analysis["document"]["id"]
            for m in messages
            if m.analysis and m.analysis.get("type") == "versions" and m.analysis.get("document")
        }
        visible = {
            str(r.id)
            for r in conn.execute(
                text("""SELECT d.id FROM documents d WHERE d.id = ANY(CAST(:ids AS uuid[]))
                        AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
                        AND d.acl_status = 'complete' AND d.deleted_at IS NULL AND NOT d.excluded"""),
                {"keys": list(scope.keys), "ids": sorted(set(compared.values()))},
            )
        }
    older = {m.id: (m.analysis.get("ancienne") or {}).get("id") for m in messages if m.id in compared}
    by_message: dict = {}
    for c in cites:
        # Droits revérifiés : un document devenu inaccessible n'affiche plus son extrait.
        by_message.setdefault(c.message_id, []).append(
            {
                "rank": c.rank,
                "document_id": str(c.document_id),
                "pages": _pages(c.page_start, c.page_end) if c.accessible else None,
                "title": c.title if c.accessible else None,
                "excerpt": c.excerpt if c.accessible else None,
                "source": c.source_name if c.accessible else None,
                "modified": c.source_modified_at.date().isoformat() if c.accessible and c.source_modified_at else None,
                "warning": passage_warning(c.warnings, c.page_start, c.page_end) if c.accessible else None,
                "accessible": c.accessible,
                "also_in": [
                    {"document_id": str(d), "title": twins[d]} for d in (c.also_in or ()) if c.accessible and d in twins
                ],
                "versions": counts.get(c.document_id, 1) if c.accessible else 1,
                # Une comparaison cite aussi l'ancienne version, dont le fichier n'est plus à la source.
                "page_image": c.accessible and c.message_id not in older and has_page(c.extension, c.page_start),
                **(
                    {"version_tag": "ancienne" if str(c.version_id) == older[c.message_id] else "actuelle"}
                    if c.message_id in older
                    else {}
                ),
            }
        )
    # §8.4 : une réponse qui cite un document devenu inaccessible n'est plus affichée (son texte peut
    # reprendre le contenu du document) ; la question de l'utilisateur reste visible.
    masked = {mid for mid, items in by_message.items() if any(not c["accessible"] for c in items)}
    with state.db.org(user.org_id) as conn:
        chip = conn.execute(
            text(f"""SELECT a.id, a.name, a.icon, a.color FROM conversations c
                     JOIN agents a ON a.id = c.agent_id AND {VISIBLE} WHERE c.id = :c"""),
            {"c": conversation_id, "u": user.user_id},
        ).first()
    return {
        "id": str(conv.id),
        "title": conv.title,
        "agent": _agent_chip(*chip) if chip else None,
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "content": MASKED if m.id in masked else m.content,
                "masked": m.id in masked,
                "insufficient": m.insufficient,
                "locality": m.locality,
                # Données masquées avant l'IA en ligne (ADR-0117) : des nombres par nature, jamais les valeurs.
                "ai_masking": None if m.id in masked else m.ai_masking,
                "feedback": m.feedback,
                "created_at": m.created_at,
                "citations": by_message.get(m.id, []) or [web_citation(x) for x in m.web_sources or []],
                "web": bool(m.web_sources),
                "analysis": None
                if m.id in masked or (m.id in compared and compared[m.id] not in visible)
                else m.analysis,
                # Actions suggérées (ADR-0062) : copie gardée, masquée avec la réponse.
                "actions": None if m.id in masked else m.actions,
                "attachments": [
                    {
                        "document_id": str(d),
                        "title": attached[str(d)].title if attached.get(str(d)) and attached[str(d)].ok else None,
                        "accessible": bool(attached.get(str(d)) and attached[str(d)].ok),
                    }
                    for d in m.attached_documents
                ],
            }
            for m in messages
        ],
    }


class PreferencesIn(BaseModel):
    """Préférences de réponse (ADR-0042) : listes fermées ; ``None`` rétablit le réglage par défaut."""

    longueur: Literal["courte", "detaillee"] | None = None
    presentation: Literal["listes", "paragraphes"] | None = None
    ton: Literal["chaleureux", "direct"] | None = None
    niveau: Literal["simple", "expert"] | None = None
    agent: uuid.UUID | None = None  # agent proposé à chaque nouvelle conversation (jamais envoyé au modèle)


def _visible_agent(conn, agent_id: uuid.UUID | None, user: CurrentUser) -> uuid.UUID | None:
    """Agent encore visible de l'utilisateur ; sinon ``None`` (agent supprimé ou retiré entre-temps)."""
    if agent_id is None:
        return None
    found = conn.execute(
        text(f"SELECT a.id FROM agents a WHERE a.id = :a AND {VISIBLE}"), {"a": agent_id, "u": user.user_id}
    ).scalar()
    return found


@router.get("/chat/quota")
def question_quota(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Questions d'IA en ligne restantes aujourd'hui pour la personne connectée (indicateur de l'assistant).
    ``quota`` est nul quand l'organisation n'utilise pas l'IA en ligne Archivexa : rien à afficher."""
    return {"quota": state.rag.question_quota(user.org_id, user.user_id)}


@router.get("/me/preferences")
def get_preferences(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        prefs = conn.execute(text("SELECT preferences FROM users WHERE id = :u"), {"u": user.user_id}).scalar()
        out = PreferencesIn.model_validate(prefs or {})
        out.agent = _visible_agent(conn, out.agent, user)
    return out.model_dump(mode="json")


@router.put("/me/preferences", status_code=204)
def set_preferences(
    body: PreferencesIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    prefs = body.model_dump(exclude_none=True, mode="json")
    with state.db.org(user.org_id) as conn:
        if body.agent is not None and _visible_agent(conn, body.agent, user) is None:
            raise problem(422, "preferences.agent", "Agent introuvable ou non partagé avec vous")
        conn.execute(
            text("UPDATE users SET preferences = CAST(:p AS jsonb), updated_at = now() WHERE id = :u"),
            {"p": json.dumps(prefs), "u": user.user_id},
        )
        record(conn, user.org_id, "user.preferences", actor=user.user_id, details=prefs)


class FeedbackIn(BaseModel):
    value: Literal[-1, 0, 1]  # 0 : avis retiré


@router.post("/messages/{message_id}/feedback", status_code=204)
def feedback(
    message_id: uuid.UUID,
    body: FeedbackIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Avis de l'auteur sur une réponse (utile / à revoir) : suivi de la qualité, sans texte libre."""
    with state.db.org(user.org_id) as conn:
        updated = conn.execute(
            text("""UPDATE messages m SET feedback = :v FROM conversations c
                    WHERE m.id = :m AND m.role = 'assistant' AND c.id = m.conversation_id
                      AND c.user_id = :u AND c.deleted_at IS NULL RETURNING m.conversation_id"""),
            {"v": body.value or None, "m": message_id, "u": user.user_id},
        ).first()
        if updated is None:
            raise problem(404, "message.not_found", "Réponse introuvable")
        record(
            conn,
            user.org_id,
            "message.feedback",
            actor=user.user_id,
            target_type="message",
            target_id=str(message_id),
            details={"avis": body.value},
        )
    return Response(status_code=204)
