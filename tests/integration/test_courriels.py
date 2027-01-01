# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Courriels automatiques (ADR-0075) : réglage fermé par défaut, essai, bienvenue, identifiants de
démonstration, mot de passe oublié avec mot-sceau, création de compte à la première connexion Google.
Vrai protocole SMTP sur un faux serveur local."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import re
import time
import uuid
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.routes import oauth
from urag_core import mail as mailer

from tests.fake_smtp import FakeSMTP, body
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

pytestmark = pytest.mark.integration
NEW_PASSWORD = "Nouveau-mot-de-passe-2026!"


@pytest.fixture
def smtp():
    server = FakeSMTP()
    yield server
    server.close()


def _link(message) -> tuple[str, str]:
    """(identifiant, code) tirés du lien « #recuperation=…&code=… »."""
    m = re.search(r"#recuperation=([^&\s]+)&code=([A-Z0-9-]+)", body(message))
    assert m, body(message)
    return unquote(m.group(1)), m.group(2)


def _configure(c, admin, smtp, **extra) -> None:
    r = c.put(
        "/api/v1/admin/mail",
        headers=admin,
        json={"enabled": True, "host": "127.0.0.1", "port": smtp.port, "security": "none",
              "from_email": "ragoria@cabinet.example", "from_name": "Ragoria Cabinet"} | extra,
    )  # fmt: skip
    assert r.status_code == 204, r.text


