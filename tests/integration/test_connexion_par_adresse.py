# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Relier un logiciel par la seule adresse qu'on ouvre tous les jours (ADR-0113) : Alfresco, M-Files, Nextcloud,
services en ligne, mail et dossier ; ce que chacun voit ensuite ; confirmation des personnes en un geste."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

for name in ("alfresco", "mfiles", "webdav"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / name))
from fake_alfresco import FakeAlfresco  # noqa: E402
from fake_mfiles import VAULT, FakeMFiles  # noqa: E402
from fake_nextcloud import FakeNextcloud  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _essais():
    from urag_api.routes import connections

    connections._attempts.clear()
    yield


@pytest.fixture
def ged(monkeypatch):
    import urag_connector_alfresco as alf

    f = FakeAlfresco()
    f.host = f"ged-{uuid.uuid4().hex[:6]}.essai.test"
    monkeypatch.setattr(alf, "TRANSPORT", f.transport())
    monkeypatch.setattr(alf, "_TICKETS", {})
    return f


@pytest.fixture
def cloud(monkeypatch):
    import urag_connector_webdav as dav

    f = FakeNextcloud()
    monkeypatch.setattr(dav, "TRANSPORT", f.transport())
    return f


@pytest.fixture
def coffre():
    f = FakeMFiles()
    yield f
    f.stop()


def _user(env, name: str, email: str) -> dict[str, str]:
    login_name = f"{name}.{uuid.uuid4().hex[:8]}"
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": name, "email": email, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return login(env["client"], login_name, PASSWORD)


def _titles(env, headers, query: str) -> set[str]:
    r = env["client"].post("/api/v1/search", headers=headers, json={"query": query})
    assert r.status_code == 200, r.text
    return {i["title"] for i in r.json()["items"]}


def _discover(env, address: str, who: str = "admin_a"):
    return env["client"].post("/api/v1/sources/discover", headers=env[who], json={"address": address})


def test_alfresco_par_son_adresse(env, database, ged):
    c, admin, tag = env["client"], env["admin_a"], uuid.uuid4().hex[:6]
    for name, first, last in (("alice", "Alice", "Adjovi"), ("bruno", "Bruno", "Bello")):
        ged.person(name, first, last, f"{name}.{tag}@essai.test")
    ged.group("PAIE", ["alice"])
    paie = ged.node(ged.root, "Paie", folder=True, inherit=False, local=[("GROUP_PAIE", "Consumer")])
    ged.node(paie, "Prime Kérou.txt", content="La prime Kérou est de 18 500 FCFA par mois.".encode())
    ged.node(ged.root, "Horaires Kérou.txt", content="Le bureau de Kérou ouvre à 8 heures.".encode())

    # Adresse collée telle quelle depuis le navigateur ; un simple utilisateur ne peut rien sonder.
    pasted = f"https://{ged.host}/share/page/user/alice/dashboard"
    assert _discover(env, pasted, "bob").status_code == 403
    found = _discover(env, pasted).json()
    assert (found["kind"], found["how"], found["version"]) == ("alfresco", "password", "26.3.0 Community")
    assert found["clear"] is False and ged.logins == 0

    body = {"address": found["address"], "username": "Admin", "password": "faux-mot-de-passe"}
    r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body)
    assert r.status_code == 422 and "mot de passe refusé" in r.json()["title"] and "faux-mot" not in r.text
    r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json={**body, "password": "mdp-admin"})
    assert r.status_code == 200, r.text
    source = r.json()
    assert source["created"] and source["linked"] and source["name"] == f"Alfresco · {ged.host}"
    assert "mdp-admin" not in r.text and "26.3.0" in source["message"]

    # Le compte de connexion est celui de la personne : elle interroge tout de suite ce qu'il lit.
    alice, bruno = _user(env, "alice", f"alice.{tag}@essai.test"), _user(env, "bruno", f"bruno.{tag}@essai.test")
    env["worker"].run_until_idle()
    assert _titles(env, admin, "prime Kérou") >= {"Prime Kérou", "Horaires Kérou"}
    assert not _titles(env, alice, "prime Kérou") & {"Prime Kérou", "Horaires Kérou"}  # pas encore confirmée

    # Deux personnes reconnues par leur adresse, confirmées ensemble ; seules celles qui étaient à l'écran.
    (row,) = [s for s in c.get("/api/v1/sources", headers=admin).json()["items"] if s["id"] == source["id"]]
    assert (row["to_confirm"], row["documents"], row["status"]) == (2, 2, "active")
    people = c.get(f"/api/v1/sources/{source['id']}/identities", headers=admin).json()
    asked = [i for i in people["items"] if i["link"] and not i["link"]["verified"]]
    assert {i["login"] for i in asked} == {"alice", "bruno"}
    confirm = f"/api/v1/sources/{source['id']}/principal-links/confirm"
    seen = {"identities": [i["id"] for i in asked]}
    assert c.post(confirm, headers=alice, json=seen).status_code == 403
    assert c.post(confirm, headers=env["admin_b"], json=seen).json() == {"confirmed": 0}  # autre organisation
    assert c.post(confirm, headers=admin, json=seen).json() == {"confirmed": 2}
    assert _titles(env, alice, "prime Kérou") >= {"Prime Kérou", "Horaires Kérou"}
    assert _titles(env, bruno, "prime Kérou") & {"Prime Kérou", "Horaires Kérou"} == {"Horaires Kérou"}

    # Retirée du groupe dans Alfresco : fermé à la question suivante, sans attendre la synchronisation.
    ged.groups["GROUP_PAIE"] = []
    assert "Prime Kérou" not in _titles(env, alice, "prime Kérou")

    # Même adresse reliée de nouveau : même source, nouveau mot de passe, rien en double.
    again = c.post("/api/v1/sources/connect/alfresco", headers=admin, json={**body, "password": "mdp-admin"}).json()
    assert again["id"] == source["id"] and again["created"] is False
    with create_engine(database["admin_url"]).connect() as conn:
        config, secret = conn.execute(
            text("""SELECT s.config::text, k.ciphertext FROM sources s JOIN secrets k ON k.id = s.secret_id
                    WHERE s.id = :s"""),
            {"s": source["id"]},
        ).one()
        assert "mdp-admin" not in config and b"mdp-admin" not in bytes(secret)


