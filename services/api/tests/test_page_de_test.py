# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La page de test /api/v1/docs fonctionne hors ligne et sous une politique CSP compatible."""

from datetime import timedelta

from fastapi.testclient import TestClient
from urag_api.main import create_app
from urag_api.state import AppState
from urag_core.config import Settings
from urag_core.security import TokenService


def _client(docs: bool = True) -> TestClient:
    state = AppState(
        Settings(api_docs=docs), None, None, TokenService(b"k" * 32, timedelta(minutes=5), timedelta(hours=1))
    )
    return TestClient(create_app(state))


def test_page_de_test_fermee_par_defaut():
    """Jamais publiée en production : elle décrit toute l'API (revue de sécurité de la phase 8)."""
    c = _client(docs=False)
    assert c.get("/api/v1/docs").status_code == 404
    assert c.get("/api/v1/openapi.json").status_code == 404
    assert c.get("/api/v1/static/swagger/swagger-ui.css").status_code == 404


def test_page_de_test_sans_ressource_externe():
    c = _client()
    page = c.get("/api/v1/docs")
    assert page.status_code == 200
    assert "http://" not in page.text.replace("http://127", "") and "https://" not in page.text
    assert "'unsafe-inline'" in page.headers["content-security-policy"]
    for asset in ("swagger-ui-bundle.js", "swagger-ui.css"):
        assert c.get(f"/api/v1/static/swagger/{asset}").status_code == 200


def test_csp_stricte_ailleurs_et_jeton_porteur_documente():
    c = _client()
    r = c.get("/api/v1/openapi.json")
    assert "unsafe-inline" not in r.headers["content-security-policy"]
    assert "HTTPBearer" in r.json()["components"]["securitySchemes"]
