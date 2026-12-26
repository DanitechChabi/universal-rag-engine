# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur M-Files : contrat commun et comportements propres, contre un faux serveur gRPC M-Files
qui répond avec les messages du paquet officiel (fake_mfiles.py). Rien ici ne remplace un vrai coffre."""

from __future__ import annotations

import pytest
from fake_mfiles import VAULT, FakeMFiles
from urag_connector_mfiles import MFilesConnector, parse_address, split_id
from urag_connectors_base import (
    AuthenticationError,
    ConnectorError,
    DocumentRef,
    ExternalPrincipalRef,
    NotFoundError,
    TransientError,
    UnsupportedError,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness

ALICE = ExternalPrincipalRef("user", "10")
BRUNO = ExternalPrincipalRef("user", "11")
CHANTAL = ExternalPrincipalRef("user", "12")


@pytest.fixture
def fake():
    server = FakeMFiles()
    yield server
    server.stop()


def connector(fake: FakeMFiles, password: str | None = None, **config) -> MFilesConnector:
    cfg = {
        "address": fake.address,
        "vault_guid": VAULT,
        "tls": False,
        "username": fake.username,
        "page_size": 2,
        **config,
    }
    return MFilesConnector(cfg, {"password": fake.password if password is None else password})


class MFilesHarness(Harness):
    def __init__(self, fake: FakeMFiles) -> None:
        self.fake = fake
        self.objects = {
            n: fake.add_document(f"Document {n.upper()}", f"Document {n.upper()}, version 1.") for n in "abc"
        }

    def connector(self):
        return connector(self.fake)

    def external_id(self, name: str) -> str:
        obj = self.objects.get(name)
        return f"0-{obj.id}-{obj.files[0].id}" if obj else "0-99999-1"

    def modify(self, name: str, text: str) -> None:
        self.fake.modify(self.objects[name], text)

    def delete(self, name: str) -> None:
        self.fake.delete(self.objects[name])

    def add(self, name: str, text: str) -> None:
        self.objects[name] = self.fake.add_document(f"Document {name}", text)

    def make_access_incomplete(self, name: str) -> bool:
        self.objects[name].effective_denied = True
        return True


class TestConformiteMFiles(ConformanceSuite):
    @pytest.fixture
    def harness(self, fake):
        return MFilesHarness(fake)


# ---------------------------------------------------------------------- configuration


def test_configuration_fermee_par_defaut(fake):
    with pytest.raises(UnsupportedError):
        MFilesConnector({"address": fake.address, "vault_guid": "pas-un-guid", "username": "x"}, {})
    with pytest.raises(UnsupportedError):
        MFilesConnector({"address": "serveur mal écrit", "vault_guid": VAULT, "username": "x"}, {})
    with pytest.raises(UnsupportedError):
        MFilesConnector({"address": fake.address, "vault_guid": VAULT}, {})  # aucun compte technique
    with pytest.raises(UnsupportedError):
        MFilesConnector({"address": fake.address, "vault_guid": VAULT, "username": "x", "auth": "magie"}, {})
    assert MFilesConnector({"address": "m.local", "vault_guid": VAULT, "username": "x"}, {}).tls is True


def test_adresses_et_identifiants():
    assert parse_address("archives.entreprise.bj") == "archives.entreprise.bj:7766"  # sur site
    assert (
        parse_address("entreprise.cloudvault.m-files.com") == "entreprise.cloudvault.m-files.com:443"
    )  # M-Files Cloud
    assert parse_address("https://10.0.0.5:7767/") == "10.0.0.5:7767"
    with pytest.raises(UnsupportedError):
        parse_address("serveur:99999")
    assert split_id("0-142-151") == (0, 142, 151)
    with pytest.raises(NotFoundError):
        split_id("0/142")


# ---------------------------------------------------------------------- connexion


def test_connexion_et_diagnostic(fake):
    with connector(fake) as c:
        report = c.test_connection()
    assert report.ok
    assert "Archives générales" in report.message and "26.11.16500.0" in report.message
    assert report.details["voit_tout_le_coffre"] and report.details["adresses_lisibles"]
    assert report.details["classes"] == 3


def test_identifiants_refuses_sans_nouvelle_tentative(fake):
    with pytest.raises(AuthenticationError), connector(fake, password="faux") as c:
        c.list_principals()
    assert fake.logins == 1  # jamais de boucle : protection du serveur contre les attaques
    report = connector(fake, password="faux").test_connection()
    assert not report.ok and "refusés" in report.message


def test_coffre_inconnu(fake):
    report = connector(fake, vault_guid="{11111111-2222-4333-8444-555555555555}").test_connection()
    assert not report.ok and "coffre" in report.message


def test_serveur_injoignable_explique():
    c = MFilesConnector(
        {"address": "127.0.0.1:1", "vault_guid": VAULT, "tls": False, "username": "x"}, {"password": "y"}
    )
    report = c.test_connection()
    assert not report.ok and "adresse, le port et TLS" in report.message


def test_compte_windows_avec_domaine(fake):
    c = connector(fake, auth="windows", domain=fake.domain)
    assert c.test_connection().ok
    assert not connector(fake, auth="windows", domain="AUTRE").test_connection().ok


def test_session_expiree_reprise_une_fois(fake):
    fake.add_document("Note", "Texte.")
    with connector(fake) as c:
        assert len(list(c.list_documents())) == 1
        fake.expire_sessions()  # session tombée (15 min sans KeepAlive, redémarrage du serveur…)
        assert len(list(c.list_documents())) == 1
    assert fake.logins == 2


def test_session_entretenue_par_keepalive(fake):
    fake.add_document("Note", "Texte.")
    with connector(fake) as c:
        c._alive_at -= 10_000  # comme après une longue synchronisation
        list(c.list_documents())
    assert fake.keepalives == 1


def test_deconnexion_libere_la_session(fake):
    with connector(fake) as c:
        c.list_principals()
        assert len(fake.sessions) == 1
    assert fake.sessions == set()  # LogOut appelé : la licence est rendue


# ---------------------------------------------------------------------- documents


def test_un_document_par_fichier_et_metadonnees(fake):
    obj = fake.add_document("Dossier client Zinsou", "", files=[("Contrat", "Contrat signé."), ("Annexe", "Annexe A.")])
    with connector(fake) as c:
        docs = list(c.list_documents())
    assert [d.ref.external_id for d in docs] == [f"0-{obj.id}-{f.id}" for f in obj.files]
    first = docs[0]
    assert first.title == "Dossier client Zinsou · Contrat" and first.filename == "Contrat.txt"
    assert first.doc_class == "Contrat" and first.author == "Alice Adjovi"
    assert first.location == "M-Files · Archives générales · Contrat"
    assert first.metadata["Classe"] == "Contrat"
    assert first.source_metadata["objectId"] == obj.id and first.content_hash


def test_pagination_complete_sans_doublon(fake):
    objs = [fake.add_document(f"Pièce {i}", f"Texte {i}.") for i in range(7)]
    with connector(fake, page_size=3) as c:
        ids = [d.ref.external_id for d in c.list_documents()]
    assert ids == [f"0-{o.id}-{o.files[0].id}" for o in objs]
    assert fake.calls.count("SearchObjects") == 3


def test_filtre_par_classes_et_extensions(fake):
    fake.add_document("Contrat", "A", class_id=1)
    fake.add_document("Note", "B", class_id=2)
    fake.add_document("Autre", "C", class_id=0)
    fake.add_document("Programme", "D", class_id=1, extension="exe")
    with connector(fake, classes=[1, 2]) as c:
        assert sorted(d.title for d in c.list_documents()) == ["Contrat", "Note"]
    with connector(fake, classes=[2]) as c:
        assert [d.title for d in c.list_documents()] == ["Note"]
        assert [b.name for b in c.browse()] == ["Document", "Contrat", "Note de service"]


def test_documents_invisibles_au_compte_ignores(fake):
    fake.add_document("Secret de direction", "Texte.", readers=(1,))
    with connector(fake) as c:
        assert list(c.list_documents()) == []


def test_telechargement_par_blocs_et_empreinte(fake, tmp_path, monkeypatch):
    import urag_connector_mfiles as mf

    monkeypatch.setattr(mf, "BLOCK", 5)
    obj = fake.add_document("Long", "0123456789abcdefghij-fin")
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        got = c.fetch_content(doc.ref, tmp_path)
    assert got.path.read_bytes() == obj.files[0].content
    assert fake.calls.count("DownloadFile_ReadBlock") == 5
    assert fake.calls.count("DownloadFile_Stop") == 1  # toujours appelé


def test_empreinte_differente_refusee(fake, tmp_path):
    fake.add_document("Note", "Texte complet.")
    fake.corrupt_next_download = True
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        with pytest.raises(TransientError):
            c.fetch_content(doc.ref, tmp_path)
    assert not (tmp_path / "content.txt").exists()


def test_fichier_trop_gros(fake, tmp_path):
    fake.add_document("Gros", "x" * 100)
    with connector(fake, max_bytes=10) as c:
        doc = next(iter(c.list_documents()))
        with pytest.raises(UnsupportedError):
            c.fetch_content(doc.ref, tmp_path)


# ---------------------------------------------------------------------- droits


def test_droits_effectifs_donnes_par_mfiles(fake):
    obj = fake.add_document("Contrat Juridique", "Texte.", readers=(10, 12, 20))
    obj.named_acl = 5
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        (access,) = c.get_access([doc.ref])
    users = {e.principal for e in access.entries}
    assert users == {ALICE, CHANTAL, ExternalPrincipalRef("user", "20")} and access.complete
    assert access.raw["namedAcl"] == 5 and access.raw["objectVersion"] == 1
    assert all(e.allow for e in access.entries)


def test_refus_explicite_respecte(fake):
    """Un refus M-Files retire l'utilisateur de la liste des droits effectifs : il ne voit rien."""
    obj = fake.add_document("Note RH", "Texte.", readers=(10, 11, 20))
    obj.readers.discard(11)  # Bruno refusé explicitement dans M-Files
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        (access,) = c.get_access([doc.ref])
        assert BRUNO not in {e.principal for e in access.entries}
        assert c.check_access(BRUNO, [doc.ref]) == {doc.ref: False}