def test_logo_sans_texte_n_est_pas_une_erreur(env, ged):
    """Une GED est pleine de logos et de photos : lus, sans texte, ils ne se comptent pas comme des pannes."""
    import io

    from PIL import Image

    picture = io.BytesIO()
    Image.new("RGB", (240, 160), (30, 90, 160)).save(picture, "PNG")
    ged.node(ged.root, "Logo.png", content=picture.getvalue(), mime="image/png")
    body = {"address": f"https://{ged.host}/alfresco", "username": "admin", "password": "mdp-admin"}
    source = env["client"].post("/api/v1/sources/connect/alfresco", headers=env["admin_a"], json=body).json()["id"]
    env["worker"].run_until_idle()
    rows = env["client"].get(f"/api/v1/documents?source_id={source}", headers=env["admin_a"]).json()["items"]
    logo = next(d for d in rows if d["title"].startswith("Logo"))
    assert logo["status"] == "excluded"
    listed = env["client"].get("/api/v1/sources", headers=env["admin_a"]).json()["items"]
    assert next(s["errors"] for s in listed if s["id"] == source) == 0


def test_compte_deja_relie_a_une_autre_personne(env, ged):
    """Le compte d'Alfresco déjà confirmé pour quelqu'un ne lui est jamais repris."""
    c, admin = env["client"], env["admin_a"]
    ged.node(ged.root, "Note.txt", content=b"x")
    body = {"address": ged.host, "username": "admin", "password": "mdp-admin", "mine": False}
    source = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body).json()
    assert source["linked"] is False
    env["worker"].run_until_idle()
    items = c.get(f"/api/v1/sources/{source['id']}/identities", headers=admin).json()["items"]
    account = next(i for i in items if i["external_id"] == "admin")
    link = {
        "user_id": env["bob_id"],
        "external_principal_id": account["id"],
    }
    assert c.put("/api/v1/principal-links", headers=admin, json=link).status_code == 204
    again = c.post("/api/v1/sources/connect/alfresco", headers=admin, json={**body, "mine": True}).json()
    assert again["linked"] is False


