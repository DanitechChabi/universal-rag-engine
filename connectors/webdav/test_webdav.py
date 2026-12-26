# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Nextcloud / WebDAV : contrat commun et comportements propres, contre un faux serveur."""

from __future__ import annotations

import httpx
import pytest
import urag_connector_webdav as dav
from fake_nextcloud import FakeNextcloud
from urag_connector_webdav import WebdavConnector, clean_url, poll_login, recognize, revoke_password, start_login
from urag_connectors_base import (
    AccessDeniedError,
    ConnectorError,
    ExternalPrincipalRef,
    TransientError,
    UnsupportedError,
    net,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness


@pytest.fixture
def fake(monkeypatch):
    f = FakeNextcloud()
    monkeypatch.setattr(dav, "TRANSPORT", f.transport())
    monkeypatch.setattr(dav.time, "sleep", lambda _s: None)
    return f


def connector(f: FakeNextcloud, **config) -> WebdavConnector:
    base = {"url": f"https://{f.host}", "login": f.login, "mode": "personal"}
    return WebdavConnector({**base, **config}, {"password": f.password})


class NextcloudHarness(Harness):
    def __init__(self, f: FakeNextcloud) -> None:
        self.f = f
        for n in "abc":
            self.add(n, f"Document {n.upper()}, version 1.")

    def connector(self):
        return connector(self.f)

    def external_id(self, name: str) -> str:
        found = self.f.files.get(f"Dossier été/{name}.txt")
        return f"f:{found['id'] if found else self.ids.get(name, 0)}"

    ids: dict[str, int] = {}

    def modify(self, name: str, text: str) -> None:
        self.f.put(f"Dossier été/{name}.txt", text.encode())

    def delete(self, name: str) -> None:
        self.ids = {**self.ids, name: self.f.files.pop(f"Dossier été/{name}.txt")["id"]}

    add = modify


class TestConformiteNextcloud(ConformanceSuite):
    @pytest.fixture
    def harness(self, fake):
        return NextcloudHarness(fake)


def test_identifiant_reel_et_noms_accentues(fake, tmp_path):
    """Le nom de connexion (adresse) diffère de l'identifiant des dossiers : il est demandé au serveur."""
    fake.put("Contrats & baux/Bail été 100%.pdf", b"%PDF-1.4", "application/pdf")
    with connector(fake) as c:
        (d,) = c.list_documents()
        assert (d.title, d.location, d.extension) == ("Bail été 100%", "Contrats & baux", "pdf")
        assert c.external_link(d.ref) == f"https://{fake.host}/index.php/f/{d.ref.external_id[2:]}"
    with connector(fake) as fresh:
        assert fresh.fetch_content(d.ref, tmp_path).path.read_bytes() == b"%PDF-1.4"


def test_fichier_deplace_garde_son_identite(fake):
    fake.put("a.txt", b"texte")
    with connector(fake) as c:
        before = next(c.list_documents()).ref
    fake.move("a.txt", "Archives/a renommé.txt")
    with connector(fake) as c:
        after = next(c.list_documents()).ref
    assert after.external_id == before.external_id and after.version != before.version


def test_dossier_choisi_et_fichiers_ignores(fake):
    for p in ("Papiers/ok.txt", "Papiers/.cache", "Papiers/~$ok.docx", "Papiers/film.mp4", "Autre/non.txt"):
        fake.put(p, b"x")
    fake.put("Papiers/vide.txt", b"")
    with connector(fake, folder="/Papiers/") as c:
        assert [d.filename for d in c.list_documents()] == ["ok.txt"]
        assert c.test_connection().ok
    assert "dossier" in connector(fake, folder="Absent").test_connection().message.lower()


def test_sous_dossier_interdit_ignore(fake):
    fake.put("ouvert/a.txt", b"x")
    fake.put("ferme/b.txt", b"x")
    fake.forbidden.add("ferme")
    with connector(fake) as c:
        assert [d.filename for d in c.list_documents()] == ["a.txt"]


def test_webdav_sans_nextcloud(fake, tmp_path):
    fake.nextcloud = False
    fake.put("a.txt", b"texte")
    with connector(fake, url=f"https://{fake.host}/remote.php/dav/files/ama/") as c:
        (d,) = c.list_documents()
        assert d.ref.external_id == "p:a.txt"
        assert c.fetch_content(d.ref, tmp_path).size_bytes == 5


def test_adresse_collee_depuis_le_navigateur():
    for typed in ("cloud.exemple.test", "https://cloud.exemple.test/", "https://cloud.exemple.test/index.php/apps/files",
                  "https://cloud.exemple.test/apps/files/files/12?dir=/Papiers"):  # fmt: skip
        assert clean_url(typed, public_only=True) == "https://cloud.exemple.test"
    assert clean_url("https://x.test/nextcloud/index.php/login", public_only=True) == "https://x.test/nextcloud"
    for bad in ("", "ftp://x.test", "http://x.test", "https://a:b@x.test"):
        with pytest.raises(UnsupportedError):
            clean_url(bad, public_only=True)
    assert clean_url("http://nas.local", public_only=False) == "http://nas.local"


def test_mot_de_passe_refuse(fake):
    c = WebdavConnector({"url": fake.host, "login": fake.login}, {"password": "secret-mauvais"})
    report = c.test_connection()
    assert not report.ok and "refusé" in report.message and "secret-mauvais" not in report.message


def test_connexion_en_un_geste(fake):
    flow = start_login("cloud.exemple.test/index.php/apps/files", public_only=True)
    assert flow["login"] == "https://cloud.exemple.test/login/v2/flow/abc"
    assert poll_login(flow["endpoint"], flow["token"], public_only=True) is None
    fake.approved = True
    got = poll_login(flow["endpoint"], flow["token"], public_only=True)
    assert got == {"login": fake.login, "password": fake.password}
    config = {"url": flow["url"], "login": got["login"], "mode": "personal"}
    assert WebdavConnector(config, got).test_connection().ok
    assert revoke_password(config, got) and fake.revoked
    assert not WebdavConnector(config, got).test_connection().ok


def test_page_d_approbation_etrangere_refusee(monkeypatch):
    body = {"poll": {"token": "t", "endpoint": "https://piege.test/poll"}, "login": "https://cloud.exemple.test/x"}
    monkeypatch.setattr(dav, "TRANSPORT", httpx.MockTransport(lambda _r: httpx.Response(200, json=body)))
    with pytest.raises(ConnectorError, match="étrangère"):
        start_login("cloud.exemple.test", public_only=True)
    monkeypatch.setattr(dav, "TRANSPORT", httpx.MockTransport(lambda _r: httpx.Response(200, text="<html>")))
    with pytest.raises(UnsupportedError, match="Nextcloud"):
        start_login("blog.exemple.test", public_only=True)


def test_reponse_piegee_refusee(fake, monkeypatch):
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><d:multistatus xmlns:d="DAV:">&a;</d:multistatus>'

    def handle(request):
        return fake.handle(request) if request.method == "GET" else httpx.Response(207, content=bomb)

    monkeypatch.setattr(dav, "TRANSPORT", httpx.MockTransport(handle))
    assert "DOCTYPE" in connector(fake).test_connection().message
    escape = (
        b'<d:multistatus xmlns:d="DAV:"><d:response><d:href>/autre/secret.txt</d:href></d:response></d:multistatus>'
    )
    monkeypatch.setattr(dav, "TRANSPORT", httpx.MockTransport(
        lambda r: fake.handle(r) if r.method == "GET" else httpx.Response(207, content=escape)))  # fmt: skip
    with connector(fake) as c:
        assert list(c.list_documents()) == []


def test_reseau_interne_refuse(monkeypatch):
    """Transport réel : le nom est contrôlé avant toute connexion."""
    monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.10", 443))])
    with pytest.raises(AccessDeniedError, match="interne"):
        start_login("cloud.exemple.test", public_only=True)
    with pytest.raises(UnsupportedError, match="https"):
        monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 80))])
        WebdavConnector({"url": "http://cloud.exemple.test", "login": "a"}, {"password": "p"}).open()


def test_reconnu_sans_compte(fake):
    found = {"url": f"https://{fake.host}", "product": "Nextcloud", "version": "31.0.2"}
    assert (
        recognize(f"https://{fake.host}/index.php/apps/files/files/12?dir=/Contrats") == found == recognize(fake.host)
    )
    fake.nextcloud = False
    assert recognize(fake.host) is None


def test_serveur_occupe(fake, monkeypatch):
    monkeypatch.setattr(dav, "TRANSPORT", httpx.MockTransport(lambda _r: httpx.Response(503)))
    with pytest.raises(TransientError):
        connector(fake).root()


def test_droits(fake):
    fake.put("a.txt", b"x")
    with connector(fake) as c:
        refs = [d.ref for d in c.list_documents()]
        me = ExternalPrincipalRef("user", "ama@exemple.test@cloud.exemple.test")
        assert c.get_access(refs)[0].entries[0].principal == me and c.list_principals().principals == (me,)
    with connector(fake, mode="shared") as c:
        assert c.get_access(refs)[0].entries[0].principal == "space"
