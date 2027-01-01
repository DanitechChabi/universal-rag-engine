# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Relier un compte en un clic (ADR-0096), de bout en bout : faux relais Archivexa, faux Microsoft, faux Gmail,
faux Dropbox, faux Notion. Un lien reçu de quelqu'un ne relie rien ; les documents ne sont vus que d'une personne."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import base64
import hashlib
import sys
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

for name in ("messagerie", "dropbox", "notion"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / name))
from fake_dropbox import FakeDropbox  # noqa: E402
from fake_messagerie import MARC, MOI, FakeGmail, FakeOutlook, FakeRelay, Msg  # noqa: E402
from fake_notion import FakeNotion  # noqa: E402

pytestmark = pytest.mark.integration
RELAIS = "https://relais.exemple.fr"
SITE = "https://ragoria.exemple.fr"
BACK_OK = "/parametres?section=connecteurs&connexion=ok&service=outlook"


@pytest.fixture
def relay(monkeypatch):
    from urag_api.routes import connections, connexion
    from urag_connectors_base import relais

    fake = FakeRelay()
    monkeypatch.setattr(relais, "TRANSPORT", httpx.MockTransport(fake))
    relais.configure(RELAIS)
    connexion._forget_offer()
    connexion._flows.clear()
    connections._attempts.clear()
    yield fake
    relais.configure("")
    connexion._forget_offer()


