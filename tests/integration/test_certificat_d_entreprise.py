# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Certificat signé par l'entreprise (ADR-0114) : montré, accepté par une personne, puis lui seul. Vraies connexions
chiffrées, vraie vérification ; seul l'Alfresco est faux."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import hashlib
import ssl

import httpx
import pytest
from sqlalchemy import create_engine, text
from urag_connectors_base import net

from tests.fixtures.serveur_https import HttpsServer, certificate
from tests.integration.test_connexion_par_adresse import _titles
from tests.integration.test_phase1 import env  # noqa: F401

pytestmark = pytest.mark.integration


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="ok")


def _get(url: str, verify) -> int:
    with httpx.Client(verify=verify, trust_env=False) as client:
        return client.get(url).status_code


@pytest.mark.parametrize(
    ("pair", "why"),
    [
        (certificate(), "unknown"),
        (certificate("ged.interne.test"), "unknown"),  # l'autorité inconnue passe avant le nom
        (certificate(days=-20), "expired"),
    ],
)
def test_certificat_montre_puis_seul_accepte(pair, why):
    with HttpsServer(_ok, pair) as server, HttpsServer(_ok) as other:
        d = net.doubtful("127.0.0.1", server.port)
        assert d is not None and d.fingerprint == hashlib.sha256(ssl.PEM_cert_to_DER_cert(d.pem)).hexdigest()
        assert d.why in (why, "unknown")  # OpenSSL peut signaler l'autorité avant la date
        with pytest.raises(httpx.ConnectError) as e:  # sans accord : toujours refusé
            _get(server.url, net.trust())
        assert net.certificate_refused(e.value)
        assert _get(server.url, net.trust(d.pem)) == 200  # accepté : même expiré, même à un autre nom
        with pytest.raises(httpx.ConnectError):  # et aucun autre
            _get(other.url, net.trust(d.pem))


def test_autre_nom_et_certificat_reconnu(monkeypatch, tmp_path):
    named, key = certificate("ged.interne.test")
    trusted = tmp_path / "autorite.pem"
    trusted.write_bytes(named)
    monkeypatch.setenv("SSL_CERT_FILE", str(trusted))  # autorité de l'entreprise connue de l'ordinateur
    with HttpsServer(_ok, (named, key)) as server:
        assert net.doubtful("127.0.0.1", server.port).why == "name"
        monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(0, 0, 0, "", ("127.0.0.1", 0))])
        assert net.doubtful("ged.interne.test", server.port) is None  # rien à demander
    assert net.doubtful("ged.interne.test", server.port) is None  # serveur arrêté : ce n'est pas un certificat


