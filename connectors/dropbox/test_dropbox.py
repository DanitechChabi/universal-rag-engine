# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Dropbox relié en un clic (ADR-0096), contre un faux Dropbox."""

from __future__ import annotations

import pytest
import urag_connector_dropbox as dbx
from fake_dropbox import ME, FakeDropbox
from urag_connector_dropbox import DropboxConnector
from urag_connectors_base import DocumentRef, Known, NotFoundError, TransientError, UnsupportedError, relais


@pytest.fixture
def box(monkeypatch):
    fake = FakeDropbox()
    fake.waits = []
    monkeypatch.setattr(dbx, "TRANSPORT", fake.transport())
    monkeypatch.setattr(dbx, "SLEEP", fake.waits.append)
    monkeypatch.setattr(relais, "TRANSPORT", fake.transport())
    relais.configure("https://relais.exemple.fr")
    yield fake
    relais.configure(relais.DEFAULT)


def connector(**config) -> DropboxConnector:
    return DropboxConnector({"account": ME, **config}, {"relais": "dropbox", "refresh_token": "r-0"})


def remember(c, documents):
    c.known = {d.ref.external_id: Known(d.ref.version, d.source_metadata) for d in documents}


def test_documents_ranges_photos_et_fichiers_en_ligne_ecartes(box, tmp_path):
    box.add("/Été/Factures/Électricité.txt", "Total : 82 euros")
    box.add("/photo.jpg", b"x")
    box.add("/Note.paper", b"x", is_downloadable=False)
    box.add("/Contrat.txt", "Durée : 12 mois")
    with connector() as c:
        assert c.test_connection().ok
        documents = {d.title: d for d in c.list_documents()}
        assert sorted(documents) == ["Contrat", "Électricité"]
        facture = documents["Électricité"]
        assert facture.location == "Dropbox › Été › Factures" and documents["Contrat"].location == "Dropbox"
        assert c.fetch_content(facture.ref, tmp_path).path.read_text() == "Total : 82 euros"
        (access,) = c.get_access([facture.ref])
        assert access.complete and [e.principal.external_id for e in access.entries] == [ME]
    assert box.renewed == [{"service": "dropbox", "refresh_token": "r-0"}]
    assert c.secrets["refresh_token"] == "r-0"  # Dropbox garde le premier jeton de renouvellement


def test_rien_de_nouveau_une_seule_demande(box):
    for i in range(5):
        box.add(f"/{i}.txt", str(i))
    with connector() as c:
        first = list(c.list_documents())
        remember(c, first)
        box.calls.clear()
        second = list(c.list_documents())
        assert len(box.calls) == 1 and all(d.same for d in second)
        assert [d.ref for d in second] == [d.ref for d in first]


def test_ajout_modification_et_suppression(box):
    a, b = box.add("/a.txt", "un"), box.add("/b.txt", "deux")
    with connector() as c:
        first = {d.ref.external_id: d for d in c.list_documents()}
        remember(c, first.values())
        box.write(a, "un bis")
        box.remove(b)
        new = box.add("/c.txt", "trois")
        now = {d.ref.external_id: d for d in c.list_documents()}
        assert set(now) == {a, new} and now[a].ref.version != first[a].ref.version


def test_document_en_echec_redonne_en_entier(box):
    a = box.add("/a.txt", "un")
    with connector() as c:
        remember(c, list(c.list_documents()))
        c.known[a] = Known(c.known[a].version, {}, healthy=False)
        assert [d.same for d in c.list_documents()] == [False]


def test_journal_perime_liste_reprise(box):
    box.add("/a.txt", "un")
    with connector() as c:
        remember(c, list(c.list_documents()))
        box.reset = True
        assert [d.title for d in c.list_documents()] == ["a"]


def test_occupe_introuvable_et_trop_gros(box, tmp_path):
    a = box.add("/a.txt", "un")
    box.busy = 1
    with connector() as c:
        assert c.test_connection().ok and box.waits == [7]
        with pytest.raises(NotFoundError):
            c.fetch_content(DocumentRef("id:absent"), tmp_path)
        with pytest.raises(NotFoundError):
            c.fetch_content(DocumentRef("/chemin"), tmp_path)
        box.busy = 9
        with pytest.raises(TransientError):
            list(c.list_documents())
        box.busy = 0
    with connector(max_bytes=1) as c, pytest.raises(UnsupportedError):
        c.fetch_content(DocumentRef(a), tmp_path)
