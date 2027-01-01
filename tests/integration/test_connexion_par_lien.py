# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connexion des connecteurs par un lien (ADR-0071) : on clique, le service donne son accord, la source est
créée avec ses contenus découverts et synchronisée. Faux Notion, faux Microsoft Graph, faux Google."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import create_engine, text

from tests.integration.test_phase1 import env  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
for name in ("notion", "microsoft365", "google_drive", "slack"):
    sys.path.insert(0, str(ROOT / "connectors" / name))
from fake_google import FakeGoogle  # noqa: E402
from fake_graph import FakeGraph  # noqa: E402
from fake_notion import FakeNotion  # noqa: E402
from fake_slack import FakeSlack  # noqa: E402

pytestmark = pytest.mark.integration


def _query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def _sources(database, kind: str) -> list:
    with create_engine(database["admin_url"]).connect() as conn:
        return conn.execute(
            text("""SELECT s.id, s.name, s.config, s.inherit_space_access, sp.name AS space, sec.ciphertext
                    FROM sources s JOIN spaces sp ON sp.id = s.space_id LEFT JOIN secrets sec ON sec.id = s.secret_id
                    WHERE s.kind = CAST(:k AS source_kind) AND s.config ? 'connect_key'"""),
            {"k": kind},
        ).all()


def _documents(database, source_id) -> int:
    with create_engine(database["admin_url"]).connect() as conn:
        return conn.execute(
            text("SELECT count(*) FROM documents WHERE source_id = :s AND deleted_at IS NULL"), {"s": source_id}
        ).scalar_one()


def test_notion_en_un_clic(env, database, monkeypatch):
    import urag_connector_notion as notion

    fake = FakeNotion()
    fake.workspace["workspace_id"] = str(uuid.uuid4())
    monkeypatch.setattr(notion, "TRANSPORT", fake.transport())
    wiki = fake.add_root("Wiki interne")
    fake.text(fake.sub_page(wiki, "Charte"), "Le badge se rend le dernier jour du contrat.")
    fake.add_root("Brouillon non partagé", shared=False)
    c, admin = env["client"], env["admin_a"]

    # Fermé par défaut : sans application déclarée, pas de lien.
    status = c.get("/api/v1/sources/connect", headers=admin).json()
    items = {i["kind"]: i["available"] for i in status["items"]}
    assert items["notion"] is False
    assert status["possible"] is True  # serveur : l'administrateur peut déclarer l'application
    assert c.get("/api/v1/sources/connect/notion", headers=admin, follow_redirects=False).status_code == 404
    assert c.get("/api/v1/sources/connect", headers=env["bob"]).status_code == 403  # simple utilisateur

    # L'administrateur déclare l'application une fois ; le secret n'est jamais renvoyé.
    app = {"client_id": fake.client_id, "client_secret": fake.client_secret}
    assert c.put("/api/v1/admin/connect/apps/notion", headers=env["bob"], json=app).status_code == 403
    assert c.put("/api/v1/admin/connect/apps/notion", headers=admin, json={"client_id": "x"}).status_code == 422
    assert c.put("/api/v1/admin/connect/apps/notion", headers=admin, json=app).status_code == 204
    listing = c.get("/api/v1/admin/connect/apps", headers=admin)
    assert fake.client_secret not in listing.text
    row = next(i for i in listing.json()["items"] if i["kind"] == "notion")
    assert row["configured"] and row["origin"] == "organisation"
    assert row["redirect_uri"].endswith("/api/v1/sources/connect/notion/callback")
    try:

        def start() -> dict[str, str]:
            r = c.get("/api/v1/sources/connect/notion", headers=admin, follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"].startswith(
                "https://api.notion.com/v1/oauth/authorize?"
            )
            q = _query(r.headers["location"])
            assert q["owner"] == "user" and q["response_type"] == "code" and q["client_id"] == fake.client_id
            return q

        def back(**params):
            return c.get("/api/v1/sources/connect/notion/callback", params=params, follow_redirects=False)

        # État absent ou falsifié, refus sur l'écran de Notion : rien n'est créé.
        q = start()
        assert back(code="x", state="autre").headers["location"] == "/connecteurs?connexion=expired&service=notion"
        q = start()
        r = back(error="access_denied", state=q["state"])
        assert r.headers["location"] == "/connecteurs?connexion=refused&service=notion"
        assert _sources(database, "notion") == []

        q = start()
        r = back(code=fake.authorize(q["redirect_uri"]), state=q["state"])
        assert r.status_code == 303
        out = _query(r.headers["location"])
        assert out["connexion"] == "ok" and out["service"] == "notion"
        [src] = _sources(database, "notion")
        assert str(src.id) == out["source"] and src.name == "Notion · Cabinet Démo" and src.space == "Notion"
        assert src.config["root_pages"] == [wiki]  # seule la page partagée, découverte par la recherche
        assert src.inherit_space_access is False  # Notion ne publie pas de droits : fermé par défaut
        assert fake.token.encode() not in bytes(src.ciphertext)
        env["worker"].run_until_idle()
        assert _documents(database, src.id) >= 1

        # Le code ne sert qu'une fois ; reconnecter le même espace met à jour la même source.
        assert (
            back(code="rejoue", state=start()["state"]).headers["location"].startswith("/connecteurs?connexion=refused")
        )
        q = start()
        r = back(code=fake.authorize(q["redirect_uri"]), state=q["state"])
        assert _query(r.headers["location"])["connexion"] == "updated"
        assert len(_sources(database, "notion")) == 1
        env["worker"].run_until_idle()  # la synchronisation relancée passe par le faux Notion, jamais par le réseau
    finally:
        c.delete("/api/v1/admin/connect/apps/notion", headers=admin)
    assert c.get("/api/v1/sources/connect/notion", headers=admin, follow_redirects=False).status_code == 404


