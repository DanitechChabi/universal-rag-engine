# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""API publique de Ragoria (ADR-0084), servie sous ``/api/public/v1``.

Application FastAPI à part, montée dans l'application principale : son schéma OpenAPI ne décrit que les
routes publiques et il est toujours publié (``/api/public/v1/openapi.json``, page de test ``/docs``).
Authentification par clé d'API (``Authorization: Bearer rgr_…`` ou ``X-API-Key``) ; mêmes conventions que
l'API de l'application : JSON, dates ISO 8601 en UTC, erreurs RFC 9457 avec un code stable, 404 pour ce
que la clé ne peut pas voir, 429 avec ``Retry-After``.
"""

from __future__ import annotations

import base64
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core.api_plans import (
    KEY_PREFIX,
    QuotaExceeded,
    RateLimited,
    give_back,
    license_features,
    month_start,
    month_usage,
    resolve_plan,
    take_call,
    take_request,
)
from urag_core.audit import record
from urag_core.citations import pages_label
from urag_core.jobs import meaning_coming
from urag_core.permissions import AccessScope
from urag_core.retrieval import SearchBusy, SearchFilters

from .api_access import VISIBLE_DOCS, ApiKey, allowed_spaces, as_filter, key_hash, key_sources, load_key, touch
from .deps import get_state, problem
from .state import AppState

logger = logging.getLogger("urag.api.public")
PREFIX = "/api/public/v1"
TASKS = Literal["synthese", "comparaison", "chronologie", "extraction", "approfondie", "contradictions"]

DESCRIPTION = """
Interrogez les documents de votre organisation depuis vos propres applications. Chaque réponse est
**tirée des documents** et **citée** : titre, pages et extrait de chaque source.

**Authentification** : `Authorization: Bearer rgr_…` (ou en-tête `X-API-Key`). Une clé se crée dans
Ragoria, *Paramètres → API*, par un administrateur de l'organisation. Elle agit avec les droits d'un
compte de l'organisation, relus à chaque appel, et ne voit jamais plus que lui.

