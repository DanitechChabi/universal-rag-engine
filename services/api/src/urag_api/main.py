# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Application FastAPI."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from urag_core import __version__
from urag_core.config import get_settings

from . import metrics, public_api
from .routes import (
    address,
    admin,
    agents,
    ai_admin,
    api_keys,
    assistance,
    audit,
    auth,
    chat,
    connect,
    connections,
    connexion,
    dashboard,
    desktop,
    documents,
    drive_personal,
    entretien,
    identities,
    indexing,
    library,
    license,
    local_ai,
    mail,
    me_documents,
    mises_a_jour,
    oauth,
    papers,
    recovery,
    renaming,
    scim,
    sharing,
    sites,
    tour,
    voice,
    workflows,
)
from .state import AppState

API_PREFIX = "/api/v1"
PUBLIC_PREFIX = public_api.PREFIX
STATIC_DIR = Path(__file__).resolve().parent / "static"
STRICT_CSP = "default-src 'self'; img-src 'self'; frame-ancestors 'none'"
# Interface web servie par l'API en mode Desktop (ADR-0033) : même politique que Caddy en Server.
WEB_CSP = (
    "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
# Dans la fenêtre Windows, la page parle à la fenêtre par l'adresse interne de Tauri, jamais à un autre site.
DESKTOP_CSP = f"{WEB_CSP}; connect-src 'self' ipc: http://ipc.localhost"
# Page de test : la bibliothèque Swagger UI est servie localement (fonctionnement hors ligne) ;
# son script d'initialisation est en ligne, d'où 'unsafe-inline' sur cette seule page.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; frame-ancestors 'none'"
)


logger = logging.getLogger("urag.api")


def install_problem_handlers(app: FastAPI) -> None:
    """Erreurs au format RFC 9457 : même forme pour l'API de l'application et l'API publique."""

    @app.exception_handler(HTTPException)
    async def problem_handler(request: Request, exc: HTTPException):  # RFC 9457
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "title": str(exc.detail)}
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={"type": "about:blank", "status": exc.status_code, **detail},
            headers=getattr(exc, "headers", None),  # ex. Retry-After
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        # Données refusées par la validation : un titre lisible en français, le détail des champs à part.
        fields = [".".join(str(p) for p in err.get("loc", ())[1:]) for err in exc.errors()]
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "about:blank",
                "status": 422,
                "code": "request.invalid",
                "title": "Données invalides : vérifiez les champs saisis.",
                "fields": [f for f in fields if f],
            },
        )

    @app.exception_handler(Exception)
    async def internal_handler(request: Request, exc: Exception):
        # Erreur imprévue : jamais de trace ni de texte brut, un message clair (le détail va au journal).
        logger.exception("erreur interne sur %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            media_type="application/problem+json",
            content={
                "type": "about:blank",
                "status": 500,
                "code": "server.error",
                "title": "Une erreur interne est survenue. Réessayez dans un instant.",
            },
        )


