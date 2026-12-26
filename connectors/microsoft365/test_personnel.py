# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""OneDrive et SharePoint d'une personne, reliés en un clic (ADR-0096), contre un faux Microsoft Graph."""

from __future__ import annotations

import json

import httpx
import pytest
import urag_connector_microsoft365 as m365
from fake_graph import FakeGraph
from urag_connector_microsoft365.personnel import OneDriveConnector
from urag_connectors_base import AuthenticationError, UnsupportedError, relais

MOI = "claire@cabinet.fr"


class Personal(FakeGraph):
    """Même Graph, vu par une personne : son OneDrive et les sites qu'elle suit."""

    def __init__(self) -> None:
        super().__init__()
        self.user_drives = {MOI: [{"id": "b!claire", "name": "OneDrive"}]}
        self.followed = list(self.sites.values())
        self.has_drive = True
        self.renewed: list[dict] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "relais.exemple.fr":
            body = json.loads(request.content)
            self.renewed.append(body)
            token = f"acces-{len(self.renewed)}"
            self.tokens = {token}
            return httpx.Response(
                200, json={"access_token": token, "refresh_token": f"r-{len(self.renewed)}", "expires_in": 3600}
            )
        if path in ("/v1.0/me/drive", "/v1.0/me/followedSites"):
            if request.headers.get("authorization", "")[7:] not in self.tokens:
                return self._error(401, "InvalidAuthenticationToken")
            if path.endswith("drive"):
                return self._json({"id": "b!claire"}) if self.has_drive else self._error(404, "itemNotFound")
            return self._json({"value": self.followed})
        return super().handle(request)


@pytest.fixture
def graph(monkeypatch):
    fake = Personal()
    monkeypatch.setattr(m365, "TRANSPORT", fake.transport())
    monkeypatch.setattr(relais, "TRANSPORT", fake.transport())
    relais.configure("https://relais.exemple.fr")
    yield fake
    relais.configure(relais.DEFAULT)


def connector(service="onedrive", **secrets) -> OneDriveConnector:
    return OneDriveConnector(
        {"account": MOI, "service": service}, {"relais": "onedrive", "refresh_token": "r-0", **secrets}
    )


def test_onedrive_documents_sans_photos_et_droits_de_la_seule_personne(graph, tmp_path):
    bail = graph.add_file("Bail.txt", "Loyer : 900 euros", "b!claire")
    graph.add_file("vacances.jpg", b"photo", "b!claire")
    graph.add_file("Autre.txt", "un site jamais demandé", "b!jur")
    with connector() as c:
        assert c.test_connection().ok
        (doc,) = c.list_documents()
        assert (doc.ref.external_id, doc.location) == (bail, "OneDrive")
        assert c.fetch_content(doc.ref, tmp_path).path.read_text() == "Loyer : 900 euros"
        (access,) = c.get_access([doc.ref])
        assert access.complete and [e.principal.external_id for e in access.entries] == [MOI]
        assert [p.external_id for p in c.list_principals().principals] == [MOI]
        cursor = c.current_cursor()
        graph.set_content(bail, "Loyer : 950 euros")
        assert [x.kind for x in c.list_changes(cursor).changes] == ["upsert"]
    assert graph.renewed == [{"service": "onedrive", "refresh_token": "r-0"}]


def test_sites_suivis(graph):
    graph.add_file("Contrat.txt", "clause", "b!jur")
    graph.sites[("x", "y")] = ferme = {"id": "contoso.sharepoint.com,ferme,w", "displayName": "Fermé depuis"}
    graph.followed.append(ferme)
    with connector("sharepoint") as c:
        assert c.test_connection().ok
        assert [d.location for d in c.list_documents()] == ["Juridique · Documents"]
    graph.followed = []
    with connector("sharepoint") as c:
        report = c.test_connection()
    assert not report.ok and "étoile" in report.message


def test_compte_sans_onedrive(graph):
    graph.has_drive = False
    with connector() as c:
        assert "n'a pas de OneDrive" in c.test_connection().message


def test_jeton_refuse_renouvele_une_fois(graph):
    graph.add_file("a.txt", "a", "b!claire")
    with connector(access_token="retire", expires_at=9_999_999_999) as c:
        assert len(list(c.list_documents())) == 1
    assert len(graph.renewed) == 1


def test_reglages_fermes(graph):
    with pytest.raises(UnsupportedError):
        OneDriveConnector({"service": "onedrive"}, {})
    with pytest.raises(UnsupportedError):
        OneDriveConnector({"account": MOI, "service": "teams"}, {})
    with pytest.raises(AuthenticationError):
        OneDriveConnector({"account": MOI}, {"relais": "onedrive"})._access_token()