def test_microsoft365_consentement_administrateur(env, database, monkeypatch):
    import urag_connector_microsoft365 as m365

    graph = FakeGraph()
    graph.add_file("Statuts.txt", "Statuts : le siège social est à Cotonou.")
    monkeypatch.setattr(m365, "TRANSPORT", graph.transport())
    c, admin = env["client"], env["admin_a"]
    app = {"client_id": graph.client_id, "client_secret": "mauvais-secret"}
    assert c.put("/api/v1/admin/connect/apps/microsoft365", headers=admin, json=app).status_code == 204
    try:

        def start() -> dict[str, str]:
            r = c.get("/api/v1/sources/connect/microsoft365", headers=admin, follow_redirects=False)
            location = r.headers["location"]
            assert location.startswith("https://login.microsoftonline.com/organizations/v2.0/adminconsent?")
            q = _query(location)
            assert q["scope"] == "https://graph.microsoft.com/.default" and q["client_id"] == graph.client_id
            return q

        def back(**params):
            r = c.get("/api/v1/sources/connect/microsoft365/callback", params=params, follow_redirects=False)
            return _query(r.headers["location"])

        assert back(state=start()["state"], error="consent_required", admin_consent="True")["connexion"] == "refused"
        assert back(state=start()["state"], tenant=graph.tenant)["connexion"] == "refused"  # pas de consentement
        # Mauvais secret : Microsoft refuse le jeton ; l'administrateur est invité à réessayer.
        assert back(state=start()["state"], admin_consent="True", tenant=graph.tenant)["connexion"] == "pending"
        app["client_secret"] = graph.client_secret
        assert c.put("/api/v1/admin/connect/apps/microsoft365", headers=admin, json=app).status_code == 204
        out = back(state=start()["state"], admin_consent="True", tenant=graph.tenant)
        assert out["connexion"] == "ok", out
        [src] = _sources(database, "microsoft365")
        assert src.config["tenant_id"] == graph.tenant and src.config["client_id"] == graph.client_id
        assert src.config["sites"] == ["contoso.sharepoint.com/sites/Juridique"]  # site personnel exclu
        assert graph.client_secret.encode() not in bytes(src.ciphertext)
        env["worker"].run_until_idle()
        assert _documents(database, src.id) >= 1
    finally:
        c.delete("/api/v1/admin/connect/apps/microsoft365", headers=admin)


