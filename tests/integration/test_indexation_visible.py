# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Indicateur d'indexation (GET /api/v1/indexing) : progression visible, portée limitée aux
documents que l'utilisateur peut déjà voir."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from urag_api.main import create_app

from tests.integration.test_mes_documents import _send, _user
from tests.integration.test_phase1 import env  # noqa: F401

pytestmark = pytest.mark.integration


def test_indexation_visible(env, monkeypatch, tmp_path):
    c = env["client"]
    _, dina = _user(env, "Dina")
    _, eli = _user(env, "Eli")
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    r = c.put(
        "/api/v1/admin/settings/uploads",
        headers=env["admin_a"],
        json={"enabled": True, "max_documents": 3, "max_size_mb": 1},
    )
    assert r.status_code == 204, r.text

    # Non connecté : refusé.
    assert TestClient(create_app(env["state"])).get("/api/v1/indexing").status_code == 401

    assert _send(env, dina, "Rapport secret de Dina.txt", b"Le projet Baobab avance bien.").status_code == 201
    vue = c.get("/api/v1/indexing", headers=dina).json()
    assert vue["active"] is True
    assert vue["queued"] + vue["running_count"] >= 1 or vue["scanning"]

    # Un autre utilisateur ne voit rien du dépôt de Dina.
    autre = c.get("/api/v1/indexing", headers=eli).json()
    assert autre["active"] is False and autre["running"] == [] and autre["queued"] == 0

    # L'administrateur voit toute l'organisation ; l'autre organisation ne voit rien.
    assert c.get("/api/v1/indexing", headers=env["admin_a"]).json()["active"] is True
    assert c.get("/api/v1/indexing", headers=env["admin_b"]).json()["active"] is False

    env["worker"].run_until_idle()
    fin = c.get("/api/v1/indexing", headers=dina).json()
    assert fin["active"] is False
    assert fin["done"] >= 1 and fin["failed"] == 0
    assert c.get("/api/v1/indexing", headers=eli).json()["done"] == 0
