"""Application FastAPI."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from urag_core.config import get_settings

from . import metrics
from .routes import (
    admin,
    ai_admin,
    audit,
    auth,
    chat,
    dashboard,
    documents,
    drive_personal,
    identities,
    license,
    oauth,
    recovery,
)
from .state import AppState

API_PREFIX = "/api/v1"
STATIC_DIR = Path(__file__).resolve().parent / "static"
STRICT_CSP = "default-src 'self'; img-src 'self'; frame-ancestors 'none'"
# Page de test : la bibliothèque Swagger UI est servie localement (fonctionnement hors ligne) ;
# son script d'initialisation est en ligne, d'où 'unsafe-inline' sur cette seule page.
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; frame-ancestors 'none'"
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
    app = FastAPI(
        title="Universal RAG Engine",
        version="0.1.0",
        openapi_url=f"{API_PREFIX}/openapi.json" if docs else None,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.urag = state

    @app.exception_handler(HTTPException)
    async def problem_handler(request: Request, exc: HTTPException):  # RFC 9457
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "title": str(exc.detail)}
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={"type": "about:blank", "status": exc.status_code, **detail},
            headers=getattr(exc, "headers", None),  # ex. Retry-After
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        csp = DOCS_CSP if request.url.path == f"{API_PREFIX}/docs" else STRICT_CSP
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
        admin.router,
        chat.router,
        documents.router,
        identities.router,
        dashboard.router,
        ai_admin.router,
        recovery.router,
        audit.router,
        license.router,
        oauth.router,
        drive_personal.router,
    ):
        app.include_router(router, prefix=API_PREFIX)
    return app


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
