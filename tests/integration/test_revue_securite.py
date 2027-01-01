# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » importée de test_phase1
"""Revue de sécurité et de robustesse de décembre 2026 : chaque défaut trouvé a son test.

- un espace « Mes documents » ne se partage pas, ne reçoit pas de source et reste invisible de l'administration ;
- deux organisations n'indexent jamais le même dossier local ;
- un nom d'espace déjà pris donne un 409 lisible (et non une erreur 500) ;
- une panne du modèle ne laisse ni question orpheline ni message technique.
"""

from __future__ import annotations

import uuid

import pytest

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env, sync  # noqa: F401

pytestmark = pytest.mark.integration


def _dina(env, monkeypatch, tmp_path):
    c = env["client"]
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    assert c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"], json={"enabled": True}).status_code == 204
    name = f"dina.{uuid.uuid4().hex[:12]}"
    r = c.post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": name, "display_name": "Dina", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    dina = login(c, name, PASSWORD)
    r = c.post(
        "/api/v1/me/documents",
        params={"name": "secret.txt"},
        headers={**dina, "content-type": "application/octet-stream"},
        content="Note privée de Dina : prime annuelle de 777 000 FCFA, projet Kapok.".encode(),
    )
    assert r.status_code == 201, r.text
    env["worker"].run_until_idle()
    return dina


def _sees(env, headers) -> bool:
    items = env["client"].post("/api/v1/search", headers=headers, json={"query": "prime annuelle projet Kapok"}).json()
    return any("777 000" in p["excerpt"] for p in items["items"])


def test_mes_documents_restent_prives(env, monkeypatch, tmp_path):
    c = env["client"]
    dina = _dina(env, monkeypatch, tmp_path)
    assert _sees(env, dina)
    assert not _sees(env, env["admin_a"])
    src = next(
        s for s in c.get("/api/v1/sources", headers=env["admin_a"]).json()["items"] if s["kind"] == "user_upload"
    )
    space_id = src.get("space_id") or src["space"]["id"]
    me = c.get("/api/v1/auth/me", headers=env["admin_a"]).json()

    # L'administrateur ne peut pas s'ajouter aux droits de l'espace personnel…
    r = c.put(
        f"/api/v1/spaces/{space_id}/grants",
        headers=env["admin_a"],
        json=[{"principal_type": "user", "principal_id": me["user_id"]}],
    )
    assert r.status_code == 409, r.text
    assert not _sees(env, env["admin_a"])
    # … ni y rattacher une source…
    r = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "simulator", "name": "Intrus", "space_id": space_id, "config": {}},
    )
    assert r.status_code == 422, r.text
    # … ni voir le dépôt dans l'administration des documents.
    docs = c.get("/api/v1/documents", headers=env["admin_a"], params={"q": "secret"}).json()["items"]
    assert not any(d["filename"] == "secret.txt" for d in docs)


def test_dossier_local_reserve_a_une_organisation(env):
    c = env["client"]
    sync(env)  # l'organisation A indexe déjà env["corpus"]
    me_b = c.get("/api/v1/auth/me", headers=env["admin_b"]).json()
    sp = c.post("/api/v1/spaces", headers=env["admin_b"], json={"name": f"Vol {uuid.uuid4().hex[:4]}"}).json()["id"]
    c.put(
        f"/api/v1/spaces/{sp}/grants",
        headers=env["admin_b"],
        json=[{"principal_type": "user", "principal_id": me_b["user_id"]}],
    )
    for root in (env["corpus"], env["corpus"].parent):  # le dossier lui-même ou un dossier qui le contient
        r = c.post(
            "/api/v1/sources",
            headers=env["admin_b"],
            json={
                "kind": "local_files",
                "name": "Copie",
                "space_id": sp,
                "config": {"roots": [str(root)]},
                "inherit_space_access": True,
            },
        )
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "source.root_not_allowed"


def test_nom_d_espace_deja_pris(env):
    c = env["client"]
    name = f"Juridique {uuid.uuid4().hex[:4]}"
    assert c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": name}).status_code == 201
    r = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": name.upper()})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "space.name_taken"


