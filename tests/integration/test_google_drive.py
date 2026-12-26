# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Google Drive de bout en bout (ADR-0032) : source créée par l'API avec une clé de compte de service
chiffrée, synchronisation par le worker contre un faux Google, droits Drive appliqués aux réponses."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "google_drive"))
from fake_google import FakeGoogle  # noqa: E402

pytestmark = pytest.mark.integration


def _user(env, email: str) -> dict[str, str]:
    login_name = email.split("@")[0] + "." + uuid.uuid4().hex[:4]
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": email, "email": email, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return login(env["client"], login_name, PASSWORD)


def _ask(env, headers, question: str) -> dict:
    env["adapter"].last_messages = None  # le modèle n'est pas appelé si aucun passage n'est autorisé
    r = env["client"].post("/api/v1/chat", headers=headers, json={"question": question})
    assert r.status_code == 200, r.text
    return dict(sse_events(r.text))


def test_google_drive_de_bout_en_bout(env, database, monkeypatch):
    import urag_connector_google_drive as gd

    suffix = uuid.uuid4().hex[:6]
    fake = FakeGoogle(domain=f"cabinet-{suffix}.example")
    monkeypatch.setattr(gd, "TRANSPORT", fake.transport())
    d = fake.domain
    fake.add_file(
        "bail_drive.txt",
        "Contrat de bail Drive. Le loyer mensuel du local Drive est fixé à 777 000 FCFA.",
        perms=[{"id": "1", "type": "user", "role": "reader", "emailAddress": f"alice@{d}"}],
    )
    fake.add_file(
        "note_juridique.txt",
        "Note du service juridique Drive : la prescription des créances Drive est de cinq ans.",
        perms=[{"id": "2", "type": "group", "role": "reader", "emailAddress": f"juridique@{d}"}],
    )
    fake.add_file(
        "public.txt",
        "Document public Drive : le code du coffre Drive est 4242.",
        perms=[{"id": "3", "type": "anyone", "role": "reader"}],
    )
    c = env["client"]
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"Drive {suffix}"}).json()["id"]
    config = {"mode": "workspace", "delegated_user": fake.admin, "shared_drive_ids": ["d1"]}

    # Paramètres invalides refusés ; la clé n'est jamais renvoyée ni journalisée.
    bad = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "google_drive", "name": "x", "space_id": space, "config": {"mode": "workspace"}},
    )
    assert bad.status_code == 422
    bad = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "google_drive", "name": "x", "space_id": space, "config": config,
              "credentials": {"service_account": {"type": "service_account"}}},
    )  # fmt: skip
    assert bad.status_code == 422 and "BEGIN" not in bad.text
    r = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "google_drive", "name": "Drive juridique", "space_id": space, "config": config,
              "credentials": {"service_account": fake.service_account}},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    source = r.json()["id"]
    detail = c.get(f"/api/v1/sources/{source}", headers=env["admin_a"])
    assert detail.json()["credentials_configured"] is True and "PRIVATE KEY" not in detail.text
    assert c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).json()["ok"] is True
    with create_engine(database["admin_url"]).connect() as conn:
        stored = conn.execute(
            text("SELECT ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id WHERE src.id = :s"),
            {"s": source},
        ).scalar_one()
        assert b"PRIVATE KEY" not in bytes(stored)  # chiffré
        audit = " ".join(
            str(x) for x in conn.execute(text("SELECT details FROM audit_log WHERE target_id = :s"), {"s": source})
        )
        assert "PRIVATE" not in audit

    # Comptes locaux portant les adresses Google : correspondances proposées puis confirmées.
    alice, bob = _user(env, f"alice@{d}"), _user(env, f"bob@{d}")
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    identities = c.get(f"/api/v1/sources/{source}/identities", headers=env["admin_a"]).json()["items"]
    for item in identities:
        if item["kind"] == "user" and item["link"] and not item["link"]["verified"]:
            assert c.post(f"/api/v1/principal-links/{item['id']}/confirm", headers=env["admin_a"]).status_code == 204
    assert {i["external_id"] for i in identities if i["kind"] == "group"} >= {f"juridique@{d}", f"domain:{d}"}
    env["worker"].run_until_idle()

    def sources(events):
        return {i["title"] for i in (events.get("citations") or {}).get("items", [])}

    def context():
        return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

    # Ce que le modèle reçoit est exactement ce que la personne a le droit de lire.
    _ask(env, alice, "Quel est le loyer mensuel du local Drive ?")
    assert "777 000" in context()
    _ask(env, bob, "Quelle est la prescription des créances Drive ?")  # par le groupe Juridique
    assert "cinq ans" in context()
    assert "bail_drive" not in sources(_ask(env, bob, "Quel est le loyer mensuel du local Drive ?"))
    assert "777 000" not in context()  # jamais transmis au modèle pour Bob
    # Lien public ignoré par défaut : personne ne voit le document.
    for who in (alice, bob):
        assert "public" not in sources(_ask(env, who, "Quel est le code du coffre Drive ?"))
        assert "4242" not in context()

    # Changement incrémental : un document supprimé de Drive disparaît des réponses.
    bail = next(fid for fid, f in fake.files.items() if f["name"] == "bail_drive.txt")
    fake.remove(bail)
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    _ask(env, alice, "Quel est le loyer mensuel du local Drive ?")
    assert "777 000" not in context()