def test_reglage_essai_et_bienvenue(env, smtp):
    c, admin = env["client"], env["admin_a"]
    # Fermé par défaut : rien d'actif, l'écran de connexion ne propose pas le lien par courriel.
    assert c.get("/api/v1/admin/mail", headers=admin).json()["active"] is None
    assert c.get("/api/v1/admin/mail", headers=env["bob"]).status_code == 403
    assert c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "x@y.example"}).status_code == 409

    # Validation : incomplet, adresse invalide, mot de passe sans chiffrement.
    url = "/api/v1/admin/mail"
    assert c.put(url, headers=admin, json={"enabled": True, "host": "smtp.example"}).status_code == 422
    assert (
        c.put(url, headers=admin, json={"enabled": True, "host": "h", "from_email": "pas-une-adresse"}).status_code
        == 422
    )
    r = c.put(url, headers=admin, json={"enabled": True, "host": "h", "from_email": "a@b.example", "security": "none",
                                         "username": "u", "password": "secret-smtp-123"})  # fmt: skip
    assert r.status_code == 422 and r.json()["code"] == "mail.insecure"
    # Mot de passe chiffré, jamais renvoyé.
    _configure(c, admin, smtp, security="starttls", username="robot", password="secret-smtp-123")
    got = c.get(url, headers=admin)
    assert "secret-smtp-123" not in got.text and got.json()["has_password"] is True
    assert got.json()["active"] == "organisation"
    _configure(c, admin, smtp)  # boucle locale : sans chiffrement ni identifiant
    assert c.get(url, headers=admin).json()["has_password"] is False  # plus d'identifiant : secret effacé

    # Essai : envoyé tout de suite, erreur exacte rapportée.
    r = c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "essai@cabinet.example"})
    assert r.status_code == 200 and r.json() == {"sent_to": "essai@cabinet.example", "server": "organisation"}
    trial = smtp.last("essai@cabinet.example")
    assert trial["Subject"] == "Ragoria — courriel d'essai" and trial["Auto-Submitted"] == "auto-generated"
    assert "Ragoria Cabinet" in trial["From"] and body(trial, "html").startswith("<!doctype html>")

    # Bienvenue : identifiant et lien à usage unique, jamais le mot de passe.
    suffix = uuid.uuid4().hex[:6]
    login = f"elise.{suffix}"
    r = c.post("/api/v1/users", headers=admin, json={"login": login, "display_name": "Élise <b>Martin</b>",
               "email": f"elise.{suffix}@cabinet.example", "password": PASSWORD})  # fmt: skip
    assert r.status_code == 201 and r.json()["welcome"] == "queued", r.text
    welcome = smtp.last(f"elise.{suffix}@cabinet.example")
    assert welcome["Subject"].startswith("Bienvenue sur Ragoria")
    assert PASSWORD not in welcome.as_string() and login in body(welcome)
    assert "<b>Martin</b>" not in body(welcome, "html") and "&lt;b&gt;Martin" in body(welcome, "html")  # échappé
    who, code = _link(welcome)
    assert who == login
    r = c.post("/api/v1/auth/reset-password", json={"login": login, "code": code, "new_password": NEW_PASSWORD})
    assert r.status_code == 204, r.text
    assert c.post("/api/v1/auth/login", json={"login": login, "password": NEW_PASSWORD}).status_code == 200
    # Usage unique.
    r = c.post("/api/v1/auth/reset-password", json={"login": login, "code": code, "new_password": NEW_PASSWORD})
    assert r.status_code == 400

    # Sans mot de passe : seulement si le courriel de bienvenue part ; la personne choisit le sien.
    r = c.post("/api/v1/users", headers=admin, json={"login": f"sans.mdp.{suffix}", "display_name": "S"})
    assert r.status_code == 422 and r.json()["code"] == "user.password_required"
    r = c.post("/api/v1/users", headers=admin, json={"login": f"lien.{suffix}", "display_name": "Lien",
               "email": f"lien.{suffix}@cabinet.example"})  # fmt: skip
    assert r.status_code == 201 and r.json()["welcome"] == "queued"
    assert c.post("/api/v1/auth/login", json={"login": f"lien.{suffix}", "password": ""}).status_code in (401, 422)
    _, code2 = _link(smtp.last(f"lien.{suffix}@cabinet.example"))
    r = c.post(
        "/api/v1/auth/reset-password", json={"login": f"lien.{suffix}", "code": code2, "new_password": NEW_PASSWORD}
    )
    assert r.status_code == 204
    assert c.post("/api/v1/auth/login", json={"login": f"lien.{suffix}", "password": NEW_PASSWORD}).status_code == 200

    # Identifiants de démonstration ; sans adresse ; envoi refusé par l'administrateur.
    r = c.post("/api/v1/users", headers=admin, json={"login": f"demo-{suffix}", "display_name": "Visiteur",
               "email": f"visiteur.{suffix}@exemple.org", "password": PASSWORD, "demo_days": 7})  # fmt: skip
    demo = smtp.last(f"visiteur.{suffix}@exemple.org")
    assert r.json()["welcome"] == "queued" and demo["Subject"] == "Vos accès à la démonstration Ragoria"
    assert "pour 7 jours" in body(demo) and PASSWORD not in demo.as_string()
    r = c.post("/api/v1/users", headers=admin,
               json={"login": f"sans.{suffix}", "display_name": "Sans", "password": PASSWORD})  # fmt: skip
    assert r.json()["welcome"] == "no_email"
    r = c.post("/api/v1/users", headers=admin, json={"login": f"muet.{suffix}", "display_name": "Muet",
               "email": f"muet.{suffix}@cabinet.example", "password": PASSWORD, "send_welcome": False})  # fmt: skip
    assert r.json()["welcome"] == "off" and smtp.last(f"muet.{suffix}@cabinet.example") is None

    # Le journal garde le type et le domaine, jamais l'adresse complète ni le contenu.
    audit = c.get("/api/v1/admin/audit", headers=admin, params={"action": "mail.send"}).text
    assert "cabinet.example" in audit and f"elise.{suffix}@" not in audit and code not in audit


