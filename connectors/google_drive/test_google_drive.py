# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Google Drive : contrat commun et comportements propres à Drive, contre un faux Google."""

from __future__ import annotations

import pytest
import urag_connector_google_drive as gd
from fake_google import FakeGoogle
from urag_connector_google_drive import GoogleDriveConnector
from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    DocumentRef,
    ExternalPrincipalRef,
    NotFoundError,
    TransientError,
    UnsupportedError,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(gd, "TRANSPORT", fake.transport())
    return fake


def workspace(fake: FakeGoogle, **config) -> GoogleDriveConnector:
    cfg = {"mode": "workspace", "delegated_user": fake.admin, "shared_drive_ids": ["d1"], **config}
    return GoogleDriveConnector(cfg, {"service_account": fake.service_account})


class DriveHarness(Harness):
    def __init__(self, fake: FakeGoogle) -> None:
        self.fake = fake
        self.names = {n: fake.add_file(f"{n}.txt", f"Document {n.upper()}, version 1.") for n in "abc"}

    def connector(self):
        return workspace(self.fake)

    def external_id(self, name: str) -> str:
        return self.names.get(name, f"absent-{name}")

    def modify(self, name: str, text: str) -> None:
        self.fake.set_content(self.names[name], text)

    def delete(self, name: str) -> None:
        self.fake.remove(self.names[name])

    def add(self, name: str, text: str) -> None:
        self.names[name] = self.fake.add_file(f"{name}.txt", text)

    def make_access_incomplete(self, name: str) -> bool:
        self.fake.permissions[self.names[name]] = []  # aucun droit lisible
        return True


class TestConformiteGoogleDrive(ConformanceSuite):
    @pytest.fixture
    def harness(self, google):
        return DriveHarness(google)


def test_assertion_du_compte_de_service_et_delegation(google):
    google.add_file("a.txt", "texte")
    with workspace(google) as c:
        assert c.test_connection().ok
    assert set(google.issued.values()) == {google.admin}  # jeton émis pour l'administrateur délégué
    bad = dict(google.service_account, private_key=FakeGoogle().service_account["private_key"])
    with GoogleDriveConnector({"mode": "workspace", "delegated_user": google.admin}, {"service_account": bad}) as c:
        report = c.test_connection()
    assert not report.ok and "refusée" in report.message
    with pytest.raises(UnsupportedError):  # délégation obligatoire : l'annuaire est nécessaire aux droits
        GoogleDriveConnector({"mode": "workspace"}, {"service_account": google.service_account})


def test_droits_drive_traduits(google):
    fid = google.add_file(
        "bail.pdf",
        "%PDF-1.4",
        perms=[
            {"id": "1", "type": "user", "role": "reader", "emailAddress": "Alice@Cabinet.example"},
            {"id": "2", "type": "group", "role": "reader", "emailAddress": "juridique@cabinet.example"},
            {"id": "3", "type": "domain", "role": "reader", "domain": "cabinet.example"},
            {"id": "4", "type": "anyone", "role": "reader"},
            {"id": "5", "type": "user", "role": "reader", "emailAddress": "externe@gmail.com"},
            {"id": "6", "type": "user", "role": "reader", "emailAddress": "ancien@cabinet.example", "deleted": True},
        ],
    )
    with workspace(google) as c:
        snap = c.list_principals()
        (access,) = c.get_access([DocumentRef(fid)])
    assert access.complete
    principals = {e.principal for e in access.entries}
    assert principals == {
        ExternalPrincipalRef("user", "alice@cabinet.example"),
        ExternalPrincipalRef("group", "juridique@cabinet.example"),
        ExternalPrincipalRef("group", "domain:cabinet.example"),
    }
    assert all(e.allow for e in access.entries)  # Drive n'a pas de refus
    assert set(access.raw["ignorees"]) == {"lien public", "externe@gmail.com"}
    group = ExternalPrincipalRef("group", "juridique@cabinet.example")
    bob = ExternalPrincipalRef("user", "bob@cabinet.example")
    assert (group, bob) in snap.memberships
    domain = ExternalPrincipalRef("group", "domain:cabinet.example")
    assert {m for g, m in snap.memberships if g == domain} == {
        ExternalPrincipalRef("user", u["primaryEmail"]) for u in google.users
    }
    assert snap.info[bob].email == "bob@cabinet.example"  # sert à proposer la correspondance de compte
    # Option : un lien public ouvre le document aux membres de l'espace.
    with workspace(google, public_links="space") as c:
        (access,) = c.get_access([DocumentRef(fid)])
    assert any(e.principal == "space" for e in access.entries)


def test_droits_illisibles_document_invisible(google):
    fid = google.add_file("secret.txt", "x")
    google.fail_next = [(403, "insufficientFilePermissions")]
    with workspace(google) as c:
        c.list_principals()
        (access,) = c.get_access([DocumentRef(fid)])
    assert not access.complete and "droits illisibles" in access.reason


def test_documents_google_exportes(google):
    fid = google.add_file("Note de synthèse", "contenu", mime="application/vnd.google-apps.document")
    google.add_file("Formulaire", "x", mime="application/vnd.google-apps.form")
    google.add_file("photo.heic", "x", mime="image/heic")
    with workspace(google) as c:
        docs = {d.ref.external_id: d for d in c.list_documents()}
        assert set(docs) == {fid}  # formulaire et format non pris en charge ignorés
        doc = docs[fid]
        assert doc.filename == "Note de synthèse.docx" and doc.location == "Juridique"
        fetched = c.fetch_content(doc.ref, google_tmp(c))
    assert fetched.path.suffix == ".docx" and fetched.path.read_bytes().startswith(b"PK-export:")
    export = next(r for r in google.requests if r.url.path.endswith("/export"))
    assert export.url.params["mimeType"].endswith("wordprocessingml.document")