def test_drive_personnel_connecte_par_l_utilisateur(env, database, monkeypatch):
    """Fermé par défaut ; l'utilisateur autorise la lecture de son Drive ; lui seul en voit les documents."""
    from urllib.parse import parse_qs, urlparse

    import urag_connector_google_drive as gd

    suffix = uuid.uuid4().hex[:6]
    fake = FakeGoogle(domain=f"perso-{suffix}.example")
    monkeypatch.setattr(gd, "TRANSPORT", fake.transport())
    monkeypatch.setattr(env["state"], "oauth_transport", fake.transport())
    c = env["client"]
    gmail = f"eve.{suffix}@gmail.com"
    eve = _user(env, f"eve.{suffix}@cabinet.example")
    fake.add_file("journal_eve.txt", "Journal personnel d'Ève : le rendez-vous secret est le 14 mars.", drive=None)

    url = "/api/v1/admin/auth/providers/google"
    assert c.get("/api/v1/me/google-drive", headers=eve).json() == {"available": False, "connected": None}
    assert c.get("/api/v1/me/google-drive/connect", headers=eve, follow_redirects=False).status_code == 404
    google_app = {"enabled": False, "client_id": "cid.apps.googleusercontent.com", "client_secret": "secret-google"}
    r = c.put(url, headers=env["admin_a"], json={**google_app, "drive_personal": True})
    assert r.status_code == 204, r.text
    listing = c.get("/api/v1/admin/auth/providers", headers=env["admin_a"]).json()["items"]
    google = next(p for p in listing if p["provider"] == "google")
    assert google["drive_personal"] and google["drive_redirect_uri"].endswith("/api/v1/me/google-drive/callback")
    assert c.get("/api/v1/me/google-drive", headers=eve).json()["available"] is True

    def connect(scope: str):
        r = c.get("/api/v1/me/google-drive/connect", headers=eve, follow_redirects=False)
        assert r.status_code == 302
        q = {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}
        assert q["access_type"] == "offline" and "drive.readonly" in q["scope"] and q["code_challenge_method"] == "S256"
        code = f"code-{uuid.uuid4().hex[:6]}"
        fake.codes[code] = {"email": gmail, "scope": scope}
        return c.get("/api/v1/me/google-drive/callback", params={"code": code, "state": q["state"]},
                     follow_redirects=False)  # fmt: skip

    try:
        # Lecture du Drive refusée sur l'écran de Google : rien n'est créé.
        assert (
            connect("openid email").headers["location"]
            == "/parametres?section=connecteurs&connexion=scope&service=google_drive"
        )
        assert c.get("/api/v1/me/google-drive", headers=eve).json()["connected"] is None
        r = connect("openid email https://www.googleapis.com/auth/drive.readonly")
        assert r.headers["location"] == "/parametres?section=connecteurs&connexion=ok&service=google_drive", r.text
        status = c.get("/api/v1/me/google-drive", headers=eve).json()["connected"]
        assert status["email"] == gmail
        env["worker"].run_until_idle()
        assert c.get("/api/v1/me/google-drive", headers=eve).json()["connected"]["documents"] == 1

        def context():
            return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

        _ask(env, eve, "Quand est le rendez-vous secret ?")
        assert "14 mars" in context()
        _ask(env, env["bob"], "Quand est le rendez-vous secret ?")
        assert "14 mars" not in context()  # le Drive d'Ève n'est visible que d'elle
        with create_engine(database["admin_url"]).connect() as conn:
            stored = conn.execute(
                text("""SELECT s.ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id
                        WHERE src.id = :s"""),
                {"s": status["source_id"]},
            ).scalar_one()
        assert b"rt-" not in bytes(stored)  # jeton de rafraîchissement chiffré

        assert c.delete("/api/v1/me/google-drive", headers=eve).status_code == 204
        assert c.get("/api/v1/me/google-drive", headers=eve).json()["connected"] is None
        _ask(env, eve, "Quand est le rendez-vous secret ?")
        assert "14 mars" not in context()
    finally:
        c.put(url, headers=env["admin_a"], json={"enabled": False, "client_id": "", "drive_personal": False})