def test_mot_de_passe_oublie_avec_mot_sceau(env, smtp):
    c, admin = env["client"], env["admin_a"]
    _configure(c, admin, smtp)  # écran de connexion (une seule organisation) : vérifié de bout en bout
    suffix = uuid.uuid4().hex[:6]
    login, address = f"oubli.{suffix}", f"oubli.{suffix}@cabinet.example"
    c.post("/api/v1/users", headers=admin, json={"login": login, "display_name": "Oubli", "email": address,
           "password": PASSWORD, "send_welcome": False})  # fmt: skip

    # Compte inconnu : même réponse, rien n'est envoyé.
    before = len(smtp.messages)
    r = c.post("/api/v1/auth/forgot", json={"login": f"personne.{suffix}"})
    assert r.status_code == 202 and r.json()["seal"] in mailer.SEALS and len(smtp.messages) == before

    r = c.post("/api/v1/auth/forgot", json={"login": login.upper()})  # casse ignorée
    seal = r.json()["seal"]
    message = smtp.last(address)
    assert message["Subject"] == f"Ragoria — mot de passe ({seal})" and seal in body(message, "html")
    who, code = _link(message)
    assert who == login and code in body(message)
    r = c.post("/api/v1/auth/reset-password", json={"login": login, "code": code, "new_password": NEW_PASSWORD})
    assert r.status_code == 204
    # Trois demandes par heure et par compte, au-delà plus rien ne part (la réponse ne change pas).
    for _ in range(2):
        c.post("/api/v1/auth/forgot", json={"login": login})
    count = len(smtp.messages)
    r = c.post("/api/v1/auth/forgot", json={"login": login})
    assert r.status_code == 202 and len(smtp.messages) == count

    # Récupération désactivée : plus de courriel.
    c.put("/api/v1/admin/settings/recovery", headers=admin, json={"enabled": False})
    try:
        count = len(smtp.messages)
        smtp_login = f"autre.{suffix}"
        c.post("/api/v1/users", headers=admin, json={"login": smtp_login, "display_name": "Autre",
               "email": f"{smtp_login}@cabinet.example", "password": PASSWORD, "send_welcome": False})  # fmt: skip
        assert c.post("/api/v1/auth/forgot", json={"login": smtp_login}).status_code == 202
        assert len(smtp.messages) == count
    finally:
        c.put("/api/v1/admin/settings/recovery", headers=admin, json={"enabled": True})

    # Courriels coupés par l'organisation : pas de repli silencieux.
    r = c.put("/api/v1/admin/mail", headers=admin, json={"enabled": False, "host": "127.0.0.1", "port": smtp.port,
              "security": "none", "from_email": "ragoria@cabinet.example"})  # fmt: skip
    assert r.status_code == 204
    assert c.get("/api/v1/admin/mail", headers=admin).json()["active"] is None
    count = len(smtp.messages)
    c.post("/api/v1/auth/forgot", json={"login": f"autre.{suffix}"})
    assert len(smtp.messages) == count


def test_envoi_smtp_avec_identifiant(smtp):
    server = FakeSMTP(username="robot", password="secret-smtp-123")
    try:
        config = mailer.MailConfig("127.0.0.1", server.port, "none", "robot", "secret-smtp-123", "a@b.example", "R")
        mailer.send(config, mailer.trial_message(org="Org", to="x@y.example", origin="organisation"))
        assert server.last("x@y.example") is not None
        bad = mailer.MailConfig("127.0.0.1", server.port, "none", "robot", "faux", "a@b.example", "R")
        with pytest.raises(mailer.MailError, match="refuse l'identifiant"):
            mailer.send(bad, mailer.trial_message(org="Org", to="x@y.example", origin="organisation"))
        closed = mailer.MailConfig("127.0.0.1", 1, "none", None, None, "a@b.example", "R")
        with pytest.raises(mailer.MailError, match="refuse la connexion sur le port 1"):
            mailer.send(closed, mailer.trial_message(org="Org", to="x@y.example", origin="organisation"))
        with pytest.raises(mailer.MailError, match="destinataire"):
            mailer.send(config, mailer.trial_message(org="Org", to="pas une adresse", origin="organisation"))
    finally:
        server.close()