def test_revérification_a_la_question(fake):
    obj = fake.add_document("Budget", "Texte.", readers=(10, 11, 20))
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        assert c.check_access(ALICE, [doc.ref]) == {doc.ref: True}
        obj.readers.discard(10)  # droit retiré dans M-Files après l'indexation
        obj.version += 1
        assert c.check_access(ALICE, [doc.ref]) == {doc.ref: False}
        assert c.check_access(ExternalPrincipalRef("group", "5"), [doc.ref]) == {doc.ref: False}
        assert c.check_access(ALICE, [DocumentRef("0-99999-1")]) == {DocumentRef("0-99999-1"): False}


def test_serveur_ancien_droits_fermes(fake):
    fake.add_document("Note", "Texte.")
    fake.effective_supported = False
    with connector(fake) as c:
        doc = next(iter(c.list_documents()))
        (access,) = c.get_access([doc.ref])
    assert not access.complete and "trop ancien" in (access.reason or "")


def test_identites_et_adresses(fake):
    with connector(fake) as c:
        snap = c.list_principals()
    assert snap.info[ALICE].email == "alice@entreprise.bj"
    assert snap.info[CHANTAL].email == "chantal@entreprise.bj"  # compte Windows ENTREPRISE\chantal
    assert (ExternalPrincipalRef("group", "5"), ALICE) in snap.memberships