def google_tmp(_c):
    import tempfile
    from pathlib import Path

    return Path(tempfile.mkdtemp())


def test_changements_par_lots_et_suppressions(google):
    keep = google.add_file("garde.txt", "1")
    with workspace(google) as c:
        cursor = c.current_cursor()
    gone = google.add_file("parti.txt", "2")
    google.set_content(keep, "1 bis")
    google.trash(gone)
    for i in range(3):
        google.add_file(f"n{i}.txt", f"nouveau {i}")
    seen = []
    with workspace(google) as c:
        batch = c.list_changes(cursor)
        seen += [(ch.kind, ch.ref.external_id) for ch in batch.changes]
    assert batch.complete and ("delete", gone) in seen and ("upsert", keep) in seen
    with workspace(google) as c:  # plus rien depuis le nouveau jeton
        assert c.list_changes(batch.cursor).changes == ()


def test_liste_incomplete_jamais_appliquee(google):
    google.add_file("a.txt", "a")
    google.incomplete_search = True
    with workspace(google) as c, pytest.raises(TransientError):
        list(c.list_documents())  # sinon une synchronisation complète retirerait des documents présents


@pytest.mark.parametrize(
    ("status", "reason", "error"),
    [
        (429, "rateLimitExceeded", TransientError),
        (403, "userRateLimitExceeded", TransientError),
        (503, "backendError", TransientError),
        (403, "insufficientFilePermissions", AccessDeniedError),
        (401, "authError", AuthenticationError),
    ],
)
def test_erreurs_google(google, monkeypatch, status, reason, error):
    monkeypatch.setattr(gd, "SLEEP", lambda _s: None)
    fid = google.add_file("a.txt", "a")
    google.fail_next = [(status, reason)] * 5  # qui dure : les nouveaux essais n'y changent rien
    with workspace(google) as c, pytest.raises(error):
        c.fetch_content(DocumentRef(fid), google_tmp(c))


def test_taille_maximale(google):
    fid = google.add_file("gros.txt", "x" * 2000)
    with workspace(google, max_bytes=1000) as c, pytest.raises(UnsupportedError):
        c.fetch_content(DocumentRef(fid), google_tmp(c))


def test_drive_personnel(google):
    mine = google.add_file("perso.pdf", "%PDF", drive=None)
    secrets = {"client_id": "cid", "client_secret": "cs", "refresh_token": "rt-ok", "account_email": "Perso@gmail.com"}
    with GoogleDriveConnector({"mode": "personal"}, secrets) as c:
        snap = c.list_principals()
        docs = list(c.list_documents())
        (access,) = c.get_access([docs[0].ref])
    me = ExternalPrincipalRef("user", "perso@gmail.com")
    assert snap.principals == (me,) and [d.ref.external_id for d in docs] == [mine]
    assert [e.principal for e in access.entries] == [me] and access.complete  # visible de lui seul
    assert docs[0].location == "Mon Drive"
    listing = next(r for r in google.requests if r.url.path == "/drive/v3/files")
    assert listing.url.params["corpora"] == "user"
    revoked = GoogleDriveConnector({"mode": "personal"}, dict(secrets, refresh_token="révoqué"))
    with revoked as c, pytest.raises(AuthenticationError):
        list(c.list_documents())


def test_document_disparu(google):
    with workspace(google) as c, pytest.raises(NotFoundError):
        c.fetch_content(DocumentRef("inconnu"), google_tmp(c))


def test_drives_partages_explorables(google):
    with workspace(google) as c:
        items = c.browse()
    assert [(i.id, i.name) for i in items] == [("d1", "Juridique")]


# ---------------------------------------------------------------------- robustesse (ADR-0120)


def test_jeton_revoque_avant_l_heure_renouvele_une_fois(google, monkeypatch):
    google.add_file("note.txt", "Bonjour")
    with workspace(google) as c:
        list(c.list_documents())
        google.issued.clear()  # Google a retiré le jeton : il en faut un neuf, sans déranger personne
        assert len(list(c.list_documents())) == 1
        google.issued.clear()
        monkeypatch.setattr(c, "_renewed", lambda _t: "toujours-refuse")
        with pytest.raises(AuthenticationError):
            list(c.list_documents())


def test_limite_de_debit_attendue(google, monkeypatch):
    waits = []
    monkeypatch.setattr(gd, "SLEEP", waits.append)
    google.add_file("note.txt", "Bonjour")
    with workspace(google) as c:
        c._load_drive_names()
        google.fail_next = [(403, "userRateLimitExceeded"), (429, "rateLimitExceeded")]
        assert len(list(c.list_documents())) == 1
    assert waits == [2, 8]


def test_vue_publiee_n_ouvre_pas_le_fichier(google):
    """Une permission « view » donne accès à la page publiée ou aux métadonnées, pas au document."""
    fid = google.add_file("budget.txt", "Budget", perms=[
        {"id": "p1", "type": "user", "role": "writer", "emailAddress": f"alice@{google.domain}"},
        {"id": "p2", "type": "group", "role": "reader", "emailAddress": f"juridique@{google.domain}",
         "view": "published"}])  # fmt: skip
    with workspace(google) as c:
        (access,) = c.get_access([DocumentRef(fid)])
    assert [e.principal.external_id for e in access.entries] == [f"alice@{google.domain}"]
