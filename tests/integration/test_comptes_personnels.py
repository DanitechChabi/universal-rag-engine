"""Comptes connectés par chacun (ADR-0092) et discussions WhatsApp (ADR-0093), de bout en bout : fermé par
défaut, connexion essayée avant d'être gardée, contenu visible de la seule personne, retrait complet."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import imaplib
import io
import sys
import uuid
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

for name in ("imap", "webdav"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / name))
from fake_imap import FakeImap  # noqa: E402
from fake_nextcloud import FakeNextcloud  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _essais():
    from urag_api.routes import connections

    connections._attempts.clear()
    yield


@pytest.fixture
def mailbox(monkeypatch):
    import urag_connector_imap as imap

    f = FakeImap().start()
    monkeypatch.setattr(imap, "CONNECT", lambda host, port, public_only: imaplib.IMAP4("127.0.0.1", f.port, 10))
    imap._pool.clear()
    yield f
    imap._pool.clear()
    f.stop()


@pytest.fixture
def cloud(monkeypatch):
    import urag_connector_webdav as dav

    f = FakeNextcloud()
    monkeypatch.setattr(dav, "TRANSPORT", f.transport())
    return f


def _user(env, name: str) -> tuple[str, dict[str, str]]:
    login_name = f"{name}.{uuid.uuid4().hex[:5]}"
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": name, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], login(env["client"], login_name, PASSWORD)


def _open(env, enabled: bool = True) -> None:
    r = env["client"].put(
        "/api/v1/admin/settings/personal-connections", headers=env["admin_a"], json={"enabled": enabled}
    )
    assert r.status_code == 204, r.text


def _titles(env, headers, query: str) -> list[str]:
    r = env["client"].post("/api/v1/search", headers=headers, json={"query": query})
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()["items"]]


def test_boite_mail_de_bout_en_bout(env, database, mailbox):
    c = env["client"]
    ama_id, ama = _user(env, "Ama")
    _, eli = _user(env, "Eli")
    mailbox.message("Koffi <koffi@garage.test>", "Devis réparation Baobab", "Le devis Baobab est de 85 000 FCFA.")
    body = {"address": "Ama@Exemple.test", "password": mailbox.password, "host": "imap.exemple.test"}

    # Fermé par défaut ; seul l'administrateur ouvre.
    listing = c.get("/api/v1/me/connections", headers=ama).json()
    assert listing["allowed"] is False and listing["can_allow"] is False and listing["items"] == []
    assert c.post("/api/v1/me/connections/mail", headers=ama, json=body).status_code == 403
    assert c.put("/api/v1/admin/settings/personal-connections", headers=ama, json={"enabled": True}).status_code == 403
    assert c.get("/api/v1/me/connections", headers=env["admin_a"]).json()["can_allow"] is True
    _open(env)

    # Mot de passe faux : rien n'est gardé, et il n'apparaît nulle part.
    r = c.post("/api/v1/me/connections/mail", headers=ama, json={**body, "password": "faux-mot-de-passe"})
    assert r.status_code == 422 and "faux-mot-de-passe" not in r.text
    assert c.get("/api/v1/me/connections", headers=ama).json()["items"] == []

    r = c.post("/api/v1/me/connections/mail", headers=ama, json=body)
    assert r.status_code == 201, r.text
    source = r.json()["id"]
    env["worker"].run_until_idle()
    (item,) = c.get("/api/v1/me/connections", headers=ama).json()["items"]
    assert (item["account"], item["status"], item["documents"], item["error"]) == (
        "ama@exemple.test",
        "active",
        1,
        None,
    )
    assert any("Devis réparation Baobab" in t for t in _titles(env, ama, "devis Baobab"))

    # Personne d'autre ne voit le courriel, ni son objet : ni un collègue, ni l'administrateur.
    assert not any("Baobab" in t for t in _titles(env, eli, "devis Baobab"))
    assert not any("Baobab" in t for t in _titles(env, env["admin_a"], "devis Baobab"))
    admin_urls = ("documents", "indexing", "admin/jobs", "admin/audit", f"sources/{source}", "sources", "spaces")
    for url in (f"/api/v1/{u}" for u in admin_urls):
        r = c.get(url, headers=env["admin_a"])
        assert r.status_code == 200, (url, r.text)
        for private in ("Baobab", mailbox.password, "ama@exemple.test"):
            assert private not in r.text, (url, private)
    assert c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).status_code == 403
    creds = {"credentials": {"password": "x"}}
    assert c.put(f"/api/v1/sources/{source}/credentials", headers=env["admin_a"], json=creds).status_code == 422
    assert c.put(f"/api/v1/sources/{source}", headers=env["admin_a"], json={"config": {}}).status_code in (403, 422)
    assert c.delete(f"/api/v1/me/connections/{source}", headers=eli).status_code == 404

    # Mot de passe changé chez le fournisseur : arrêt net, dit clairement, puis reconnexion du même compte.
    old, mailbox.password = mailbox.password, "nouveau-code"
    import urag_connector_imap as imap

    imap._pool.clear()
    assert c.post(f"/api/v1/me/connections/{source}/sync", headers=ama).status_code == 202
    env["worker"].run_until_idle()
    (item,) = c.get("/api/v1/me/connections", headers=ama).json()["items"]
    assert item["status"] == "error" and item["error"] and old not in item["error"]
    tries = mailbox.logins
    env["worker"].schedule_syncs()
    env["worker"].run_until_idle()
    assert mailbox.logins == tries  # plus aucun essai tout seul : le compte ne sera pas bloqué
    r = c.post("/api/v1/me/connections/mail", headers=ama, json={**body, "password": "nouveau-code"})
    assert r.status_code == 201 and r.json()["id"] == source
    (item,) = c.get("/api/v1/me/connections", headers=ama).json()["items"]
    assert item["status"] == "active" and item["documents"] == 1

    # Fonction refermée : plus d'ajout, mais chacun retire toujours ce qu'il a connecté.
    _open(env, False)
    assert c.post("/api/v1/me/connections/mail", headers=ama, json=body).status_code == 403
    assert c.delete(f"/api/v1/me/connections/{source}", headers=ama).status_code == 204
    assert not any("Baobab" in t for t in _titles(env, ama, "devis Baobab"))
    with create_engine(database["admin_url"]).connect() as conn:
        left = conn.execute(
            text("""SELECT (SELECT count(*) FROM sources WHERE id = :s),
                           (SELECT count(*) FROM spaces WHERE kind = 'personnel' AND name LIKE :n)"""),
            {"s": source, "n": f"%{ama_id[:8]}"},
        ).one()
    assert tuple(left) == (0, 0)


def test_fournisseur_reconnu_avant_de_saisir(env):
    c = env["client"]

    def info(address):
        return c.get("/api/v1/me/connections/mail/provider", headers=env["bob"], params={"address": address}).json()

    gmail = info("ama@gmail.com")
    assert gmail["known"] and gmail["app_password"] and gmail["help_url"].startswith("https://")
    assert info("ama@outlook.com")["blocked"]
    assert info("ama@monentreprise.test") == {"known": False} == info("pas une adresse")


def test_essais_limites_et_reseau_interne_refuse(env, monkeypatch):
    c = env["client"]
    _open(env)
    body = {"address": "ama@exemple.test", "password": "x", "host": "127.0.0.1"}
    codes = []
    for _ in range(13):
        r = c.post("/api/v1/me/connections/mail", headers=env["bob"], json=body)
        codes.append(r.status_code)
    assert codes[:12] == [422] * 12 and codes[12] == 429
    from urag_api.routes import connections

    connections._attempts.clear()
    for url in ("http://169.254.169.254/", "https://127.0.0.1/", "https://localhost/"):
        r = c.post("/api/v1/me/connections/nextcloud/start", headers=env["bob"], json={"url": url})
        assert r.status_code == 422, (url, r.text)
    _open(env, False)


def test_nextcloud_en_un_geste(env, cloud):
    c = env["client"]
    _open(env)
    _, ama = _user(env, "Ama")
    _, eli = _user(env, "Eli")
    cloud.put("Contrats/Bail Iroko.txt", b"Le loyer du local Iroko est de 120 000 FCFA par mois.")
    r = c.post("/api/v1/me/connections/nextcloud/start", headers=ama, json={"url": cloud.host})
    assert r.status_code == 200, r.text
    ticket = r.json()["ticket"]
    assert r.json()["login_url"].startswith(f"https://{cloud.host}/")
    wait = "/api/v1/me/connections/nextcloud/wait"
    assert c.post(wait, headers=ama, json={"ticket": ticket}).json() == {"state": "waiting"}
    # Le ticket n'est valable que pour la personne qui l'a demandé, et non modifié.
    assert c.post(wait, headers=eli, json={"ticket": ticket}).status_code == 422
    assert (
        c.post(wait, headers=ama, json={"ticket": ticket[:-1] + ("0" if ticket[-1] != "0" else "1")}).status_code == 422
    )
    cloud.approved = True
    r = c.post(wait, headers=ama, json={"ticket": ticket})
    assert r.status_code == 200 and r.json()["state"] == "connected", r.text
    source = r.json()["id"]
    env["worker"].run_until_idle()
    assert any("Bail Iroko" in t for t in _titles(env, ama, "loyer du local Iroko"))
    assert not any("Iroko" in t for t in _titles(env, eli, "loyer du local Iroko"))
    # Déconnecter : l'accès donné à Ragoria est aussi retiré chez Nextcloud.
    assert c.delete(f"/api/v1/me/connections/{source}", headers=ama).status_code == 204
    assert cloud.revoked is True
    assert _titles(env, ama, "loyer du local Iroko") == [] or "Bail Iroko" not in str(
        _titles(env, ama, "loyer du local Iroko")
    )
    _open(env, False)


def test_source_partagee_boite_et_nextcloud(env, mailbox, cloud):
    """Boîte du secrétariat et nuage de l'équipe, ajoutés par l'administrateur pour un espace."""
    c = env["client"]
    mailbox.message("Client <client@exemple.test>", "Commande Karité", "Nous commandons 40 pots de karité.")
    cloud.put("Tarifs karité.txt", b"Le pot de karite coute 2 500 FCFA.")
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"Sec {uuid.uuid4().hex[:5]}"}).json()["id"]
    c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"],
          json=[{"principal_type": "user", "principal_id": env["bob_id"]}])  # fmt: skip
    mail = {"kind": "imap", "name": "Secrétariat", "space_id": space, "inherit_space_access": True,
            "config": {"address": mailbox.login, "host": "imap.exemple.test"},
            "credentials": {"password": mailbox.password}}  # fmt: skip
    dav = {"kind": "webdav", "name": "Nuage", "space_id": space, "inherit_space_access": True,
           "config": {"url": cloud.host, "login": cloud.login},
           "credentials": {"password": cloud.password}}  # fmt: skip
    # Un compte personnel ne se crée pas par cette voie, et un mot de passe n'entre jamais dans les réglages.
    bad = {**mail, "config": {**mail["config"], "mode": "personal"}}
    assert c.post("/api/v1/sources", headers=env["admin_a"], json=bad).status_code == 422
    bad = {**mail, "config": {**mail["config"], "password": "fuite"}}
    r = c.post("/api/v1/sources", headers=env["admin_a"], json=bad)
    assert r.status_code == 422 and "fuite" not in r.text
    for body in (mail, dav):
        r = c.post("/api/v1/sources", headers=env["admin_a"], json=body)
        assert r.status_code == 201, r.text
        test = c.post(f"/api/v1/sources/{r.json()['id']}/test", headers=env["admin_a"]).json()
        assert test["ok"] is True, test
        assert c.post(f"/api/v1/sources/{r.json()['id']}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    titles = " ".join(_titles(env, env["bob"], "karité"))
    assert "Commande Karité" in titles and "Tarifs karité" in titles
    assert "arité" not in " ".join(_titles(env, env["carol"], "karité"))


CHAT = """03/03/2026, 10:12 - Marie Dossou: Bonjour, le devis Moringa est à 85 000 FCFA
03/03/2026, 10:15 - Ama: Pouvez-vous faire 80 000 ?
04/03/2026, 08:01 - Marie Dossou: 00000003-Devis Moringa.pdf (fichier joint)
04/03/2026, 08:02 - Marie Dossou: D'accord pour 80 000, livraison le 12 mars
"""


def _zip(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return out.getvalue()


def test_discussion_whatsapp(env, monkeypatch, tmp_path):
    c = env["client"]
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    r = c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"],
              json={"enabled": True, "max_documents": 3, "max_size_mb": 1})  # fmt: skip
    assert r.status_code == 204
    _, ama = _user(env, "Ama")
    _, eli = _user(env, "Eli")

    def send(name: str, body: bytes):
        return c.post("/api/v1/me/documents", params={"name": name}, content=body,
                      headers={**ama, "content-type": "application/octet-stream"})  # fmt: skip

    r = send("photos.zip", _zip({"a.jpg": b"x"}))
    assert r.status_code == 422 and "WhatsApp" in r.json()["title"]
    assert send("faux.zip", b"PK pas une archive").status_code == 422
    r = send("Discussion WhatsApp avec Marie Dossou.txt", CHAT.encode())
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "WhatsApp — Marie Dossou.md"
    assert r.json()["chat"]["messages"] == 4 and r.json()["chat"]["updated"] is False
    env["worker"].run_until_idle()
    assert any("Marie Dossou" in t for t in _titles(env, ama, "devis Moringa livraison"))
    assert not any("Marie Dossou" in t for t in _titles(env, eli, "devis Moringa livraison"))

    # Nouvel export, avec les fichiers : la discussion est remplacée, le devis devient un document à part.
    archive = _zip({"_chat.txt": (CHAT + "05/03/2026, 09:00 - Ama: Bien reçu, merci\n").encode(),
                    "00000003-Devis Moringa.pdf": (Path(__file__).parents[1] / "x").name.encode() * 10,
                    "00000004-PHOTO.jpg": b"x" * 10})  # fmt: skip
    r = send("WhatsApp Chat - Marie Dossou.zip", archive)
    assert r.status_code == 201, r.text
    chat = r.json()["chat"]
    assert (chat["updated"], chat["messages"], chat["left_out"], chat["files_over_quota"]) == (True, 5, 1, 0)
    assert chat["files"] == ["Devis Moringa — Marie Dossou, 4 mars 2026.pdf"]
    names = {i["name"] for i in c.get("/api/v1/me/documents", headers=ama).json()["items"]}
    assert names == {"WhatsApp — Marie Dossou.md", "Devis Moringa — Marie Dossou, 4 mars 2026.pdf"}
    assert not list((tmp_path / "depots").rglob("*.part"))