def test_google_cree_le_compte_a_la_premiere_connexion(env, smtp, database):
    c, admin, state = env["client"], env["admin_a"], env["state"]
    _configure(c, admin, smtp)
    suffix = uuid.uuid4().hex[:6]
    email = f"nouveau.{suffix}@cabinet.example"
    url = "/api/v1/admin/auth/providers/google"
    base = {"enabled": True, "client_id": "client-google", "client_secret": "secret-google-123"}
    # Création demandée sans domaine autorisé : refusée.
    r = c.put(url, headers=admin, json=base | {"allowed_domains": [], "jit": True})
    assert r.status_code == 422 and r.json()["code"] == "sso.jit_domains"
    with create_engine(database["admin_url"]).connect() as conn:
        org = str(conn.execute(text("SELECT org_id FROM users WHERE id = :id"), {"id": env["bob_id"]}).scalar_one())

    profile = {"email": email, "email_verified": True}

    def provider(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "jeton", "token_type": "Bearer"})
        if request.url.host == "openidconnect.googleapis.com":
            return httpx.Response(200, json=profile)
        return httpx.Response(404)

    def attempt():
        s = "etat-" + uuid.uuid4().hex
        cookie = oauth._sign(state, {"p": "google", "o": org, "s": s, "n": "n", "v": "v", "exp": int(time.time()) + 60})
        browser = TestClient(c.app)
        browser.cookies.set(oauth.STATE_COOKIE, cookie, path=oauth.STATE_PATH)
        r = browser.get("/api/v1/auth/oauth/google/callback", params={"code": "c", "state": s}, follow_redirects=False)
        return browser, r

    state.oauth_transport = httpx.MockTransport(provider)
    try:
        # Sans création : « aucun compte », comme avant (fermé par défaut).
        assert c.put(url, headers=admin, json=base | {"allowed_domains": ["cabinet.example"]}).status_code == 204
        assert c.get("/api/v1/admin/auth/providers", headers=admin).json()["items"][0]["jit"] is False
        _, r = attempt()
        assert r.headers["location"] == "/connexion?oauth=no_account"
        # Avec création, domaine autorisé : compte « user » créé, session ouverte, courriel de bienvenue.
        assert (
            c.put(url, headers=admin, json=base | {"allowed_domains": ["cabinet.example"], "jit": True}).status_code
            == 204
        )
        browser, r = attempt()
        assert r.status_code == 303 and r.headers["location"] == "/", r.text
        me = browser.get("/api/v1/auth/me").json()
        assert me["roles"] == ["user"]
        hello = smtp.last(email)
        assert hello is not None and "Continuer avec Google" in body(hello)
        # Seconde connexion : même compte, pas de nouveau courriel.
        count = len(smtp.messages)
        browser2, r = attempt()
        assert browser2.get("/api/v1/auth/me").json()["user_id"] == me["user_id"] and len(smtp.messages) == count
        # Autre domaine : jamais de création.
        profile["email"] = f"intrus.{suffix}@ailleurs.example"
        _, r = attempt()
        assert r.headers["location"] == "/connexion?oauth=domain"
    finally:
        state.oauth_transport = None
        c.put(url, headers=admin, json={"enabled": False, "client_id": "client-google"})
    with create_engine(database["admin_url"]).connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users WHERE email = :e"), {"e": email}).scalar_one() == 1
        assert not conn.execute(
            text("SELECT count(*) FROM users WHERE email LIKE :e"), {"e": f"intrus.{suffix}%"}
        ).scalar_one()