@pytest.fixture
def world(relay, monkeypatch):
    """Internet : chaque adresse mène à son faux service."""
    import urag_connector_dropbox as dbx
    import urag_connector_messagerie.commun as mails
    from urag_api.routes import connexion

    outlook, gmail, dropbox = FakeOutlook([], relay), FakeGmail([], relay), FakeDropbox()

    def route(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "graph.microsoft.com":
            return outlook(request)
        if host.endswith("googleapis.com"):
            return gmail(request)
        dropbox.token = relay.current
        return dropbox.handle(request)

    for module in (dbx, mails, connexion):
        monkeypatch.setattr(module, "TRANSPORT", httpx.MockTransport(route))
    relay.extra["gmail"] = {"scope": "openid email https://www.googleapis.com/auth/gmail.readonly"}
    world = type("World", (), {})()
    world.outlook, world.gmail, world.dropbox, world.relay = outlook, gmail, dropbox, relay
    return world


def _user(env, name: str) -> tuple[str, dict[str, str]]:
    login_name = f"{name}.{uuid.uuid4().hex[:12]}"
    body = {"login": login_name, "display_name": name, "password": PASSWORD, "roles": ["user"]}
    r = env["client"].post("/api/v1/users", headers=env["admin_a"], json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"], login(env["client"], login_name, PASSWORD)


def _open(env, enabled=True):
    r = env["client"].put(
        "/api/v1/admin/settings/personal-connections", headers=env["admin_a"], json={"enabled": enabled}
    )
    assert r.status_code == 204


def _start(env, headers, service: str) -> dict[str, str]:
    r = env["client"].post(f"/api/v1/connexion/{service}", headers={**headers, "Origin": SITE})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith(f"{RELAIS}/api/connexion/depart?")
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def _return(env, query: dict[str, str], **params) -> httpx.Response:
    """Le navigateur revient du relais, avec le cookie posé au départ."""
    cookie = env["client"].cookies.get("urag_connexion")
    return env["client"].get("/api/v1/connexion/retour", params={"etat": query["etat"], **params},
                             headers={"Cookie": f"urag_connexion={cookie}"}, follow_redirects=False)  # fmt: skip


def _link(env, headers, service: str) -> dict[str, str]:
    q = _start(env, headers, service)
    r = _return(env, q, billet=f"{service}|billet-scelle-000000")
    assert r.status_code == 303, r.text
    parts = urlsplit(r.headers["location"])
    return {"page": parts.path, **{k: v[0] for k, v in parse_qs(parts.query).items()}}


def _items(env, headers) -> list[dict]:
    return env["client"].get("/api/v1/me/connections", headers=headers).json()["items"]


def _titles(env, headers, query: str) -> list[str]:
    r = env["client"].post("/api/v1/search", headers=headers, json={"query": query})
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()["items"]]


def test_outlook_en_un_clic(env, database, world):
    c, relay = env["client"], world.relay
    world.outlook.messages = [
        Msg("o1", "p1", "Bail du local Kapokier", MARC, [MOI], "Le loyer du local Kapokier est de 120 000 FCFA.", 3),
        Msg("o2", "p2", "Devis Kapokier", MARC, [MOI], "Devis joint.", 2,
            [("devis.txt", b"Total Kapokier : 45 000", False)]),
    ]  # fmt: skip
    _, ama = _user(env, "Ama")
    _, eli = _user(env, "Eli")
    _open(env, False)
    assert c.post("/api/v1/connexion/outlook", headers={**ama, "Origin": SITE}).status_code == 403
    _open(env)

    offer = c.get("/api/v1/connexion/services", headers={**ama, "Origin": SITE}).json()
    assert {s["id"] for s in offer["personal"] if s["available"]} == {
        "outlook", "gmail", "onedrive", "sharepoint", "google_drive", "dropbox"}  # fmt: skip
    assert offer["organisation"] == [] and offer["reason"] is None  # simple utilisateur

    q = _start(env, ama, "outlook")
    assert (q["service"], q["retour"]) == ("outlook", f"{SITE}/api/v1/connexion/retour")
    out = _return(env, q, billet="outlook|billet-scelle-000000")
    assert out.status_code == 303 and out.headers["location"].startswith(BACK_OK)
    # Le relais n'a reçu au départ que l'empreinte du secret ; le secret lui-même ne part qu'avec le billet.
    (sent,) = relay.exchanged
    digest = hashlib.sha256(sent["verificateur"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == q["defi"]

    env["worker"].run_until_idle()
    (item,) = _items(env, ama)
    assert (item["service"], item["account"], item["status"], item["documents"], item["older"]) == (
        "outlook", MOI[1], "active", 3, 0)  # fmt: skip
    assert "Bail du local Kapokier" in _titles(env, ama, "loyer Kapokier")
    assert not any("Kapokier" in t for t in _titles(env, eli, "loyer Kapokier"))
    assert not any("Kapokier" in t for t in _titles(env, env["admin_a"], "loyer Kapokier"))

    # Aucun jeton lisible : chiffrés en base, absents des réponses.
    with create_engine(database["admin_url"]).connect() as conn:
        row = conn.execute(text("SELECT config::text AS c, ciphertext FROM sources s "
                                "JOIN secrets k ON k.id = s.secret_id "
                                "WHERE s.id = :s"), {"s": item["id"]}).one()  # fmt: skip
    assert b"renouvellement" not in bytes(row.ciphertext) and "acces-" not in row.c

    # Même compte relié de nouveau : même source. Puis retrait complet.
    assert _link(env, ama, "outlook")["connexion"] == "updated"
    env["worker"].run_until_idle()
    assert len(_items(env, ama)) == 1
    assert c.delete(f"/api/v1/me/connections/{item['id']}", headers=ama).status_code == 204
    assert _items(env, ama) == [] and not any("Kapokier" in t for t in _titles(env, ama, "loyer Kapokier"))


def test_un_lien_recu_ne_relie_rien(env, world):
    c = env["client"]
    _open(env)
    _, ama = _user(env, "Ama")
    q = _start(env, ama, "outlook")
    c.cookies.delete("urag_connexion")
    android = {"User-Agent": "Mozilla/5.0 (Linux; Android 11)"}
    url = "/api/v1/connexion/retour"
    billet = {"etat": q["etat"], "billet": "outlook-billet-scelle-000000"}

    # Sans le secret du départ : rien, sinon le retour vers l'application Android, qui a le sien.
    r = c.get(url, params=billet)
    assert r.status_code == 400 and "Rien n'a été relié" in r.text.replace("&#x27;", "'") and "intent:" not in r.text
    r = c.get(url, params=billet, headers=android)
    assert "intent://connexion?etat=" in r.text and "package=com.archivexa.ragoria;" in r.text
    assert "script" not in r.headers["content-security-policy"] and r.headers["referrer-policy"] == "no-referrer"
    # Rien de ce que contient le lien n'est recopié sans contrôle.
    r = c.get(url, params={**billet, "billet": '"><script>alert(1)</script>'}, headers=android)
    assert "<script" not in r.text and "intent:" not in r.text

    # Cookie d'un autre parcours : refusé aussi.
    _start(env, ama, "outlook")
    assert _return(env, q, billet=billet["billet"]).status_code == 400
    assert world.relay.exchanged == [] and _items(env, ama) == []


def test_refus_et_pannes_dits_clairement(env, world):
    _open(env)
    c = env["client"]
    _, ama = _user(env, "Ama")

    def outcome(service="outlook", **params):
        r = _return(env, _start(env, ama, service), **(params or {"billet": f"{service}|billet-scelle-000000"}))
        return parse_qs(urlsplit(r.headers["location"]).query)["connexion"][0]

    assert outcome(erreur="refus") == "refused"
    assert outcome(erreur="administrateur") == "admin"
    world.relay.refused = True
    assert outcome() == "expired"
    world.relay.refused = False
    world.relay.extra["gmail"] = {"scope": "openid email"}
    assert outcome("gmail") == "scope"
    world.outlook.account = {"mail": None, "userPrincipalName": "sans-adresse"}
    assert outcome() == "unverified"
    assert _items(env, ama) == []

    assert c.post("/api/v1/connexion/teams", headers={**ama, "Origin": SITE}).status_code == 404
    assert c.post("/api/v1/connexion/notion", headers={**ama, "Origin": SITE}).status_code == 403
    r = c.post("/api/v1/connexion/outlook", headers={**ama, "Origin": "http://192.168.1.20:8080"})
    assert r.status_code == 422 and "https" in r.text

    from urag_api.routes import connexion

    world.relay.offered = ["dropbox"]
    connexion._forget_offer()
    assert c.post("/api/v1/connexion/outlook", headers={**ama, "Origin": SITE}).status_code == 404
    world.relay.down = True
    connexion._forget_offer()
    assert c.post("/api/v1/connexion/dropbox", headers={**ama, "Origin": SITE}).status_code == 503
    offer = c.get("/api/v1/connexion/services", headers=ama).json()
    assert offer["reason"] == "injoignable" and not any(s["available"] for s in offer["personal"])


def test_personne_desactivee_pendant_son_accord(env, world):
    _open(env)
    ama_id, ama = _user(env, "Ama")
    q = _start(env, ama, "outlook")
    r = env["client"].patch(f"/api/v1/users/{ama_id}", headers=env["admin_a"], json={"status": "disabled"})
    assert r.status_code in (200, 204), r.text
    assert "connexion=closed" in _return(env, q, billet="outlook|billet-scelle-000000").headers["location"]
    assert world.relay.exchanged == []


def test_gmail_lu_par_passages_puis_dropbox(env, world, monkeypatch):
    import urag_connector_messagerie.gmail as gmail

    _open(env)
    _, ama = _user(env, "Ama")
    monkeypatch.setattr(gmail, "UNITS_PER_PASS", 3 * 120)
    world.gmail.messages = [
        Msg(f"g{i}", f"h{i}", f"Facture Tamarinier {i}", MARC, [MOI], f"Facture Tamarinier numéro {i}.", i + 1,
            [(f"facture-{i}.txt", f"Tamarinier {i} : {i}00 FCFA".encode(), False)]) for i in range(7)
    ]  # fmt: skip
    assert _link(env, ama, "gmail")["connexion"] == "ok"
    env["worker"].run_until_idle()  # les passages suivants s'enchaînent tout seuls, sans attendre 15 minutes
    (item,) = _items(env, ama)
    assert (item["service"], item["documents"], item["waiting"], item["older"]) == ("gmail", 14, 0, 0)

    world.dropbox.add("/Contrats/Bail Iroko.txt", "Le bail Iroko dure trois ans.")
    assert _link(env, ama, "dropbox")["connexion"] == "ok"
    env["worker"].run_until_idle()
    assert [i["service"] for i in _items(env, ama)] == ["gmail", "dropbox"]
    assert "Bail Iroko" in _titles(env, ama, "durée du bail Iroko")


def test_notion_de_l_organisation_sans_application_declaree(env, world, monkeypatch):
    import urag_connector_notion as notion

    fake = FakeNotion()
    fake.workspace["workspace_id"] = str(uuid.uuid4())
    monkeypatch.setattr(notion, "TRANSPORT", fake.transport())
    wiki = fake.add_root("Wiki maison")
    fake.text(fake.sub_page(wiki, "Congés"), "Les congés Fromager se demandent un mois avant.")
    world.relay.extra["notion"] = {"access_token": fake.token, "expires_in": None, **fake.workspace}

    offer = env["client"].get("/api/v1/connexion/services", headers={**env["admin_a"], "Origin": SITE}).json()
    assert {s["id"] for s in offer["organisation"] if s["available"]} == {"notion", "slack", "google_workspace"}
    out = _link(env, env["admin_a"], "notion")
    assert (out["page"], out["connexion"], out["service"]) == ("/connecteurs", "ok", "notion")
    env["worker"].run_until_idle()
    r = env["client"].get(f"/api/v1/sources/{out['source']}", headers=env["admin_a"])
    assert r.status_code == 200 and fake.token not in r.text


def test_application_de_bureau(env, world, monkeypatch):
    """Le navigateur de l'ordinateur n'a pas la session : l'état reste dans Ragoria, à usage unique."""
    from fastapi.testclient import TestClient

    _, ama = _user(env, "Ama")
    state = env["client"].app.state.urag
    monkeypatch.setattr(
        state, "settings", state.settings.model_copy(update={"mode": "desktop", "desktop_secret": "d" * 40})
    )
    here = {**ama, "Origin": "http://127.0.0.1:8123"}
    c, browser = env["client"], TestClient(env["client"].app, base_url="http://127.0.0.1:8123")
    r = c.post("/api/v1/connexion/outlook", headers=here).json()
    assert "retour=http%3A%2F%2F127.0.0.1%3A8123%2Fapi%2Fv1%2Fconnexion%2Fretour" in r["url"]
    follow = {"params": {"etat": r["etat"]}, "headers": ama}
    assert c.get("/api/v1/connexion/suivi", **follow).json() == {"state": "waiting"}

    # Lien reçu d'un inconnu (état jamais donné ici) : refusé, sans rien échanger.
    billet = {"billet": "outlook|billet-scelle-000000"}
    assert browser.get("/api/v1/connexion/retour", params={"etat": "x" * 32, **billet}).status_code == 400
    assert world.relay.exchanged == []
    page = browser.get("/api/v1/connexion/retour", params={"etat": r["etat"], **billet})
    assert page.status_code == 200 and "Outlook est relié" in page.text
    assert browser.get("/api/v1/connexion/retour", params={"etat": r["etat"], **billet}).status_code == 400
    done = c.get("/api/v1/connexion/suivi", **follow).json()
    assert done["state"] == "done" and done["to"].startswith(BACK_OK)
    assert c.get("/api/v1/connexion/suivi", **follow).json() == {"state": "expired"}