def test_alfresco_interne_de_l_adresse_a_la_lecture(env, database):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "alfresco"))
    from fake_alfresco import FakeAlfresco

    c, admin = env["client"], env["admin_a"]
    ged = FakeAlfresco()
    ged.host = "127.0.0.1"
    note = ged.node(ged.root, "Marché de Savalou.txt", content="Le marché de Savalou coûte 9 millions.".encode())
    with HttpsServer(ged.handle) as server:

        def discover(**more) -> dict:
            address = f"{server.url}/share/page"
            r = c.post("/api/v1/sources/discover", headers=admin, json={"address": address, **more})
            assert r.status_code == 200, r.text
            return r.json()

        seen = discover()
        assert (seen["kind"], seen["reason"], seen["local"]) == (None, "certificate", True)
        shown = seen["certificate"]
        assert shown["names"] == ["127.0.0.1"] and shown["issuer"] == "" and shown["until"]
        assert "BEGIN" not in str(seen)
        assert not ged.requests  # rien n'a été demandé au serveur avant l'accord

        account = {"username": "admin", "password": "mdp-admin"}
        wrong = {"address": server.url, "trust": "ab" * 32}
        assert c.post("/api/v1/sources/discover", headers=admin, json=wrong).json()["code"] == "connect.certificate"
        assert ged.logins == 0
        found = discover(trust=shown["fingerprint"].upper())
        assert (found["kind"], found["trust"]) == ("alfresco", shown["fingerprint"])
        body = {"address": found["address"], "trust": found["trust"], **account}
        r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body)
        assert r.status_code == 200, r.text
        source = r.json()["id"]
        env["worker"].run_until_idle()
        assert "Marché de Savalou" in _titles(env, admin, "marché Savalou")

        with create_engine(database["admin_url"]).connect() as conn:
            details = conn.execute(
                text("SELECT details FROM audit_log WHERE action = 'source.connect' ORDER BY id DESC LIMIT 1")
            ).scalar_one()
        assert details["certificat accepté"] == shown["fingerprint"]

        # Modifier le dossier lu garde l'accord ; changer de serveur l'oublie.
        config = {k: v for k, v in c.get(f"/api/v1/sources/{source}", headers=admin).json()["config"].items()
                  if k in ("url", "username", "folder", "front_url")}  # fmt: skip
        assert c.put(f"/api/v1/sources/{source}", headers=admin, json={"config": config}).status_code == 200
        kept = c.get(f"/api/v1/sources/{source}", headers=admin).json()["config"]
        assert kept["certificate"].startswith("-----BEGIN CERTIFICATE") and kept["connect_key"]

        # Le serveur change de certificat : la lecture s'arrête et dit quoi faire ; rien n'est retiré.
        server.present(certificate())
        ged.write(note, "Le marché de Savalou coûte 11 millions.".encode())
        report = c.post(f"/api/v1/sources/{source}/test", headers=admin).json()
        assert report["ok"] is False and "collez de nouveau son adresse" in report["message"]
        c.post(f"/api/v1/sources/{source}/sync", headers=admin)
        env["worker"].run_until_idle()

        def said() -> str | None:
            items = c.get("/api/v1/sources", headers=admin).json()["items"]
            return next(s["waiting"] for s in items if s["id"] == source)

        assert "Dernière lecture interrompue" in said() and "collez de nouveau son adresse" in said()
        again = discover()
        assert again["certificate"]["fingerprint"] != shown["fingerprint"]
        body["trust"] = again["certificate"]["fingerprint"]
        r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body).json()
        assert (r["id"], r["created"]) == (source, False)  # même source, accord renouvelé
        env["worker"].run_until_idle()  # tout de suite : pas à la prochaine reprise automatique
        assert said() is None
        assert "11 millions" in str(
            c.post("/api/v1/search", headers=admin, json={"query": "marché Savalou"}).json()["items"]
        )


@pytest.mark.parametrize("name", ["127.0.0.1", "mfiles.mairie.test"])
def test_mfiles_interne_meme_sous_un_autre_nom(env, name):
    """gRPC compare le nom du certificat à l'adresse : ouvert par son nom court ou son numéro, M-Files se lit aussi."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "mfiles"))
    from fake_mfiles import FakeMFiles

    c, admin = env["client"], env["admin_a"]
    vault = FakeMFiles(certificate(name))
    vault.add_document("Caution Djougou", "La caution Djougou est de 7 millions.", readers=(20,))
    try:
        address = {"address": f"https://{vault.address}"}
        seen = c.post("/api/v1/sources/discover", headers=admin, json=address).json()
        assert seen["reason"] == "certificate" and seen["certificate"]["names"] == [name]
        body = {**address, "trust": seen["certificate"]["fingerprint"]}
        assert c.post("/api/v1/sources/discover", headers=admin, json=body).json()["kind"] == "mfiles"
        body |= {"username": vault.username, "password": vault.password}
        r = c.post("/api/v1/sources/connect/mfiles", headers=admin, json=body)
        assert r.status_code == 200, r.text
        env["worker"].run_until_idle()
        rows = c.get(f"/api/v1/documents?source_id={r.json()['id']}", headers=admin).json()["items"]
        assert [(d["title"], d["status"]) for d in rows] == [("Caution Djougou", "indexed")]
    finally:
        vault.stop()


def test_reglages_poses_a_la_connexion():
    from urag_api.routes.admin import keep_connection

    before = {"url": "https://a", "login": "x", "folder": "", "granted": True, "connect_key": "k", "certificate": "PEM"}
    same = keep_connection(before, {"url": "https://a", "login": "x", "folder": "Contrats"})
    assert same == {**before, "folder": "Contrats"}
    moved = {"url": "https://b", "login": "x", "folder": ""}
    assert keep_connection(before, moved) == moved