def test_synchronisation_planifiee(env, database):
    """Drive : incrémentale toutes les 15 min, contrôle complet chaque jour ; les autres sources à la demande."""
    import json as _json

    admin = create_engine(database["admin_url"])
    with admin.begin() as conn:
        org = conn.execute(text("SELECT org_id FROM users WHERE id = :u"), {"u": env["bob_id"]}).scalar_one()
        space = conn.execute(text("SELECT id FROM spaces WHERE org_id = :o LIMIT 1"), {"o": org}).scalar_one()
        drive = conn.execute(
            text("""INSERT INTO sources (org_id, space_id, kind, name, config, last_sync_at, last_full_sync_at)
                    VALUES (:o, :s, 'google_drive', :n, CAST(:c AS jsonb), now(), now()) RETURNING id"""),
            {
                "o": org,
                "s": space,
                "n": f"Drive planifié {uuid.uuid4().hex[:6]}",
                "c": _json.dumps({"mode": "workspace"}),
            },
        ).scalar_one()

    def queued():
        with admin.connect() as conn:
            return (
                conn.execute(
                    text("SELECT payload->>'mode' FROM jobs WHERE payload->>'source_id' = :s AND status = 'queued'"),
                    {"s": str(drive)},
                )
                .scalars()
                .all()
            )

    try:
        env["worker"].schedule_syncs()
        assert queued() == []  # synchronisée à l'instant
        with admin.begin() as conn:
            conn.execute(
                text("UPDATE sources SET last_sync_at = now() - interval '20 minutes' WHERE id = :s"), {"s": drive}
            )
        env["worker"].schedule_syncs()
        env["worker"].schedule_syncs()  # pas de doublon
        assert queued() == ["quick"]  # une source incrémentale ne relit que les changements
        with admin.begin() as conn:
            conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(drive)})
            conn.execute(
                text("UPDATE sources SET last_full_sync_at = now() - interval '25 hours' WHERE id = :s"), {"s": drive}
            )
        env["worker"].schedule_syncs()
        assert queued() == ["full"]
        with admin.begin() as conn:  # une source en erreur (identifiants refusés) n'est pas relancée en boucle
            conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(drive)})
            conn.execute(text("UPDATE sources SET status = 'error' WHERE id = :s"), {"s": drive})
        env["worker"].schedule_syncs()
        assert queued() == []
    finally:
        with admin.begin() as conn:
            conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(drive)})
            conn.execute(text("DELETE FROM sources WHERE id = :s"), {"s": drive})


