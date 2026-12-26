# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Application installable (ADR-0048) servie par l'API (mode hébergé, application de bureau) :
manifeste et service worker relus à chaque lancement, aperçus du scanner autorisés (images blob:)
sans rien ouvrir d'autre, aucune copie de /api par le service worker."""

import json
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from urag_api.main import create_app
from urag_api.state import AppState
from urag_core.config import Settings
from urag_core.security import TokenService

PUBLIC = Path(__file__).resolve().parents[3] / "apps" / "web" / "public"


def _client(tmp_path: Path) -> TestClient:
    for name in ("manifest.json", "sw.js", "hors-ligne.html", "hors-ligne.css"):
        (tmp_path / name).write_bytes((PUBLIC / name).read_bytes())
    (tmp_path / "index.html").write_text("<!doctype html><title>Ragoria</title>", encoding="utf-8")
    state = AppState(
        Settings(web_dir=tmp_path), None, None, TokenService(b"k" * 32, timedelta(minutes=5), timedelta(hours=1))
    )
    return TestClient(create_app(state))


def test_manifeste_et_service_worker(tmp_path):
    c = _client(tmp_path)
    sw = c.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.headers["content-type"]
    assert sw.headers["cache-control"] == "no-cache"
    manifest = c.get("/manifest.json")
    assert manifest.status_code == 200 and manifest.headers["cache-control"] == "no-cache"
    data = json.loads(manifest.text)
    assert data["display"] == "standalone" and data["start_url"].startswith("/")
    assert {i["purpose"] for i in data["icons"]} == {"any", "maskable"}
    for icon in data["icons"]:
        assert (PUBLIC / icon["src"].lstrip("/")).is_file(), icon["src"]
    assert data["share_target"]["action"] == "/partager"


def test_politique_de_securite(tmp_path):
    csp = _client(tmp_path).get("/mes-documents").headers["content-security-policy"]
    assert "img-src 'self' data: blob:;" in csp  # aperçus du scanner, rien de plus
    assert "default-src 'self'" in csp and "script-src" not in csp


def test_service_worker_ne_copie_jamais_l_api():
    sw = (PUBLIC / "sw.js").read_text(encoding="utf-8")
    assert 'if (url.pathname.startsWith("/api/")) return;' in sw
    # La règle /api passe avant tout traitement (partage, pages, fichiers).
    assert sw.index('startsWith("/api/")') < sw.index('url.pathname === "/partager"')


def test_partage_sans_service_worker(tmp_path):
    r = _client(tmp_path).post("/partager", files={"fichiers": ("a.txt", b"x")}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/partager?erreur=1"