def test_panne_du_modele_sans_question_orpheline(env, monkeypatch):
    from urag_core.ai import ProviderError

    c = env["client"]
    sync(env)
    before = c.get("/api/v1/conversations", headers=env["bob"]).json()["items"]

    def panne(self, model, messages, result):
        raise ProviderError("Ollama : Client error '404 Not Found' for url 'http://ollama:11434/api/chat'")
        yield ""

    monkeypatch.setattr(type(env["adapter"]), "chat", panne)
    r = c.post("/api/v1/chat", headers=env["bob"], json={"question": "Quel est le loyer mensuel du bail ?"})
    events = sse_events(r.text)
    errors = [data for name, data in events if name == "error"]
    assert errors and errors[0]["code"] == "ai.unavailable"
    # Message clair, sans adresse interne ni code HTTP.
    assert "ollama" not in errors[0]["detail"].lower() and "404" not in errors[0]["detail"]
    # Ni conversation vide ni question seule dans l'historique.
    after = c.get("/api/v1/conversations", headers=env["bob"]).json()["items"]
    assert len(after) == len(before)


def test_donnees_invalides_message_en_francais(env):
    r = env["client"].post("/api/v1/spaces", headers=env["admin_a"], json={"name": ""})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "request.invalid" and body["title"].startswith("Données invalides")
    assert body["fields"] == ["name"]


def test_deconnexion_apres_expiration_du_jeton(env):
    from urag_api.deps import ACCESS_COOKIE, CSRF_COOKIE

    c = env["client"]
    name = f"eli.{uuid.uuid4().hex[:12]}"
    c.post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": name, "display_name": "Eli", "password": PASSWORD, "roles": ["user"]},
    )
    assert c.post("/api/v1/auth/login", json={"login": name, "password": PASSWORD}).status_code == 200
    # Jeton d'accès expiré (simulé : absent) ; il reste le cookie de rafraîchissement.
    c.cookies.delete(ACCESS_COOKIE, path="/api")
    r = c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": c.cookies.get(CSRF_COOKIE) or ""})
    assert r.status_code == 204, r.text
    # La session est fermée : le cookie de rafraîchissement ne rouvre plus rien.
    assert c.post("/api/v1/auth/refresh").status_code == 401


def test_adresse_de_metadonnees_refusee_comme_fournisseur(env):
    r = env["client"].post(
        "/api/v1/admin/ai/providers",
        headers=env["admin_a"],
        json={
            "kind": "openai_compatible",
            "name": "Piège",
            "endpoint": "http://169.254.169.254/v1",
            "locality": "local",
        },
    )
    assert r.status_code == 422, r.text


def test_ticket_d_entree_de_la_demonstration(env, monkeypatch):
    """ADR-0082 : le compte de service crée un ticket ; le visiteur entre une fois, sans mot de passe."""
    from fastapi.testclient import TestClient

    c = env["client"]
    # Identifiant de service propre au test : « site-demo » peut déjà exister (test du compte de service).
    service_login = f"site-demo-{uuid.uuid4().hex[:6]}"
    monkeypatch.setattr(c.app.state.urag.settings, "demo_service_login", service_login)
    users = {}
    for name, roles in ((service_login, ["org_admin"]), (f"demo-{uuid.uuid4().hex[:6]}", ["user"])):
        r = c.post(
            "/api/v1/users",
            headers=env["admin_a"],
            json={"login": name, "display_name": name, "password": PASSWORD, "roles": roles},
        )
        assert r.status_code == 201, r.text
        users[name] = r.json()["id"]
    service = login(c, service_login, PASSWORD)
    visitor = next(u for n, u in users.items() if n != service_login)

    # Un administrateur ordinaire ne crée pas de ticket ; aucun ticket pour un administrateur.
    assert c.post("/api/v1/auth/entry-tickets", headers=env["admin_a"], json={"user_id": visitor}).status_code == 403
    r = c.post("/api/v1/auth/entry-tickets", headers=service, json={"user_id": users[service_login]})
    assert r.status_code == 422

    r = c.post("/api/v1/auth/entry-tickets", headers=service, json={"user_id": visitor})
    assert r.status_code == 201, r.text
    ticket = r.json()["ticket"]

    browser = TestClient(c.app)
    r = browser.post("/api/v1/auth/entry", json={"ticket": ticket})
    assert r.status_code == 200, r.text
    assert browser.get("/api/v1/auth/me").json()["user_id"] == visitor  # session ouverte par cookies
    # Usage unique.
    assert TestClient(c.app).post("/api/v1/auth/entry", json={"ticket": ticket}).status_code == 401
    assert TestClient(c.app).post("/api/v1/auth/entry", json={"ticket": "nimporte.quoi-du-tout"}).status_code == 401