def test_drive_personnel_depuis_l_application_de_bureau(env, database, monkeypatch):
    """Desktop (ADR-0033) : connexion ouverte dans le navigateur du système, retour sur l'adresse de
    bouclage http://127.0.0.1:<port> (client Google « Application de bureau », PKCE), sans session."""
    from urllib.parse import parse_qs, urlparse

    import urag_connector_google_drive as gd
    from fastapi.testclient import TestClient
    from urag_api.main import create_app

    suffix = uuid.uuid4().hex[:6]
    fake = FakeGoogle(domain=f"bureau-{suffix}.example")
    monkeypatch.setattr(gd, "TRANSPORT", fake.transport())
    monkeypatch.setattr(env["state"], "oauth_transport", fake.transport())
    c = env["client"]
    gmail = f"zoe.{suffix}@gmail.com"
    zoe = _user(env, f"zoe.{suffix}@cabinet.example")
    fake.add_file(
        "notes_zoe.txt", "Notes de Zoé : le code du coffre de l'agence est rangé chez le notaire.", drive=None
    )
    url = "/api/v1/admin/auth/providers/google"
    google_app = {"enabled": False, "client_id": "bureau.apps.googleusercontent.com", "client_secret": "s-bureau"}
    assert c.put(url, headers=env["admin_a"], json={**google_app, "drive_personal": True}).status_code == 204

    # En Server, le parcours de bureau n'existe pas.
    assert c.get("/api/v1/me/google-drive/connect-desktop", headers=zoe).status_code == 404

    state = env["state"]
    desktop_settings = state.settings.model_copy(update={"mode": "desktop", "desktop_secret": "d" * 40})
    monkeypatch.setattr(state, "settings", desktop_settings)
    d = TestClient(create_app(state), base_url="http://127.0.0.1:43210")

    def start() -> dict[str, str]:
        r = d.get("/api/v1/me/google-drive/connect-desktop", headers=zoe)
        assert r.status_code == 200, r.text
        q = {k: v[0] for k, v in parse_qs(urlparse(r.json()["url"]).query).items()}
        assert q["redirect_uri"] == "http://127.0.0.1:43210"  # adresse de bouclage, sans chemin
        assert q["code_challenge_method"] == "S256" and "drive.readonly" in q["scope"]
        return q

    try:
        # Un « state » inconnu sur « / » n'est jamais traité comme un retour de Google.
        assert "Google Drive" not in d.get("/", params={"state": "inconnu", "code": "x"}).text
        # Refus sur l'écran de Google.
        q = start()
        r = d.get("/", params={"state": q["state"], "error": "access_denied"})
        assert r.status_code == 400 and "Connexion annulée" in r.text
        # Accord : la page du navigateur confirme, la source est créée, sans aucun cookie de session.
        q = start()
        code = f"code-{uuid.uuid4().hex[:6]}"
        fake.codes[code] = {"email": gmail, "scope": "openid email https://www.googleapis.com/auth/drive.readonly"}
        anonymous = TestClient(create_app(state), base_url="http://127.0.0.1:43210")
        r = anonymous.get("/", params={"state": q["state"], "code": code})
        assert r.status_code == 200 and "Google Drive connecté" in r.text, r.text
        assert "default-src 'none'" in r.headers["content-security-policy"]
        # Usage unique : le même retour rejoué n'est plus reconnu.
        assert "Google Drive connecté" not in anonymous.get("/", params={"state": q["state"], "code": code}).text
        status = d.get("/api/v1/me/google-drive", headers=zoe).json()["connected"]
        assert status["email"] == gmail
        env["worker"].run_until_idle()
        assert d.get("/api/v1/me/google-drive", headers=zoe).json()["connected"]["documents"] == 1
        assert d.delete("/api/v1/me/google-drive", headers=zoe).status_code == 204
    finally:
        c.put(url, headers=env["admin_a"], json={"enabled": False, "client_id": "", "drive_personal": False})