def test_identites_sans_droit_gerer_les_utilisateurs(fake):
    fake.technical_admin = False
    with connector(fake) as c:
        snap = c.list_principals()
        report = c.test_connection()
    assert snap.info[ALICE].email is None and snap.info[ALICE].display_name == "Alice Adjovi"
    assert report.ok and "adresses des utilisateurs illisibles" in report.message


# ---------------------------------------------------------------------- changements


def _catch_up(c: MFilesConnector) -> dict:
    batch = c.list_changes(None)
    while not batch.complete:
        batch = c.list_changes(batch.cursor)
    return batch.cursor


def _drain(c: MFilesConnector, cursor: dict) -> tuple[list, dict]:
    changes = []
    while True:
        batch = c.list_changes(cursor)
        changes += list(batch.changes)
        cursor = batch.cursor
        if batch.complete:
            return changes, cursor


def test_changements_modification_et_suppression(fake):
    a = fake.add_document("A", "Texte A.")
    b = fake.add_document("B", "Texte B.")
    with connector(fake) as c:
        cursor = _catch_up(c)
        changes, cursor = _drain(c, cursor)
        assert changes == []  # rien de neuf : aucun doublon dans la marge
        fake.modify(a, "Texte A, version 2.")
        fake.delete(b)
        changes, cursor = _drain(c, cursor)
    kinds = {(ch.kind, ch.ref.external_id) for ch in changes}
    assert kinds == {("upsert", f"0-{a.id}-{a.files[0].id}"), ("delete", f"0-{b.id}-{b.files[0].id}")}
    assert next(ch for ch in changes if ch.kind == "upsert").ref.version == "2"