def test_google_workspace_par_l_administrateur(env, database, monkeypatch):
    import urag_connector_google_drive as gd

    suffix = uuid.uuid4().hex[:6]
    fake = FakeGoogle(domain=f"lien-{suffix}.example")
    fake.add_file("note.txt", "Note interne : l'inventaire a lieu le 3 juin.")
    monkeypatch.setattr(gd, "TRANSPORT", fake.transport())
    monkeypatch.setattr(env["state"], "oauth_transport", fake.transport())
    c, admin = env["client"], env["admin_a"]
    # L'application Google déclarée pour la connexion (ADR-0031) suffit : aucune autre saisie.
    url = "/api/v1/admin/auth/providers/google"
    google_app = {"enabled": False, "client_id": "cid.apps.googleusercontent.com", "client_secret": "secret-google"}
    assert c.put(url, headers=admin, json=google_app).status_code == 204
    try:
        row = next(i for i in c.get("/api/v1/admin/connect/apps", headers=admin).json()["items"]
                   if i["kind"] == "google_drive")  # fmt: skip
        assert row["configured"] and row["origin"] == "connexion"

        def connect(scope: str) -> dict[str, str]:
            r = c.get("/api/v1/sources/connect/google_drive", headers=admin, follow_redirects=False)
            q = _query(r.headers["location"])
            assert q["access_type"] == "offline" and q["prompt"] == "consent" and q["code_challenge_method"] == "S256"
            for s in ("drive.readonly", "admin.directory.user.readonly", "admin.directory.group.member.readonly"):
                assert s in q["scope"]
            code = f"code-{uuid.uuid4().hex[:6]}"
            fake.codes[code] = {"email": fake.admin, "scope": scope}
            r = c.get("/api/v1/sources/connect/google_drive/callback", params={"code": code, "state": q["state"]},
                      follow_redirects=False)  # fmt: skip
            return _query(r.headers["location"])

        assert connect("openid email https://www.googleapis.com/auth/drive.readonly")["connexion"] == "scope"
        full = " ".join(["openid", "email", gd.SCOPE_DRIVE, gd.SCOPE_USERS, gd.SCOPE_GROUPS, gd.SCOPE_MEMBERS])
        out = connect(full)
        assert out["connexion"] == "ok", out
        [src] = [s for s in _sources(database, "google_drive") if s.config["connect_key"] == fake.domain]
        assert src.config["auth"] == "oauth" and src.config["admin_email"] == fake.admin
        assert src.name == f"Google Drive · {fake.domain}"
        assert b"rt-" not in bytes(src.ciphertext)
        env["worker"].run_until_idle()
        assert _documents(database, src.id) >= 1
        assert c.get(f"/api/v1/sources/{src.id}", headers=admin).json()["status"] == "active"
    finally:
        c.put(url, headers=admin, json={"enabled": False, "client_id": "", "drive_personal": False})


def test_slack_en_un_clic(env, database, monkeypatch):
    import urag_connector_slack as slack

    fake = FakeSlack()
    fake.team["id"] = f"T{uuid.uuid4().hex[:8].upper()}"
    monkeypatch.setattr(slack, "TRANSPORT", fake.transport())
    awa = fake.user("Awa", "awa@cabinet.test")
    c, admin = env["client"], env["admin_a"]
    app = {"client_id": fake.client_id, "client_secret": fake.client_secret}
    assert c.put("/api/v1/admin/connect/apps/slack", headers=admin, json=app).status_code == 204
    try:

        def start() -> dict[str, str]:
            r = c.get("/api/v1/sources/connect/slack", headers=admin, follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"].startswith("https://slack.com/oauth/v2/authorize?")
            q = _query(r.headers["location"])
            assert q["client_id"] == fake.client_id and set(q["scope"].split(",")) == set(slack.SCOPES)
            return q

        def back(**params):
            return c.get("/api/v1/sources/connect/slack/callback", params=params, follow_redirects=False)

        # Portées retirées dans la fenêtre de Slack : refus expliqué, rien n'est créé.
        fake.granted = "channels:read,channels:history"
        q = start()
        out = _query(back(code=fake.authorize(q["redirect_uri"]), state=q["state"]).headers["location"])
        assert out == {"connexion": "scope", "service": "slack"} and _sources(database, "slack") == []
        fake.granted = ",".join(slack.SCOPES)

        # Aucun canal rejoint : la source est créée, l'écran dira d'inviter l'application.
        q = start()
        out = _query(back(code=fake.authorize(q["redirect_uri"]), state=q["state"]).headers["location"])
        assert out["connexion"] == "ok" and out["canaux"] == "0"
        [src] = _sources(database, "slack")
        assert src.name == "Slack · Cabinet Démo" and src.space == "Slack" and src.inherit_space_access is False
        assert fake.token.encode() not in bytes(src.ciphertext)

        # Une fois l'application invitée, une reconnexion met à jour la même source et la synchronisation lit le canal.
        general = fake.channel("general", [awa])
        fake.post(general, awa, "La permanence du samedi est supprimée en janvier.")
        q = start()
        out = _query(back(code=fake.authorize(q["redirect_uri"]), state=q["state"]).headers["location"])
        assert out["connexion"] == "updated" and out["canaux"] == "1" and len(_sources(database, "slack")) == 1
        env["worker"].run_until_idle()
        assert _documents(database, src.id) == 1
        assert (
            back(code="rejoue", state=start()["state"]).headers["location"].startswith("/connecteurs?connexion=refused")
        )
    finally:
        c.delete("/api/v1/admin/connect/apps/slack", headers=admin)