**Quotas** : chaque question ou recherche compte pour une requête du mois (toutes clés de
l'organisation). Une question qui n'aboutit pas est rendue. En-têtes renvoyés : `RateLimit-Limit`,
`RateLimit-Remaining`, `RateLimit-Reset` (débit par minute), `X-Quota-Limit`, `X-Quota-Remaining`,
`X-Quota-Reset` (mois en cours).

**Erreurs** : `application/problem+json` avec un `code` stable (`api.invalid_key`, `api.scope`,
`api.rate_limited`, `api.quota_exceeded`, `document.not_found`…).
"""

bearer = HTTPBearer(auto_error=False, description="Clé d'API : rgr_…")
header_key = APIKeyHeader(name="X-API-Key", auto_error=False, description="Clé d'API, autre en-tête possible")


class KeyContext:
    """Clé authentifiée pour la requête en cours, avec les en-têtes de quota à renvoyer."""

    def __init__(self, key: ApiKey) -> None:
        self.key = key
        self.headers: dict[str, str] = {}

    def quota_headers(self, used: int, limit: int, resets_at: datetime) -> None:
        self.headers.update(
            {
                "X-Quota-Limit": str(limit),
                "X-Quota-Remaining": str(max(0, limit - used)),
                "X-Quota-Reset": resets_at.isoformat().replace("+00:00", "Z"),
            }
        )
        if used >= limit * 0.8:
            self.headers["X-Quota-Warning"] = "80"


def authenticate(
    request: Request,
    response: Response,
    state: AppState = Depends(get_state),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    x_api_key: str | None = Depends(header_key),
) -> KeyContext:
    token = (credentials.credentials if credentials else x_api_key or "").strip()
    if not token.startswith(KEY_PREFIX) or len(token) > 200:
        raise problem(401, "api.invalid_key", "Clé d'API absente, invalide, expirée ou révoquée")
    with state.db.anonymous() as conn:
        found = conn.execute(text("SELECT org_id, key_id FROM urag_api_key_org(:h)"), {"h": key_hash(token)}).first()
    if found is None:
        raise problem(401, "api.invalid_key", "Clé d'API absente, invalide, expirée ou révoquée")
    with state.db.org(found.org_id) as conn:
        row = load_key(conn, found.key_id)
        if row is None or row.account_status != "active":
            raise problem(401, "api.invalid_key", "Clé d'API absente, invalide, expirée ou révoquée")
        plan = resolve_plan(conn, license_features(conn))
        try:
            left = take_call(conn, found.org_id, plan)
        except RateLimited as e:
            raise _limited(e) from None
        touch(conn, row.id, row.last_used_at)
    key = ApiKey(
        row.id, row.org_id, row.name, row.prefix, row.account_id, tuple(row.space_ids), frozenset(row.scopes),
        row.expires_at, plan, frozenset(row.roles),
    )  # fmt: skip
    ctx = KeyContext(key)
    now = datetime.now(UTC)
    ctx.headers.update(
        {
            "RateLimit-Limit": str(plan.per_minute),
            "RateLimit-Remaining": str(left),
            "RateLimit-Reset": str(60 - now.second),
        }
    )
    response.headers.update(ctx.headers)
    request.state.api_key = ctx
    return ctx


def _limited(e: RateLimited):
    exc = problem(
        429,
        "api.rate_limited",
        f"Trop d'appels : {e.limit} par minute pour votre offre. Réessayez dans {e.retry_after} s.",
    )
    exc.headers = {"Retry-After": str(e.retry_after), "RateLimit-Limit": str(e.limit), "RateLimit-Remaining": "0"}
    return exc


def _over_quota(e: QuotaExceeded):
    reset = e.usage.resets_at.isoformat().replace("+00:00", "Z")
    exc = problem(
        429, "api.quota_exceeded", f"Quota du mois atteint ({e.usage.limit} requêtes). Il repart le {reset[:10]}."
    )
    seconds = max(1, int((e.usage.resets_at - datetime.now(UTC)).total_seconds()))
    exc.headers = {
        "Retry-After": str(seconds),
        "X-Quota-Limit": str(e.usage.limit),
        "X-Quota-Remaining": "0",
        "X-Quota-Reset": reset,
    }
    return exc


def needs(scope: str):
    def checker(ctx: KeyContext = Depends(authenticate)) -> KeyContext:
        if not ctx.key.allows(scope):
            raise problem(403, "api.scope", f"Cette clé n'a pas la permission « {scope} »")
        return ctx

    return checker


# — modèles —


class Citation(BaseModel):
    rank: int = Field(description="Numéro [n] utilisé dans la réponse")
    document_id: str | None = Field(description="Document cité (null pour une source web)")
    title: str
    source: str | None = Field(description="Source du document (connecteur) ou site web")
    pages: str | None = Field(
        description="Pages citées, par exemple « page 3 » ou « pages 3-4 » ; null sans pagination"
    )
    excerpt: str = Field(description="Extrait cité, 600 caractères au plus")
    version: str | None = None
    warning: str | None = Field(default=None, description="Extrait issu d'une page mal reconnue, ou document incomplet")
    inferred: bool = Field(default=False, description="Source rattachée sans renvoi [n] explicite du modèle")
    web: bool = False
    url: str | None = None
    content_url: str | None = Field(default=None, description="Ouvrir le document cité (permission documents:read)")


class Usage(BaseModel):
    used: int
    limit: int
    remaining: int
    resets_at: datetime
    warning: bool = Field(default=False, description="Vrai à partir de 80 % du quota du mois")


class Answer(BaseModel):
    id: str = Field(description="Identifiant de la réponse")
    conversation_id: str = Field(description="À renvoyer pour poser une question de suite")
    answer: str
    insufficient: bool = Field(description="Vrai si les documents ne permettent pas de répondre")
    citations: list[Citation]
    removed_citations: int = Field(description="Renvois du modèle écartés faute de passage correspondant")
    incomplete: bool = Field(description="Réponse coupée par la limite de longueur du modèle")
    model_locality: Literal["local", "external"] | None = Field(description="IA de l'installation ou IA en ligne")
    notices: list[dict] = Field(default_factory=list, description="Avis : recherche web indisponible, périmètre vide…")
    usage: Usage


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = Field(
        default=None, description="Question de suite dans une conversation de cette clé"
    )
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10, description="Limiter à ces espaces")
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5, description="Limiter à ces documents")
    task: TASKS | None = Field(default=None, description="Analyse : synthèse, comparaison, chronologie, extraction…")
    web: bool = Field(
        default=False, description="Recherche web si les documents ne suffisent pas (si l'organisation l'autorise)"
    )
    stream: bool = Field(default=False, description="Réponse progressive en Server-Sent Events")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"question": "Combien de jours de congés annuels prévoit le règlement intérieur ?"},
                {"question": "Quelle est la procédure pour une demande d'achat ?", "task": "synthese", "stream": True},
            ]
        }
    }


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)

    model_config = {"json_schema_extra": {"examples": [{"query": "délai de conservation des factures", "limit": 5}]}}


class Passage(BaseModel):
    document_id: str
    title: str
    source: str | None
    pages: str | None
    section: list[str]
    excerpt: str
    score: float
    warning: str | None = None


class SearchOut(BaseModel):
    items: list[Passage]
    usage: Usage


class Space(BaseModel):
    id: str
    name: str
    kind: str


class Document(BaseModel):
    id: str
    title: str
    filename: str | None
    mime_type: str | None
    size_bytes: int | None
    source: str
    space: Space | None
    status: str = Field(description="indexed, indexed_with_warning, pending, processing, failed…")
    ready: bool = Field(description="Vrai si le document peut être cité")
    refining: bool = Field(
        default=False,
        description="Vrai juste après la lecture : le document est trouvé par ses mots, son sens se calcule encore",
    )
    version: str | None
    modified_at: datetime | None
    updated_at: datetime


class DocumentPage(BaseModel):
    items: list[Document]
    next_cursor: str | None


class KeyInfo(BaseModel):
    id: str
    name: str
    prefix: str
    scopes: list[str]
    spaces: list[Space]
    expires_at: datetime | None


class Me(BaseModel):
    organization: str
    account: str = Field(description="Compte dont la clé porte les droits")
    key: KeyInfo
    plan: dict[str, Any]
    usage: Usage


# — outils —


def _usage(u) -> dict:
    # warning : 80 % du quota du mois atteints, pour prévenir avant le refus.
    return {
        "used": u.used,
        "limit": u.limit,
        "remaining": u.remaining,
        "resets_at": u.resets_at,
        "warning": u.used >= u.limit * 0.8,
    }


def _spaces(conn, key: ApiKey) -> dict[uuid.UUID, str]:
    allowed = allowed_spaces(conn, key.account_id, key.roles)
    return {s: allowed[s] for s in key.space_ids if s in allowed} if key.space_ids else allowed


def _filters(conn, key: ApiKey, space_ids: list[uuid.UUID], document_ids: list[uuid.UUID]) -> SearchFilters:
    """Sources de la clé, croisées avec les espaces demandés ; un espace hors de la clé est inconnu (404)."""
    if space_ids:
        visible = _spaces(conn, key)
        if set(space_ids) - set(visible):
            raise problem(404, "space.not_found", "Espace introuvable")
        sources = key_sources(conn, list(space_ids))
    elif key.space_ids:  # espaces de la clé encore accessibles au compte ; aucun : rien à chercher
        visible = _spaces(conn, key)
        sources = key_sources(conn, list(visible)) if visible else set()
    else:
        sources = key_sources(conn, [])
    return SearchFilters(as_filter(sources), (), tuple(document_ids))


def _citation(item: dict) -> dict:
    return {
        "rank": item.get("rank"),
        "document_id": item.get("document_id") or None,
        "title": item.get("title") or "",
        "source": item.get("source"),
        "pages": item.get("pages") or None,
        "excerpt": (item.get("excerpt") or "")[:600],
        "version": item.get("version"),
        "warning": item.get("warning"),
        "inferred": bool(item.get("inferred")),
        "web": bool(item.get("web")),
        "url": item.get("url"),
        "content_url": f"{PREFIX}/documents/{item['document_id']}/content" if item.get("document_id") else None,
    }


ERRORS = {"search.busy": 503, "ai.unavailable": 503, "ai.policy": 403, "versions.unavailable": 422}


def _sse(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def create_public_app(state: AppState, install_handlers, static_dir) -> FastAPI:
    app = FastAPI(
        title="API Ragoria",
        version="1.0.0",
        summary="Réponses citées depuis les documents de votre organisation",
        description=DESCRIPTION,
        openapi_url="/openapi.json",
        docs_url=None,
        redoc_url=None,
        servers=[{"url": PREFIX}],
    )
    app.state.urag = state
    install_handlers(app)
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/docs", include_in_schema=False)
    async def docs_page() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=f"{PREFIX}/openapi.json",
            title="API Ragoria — page de test",
            swagger_js_url=f"{PREFIX}/static/swagger/swagger-ui-bundle.js",
            swagger_css_url=f"{PREFIX}/static/swagger/swagger-ui.css",
            swagger_favicon_url=f"{PREFIX}/static/swagger/favicon.png",
        )

    @app.get("/me", response_model=Me, tags=["clé"], summary="La clé, son compte, son offre et le quota du mois")
    def me(ctx: KeyContext = Depends(authenticate), state: AppState = Depends(get_state)):
        key = ctx.key
        with state.db.org(key.org_id) as conn:
            org = conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": key.org_id}).scalar_one()
            account = conn.execute(
                text("SELECT display_name FROM users WHERE id = :u"), {"u": key.account_id}
            ).scalar_one()
            spaces = _spaces(conn, key) if key.space_ids else {}
            kinds = _kinds(conn, list(spaces))
            usage = month_usage(conn, key.plan)
        return {
            "organization": org,
            "account": account,
            "key": {
                "id": str(key.id),
                "name": key.name,
                "prefix": key.prefix,
                "scopes": sorted(key.scopes),
                "spaces": [{"id": str(s), "name": n, "kind": kinds.get(s, "")} for s, n in spaces.items()],
                "expires_at": key.expires_at,
            },  # fmt: skip
            "plan": key.plan.public(),
            "usage": _usage(usage),
        }

    @app.get("/usage", tags=["clé"], summary="Consommation du mois : organisation et cette clé")
    def usage(ctx: KeyContext = Depends(authenticate), state: AppState = Depends(get_state)):
        key = ctx.key
        with state.db.org(key.org_id) as conn:
            total = month_usage(conn, key.plan)
            mine = conn.execute(
                text("SELECT questions, searches FROM api_usage WHERE key_id = :k AND month = :m"),
                {"k": key.id, "m": month_start()},
            ).first()
        return {
            "plan": key.plan.public(),
            "organization": _usage(total),
            "key": {"questions": mine.questions if mine else 0, "searches": mine.searches if mine else 0},
        }

    @app.get("/spaces", response_model=list[Space], tags=["documents"], summary="Espaces que la clé peut interroger")
    def spaces(ctx: KeyContext = Depends(needs("documents:read")), state: AppState = Depends(get_state)):
        with state.db.org(ctx.key.org_id) as conn:
            found = _spaces(conn, ctx.key)
            kinds = _kinds(conn, list(found))
        return [
            {"id": str(s), "name": n, "kind": kinds.get(s, "")}
            for s, n in sorted(found.items(), key=lambda x: x[1].lower())
        ]

    @app.get("/documents", response_model=DocumentPage, tags=["documents"], summary="Documents que la clé peut lire")
    def documents(
        ctx: KeyContext = Depends(needs("documents:read")),
        state: AppState = Depends(get_state),
        q: str | None = Query(default=None, max_length=200, description="Recherche dans les titres"),
        space_id: uuid.UUID | None = Query(default=None),
        ready: bool | None = Query(default=None, description="Seulement les documents prêts (ou seulement les autres)"),
        limit: int = Query(default=50, ge=1, le=200),
        cursor: str | None = Query(default=None, max_length=200),
    ):
        key = ctx.key
        after = _decode_cursor(cursor)
        with state.db.org(key.org_id) as conn:
            filters = _filters(conn, key, [space_id] if space_id else [], [])
            scope = AccessScope.for_user(conn, key.org_id, key.account_id)
            if not scope.keys:
                return {"items": [], "next_cursor": None}
            like = "%" + (q or "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = conn.execute(
                text(f"""SELECT {DOC_COLUMNS} FROM documents d JOIN sources s ON s.id = d.source_id
                         LEFT JOIN spaces sp ON sp.id = s.space_id
                         WHERE {VISIBLE_DOCS}
                           AND (CAST(:q AS text) IS NULL OR d.title ILIKE :like ESCAPE '\\')
                           AND (CAST(:ready AS boolean) IS NULL
                                OR (d.status::text IN ('indexed', 'indexed_with_warning')) = CAST(:ready AS boolean))
                           AND (CAST(:at AS timestamptz) IS NULL
                                OR (d.updated_at, d.id) < (CAST(:at AS timestamptz), CAST(:id AS uuid)))
                         ORDER BY d.updated_at DESC, d.id DESC LIMIT :n"""),
                {
                    "keys": list(scope.keys),
                    "sources": [str(s) for s in filters.source_ids],
                    "q": q.strip() if q and q.strip() else None,
                    "like": like,
                    "ready": ready,
                    "at": after[0] if after else None,
                    "id": after[1] if after else None,
                    "n": limit + 1,
                },  # fmt: skip
            ).all()
        items = [_document(r) for r in rows[:limit]]
        last = rows[limit - 1] if len(rows) > limit else None
        return {"items": items, "next_cursor": _encode_cursor(last.updated_at, last.id) if last else None}

    @app.get(
        "/documents/{document_id}", response_model=Document, tags=["documents"], summary="Un document (métadonnées)"
    )
    def document(
        document_id: uuid.UUID, ctx: KeyContext = Depends(needs("documents:read")), state: AppState = Depends(get_state)
    ):
        key = ctx.key
        with state.db.org(key.org_id) as conn:
            filters = _filters(conn, key, [], [])
            scope = AccessScope.for_user(conn, key.org_id, key.account_id)
            row = None
            if scope.keys:
                row = conn.execute(
                    text(f"""SELECT {DOC_COLUMNS} FROM documents d JOIN sources s ON s.id = d.source_id
                             LEFT JOIN spaces sp ON sp.id = s.space_id WHERE d.id = :d AND {VISIBLE_DOCS}"""),
                    {"d": document_id, "keys": list(scope.keys), "sources": [str(s) for s in filters.source_ids]},
                ).first()
        if row is None:
            raise problem(404, "document.not_found", "Document introuvable")
        return _document(row)

    @app.get(
        "/documents/{document_id}/content",
        tags=["documents"],
        summary="Ouvrir un document : le fichier, ou une redirection vers la source",
        responses={200: {"content": {"application/octet-stream": {}}}, 303: {"description": "Lien de la source"}},
    )
    def document_content(
        document_id: uuid.UUID, ctx: KeyContext = Depends(needs("documents:read")), state: AppState = Depends(get_state)
    ):
        """Droits revérifiés au moment de l'ouverture, comme dans l'application ; journal « document.open »."""
        from .routes.documents import open_for

        key = ctx.key
        with state.db.org(key.org_id) as conn:
            sources = list(_filters(conn, key, [], []).source_ids)
        response = open_for(state, key.org_id, key.account_id, document_id, sources, {"cle_api": str(key.id)})
        response.headers.update(ctx.headers)
        return response

    @app.get("/conversations/{conversation_id}", tags=["questions"], summary="Relire une conversation de cette clé")
    def conversation(
        conversation_id: uuid.UUID, ctx: KeyContext = Depends(needs("questions")), state: AppState = Depends(get_state)
    ):
        """Questions et réponses, citations relues avec les droits du moment (une réponse qui cite un document
        devenu inaccessible est masquée)."""
        from .deps import CurrentUser
        from .routes.chat import conversation_view

        key = ctx.key
        with state.db.org(key.org_id) as conn:
            owner = conn.execute(
                text("SELECT api_key_id FROM conversations WHERE id = :c AND deleted_at IS NULL"),
                {"c": conversation_id},
            ).scalar_one_or_none()
        if owner != key.id:
            raise problem(404, "conversation.not_found", "Conversation introuvable")
        reader = CurrentUser(key.account_id, key.org_id, uuid.UUID(int=0), key.roles)
        view = conversation_view(state, reader, conversation_id)
        return _with_headers(
            {
                "id": view["id"],
                "title": view["title"],
                "messages": [
                    {
                        "id": m["id"],
                        "role": "question" if m["role"] == "user" else "answer",
                        "content": m["content"],
                        "masked": m["masked"],
                        "insufficient": m["insufficient"],
                        "created_at": m["created_at"],
                        "citations": [_citation(c) for c in m["citations"] if c.get("accessible", True)],
                    }
                    for m in view["messages"]
                ],
            },
            ctx,
        )

    @app.post(
        "/search",
        response_model=SearchOut,
        tags=["questions"],
        summary="Passages pertinents, sans génération de réponse",
    )
    def search(
        body: SearchIn,
        ctx: KeyContext = Depends(needs("search")),
        state: AppState = Depends(get_state),
        idempotency_key: str | None = IDEMPOTENCY,
    ):
        key = ctx.key
        replay = _idem_begin(state, ctx, idempotency_key, "search", body)
        if replay is not None:
            return replay
        used = None
        try:
            with state.db.org(key.org_id) as conn:
                filters = _filters(conn, key, body.space_ids, body.document_ids)
                try:
                    used = take_request(conn, key.org_id, key.id, key.plan, "searches")
                except QuotaExceeded as e:
                    raise _over_quota(e) from None
            with state.retriever.admit(), state.db.org(key.org_id) as conn:
                scope = AccessScope.for_user(conn, key.org_id, key.account_id)
                passages = state.retriever.search(
                    conn,
                    scope,
                    body.query,
                    limit=body.limit,
                    candidates=state.settings.retrieval_candidates,
                    filters=filters,
                )
                record(
                    conn, key.org_id, "api.search", actor=key.account_id, target_type="api_key",
                    target_id=str(key.id), details={"results": len(passages)},
                )  # fmt: skip
        except Exception as e:
            if used is not None:  # recherche comptée mais pas rendue : elle ne coûte rien
                with state.db.org(key.org_id) as conn:
                    give_back(conn, key.id, "searches", month_start())
            _idem_abort(state, ctx, idempotency_key)
            if isinstance(e, SearchBusy):
                raise problem(503, "search.busy", "Serveur occupé : réessayez dans un instant") from None
            raise
        ctx.quota_headers(used.used, used.limit, used.resets_at)
        return _idem_finish(
            state,
            ctx,
            idempotency_key,
            {
                "items": [
                    {
                        "document_id": str(p.document_id),
                        "title": p.title,
                        "source": p.source_name,
                        "pages": pages_label(p) or None,
                        "section": list(p.section_path),
                        "excerpt": p.text[:600],
                        "score": round(p.score, 5),
                        "warning": p.warning,
                    }  # fmt: skip
                    for p in passages
                ],
                "usage": _usage(used),
            },
        )

    @app.post(
        "/questions",
        response_model=Answer,
        tags=["questions"],
        summary="Poser une question : réponse citée depuis les documents",
        responses={200: {"content": {"text/event-stream": {}}, "description": "JSON, ou flux SSE si stream = true"}},
    )
    def ask(
        body: QuestionIn,
        ctx: KeyContext = Depends(needs("questions")),
        state: AppState = Depends(get_state),
        idempotency_key: str | None = IDEMPOTENCY,
    ):
        key = ctx.key
        month = month_start()
        if idempotency_key and body.stream:
            raise problem(
                422,
                "idempotency.stream",
                "Idempotency-Key vaut pour une réponse JSON, pas pour un flux (stream = true)",
            )
        replay = _idem_begin(state, ctx, idempotency_key, "questions", body)
        if replay is not None:
            return replay
        try:
            return _ask(body, ctx, state, key, month, idempotency_key)
        except Exception:
            _idem_abort(state, ctx, idempotency_key)
            raise

    def _ask(body: QuestionIn, ctx: KeyContext, state: AppState, key: ApiKey, month, idempotency_key: str | None):
        with state.db.org(key.org_id) as conn:
            if body.conversation_id is not None:
                conv = conn.execute(
                    text("SELECT user_id, api_key_id FROM conversations WHERE id = :c AND deleted_at IS NULL"),
                    {"c": body.conversation_id},
                ).first()
                if conv is None or conv.api_key_id != key.id or conv.user_id != key.account_id:
                    raise problem(404, "conversation.not_found", "Conversation introuvable")
            filters = _filters(conn, key, body.space_ids, body.document_ids)
            try:
                used = take_request(conn, key.org_id, key.id, key.plan, "questions")
            except QuotaExceeded as e:
                raise _over_quota(e) from None
        ctx.quota_headers(used.used, used.limit, used.resets_at)
        notices: list[dict] = []
        if filters.source_ids == as_filter(set()):
            notices.append(
                {
                    "code": "scope.empty",
                    "message": "Rien à chercher : le périmètre de la clé ne contient aucune source.",
                }
            )
        events = state.rag.answer(
            key.org_id,
            key.account_id,
            body.question,
            body.conversation_id,
            filters,
            None,
            task=body.task,
            web=body.web,
            general=False,  # l'API ne rend que des réponses tirées des documents (ADR-0089)
        )
        run = _Run(state, key, month, used)

        if body.stream:

            def stream():
                for n in notices:
                    yield _sse("notice", n)
                for name, data in run.events(events):
                    yield _sse(name, data)

            return StreamingResponse(
                stream(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", **ctx.headers},
            )

        for _ in run.events(events):
            pass
        if run.error is not None:
            code = run.error.get("code", "server.error")
            detail = run.error.get("message") or run.error.get("detail") or "La réponse n'a pas pu être produite."
            raise problem(ERRORS.get(code, 500), code, detail)
        return _idem_finish(
            state,
            ctx,
            idempotency_key,
            {
                "id": run.meta.get("message_id", ""),
                "conversation_id": run.meta.get("conversation_id", ""),
                "answer": run.done.get("answer", ""),
                "insufficient": bool(run.done.get("insufficient")),
                "citations": run.citations,
                "removed_citations": int(run.done.get("removed_citations") or 0),
                "incomplete": bool(run.done.get("reponse_incomplete")),
                "model_locality": (run.meta.get("model") or {}).get("locality"),
                "notices": notices + run.notices,
                "usage": _usage(used),
            },
        )

    return app


class _Run:
    """Une question en cours : évènements filtrés pour l'API, conversation rattachée à la clé, requête rendue
    au quota si la réponse n'aboutit pas."""

    PASS = {"progression", "etape", "notice", "sources", "token", "web"}

    def __init__(self, state: AppState, key: ApiKey, month, used) -> None:
        self.state, self.key, self.month, self.used = state, key, month, used
        self.meta: dict = {}
        self.done: dict = {}
        self.citations: list[dict] = []
        self.notices: list[dict] = []
        self.error: dict | None = None

    def _claim(self, conversation_id: str) -> None:
        with self.state.db.org(self.key.org_id) as conn:
            conn.execute(
                text("UPDATE conversations SET api_key_id = :k WHERE id = :c AND user_id = :u AND api_key_id IS NULL"),
                {"k": self.key.id, "c": conversation_id, "u": self.key.account_id},
            )

    def events(self, events):
        finished = False
        try:
            for e in events:
                if e.name == "meta":
                    self.meta = e.data
                    if e.data.get("conversation_id"):
                        self._claim(e.data["conversation_id"])
                    yield (
                        "meta",
                        {
                            "message_id": e.data.get("message_id"),
                            "conversation_id": e.data.get("conversation_id"),
                            "model_locality": (e.data.get("model") or {}).get("locality"),
                        },
                    )
                elif e.name == "citations":
                    self.citations = [_citation(i) for i in e.data.get("items", [])]
                    yield "citations", {"items": self.citations}
                elif e.name == "done":
                    self.done = e.data
                    finished = True
                    with self.state.db.org(self.key.org_id) as conn:
                        record(
                            conn, self.key.org_id, "api.question", actor=self.key.account_id, target_type="api_key",
                            target_id=str(self.key.id), details={"insufficient": bool(e.data.get("insufficient"))},
                        )  # fmt: skip
                    yield (
                        "done",
                        {
                            "answer": e.data.get("answer", ""),
                            "insufficient": bool(e.data.get("insufficient")),
                            "removed_citations": int(e.data.get("removed_citations") or 0),
                            "incomplete": bool(e.data.get("reponse_incomplete")),
                            "usage": {**_usage(self.used), "resets_at": self.used.resets_at.isoformat()},
                        },
                    )
                elif e.name == "error":
                    self.error = e.data
                    yield "error", {k: v for k, v in e.data.items() if k in ("code", "detail", "message")}
                elif e.name in self.PASS:
                    if e.name == "notice":
                        self.notices.append(e.data)
                    yield e.name, e.data
        except Exception:  # noqa: BLE001 - base ou index indisponible en cours de route
            logger.exception("réponse de l'API interrompue par une erreur interne")
            self.error = {
                "code": "server.error",
                "detail": "Une erreur interne a interrompu la réponse. Réessayez dans un instant.",
            }
            yield "error", self.error
        finally:
            close = getattr(events, "close", None)
            if close is not None:
                close()  # la question abandonnée est effacée (RagService.answer)
            if not finished:  # question sans réponse : rendue au quota
                with self.state.db.org(self.key.org_id) as conn:
                    give_back(conn, self.key.id, "questions", self.month)


DOC_COLUMNS = f"""d.id, d.title, d.filename, d.mime_type, d.size_bytes, d.status::text AS status, d.source_version,
    d.source_modified_at, d.updated_at, s.name AS source_name, sp.id AS space_id, sp.name AS space_name,
    sp.kind::text AS space_kind, {meaning_coming("d.current_version_id")} AS refining"""


def _document(r) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "filename": r.filename,
        "mime_type": r.mime_type,
        "size_bytes": r.size_bytes,
        "source": r.source_name,
        "space": {"id": str(r.space_id), "name": r.space_name, "kind": r.space_kind} if r.space_id else None,
        "status": r.status,
        "ready": r.status in ("indexed", "indexed_with_warning"),
        "refining": r.refining,
        "version": r.source_version,
        "modified_at": r.source_modified_at,
        "updated_at": r.updated_at,
    }


