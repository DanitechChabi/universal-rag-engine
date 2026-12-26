# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Alfresco : contrat commun, droits et comportements propres, contre un faux serveur calé sur de
vraies réponses. ``test_vrai_serveur`` recompare tout avec un vrai Alfresco quand on lui en donne un."""

from __future__ import annotations

import os

import httpx
import pytest
import urag_connector_alfresco as alf
from fake_alfresco import ADMINS, FakeAlfresco
from urag_connector_alfresco import AlfrescoConnector, candidates, recognize
from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    DocumentRef,
    ExternalPrincipalRef,
    NotFoundError,
    TransientError,
    UnsupportedError,
    net,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness


@pytest.fixture
def ged(monkeypatch):
    f = FakeAlfresco()
    monkeypatch.setattr(alf, "TRANSPORT", f.transport())
    monkeypatch.setattr(alf.time, "sleep", lambda _s: None)
    monkeypatch.setattr(alf, "_TICKETS", {})
    for name, first, last in (("alice", "Alice", "Adjovi"), ("bruno", "Bruno", "Bello"), ("chloe", "Chloé", "Codjo")):
        f.person(name, first, last, f"{name}@essai.test")
    return f


def connector(f: FakeAlfresco, username: str = "admin", **config) -> AlfrescoConnector:
    base = {"url": f"https://{f.host}/alfresco", "username": username, "front_url": f"https://{f.host}/share"}
    return AlfrescoConnector({**base, **config}, {"password": f"mdp-{username}"})


class AlfrescoHarness(Harness):
    def __init__(self, f: FakeAlfresco) -> None:
        self.f, self.ids = f, {}
        self.folder = f.node(f.root, "Dossier", folder=True)
        for n in "abc":
            self.add(n, f"Document {n.upper()}, version 1.")

    def connector(self):
        return connector(self.f)

    def external_id(self, name: str) -> str:
        return self.ids.get(name, "00000000-0000-0000-0000-000000000000")

    def modify(self, name: str, text: str) -> None:
        self.f.write(self.ids[name], text.encode())

    def delete(self, name: str) -> None:
        del self.f.nodes[self.ids[name]]

    def add(self, name: str, text: str) -> None:
        self.ids[name] = self.f.node(self.folder, f"{name}.txt", content=text.encode())

    def deny_user(self, name: str) -> ExternalPrincipalRef:
        self.f.nodes[self.ids[name]]["local"] = [("alice", "Consumer", "DENIED")]
        return ExternalPrincipalRef("user", "alice")


class TestConformiteAlfresco(ConformanceSuite):
    @pytest.fixture
    def harness(self, ged):
        return AlfrescoHarness(ged)


def compare(c: AlfrescoConnector, people: list[str], truth) -> tuple[list, list]:
    """Écarts entre ce que la source laisse lire et ce que Ragoria ouvrirait, par les clés puis à la question."""
    docs = [d.ref for d in c.list_documents()]
    snapshot, access = c.list_principals(), {a.ref: a for a in c.get_access(docs)}
    groups: dict[str, set] = {}
    for g, u in snapshot.memberships:
        groups.setdefault(u.external_id, set()).add(g)
    too_open, too_closed = [], []
    for name in people:
        me = ExternalPrincipalRef("user", name)
        mine, live = {me} | groups.get(name, set()), c.check_access(me, docs)
        for ref in docs:
            entries = [e for e in access[ref].entries if e.principal in mine]
            keys = access[ref].complete and any(e.allow for e in entries) and all(e.allow for e in entries)
            for how, given in (("clés", keys), ("question", live[ref])):
                if given != truth(name, ref.external_id):
                    (too_open if given else too_closed).append((name, ref.external_id, how))
    return too_open, too_closed


def test_droits_exactement_ceux_d_alfresco(ged):
    """Groupe dans un groupe, refus, héritage coupé, site, propriétaire : mêmes lectures, ni plus ni moins."""
    ged.group("PAIE", ["alice"])
    ged.group("RH", ["GROUP_PAIE", "bruno"])
    ged.group("site_essai_SiteConsumer", ["chloe"])
    ged.sites["essai"] = "Projet Essai"
    ged.node(ged.root, "Horaires.txt", content=b"public")
    rh = ged.node(ged.root, "RH", folder=True, inherit=False, local=[("GROUP_RH", "Collaborator")])
    ged.node(rh, "Conges.txt", content=b"24 jours")
    ged.node(rh, "Prime.txt", content=b"18500", local=[("bruno", "Consumer", "DENIED")])
    ged.node(rh, "Ecriture refusee.txt", content=b"lisible", local=[("bruno", "Write", "DENIED")])
    ged.node(rh, "De Chloe.txt", content=b"creee par elle", creator="chloe")
    ged.node(rh, "Cedee.txt", content=b"a alice", creator="chloe", props={"cm:owner": "alice"})
    ged.node(rh, "Refusee a sa proprietaire.txt", content=b"x", creator="alice", local=[("alice", "Read", "DENIED")])
    sites = ged.node(ged.root, "Sites", folder=True, kind="st:sites")
    essai = ged.node(sites, "essai", folder=True, inherit=False, kind="st:site",
                     local=[("GROUP_site_essai_SiteConsumer", "SiteConsumer")])  # fmt: skip
    library = ged.node(essai, "documentLibrary", folder=True)
    plan = ged.node(library, "Planning.txt", content=b"3 fevrier")
    with connector(ged) as c:
        assert compare(c, ["admin", "alice", "bruno", "chloe"], ged.reads) == ([], [])
        found = {d.title: d for d in c.list_documents()}
        assert found["Planning"].location == "Site Projet Essai"
        assert c.external_link(DocumentRef(plan)) == (
            f"https://{ged.host}/share/page/document-details?nodeRef=workspace://SpacesStore/{plan}"
        )
    ged.closed_proxy = True  # relais d'entreprise qui ferme l'ancienne API : personne par personne
    with connector(ged) as c:
        assert compare(c, ["alice", "bruno", "chloe"], ged.reads) == ([], [])


def test_compte_simple_lit_ce_qu_il_voit(ged):
    """Un compte ordinaire suffit pour un essai : ses documents, et jamais plus que lui pour les autres."""
    ged.node(ged.root, "Horaires.txt", content=b"public")  # ses droits lui sont cachés
    rh = ged.node(ged.root, "RH", folder=True, inherit=False, local=[("bruno", "Collaborator")])
    ged.node(rh, "Conges.txt", content=b"24 jours")
    ged.node(ged.root, "Direction.txt", content=b"secret", inherit=False)
    with connector(ged, "bruno") as c:
        assert sorted(d.title for d in c.list_documents()) == ["Conges", "Horaires"]
        too_open, too_closed = compare(c, ["alice", "bruno", "chloe"], ged.reads)
        assert too_open == [] and {n for n, *_ in too_closed} == {"alice", "chloe"}
        report = c.test_connection()
        assert report.ok and "administrateur" in report.message and report.details["droits_lisibles"] is False


def test_role_inconnu_n_ouvre_rien_tant_qu_il_n_est_pas_declare(ged):
    ged.node(ged.root, "Note.txt", content=b"x", inherit=False, local=[("alice", "Lecteur maison")])
    alice = ExternalPrincipalRef("user", "alice")
    with connector(ged) as c:
        (d,) = c.list_documents()
        (a,) = c.get_access([d.ref])
        assert alice not in {e.principal for e in a.entries} and a.raw["roles_non_reconnus"] == ["Lecteur maison"]
        assert c.check_access(alice, [d.ref]) == {d.ref: False}
        assert c.scan_report()["roles_non_reconnus"] == ["Lecteur maison"]
    with connector(ged, read_roles=["Lecteur maison"]) as c:
        assert c.check_access(alice, [d.ref]) == {d.ref: True}


def test_compte_desactive_ou_inconnu(ged):
    ged.node(ged.root, "Note.txt", content=b"x", local=[("parti", "Consumer"), ("GROUP_DISSOUS", "Editor")])
    ged.people["alice"]["enabled"] = False
    with connector(ged) as c:
        refs = [d.ref for d in c.list_documents()]
        names = {p.external_id for p in c.list_principals().principals}
        assert "alice" not in names and "guest" not in names and "GROUP_DISSOUS" not in names
        assert all(a.complete for a in c.get_access(refs))
        for name in ("alice", "guest", "parti"):
            assert not any(c.check_access(ExternalPrincipalRef("user", name), refs).values())


def test_droits_relus_a_la_question(ged):
    """Un accès retiré dans Alfresco se referme tout de suite, sans attendre la prochaine synchronisation."""
    n = ged.node(ged.root, "Note.txt", content=b"x", inherit=False, local=[("alice", "Consumer")])
    alice = ExternalPrincipalRef("user", "alice")
    with connector(ged) as c:
        (d,) = c.list_documents()
        assert c.check_access(alice, [d.ref]) == {d.ref: True}
        ged.nodes[n]["local"] = []
        assert c.check_access(alice, [d.ref]) == {d.ref: False}
        del ged.nodes[n]
        assert c.check_access(alice, [d.ref]) == {d.ref: False}


def test_ce_qui_est_lu_et_ce_qui_ne_l_est_pas(ged, tmp_path):
    ged.node(ged.node(ged.root, "Dictionnaire de données", folder=True), "Modele.txt", content=b"technique")
    keep = ged.node(ged.root, "Archives", folder=True)
    ged.node(ged.node(keep, "Dictionnaire de données", folder=True), "Lexique.txt", content=b"celui du client")
    ged.node(keep, "Contrat 2024", content=b"%PDF-1.4", mime="application/pdf", kind="acme:contrat",
             props={"cm:title": "Bail de Parakou", "acme:numeroContrat": "C-118", "cm:versionLabel": "1.0",
                    "acme:signataires": ["A", "B"], "sys:x": 1})  # fmt: skip
    for name in (".DS_Store", "~$brouillon.docx", "video.mp4", "vide.txt"):
        ged.node(keep, name, content=b"" if name == "vide.txt" else b"x", mime="application/octet-stream")
    ged.node(keep, "Bail (copie de travail).txt", content=b"x", aspects=["cm:workingcopy"])
    with connector(ged) as c:
        docs = {d.title: d for d in c.list_documents()}
        assert set(docs) == {"Lexique", "Bail de Parakou"}
        bail = docs["Bail de Parakou"]
        assert (bail.filename, bail.extension, bail.doc_class) == ("Contrat 2024.pdf", "pdf", "contrat")
        assert bail.metadata == {"numeroContrat": "C-118", "signataires": "A, B"}
        fetched = c.fetch_content(bail.ref, tmp_path)
        assert fetched.path.name == "contenu.pdf" and fetched.path.read_bytes() == b"%PDF-1.4"
        with pytest.raises(NotFoundError):
            c.fetch_content(DocumentRef("../../people/-me-"), tmp_path)
    with connector(ged, folder="Archives/Dictionnaire de données") as c:
        assert [d.title for d in c.list_documents()] == ["Lexique"]
    with connector(ged, folder="Absent") as c:
        assert not c.test_connection().ok
        with pytest.raises(NotFoundError):
            list(c.list_documents())


def test_grand_dossier_lu_en_plusieurs_pages(ged, monkeypatch):
    """Un ajout pendant la lecture décale les pages : la liste est relue, rien ne passe pour supprimé."""
    monkeypatch.setattr(alf, "PAGE", 10)
    big = ged.node(ged.root, "Grand", folder=True)
    for i in range(35):
        ged.node(big, f"p{i:02}.txt", content=b"x")
    original, state = ged.handle, {"done": False}

    def shifting(request):
        if "skipCount=20" in str(request.url) and not state["done"]:
            state["done"] = True
            nodes = dict(ged.nodes)
            ged.nodes.clear()
            ged.nodes.update({k: v for k, v in nodes.items() if v["name"] != "p03.txt"})
        return original(request)

    monkeypatch.setattr(alf, "TRANSPORT", httpx.MockTransport(shifting))
    with connector(ged) as c:
        assert len(list(c.list_documents())) == 34


def test_session(ged, monkeypatch):
    """Une seule connexion pour plusieurs ouvertures ; un ticket perdu est redemandé ; jamais supprimé."""
    for _ in range(3):
        with connector(ged) as c:
            assert c.account() == {"id": "admin", "name": "Administrator", "email": "admin@essai.test", "admin": True}
    assert ged.logins == 1
    ged.tickets.clear()
    with connector(ged) as c:
        assert c.test_connection().ok
    assert ged.logins == 2
    assert not [r for r in ged.requests if r.method == "DELETE"]
    assert not [r for r in ged.requests if "mdp-admin" in r.headers.get("Authorization", "")]
    with pytest.raises(AuthenticationError):
        AlfrescoConnector({"url": f"https://{ged.host}/alfresco", "username": "admin"}, {"password": "faux"}).account()
    ged.saml = True
    monkeypatch.setattr(alf, "_TICKETS", {})
    with pytest.raises(UnsupportedError, match="SAML"):
        connector(ged).account()


def test_panne_ne_vide_pas_la_source(ged, monkeypatch):
    ged.node(ged.node(ged.root, "Archives", folder=True), "Note.txt", content=b"x")
    original = ged.handle

    def broken(request):
        return httpx.Response(503) if "/children" in str(request.url) and "-root-" not in str(request.url) else (
            original(request))  # fmt: skip

    monkeypatch.setattr(alf, "TRANSPORT", httpx.MockTransport(broken))
    with connector(ged) as c, pytest.raises(TransientError):
        list(c.list_documents())


@pytest.mark.parametrize("pasted, expected", [
    ("https://ged.essai.test/share/page/user/alice/dashboard", ["https://ged.essai.test/alfresco"]),
    ("https://ged.essai.test/intranet/share/", ["https://ged.essai.test/intranet/alfresco"]),
    ("ged.essai.test:8080", ["https://ged.essai.test:8080/alfresco", "http://ged.essai.test:8080/alfresco"]),
    ("http://ged/alfresco/", ["https://ged/alfresco", "http://ged/alfresco", "http://ged:8080/alfresco"]),
    ("https://ged.essai.test/workspace/#/libraries", ["https://ged.essai.test/alfresco"]),
])  # fmt: skip
def test_adresse_collee(pasted, expected):
    assert candidates(pasted) == expected


@pytest.mark.parametrize("pasted", ["", "ftp://ged", "https://moi:secret@ged/share", "http://", "ged:99999"])
def test_adresse_refusee(pasted):
    with pytest.raises(UnsupportedError):
        candidates(pasted)


def test_reconnu_sans_compte(ged):
    found = recognize(f"https://{ged.host}/share/page/user/alice/dashboard")
    assert found == {"url": f"https://{ged.host}/alfresco", "edition": "Community", "version": "26.3.0",
                     "front_url": f"https://{ged.host}/share"}  # fmt: skip
    ged.version_page, ged.no_share = False, True  # page de version fermée, pas de Share : reconnu quand même
    assert recognize(ged.host) == {"url": f"https://{ged.host}/alfresco", "edition": "", "version": "", "front_url": ""}
    assert ged.logins == 0


def test_autre_site_non_reconnu(monkeypatch):
    monkeypatch.setattr(alf, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(200, text="<html>bonjour")))
    assert recognize("https://exemple.test") is None


def test_adresses_gardees(monkeypatch):
    """Réseau local permis à l'administrateur ; métadonnées d'hébergeur et mot de passe en clair sur Internet, non."""

    def at(address):
        monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", (address, 0))])

    at("10.0.0.5")
    alf.guard("http://ged/alfresco")
    at("169.254.169.254")
    with pytest.raises(AccessDeniedError):
        alf.guard("http://ged/alfresco")
    at("8.8.8.8")
    alf.guard("https://ged.exemple.bj/alfresco")
    with pytest.raises(UnsupportedError, match="chiffrement"):
        alf.guard("http://ged.exemple.bj/alfresco")


@pytest.mark.skipif(not os.environ.get("RAGORIA_ALFRESCO_URL"), reason="aucun vrai Alfresco donné")
def test_vrai_serveur():
    """``RAGORIA_ALFRESCO_URL``, ``_COMPTE``, ``_MOT_DE_PASSE`` : lecture seule. ``RAGORIA_ALFRESCO_TEMOINS`` :
    ``nom:motdepasse,…``, comptes dont chaque lecture réelle est comparée à ce que Ragoria ouvrirait."""
    found = recognize(os.environ["RAGORIA_ALFRESCO_URL"])
    assert found, "aucun Alfresco à cette adresse"
    config = {**found, "username": os.environ["RAGORIA_ALFRESCO_COMPTE"]}
    witnesses = dict(w.split(":", 1) for w in os.environ.get("RAGORIA_ALFRESCO_TEMOINS", "").split(",") if ":" in w)
    clients = {n: httpx.Client(auth=(n.encode(), p.encode()), timeout=30) for n, p in witnesses.items()}

    def truth(name, node_id):
        return clients[name].get(f"{found['url']}{alf.API}/nodes/{node_id}/content").status_code == 200

    with AlfrescoConnector(config, {"password": os.environ["RAGORIA_ALFRESCO_MOT_DE_PASSE"]}) as c:
        assert c.test_connection().ok
        assert list(c.list_documents())
        assert compare(c, list(clients), truth) == ([], [])


def test_administrateurs_toujours_presents(ged):
    with connector(ged) as c:
        assert ExternalPrincipalRef("group", ADMINS) in c.list_principals().principals