def test_changements_repere_pris_sur_horloge_du_serveur(fake):
    fake.add_document("Ancien", "Texte.")
    with connector(fake) as c:
        cursor = _catch_up(c)
    assert cursor["w"] == fake.clock.isoformat()


def test_suppressions_invisibles_laissees_au_controle_quotidien(fake):
    b = fake.add_document("B", "Texte B.")
    fake.see_deleted = False
    with connector(fake) as c:
        cursor = _catch_up(c)
        fake.delete(b)
        changes, _ = _drain(c, cursor)
    assert changes == []  # rien d'inventé : le contrôle complet retirera le document


def test_curseur_json(fake):
    import json

    fake.add_document("A", "Texte.")
    with connector(fake) as c:
        cursor = _catch_up(c)
    assert json.loads(json.dumps(cursor)) == cursor


def test_erreur_inattendue_typee(fake):
    with connector(fake) as c, pytest.raises(ConnectorError):
        c.fetch_content(DocumentRef("pas-un-identifiant"), __import__("pathlib").Path("/tmp"))


# ---------------------------------------------------------------------- connexion en un clic (OAuth)


@pytest.fixture
def oauth_fake(fake, monkeypatch):
    """Faux coffre avec extension OAuth ; le canal reste en clair pour le test (TLS exigé par la config)."""
    import urag_connector_mfiles as mf
    from mfiles_grpc import Config, MFilesClient

    monkeypatch.setattr(mf, "TRANSPORT", fake.idp.transport())
    monkeypatch.setattr(
        mf, "CLIENT_FACTORY", lambda cfg: MFilesClient(Config(**{**cfg.__dict__, "tls": False}), client_name="test")
    )
    return fake


def _oauth_source(fake: FakeMFiles) -> tuple[dict, dict]:
    """Ce que la connexion en un clic enregistre : réglages en clair, jeton de rafraîchissement chiffré."""
    import urag_connector_mfiles as mf
    from mfiles_grpc import Config, MFilesClient, sso

    with MFilesClient(Config(address=fake.address, vault=VAULT, tls=False), client_name="test") as client:
        settings = sso.find_oauth_config(client, VAULT)
    verifier, challenge = sso.pkce_pair()
    code = fake.idp.authorize(challenge, "https://ragoria.test/retour")
    tokens = mf.token_request(settings, None, {"grant_type": "authorization_code", "code": code,
                                               "redirect_uri": "https://ragoria.test/retour",
                                               "client_id": settings.client_id, "code_verifier": verifier})  # fmt: skip
    config = {"address": fake.address, "vault_guid": VAULT, "auth": "oauth", "oauth": mf.oauth_settings(settings)}
    return config, {"refresh_token": tokens["refresh_token"]}


def test_un_clic_jeton_tournant_enregistre_avant_usage(oauth_fake):
    fake = oauth_fake
    fake.add_document("Note", "Texte.", readers=(10, 20))
    config, stored = _oauth_source(fake)

    def refresher(update):  # comme le cœur : relire, appliquer, enregistrer, puis rendre
        new = update(dict(stored))
        stored.clear()
        stored.update(new)
        return new

    c = MFilesConnector(config, dict(stored))
    c.refresh_secrets = refresher
    with c:
        assert len(list(c.list_documents())) == 1
    assert fake.idp.refreshes == 1 and stored["refresh_token"] in fake.idp.refresh_tokens
    second = MFilesConnector(config, dict(stored))
    second.refresh_secrets = refresher
    with second:  # jeton encore valide : réutilisé, aucun renouvellement de plus
        assert second.test_connection().ok
    assert fake.idp.refreshes == 1