def create_app(state: AppState, warm: bool = False) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if warm:
            # Modèles chargés avant d'accepter des requêtes : la première question n'attend pas
            # leur chargement (≈ 15 s mesurées) ; la sonde de santé n'est verte qu'après.
            await asyncio.to_thread(state.warm_up)
        yield

    docs = state.settings.api_docs
    web_dir = state.settings.web_dir
    app = FastAPI(
        title="Universal RAG Engine",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs else None,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.urag = state

    install_problem_handlers(app)

    @app.exception_handler(scim.ScimError)
    async def scim_handler(request: Request, exc: scim.ScimError):  # RFC 7644 §3.12
        return scim.scim_error_response(exc)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        path = request.url.path
        if path in (f"{API_PREFIX}/docs", f"{PUBLIC_PREFIX}/docs"):
            csp = DOCS_CSP
        elif web_dir is not None and not path.startswith("/api/"):
            csp = DESKTOP_CSP if state.settings.mode == "desktop" else WEB_CSP
        else:
            csp = STRICT_CSP
        response.headers.setdefault("Content-Security-Policy", csp)
        return response

    metrics.install(app, state)
    if docs:
        app.mount(f"{API_PREFIX}/static", StaticFiles(directory=STATIC_DIR), name="static")

    if docs:  # jamais publiée par défaut : décrit toute l'API (URAG_API_DOCS=true en développement)

        @app.get(f"{API_PREFIX}/docs", include_in_schema=False)
        async def docs_page() -> HTMLResponse:
            return get_swagger_ui_html(
                openapi_url=f"{API_PREFIX}/openapi.json",
                title="Universal RAG Engine — page de test",
                swagger_js_url=f"{API_PREFIX}/static/swagger/swagger-ui-bundle.js",
                swagger_css_url=f"{API_PREFIX}/static/swagger/swagger-ui.css",
                swagger_favicon_url=f"{API_PREFIX}/static/swagger/favicon.png",
            )

    for router in (
        auth.router,
        mail.router,
        address.router,  # avant « connect » : « /sources/connect/alfresco » n'est pas un service générique
        connect.router,  # avant admin : « /sources/connect » ne doit pas passer pour un identifiant
        admin.router,
        chat.router,
        documents.router,
        identities.router,
        dashboard.router,
        ai_admin.router,
        local_ai.router,
        recovery.router,
        audit.router,
        license.router,
        oauth.router,
        drive_personal.router,
        connections.router,
        connexion.router,
        me_documents.router,
        library.router,
        papers.router,
        voice.router,
        renaming.router,
        indexing.router,
        agents.router,
        workflows.router,
        scim.router,
        sharing.router,
        sites.router,
        tour.router,
        entretien.router,
        assistance.router,
        mises_a_jour.router,
        api_keys.router,
    ):
        app.include_router(router, prefix=API_PREFIX)
    # API publique (ADR-0084) : application à part, son propre schéma OpenAPI toujours publié.
    app.mount(PUBLIC_PREFIX, public_api.create_public_app(state, install_problem_handlers, STATIC_DIR))
    if state.settings.mode == "desktop" and state.settings.desktop_secret is not None:
        app.include_router(desktop.router, prefix=API_PREFIX)

        @app.middleware("http")
        async def google_drive_loopback(request: Request, call_next):
            # Retour de Google dans le navigateur du système (http://127.0.0.1:<port>/?state=…&code=…),
            # seulement pour un parcours de connexion de Drive en cours (ADR-0033).
            if request.url.path == "/" and drive_personal.owns_desktop_callback(request.query_params):
                return await asyncio.to_thread(drive_personal.desktop_callback, state, request.query_params)
            return await call_next(request)

    if web_dir is not None:
        _serve_web(app, web_dir)
    return app


def _serve_web(app: FastAPI, web_dir: Path) -> None:
    """Fichiers de l'interface ; toute autre adresse hors /api renvoie index.html (routage côté client)."""
    from fastapi.responses import FileResponse

    root = web_dir.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"interface web introuvable : {index}")

    @app.post("/partager", include_in_schema=False)
    async def shared_without_worker():
        """« Partager vers Ragoria » reçu sans service worker actif (ADR-0048) : rien n'est gardé, la
        page explique qu'il faut recommencer."""
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/partager?erreur=1", status_code=303)

    @app.get("/{path:path}", include_in_schema=False)
    async def web(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, detail={"code": "not_found", "title": "Ressource introuvable"})
        if "\0" in path:
            raise HTTPException(404, detail={"code": "not_found", "title": "Ressource introuvable"})
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def app_from_settings() -> FastAPI:
    """Fabrique utilisée par uvicorn : chaque processus construit son propre état."""
    return create_app(AppState.from_settings(get_settings()), warm=True)


def run() -> None:
    import uvicorn

    settings = get_settings()
    if settings.api_workers > 1:
        # Compteurs partagés entre processus (prometheus_client, mode multiprocessus) : dossier vidé
        # au démarrage, avant que les processus ne soient créés.
        import shutil
        import tempfile

        directory = Path(tempfile.gettempdir()) / "urag-prometheus"
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir(mode=0o700)
        os.environ["PROMETHEUS_MULTIPROC_DIR"] = str(directory)
    from urag_core.logs import UVICORN_LOG_CONFIG

    uvicorn.run(
        "urag_api.main:app_from_settings",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        workers=settings.api_workers,
        # Derrière le relais HTTPS (Caddy), seul à joindre l'API sur le réseau interne.
        proxy_headers=True,
        forwarded_allow_ips=settings.forwarded_allow_ips,
        access_log=False,  # remplacé par le journal des requêtes sans paramètres (metrics.py)
        log_config=UVICORN_LOG_CONFIG,
    )