def test_essai_refuse_renvoie_le_message_du_serveur(env, smtp):
    """Échec d'essai : 422 et non 502, que les relais (Codespaces, Cloudflare) remplacent par leur page."""
    c, admin = env["client"], env["admin_a"]
    # Mot de passe sans identifiant : refusé avec un message, jamais ignoré en silence.
    r = c.put("/api/v1/admin/mail", headers=admin, json={"enabled": True, "host": "smtp.example", "port": 587,
              "security": "starttls", "password": "cle-smtp", "from_email": "a@b.example"})  # fmt: skip
    assert r.status_code == 422 and r.json()["code"] == "mail.username_required"
    _configure(c, admin, smtp, port=1)  # aucun serveur n'écoute sur ce port
    try:
        r = c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "essai@cabinet.example"})
        assert r.status_code == 422 and r.json()["code"] == "mail.failed"
        assert "refuse la connexion" in r.json()["title"]
    finally:
        assert c.put("/api/v1/admin/mail", headers=admin, json={"enabled": False}).status_code in (204, 422)


def test_api_brevo_quand_les_ports_smtp_sont_bloques(env, monkeypatch):
    """Mode « API Brevo (HTTPS) » : clé API chiffrée, appel conforme à la documentation officielle."""
    import json as _json

    calls: list[httpx.Request] = []
    answers = iter([
        httpx.Response(201, json={"messageId": "<1@relay.brevo.com>"}),
        httpx.Response(401, json={"code": "unauthorized", "message": "Key not found"}),
        httpx.Response(400, json={"code": "invalid_parameter", "message": "sender is not valid"}),
    ])  # fmt: skip

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return next(answers)

    monkeypatch.setattr(mailer, "BREVO_TRANSPORT", httpx.MockTransport(handler))
    c, admin = env["client"], env["admin_a"]
    url = "/api/v1/admin/mail"
    base = {"enabled": True, "security": "brevo_api", "from_email": "ragoria@cabinet.example", "from_name": "Ragoria"}
    r = c.put(url, headers=admin, json=base)
    assert r.status_code == 422 and r.json()["code"] == "mail.key_required"  # pas de clé : refusé
    assert c.put(url, headers=admin, json=base | {"password": "xkeysib-cle-de-test"}).status_code == 204
    state = c.get(url, headers=admin).json()
    assert state["security"] == "brevo_api" and state["has_password"] and state["active"] == "organisation"
    assert "xkeysib" not in _json.dumps(state)  # la clé n'est jamais renvoyée
    try:
        r = c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "essai@cabinet.example"})
        assert r.status_code == 200, r.text
        sent = calls[-1]
        assert str(sent.url) == "https://api.brevo.com/v3/smtp/email" and sent.method == "POST"
        assert sent.headers["api-key"] == "xkeysib-cle-de-test"
        payload = _json.loads(sent.content)
        assert payload["sender"] == {"name": "Ragoria", "email": "ragoria@cabinet.example"}
        assert payload["to"] == [{"email": "essai@cabinet.example"}]
        assert payload["subject"] == "Ragoria — courriel d'essai" and payload["htmlContent"] and payload["textContent"]
        # Clé refusée, puis refus motivé : le message de Brevo arrive tel quel à l'administrateur.
        r = c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "essai@cabinet.example"})
        assert r.status_code == 422 and "clé API" in r.json()["title"]
        r = c.post("/api/v1/admin/mail/test", headers=admin, json={"to": "essai@cabinet.example"})
        assert r.status_code == 422 and "sender is not valid" in r.json()["title"]
    finally:
        assert c.put(url, headers=admin, json=base | {"enabled": False}).status_code == 204


def test_serveur_smtp_muet_explique_le_blocage(monkeypatch):
    """Port filtré par l'hébergeur : message clair (et rapide) au lieu d'une erreur technique."""
    import socket as _socket

    silent = _socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen(1)  # accepte la connexion mais ne dit jamais bonjour
    monkeypatch.setattr(mailer, "TIMEOUT_S", 0.5)
    try:
        config = mailer.MailConfig("127.0.0.1", silent.getsockname()[1], "starttls", None, None, "a@b.example", "R")
        with pytest.raises(mailer.MailError, match="bloque sans doute les envois SMTP"):
            mailer.send(config, mailer.trial_message(org="Org", to="x@y.example", origin="organisation"))
    finally:
        silent.close()