def _kinds(conn, space_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not space_ids:
        return {}
    rows = conn.execute(
        text("SELECT id, kind::text AS kind FROM spaces WHERE id = ANY(CAST(:s AS uuid[]))"),
        {"s": [str(s) for s in space_ids]},
    )
    return {r.id: r.kind for r in rows}


def _encode_cursor(at: datetime, doc_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{at.isoformat()}|{doc_id}".encode()).decode().rstrip("=")


def _decode_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, doc_id = raw.split("|", 1)
        return datetime.fromisoformat(at), uuid.UUID(doc_id)
    except (ValueError, UnicodeDecodeError):
        raise problem(422, "request.bad_cursor", "Curseur de pagination invalide") from None


# — idempotence (Idempotency-Key) —

IDEMPOTENCY = Header(
    default=None,
    alias="Idempotency-Key",
    max_length=200,
    description="Renvoyer la même requête avec la même valeur (24 h) : même réponse, requête comptée une fois",
)
IDEM_TTL_HOURS = 24


def _idem_hash(route: str, body: BaseModel) -> bytes:
    import hashlib

    raw = json.dumps({"route": route, "body": body.model_dump(mode="json")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).digest()


def _idem_begin(state: AppState, ctx: KeyContext, idem: str | None, route: str, body: BaseModel):
    """Réponse déjà donnée pour cette valeur (rejouée sans décompte), ou ``None`` après avoir réservé la valeur."""
    if not idem:
        return None
    from fastapi.responses import JSONResponse

    key = ctx.key
    digest = _idem_hash(route, body)
    with state.db.org(key.org_id) as conn:
        conn.execute(
            # Sans réponse après un quart d'heure : le serveur s'est arrêté en route, la valeur est rendue.
            text("""DELETE FROM api_idempotency WHERE key_id = :k
                    AND (created_at < now() - make_interval(hours => :h)
                         OR (status IS NULL AND created_at < now() - interval '15 minutes'))"""),
            {"k": key.id, "h": IDEM_TTL_HOURS},
        )
        row = conn.execute(
            text("""INSERT INTO api_idempotency (org_id, key_id, idem_key, request_hash) VALUES (:o, :k, :i, :h)
                    ON CONFLICT (key_id, idem_key) DO NOTHING RETURNING 1"""),
            {"o": key.org_id, "k": key.id, "i": idem, "h": digest},
        ).first()
        if row is not None:
            return None
        kept = conn.execute(
            text("SELECT request_hash, status, response FROM api_idempotency WHERE key_id = :k AND idem_key = :i"),
            {"k": key.id, "i": idem},
        ).first()
    if kept is None:  # effacée entre-temps : on la traite comme neuve au prochain essai
        raise problem(409, "idempotency.in_progress", "Requête en cours avec cette Idempotency-Key : réessayez")
    if bytes(kept.request_hash) != digest:
        raise problem(422, "idempotency.mismatch", "Cette Idempotency-Key a déjà servi pour une autre requête")
    if kept.status is None:
        raise problem(409, "idempotency.in_progress", "La même requête est encore en cours : réessayez dans un instant")
    return JSONResponse(kept.response, status_code=kept.status, headers={**ctx.headers, "Idempotent-Replayed": "true"})


def _idem_finish(state: AppState, ctx: KeyContext, idem: str | None, body: dict):
    from fastapi.encoders import jsonable_encoder

    payload = jsonable_encoder(body)
    if idem:
        with state.db.org(ctx.key.org_id) as conn:
            conn.execute(
                text("""UPDATE api_idempotency SET status = 200, response = CAST(:r AS jsonb)
                        WHERE key_id = :k AND idem_key = :i"""),
                {"k": ctx.key.id, "i": idem, "r": json.dumps(payload, ensure_ascii=False)},
            )
    return _with_headers(payload, ctx)


def _idem_abort(state: AppState, ctx: KeyContext, idem: str | None) -> None:
    """Requête en échec : la valeur est libérée, un nouvel essai est traité comme neuf."""
    if idem:
        with state.db.org(ctx.key.org_id) as conn:
            conn.execute(
                text("DELETE FROM api_idempotency WHERE key_id = :k AND idem_key = :i AND status IS NULL"),
                {"k": ctx.key.id, "i": idem},
            )


def _with_headers(body: dict, ctx: KeyContext):
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    return JSONResponse(jsonable_encoder(body), headers=ctx.headers)
