# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Microsoft 365 : contrat commun et comportements propres, contre un faux Microsoft Graph."""

from __future__ import annotations

import pytest
import urag_connector_microsoft365 as m365
from fake_graph import FakeGraph
from urag_connector_microsoft365 import Microsoft365Connector, parse_site
from urag_connectors_base import (
    AccessEntry,
    AuthenticationError,
    ConnectorError,
    DocumentRef,
    ExternalPrincipalRef,
    NotFoundError,
    UnsupportedError,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness

SITE = "contoso.sharepoint.com/sites/Juridique"
JURIDIQUE = ExternalPrincipalRef("group", "g-juridique")
ALICE = ExternalPrincipalRef("user", "u-alice")


@pytest.fixture
def graph(monkeypatch):
    fake = FakeGraph()
    monkeypatch.setattr(m365, "TRANSPORT", fake.transport())
    return fake


def connector(fake: FakeGraph, **config) -> Microsoft365Connector:
    cfg = {"tenant_id": fake.tenant, "client_id": fake.client_id, "sites": [SITE], "drive_ids": ["b!jur"], **config}
    return Microsoft365Connector(cfg, {"client_secret": fake.client_secret})


class GraphHarness(Harness):
    def __init__(self, fake: FakeGraph) -> None:
        self.fake = fake
        fake.add_folder("Contrats")
        self.names = {n: fake.add_file(f"{n}.txt", f"Document {n.upper()}, version 1.") for n in "abc"}

    def connector(self):
        return connector(self.fake)

    def external_id(self, name: str) -> str:
        return self.names.get(name, f"b!jur::absent-{name}")

    def modify(self, name: str, text: str) -> None:
        self.fake.set_content(self.names[name], text)

    def delete(self, name: str) -> None:
        self.fake.remove(self.names[name])

    def add(self, name: str, text: str) -> None:
        self.names[name] = self.fake.add_file(f"{name}.txt", text)

    def make_access_incomplete(self, name: str) -> bool:
        self.fake.permissions[tuple(self.names[name].split("::"))] = []  # type: ignore[index]
        return True


class TestConformiteMicrosoft365(ConformanceSuite):
    @pytest.fixture
    def harness(self, graph):
        return GraphHarness(graph)


# ---------------------------------------------------------------------- configuration


def test_configuration_fermee_par_defaut(graph):
    with pytest.raises(UnsupportedError):  # aucun site ni OneDrive : rien n'est lu « par défaut »
        Microsoft365Connector({"tenant_id": graph.tenant, "client_id": "x"}, {"client_secret": "s"})
    with pytest.raises(UnsupportedError):
        Microsoft365Connector({"tenant_id": "bad tenant/..", "client_id": "x", "sites": [SITE]}, {})
    with pytest.raises(UnsupportedError):
        parse_site("pas une adresse")
    assert parse_site("https://contoso.sharepoint.com/sites/Juridique/") == (
        "contoso.sharepoint.com",
        "sites/Juridique",
    )
    assert parse_site("Contoso.SharePoint.com") == ("contoso.sharepoint.com", "")


def test_secret_refuse_ou_absent(graph):
    bad = Microsoft365Connector(
        {"tenant_id": graph.tenant, "client_id": graph.client_id, "sites": [SITE]}, {"client_secret": "faux"}
    )
    with bad:
        report = bad.test_connection()
    assert not report.ok and "refusée" in report.message
    unset = Microsoft365Connector({"tenant_id": graph.tenant, "client_id": "x", "sites": [SITE]}, {})
    with unset as c, pytest.raises(AuthenticationError):
        c.list_principals()


def test_bibliotheques_des_sites_et_onedrive(graph):
    with connector(graph, drive_ids=[], onedrive_users=["alice@contoso.com"]) as c:
        report = c.test_connection()
        assert report.ok and report.details["bibliotheques"] == 3
        assert [b.name for b in c.browse()] == [
            "Juridique · Documents",
            "Juridique · Archives",
            "OneDrive · alice@contoso.com",
        ]
    with connector(graph, sites=["contoso.sharepoint.com/sites/Inconnu"]) as c:
        assert not c.test_connection().ok


# ---------------------------------------------------------------------- documents


def test_liste_complete_paginee_et_filtree(graph):
    for i in range(5):
        graph.add_file(f"note{i}.txt", f"Note {i}")
    graph.add_file("photo.heic", "binaire")  # extension non retenue
    graph.add_file("rapport.pdf", "%PDF-1.4 rapport", drive="b!arch")  # autre bibliothèque, non cochée
    with connector(graph) as c:
        docs = list(c.list_documents())
    assert sorted(d.filename for d in docs) == [f"note{i}.txt" for i in range(5)]
    doc = docs[0]
    assert doc.ref.external_id.startswith("b!jur::") and doc.ref.version
    assert doc.location == "Juridique · Documents" and doc.author == "Alice Martin"
    assert doc.source_metadata["webUrl"].startswith("https://contoso.sharepoint.com/")
    assert sum("$skiptoken" in call for call in graph.calls) >= 2  # pages suivies jusqu'au lien final


def test_liste_interrompue_jamais_appliquee(graph, monkeypatch):
    graph.add_file("a.txt", "A")
    original = graph._page

    def cut(values, url, skip, extra):  # ni page suivante ni lien final
        resp = original(values, url, skip, extra)
        body = resp.json()
        body.pop("@odata.deltaLink", None)
        return graph._json(body)

    monkeypatch.setattr(graph, "_page", cut)
    with connector(graph) as c, pytest.raises(ConnectorError):
        list(c.list_documents())


def test_contenu_sans_jeton_vers_l_adresse_preauthentifiee(graph, tmp_path):
    xid = graph.add_file("bail.txt", "Le loyer mensuel est de 1 200 euros.")
    with connector(graph) as c:
        fetched = c.fetch_content(DocumentRef(xid), tmp_path)
    assert fetched.path.read_text() == "Le loyer mensuel est de 1 200 euros."
    # le faux serveur échoue si le jeton accompagne le téléchargement ; ici, il a bien été servi
    assert any(call.startswith("GET https://telechargement.") for call in graph.calls)
    with connector(graph) as c, pytest.raises(NotFoundError):
        c.fetch_content(DocumentRef("identifiant-sans-bibliotheque"), tmp_path)
    with connector(graph, max_bytes=5) as c, pytest.raises(UnsupportedError):
        c.fetch_content(DocumentRef(xid), tmp_path)


def test_jeton_jamais_envoye_hors_de_graph(graph):
    with connector(graph) as c:
        c.list_documents  # noqa: B018 - ouverture
        cursor = {"links": {"b!jur": "https://ailleurs.example/v1.0/drives/b!jur/root/delta?token=1"}}
        with pytest.raises(ConnectorError):
            c.list_changes(cursor)
    assert not any("ailleurs.example" in call for call in graph.calls)


# ---------------------------------------------------------------------- changements


def test_changements_et_reprise_apres_jeton_expire(graph):
    a = graph.add_file("a.txt", "A")
    with connector(graph) as c:
        cursor = c.list_changes(None).cursor
    b = graph.add_file("b.txt", "B")
    graph.set_content(a, "A2")
    graph.remove(a)
    graph.add_folder("Nouveau dossier")
    with connector(graph) as c:
        batch = c.list_changes(cursor)
        kinds = [(ch.kind, ch.ref.external_id) for ch in batch.changes]
        while not batch.complete:  # pages de deux éléments : nextLink suivi lot par lot
            batch = c.list_changes(batch.cursor)
            kinds += [(ch.kind, ch.ref.external_id) for ch in batch.changes]
        assert ("upsert", b) in kinds and ("delete", a) in kinds
        assert len(kinds) == 2  # le dossier n'est pas un document
        # jeton trop ancien : Microsoft répond 410 et l'adresse d'une nouvelle énumération
        graph.expired_tokens.add(batch.cursor["links"]["b!jur"].rsplit("=", 1)[1])
        restarted = c.list_changes(batch.cursor)
        assert not restarted.complete and restarted.cursor["links"]["b!jur"].endswith("/root/delta")
        final = c.list_changes(restarted.cursor)
        while not final.complete:
            final = c.list_changes(final.cursor)
    assert final.cursor["links"]["b!jur"].startswith("https://graph.microsoft.com/")


# ---------------------------------------------------------------------- identités et droits


def test_annuaire_entra(graph):
    with connector(graph) as c:
        snap = c.list_principals()
    assert ExternalPrincipalRef("user", "u-parti") not in snap.principals  # compte désactivé
    assert snap.info[ALICE].login == "alice@contoso.com"
    assert (JURIDIQUE, ALICE) in snap.memberships
    assert all(m.external_id != "g-imbrique" for _, m in snap.memberships)  # seuls les utilisateurs


def test_droits_traduits_fermes_par_defaut(graph):
    perms = [
        {"id": "1", "roles": ["read"], "grantedToV2": {"user": {"id": "u-alice"}}},
        {"id": "2", "roles": ["write"], "grantedToV2": {"user": {"id": "invite-externe"}}},
        {"id": "3", "roles": ["read"], "link": {"scope": "anonymous", "type": "view"}},
        {"id": "4", "roles": ["read"], "link": {"scope": "organization", "type": "view"}},
        {"id": "5", "roles": ["read"], "link": {"scope": "users", "type": "view"},
         "grantedToIdentitiesV2": [{"user": {"id": "u-bob"}}]},
        {"id": "6", "roles": ["owner"], "grantedToV2": {"siteGroup": {"displayName": "Propriétaires de Juridique",
                                                                       "loginName": "Juridique Owners"}}},
        {"id": "7", "roles": ["read"], "grantedToV2": {"user": {"id": "u-bob"}},
         "expirationDateTime": "2020-01-01T00:00:00Z"},
    ]  # fmt: skip
    xid = graph.add_file("contrat.txt", "contrat", perms=perms)
    ref = DocumentRef(xid)
    with connector(graph) as c:
        (access,) = c.get_access([ref])
    assert access.complete
    assert set(access.entries) == {AccessEntry(ALICE), AccessEntry(ExternalPrincipalRef("user", "u-bob"))}
    ignored = " ".join(access.raw["ignorees"])
    assert "invite-externe" in ignored and "tout le monde" in ignored and "organisation" in ignored
    assert "groupe SharePoint non associé" in ignored and "expirée" in ignored
    # options explicites de l'administrateur : lien « organisation » et groupe SharePoint associé
    mapping = {"site_groups": {"Propriétaires de Juridique": "g-juridique"}, "organization_links": "space"}
    with connector(graph, **mapping) as c:
        (access,) = c.get_access([ref])
    assert AccessEntry("space") in access.entries and AccessEntry(JURIDIQUE) in access.entries


def test_aucun_droit_retenu_document_invisible(graph):
    xid = graph.add_file("secret.txt", "secret", perms=[{"id": "1", "link": {"scope": "anonymous"}}])
    unreadable = graph.add_file("illisible.txt", "x")
    graph.permissions.pop(tuple(unreadable.split("::")))  # 403 sur les droits
    with connector(graph) as c:
        first, second = c.get_access([DocumentRef(xid), DocumentRef(unreadable)])
    assert not first.complete and first.reason == "aucun droit retenu" and not first.entries
    assert not second.complete and "illisibles" in (second.reason or "")