def test_mfiles_sans_identifiant_de_coffre(env, coffre):
    c, admin = env["client"], env["admin_a"]
    coffre.add_document("Caution Tanguiéta", "La caution Tanguiéta est de 12 millions.", readers=(20,))
    found = _discover(env, coffre.address).json()
    assert (found["kind"], found["version"], found["clear"]) == ("mfiles", "26.11.16500.0", True)
    body = {"address": found["address"], "username": coffre.username, "password": coffre.password}
    other = "{11111111-2222-4333-8444-555555555555}"
    coffre.vaults[other] = "Archives 2010"
    choice = c.post("/api/v1/sources/connect/mfiles", headers=admin, json=body).json()
    assert [v["name"] for v in choice["choose"]] == ["Archives 2010", "Archives générales"]
    r = c.post("/api/v1/sources/connect/mfiles", headers=admin, json={**body, "vault": VAULT})
    assert r.status_code == 200, r.text
    assert r.json()["linked"] and r.json()["name"] == "M-Files · Archives générales"
    env["worker"].run_until_idle()
    assert "Caution Tanguiéta" in _titles(env, admin, "caution Tanguiéta")
    del coffre.vaults[other]  # un seul coffre : aucune question
    assert c.post("/api/v1/sources/connect/mfiles", headers=admin, json=body).json()["created"] is False
    r = c.post("/api/v1/sources/connect/mfiles", headers=admin, json={**body, "password": "faux"})
    assert r.status_code == 422 and "identifiants" in r.json()["title"].lower()


def test_nextcloud_d_equipe_par_accord(env, cloud):
    c, admin = env["client"], env["admin_a"]
    cloud.put("Équipe/Bail Natitingou.txt", b"Le loyer de Natitingou est de 90 000 FCFA.")
    found = _discover(env, f"https://{cloud.host}/index.php/apps/files/files?dir=/Equipe").json()
    assert (found["kind"], found["how"], found["version"]) == ("webdav", "approval", "31.0.2")
    started = c.post("/api/v1/sources/connect/nextcloud/start", headers=admin, json={"address": cloud.host}).json()
    wait = {"ticket": started["ticket"]}
    assert c.post("/api/v1/sources/connect/nextcloud/wait", headers=admin, json=wait).json() == {"state": "waiting"}
    assert c.post("/api/v1/sources/connect/nextcloud/wait", headers=env["admin_b"], json=wait).status_code == 422
    cloud.approved = True
    done = c.post("/api/v1/sources/connect/nextcloud/wait", headers=admin, json=wait).json()
    assert done["state"] == "connected" and done["created"]
    env["worker"].run_until_idle()
    assert "Bail Natitingou" in _titles(env, admin, "loyer Natitingou")  # la personne qui a donné son accord
    assert "Bail Natitingou" not in _titles(env, env["bob"], "loyer Natitingou")  # et elle seule
    # Retirée : le mot de passe que Nextcloud avait donné à Ragoria est révoqué.
    assert c.delete(f"/api/v1/sources/{done['id']}", headers=admin).status_code == 204
    assert cloud.revoked


def test_reconnu_a_l_ecriture(env):
    for value, kind, how in (
        ("https://entreprise.sharepoint.com/sites/rh", "microsoft365", "agreement"),
        ("https://drive.google.com/drive/folders/abc", "google_drive", "agreement"),
        ("https://www.notion.so/equipe/Accueil-123", "notion", "agreement"),
        ("https://app.slack.com/client/T1/C1", "slack", "agreement"),
        ("https://www.dropbox.com/home", "dropbox", "personal"),
        ("Secretariat@Entreprise.bj", "imap", "mail"),
        ("\\\\serveur\\commun", "local_files", "folder"),
        ("C:\\Documents\\Contrats", "local_files", "folder"),
        ("smb://serveur/commun/Contrats", "local_files", "folder"),
    ):
        found = _discover(env, value).json()
        assert (found["kind"], found["how"]) == (kind, how), value
    assert _discover(env, "smb://serveur/commun/Contrats").json()["address"] == "\\\\serveur\\commun\\Contrats"
    assert _discover(env, "https://notion.so.pirate.test/x").json()["kind"] is None


def test_rien_a_cette_adresse(env, monkeypatch):
    from urag_connectors_base import net

    def at(ip):
        monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", (ip, 0))])

    at("127.0.0.1")  # adresse de bureau vue d'un serveur : dite telle quelle
    assert _discover(env, "http://127.0.0.1:9/share").json() == {"kind": None, "reason": "local", "host": "127.0.0.1"}
    at("169.254.169.254")
    assert _discover(env, "http://169.254.169.254/latest").json()["reason"] == "address"
    assert _discover(env, "m-files://show/{0A1B2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D}/0-1").json()["reason"] == "address"