def test_un_clic_ancien_jeton_refuse(oauth_fake):
    config, stored = _oauth_source(oauth_fake)
    with MFilesConnector(config, dict(stored)) as c:  # renouvelle (rotation) sans pouvoir enregistrer
        c.list_principals()
    stale = MFilesConnector(config, dict(stored))  # ancien jeton : refusé par le fournisseur
    report = stale.test_connection()
    assert not report.ok and "refaites la connexion en un clic" in report.message


def test_un_clic_exige_tls(fake):
    import urag_connector_mfiles as mf

    with pytest.raises(UnsupportedError):
        MFilesConnector({"address": fake.address, "vault_guid": VAULT, "auth": "oauth", "tls": False,
                         "oauth": {"plugin_name": "p", "client_id": "c", "authorization_endpoint": "https://a",
                                   "token_endpoint": "https://t"}}, {})  # fmt: skip
    with pytest.raises(UnsupportedError):
        mf.oauth_config({"plugin_name": "p", "client_id": "c", "authorization_endpoint": "https://a",
                         "token_endpoint": "http://t"})  # fmt: skip


# ------------------------------------------------------------------ par la seule adresse (ADR-0113)


def test_adresse_collee(monkeypatch):
    import urag_connector_mfiles as mf
    from urag_connectors_base import AccessDeniedError, net

    def at(ip):
        monkeypatch.setattr(net, "RESOLVE", lambda *a, **k: [(2, 1, 6, "", (ip, 0))])

    at("8.8.8.8")
    cloud = f"https://entreprise.cloudvault.m-files.com/Default.aspx#{VAULT}/views/_all"
    assert mf.endpoints(cloud) == [("entreprise.cloudvault.m-files.com:443", True)]
    assert mf.vault_in(cloud) == VAULT == mf.vault_in("m-files://show/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d/0-12")
    assert mf.endpoints("mfiles.entreprise.bj") == [
        ("mfiles.entreprise.bj:7766", True),
        ("mfiles.entreprise.bj:443", True),
    ]
    at("10.0.0.7")  # réseau interne : le serveur d'origine parle en clair, essayé en dernier
    assert mf.endpoints("srv-ged") == [("srv-ged:7766", True), ("srv-ged:443", True), ("srv-ged:7766", False)]
    at("169.254.169.254")
    with pytest.raises(AccessDeniedError):
        mf.endpoints("metadonnees")
    for wrong in ("m-files://show/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d/0-12", "", "deux mots", "hote:99999"):
        with pytest.raises(UnsupportedError):
            mf.endpoints(wrong)


def test_reconnu_puis_coffres_du_compte(fake):
    """Sans fabrique de test : vrai canal gRPC, chiffré essayé d'abord, puis le clair du réseau interne."""
    import urag_connector_mfiles as mf

    found = mf.recognize(fake.address)
    assert found == {"address": fake.address, "tls": False, "version": "26.11.16500.0", "vault": "", "sso": False}
    assert fake.logins == 0
    other = "{11111111-2222-4333-8444-555555555555}"
    fake.vaults[other] = "Archives 2010"
    vaults = mf.list_vaults(fake.address, False, fake.username, fake.password)
    assert vaults == [{"guid": VAULT, "name": "Archives générales"}, {"guid": other, "name": "Archives 2010"}]
    assert fake.logins == 1 and not fake.sessions  # session du serveur refermée : licence rendue
    with pytest.raises(AuthenticationError, match="identifiants"):
        mf.list_vaults(fake.address, False, fake.username, "faux")
    assert fake.logins == 2  # une seule tentative par essai
    assert mf.list_vaults(fake.address, False, f"{fake.domain}\\{fake.username}", fake.password) == vaults
    with connector(fake) as c:
        assert c.account_id() == "20"


def test_autre_serveur_non_reconnu():
    import urag_connector_mfiles as mf

    assert mf.recognize("127.0.0.1:1") is None
