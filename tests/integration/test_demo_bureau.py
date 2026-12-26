# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Démonstration publique (ADR-0047) : sources, renommage, sauvegardes et licence réservés à
l'administrateur de l'organisation ; les autres comptes reçoivent « Disponible dans l'application
de bureau ». Hors démonstration, rien ne change."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from urag_api.cli import bootstrap
from urag_api.demo_service import ensure_demo_service
from urag_api.main import create_app
from urag_core.ai import ModelRouter, ModelSpec
from urag_core.embeddings import HashingEncoder

from tests.integration.conftest import login, make_state
from tests.integration.test_phase1 import ScriptedAdapter

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("demo")
    corpus = tmp / "corpus"
    corpus.mkdir()
    (corpus / "note.txt").write_text("Note de démonstration.", encoding="utf-8")
    router = ModelRouter({"fake": ScriptedAdapter()}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"demo-{uuid.uuid4().hex[:6]}"
    bootstrap(database["admin_url"], "Démo", slug, f"adm.{slug}", PASSWORD, "Adm", False)
    admin = login(client, f"adm.{slug}", PASSWORD)
    headers = {"admin": admin}
    for name, roles in (("doc", ["doc_admin"]), ("visiteur", ["user"])):
        r = client.post(
            "/api/v1/users",
            headers=admin,
            json={"login": f"{name}.{slug}", "display_name": name, "password": PASSWORD, "roles": roles},
        )
        assert r.status_code == 201, r.text
        headers[name] = login(client, f"{name}.{slug}", PASSWORD)
    ids = {u["login"].split(".")[0]: u["id"] for u in client.get("/api/v1/users", headers=admin).json()["items"]}
    space = client.post("/api/v1/spaces", headers=admin, json={"name": "Public"}).json()["id"]
    source = client.post(
        "/api/v1/sources",
        headers=admin,
        json={"kind": "local_files", "name": "Corpus", "space_id": space, "config": {"roots": [str(corpus)]}},
    ).json()["id"]
    return {"state": state, "client": client, "h": headers, "source": source, "space": space, "corpus": corpus,
            "ids": ids, "slug": slug, "url": database["admin_url"]}  # fmt: skip


def _actions(env):
    source, corpus = env["source"], str(env["corpus"])
    return [
        ("post", f"/api/v1/sources/{source}/sync", {"mode": "full"}),
        ("put", f"/api/v1/sources/{source}", {"name": "Corpus", "config": {"roots": [corpus]}}),
        ("put", f"/api/v1/sources/{source}/handwriting", {"enabled": False}),
        ("post", "/api/v1/admin/naming-rules", {"name": "Règle", "template": "{titre}"}),
        ("post", "/api/v1/renaming/batches", {"document_ids": []}),
    ]


def test_hors_demo_rien_ne_change(env):
    c, h = env["client"], env["h"]
    env["state"].settings.demo = False
    assert c.get("/api/v1/auth/me", headers=h["visiteur"]).json()["demo"] is False
    r = c.post(f"/api/v1/sources/{env['source']}/sync", headers=h["doc"], json={"mode": "full"})
    assert r.status_code == 202, r.text


def test_demo_reserve_a_l_administrateur(env):
    c, h, state = env["client"], env["h"], env["state"]
    state.settings.demo = True
    try:
        assert c.get("/api/v1/auth/me", headers=h["visiteur"]).json()["demo"] is True
        for who in ("doc", "visiteur"):
            for method, path, body in _actions(env):
                r = getattr(c, method)(path, headers=h[who], json=body)
                assert r.status_code == 403, (who, path, r.text)
                if who == "doc" or "renaming/batches" in path:  # sinon refusé avant, faute de droits
                    assert r.json()["code"] == "demo.desktop_only", (who, path)
                    assert r.json()["title"] == "Disponible dans l'application de bureau"
        # Lecture toujours possible ; l'administrateur garde la main pour entretenir la démonstration.
        assert c.get(f"/api/v1/sources/{env['source']}", headers=h["doc"]).status_code == 200
        r = c.post(f"/api/v1/sources/{env['source']}/sync", headers=h["admin"], json={"mode": "full"})
        assert r.status_code == 202, r.text
    finally:
        state.settings.demo = False


def test_visiteurs_reconnus_sans_le_reglage(env):
    """Constaté en ligne le 24 décembre 2026 : ``URAG_DEMO`` n'était pas posé chez l'hébergeur, et les comptes ouverts
    par le site ne voyaient ni les fonctions grisées ni la visite de l'administration (ADR-0115)."""
    c, h = env["client"], env["h"]
    env["state"].settings.demo = False

    def demo(who: str) -> bool:
        return c.get("/api/v1/auth/me", headers=h[who]).json()["demo"]

    # Un groupe du même nom dans une organisation ordinaire ne change rien.
    groupe = c.post("/api/v1/groups", headers=h["admin"], json={"name": "Démonstration"}).json()["id"]
    membres = [env["ids"]["visiteur"], env["ids"]["doc"]]
    assert c.put(f"/api/v1/groups/{groupe}/members", headers=h["admin"], json=membres).status_code == 204
    assert not demo("visiteur")

    ensure_demo_service(env["url"], env["slug"], f"site.{env['slug']}", None)  # le serveur accueille des visiteurs
    assert demo("visiteur")
    r = c.post("/api/v1/renaming/batches", headers=h["visiteur"], json={"document_ids": []})
    assert (r.status_code, r.json()["code"]) == (403, "demo.desktop_only")
    # Les autres comptes de la même installation gardent toutes leurs fonctions.
    assert not demo("doc") and not demo("admin")
    r = c.post(f"/api/v1/sources/{env['source']}/sync", headers=h["doc"], json={"mode": "full"})
    assert r.status_code == 202, r.text
    # Sorti du groupe, le compte redevient un compte ordinaire.
    assert c.put(f"/api/v1/groups/{groupe}/members", headers=h["admin"], json=[]).status_code == 204
    assert not demo("visiteur")
