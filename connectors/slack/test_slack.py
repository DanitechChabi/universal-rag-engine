# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Slack : contrat commun et comportements propres, contre un faux Slack."""

from __future__ import annotations

import pytest
import urag_connector_slack as slack
from fake_slack import FakeSlack
from urag_connector_slack import SlackConnector
from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    DocumentRef,
    ExternalPrincipalRef,
    TransientError,
    UnsupportedError,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness


@pytest.fixture
def fake(monkeypatch):
    f = FakeSlack()
    monkeypatch.setattr(slack, "TRANSPORT", f.transport())
    monkeypatch.setattr(slack.time, "sleep", lambda _s: None)
    return f


def connector(f: FakeSlack, *channels: str, **config) -> SlackConnector:
    return SlackConnector({"channels": list(channels), **config}, {"token": f.token})


class SlackHarness(Harness):
    def __init__(self, f: FakeSlack) -> None:
        self.f = f
        self.alice = f.user("Alice Martin", "alice@cabinet.test")
        self.bob = f.user("Bob Durand", "bob@cabinet.test")
        self.general = f.channel("general", [self.alice, self.bob])
        self.secret = f.channel("direction", [self.alice], private=True)
        self.threads: dict[str, tuple[str, str]] = {}
        for n in "ab":
            self.add(n, f"Document {n.upper()}, version 1.")
        self.add("c", "Document C, version 1.", self.secret)

    def connector(self):
        return SlackConnector({}, {"token": self.f.token})

    def external_id(self, name: str) -> str:
        cid, ts = self.threads.get(name, (self.general, "1.000001"))
        return f"{cid}:{ts}"

    def modify(self, name: str, text: str) -> None:
        self.f.edit(*self.threads[name], text)

    def delete(self, name: str) -> None:
        self.f.delete(*self.threads[name])

    def add(self, name: str, text: str, channel: str | None = None) -> None:
        cid = channel or self.general
        ts = self.f.post(cid, self.alice, text)
        self.f.reply(cid, ts, self.bob, "Bien reçu.")
        self.threads[name] = (cid, ts)

    def make_access_incomplete(self, name: str) -> bool:
        self.f.members_denied.add(self.threads[name][0])
        return True


class TestConformiteSlack(ConformanceSuite):
    @pytest.fixture
    def harness(self, fake):
        return SlackHarness(fake)


# ---------------------------------------------------------------------- configuration


def test_configuration_et_jeton(fake):
    with pytest.raises(UnsupportedError):
        SlackConnector({"channels": ["Pas Un Canal!"]}, {"token": fake.token})
    fake.channel("general", [])
    with SlackConnector({}, {"token": "xoxb-faux"}) as c:
        report = c.test_connection()
        assert not report.ok and "refusé" in report.message
    with SlackConnector({}, {}) as c, pytest.raises(AuthenticationError):
        c.scan()
    with connector(fake) as c:
        report = c.test_connection()
        assert report.ok and "#general" in report.message and "une page d'historique par minute" in report.message


def test_application_non_invitee_expliquee(fake):
    fake.channel("compta", [], member=False)
    with connector(fake) as c:
        report = c.test_connection()
        assert not report.ok and "/invite @Ragoria" in report.message  # aucun canal lisible
    with connector(fake, "#compta") as c, pytest.raises(AccessDeniedError, match="pas invitée dans #compta"):
        list(c.list_documents())
    with connector(fake, "#inconnu") as c, pytest.raises(AccessDeniedError, match="introuvable"):
        list(c.list_documents())


# ---------------------------------------------------------------------- unité documentaire


def test_fils_et_journees(fake, tmp_path):
    alice = fake.user("Alice Martin", "alice@cabinet.test")
    bob = fake.user("Bob Durand", "bob@cabinet.test")
    gen = fake.channel("general", [alice, bob])
    other = fake.channel("random", [alice])
    fake.post(gen, alice, "Bonjour à tous", day=0)
    fake.post(gen, bob, "", day=0, subtype="channel_join")  # message de service : ignoré
    fake.post(gen, bob, f"Merci <@{alice}>, voir <https://intranet.test/conges|la procédure>", day=0)
    parent = fake.post(gen, alice, "Faut-il passer au télétravail le vendredi ?", day=1)
    fake.reply(gen, parent, bob, "Oui, décision validée en comité.")
    fake.reply(gen, parent, alice, "Parfait, je mets la charte à jour.")
    fake.post(gen, bob, "Autre sujet", day=1)
    fake.post(other, alice, "Hors périmètre")
    with connector(fake, "general") as c:
        docs = {d.title: d for d in c.list_documents()}
        assert set(docs) == {
            "#general — 1 déc. 2026",
            "#general — 2 déc. 2026",
            "#general — fil de Alice Martin : Faut-il passer au télétravail le vendredi ?",
        }
        day = c.fetch_content(docs["#general — 1 déc. 2026"].ref, tmp_path / "j").path.read_text()
        assert "**Alice Martin** (09:00) : Bonjour à tous" in day
        assert "Merci @Alice Martin, voir la procédure" in day and "<@" not in day
        assert "channel_join" not in day and day.count("**") == 4
        thread = docs["#general — fil de Alice Martin : Faut-il passer au télétravail le vendredi ?"]
        text = c.fetch_content(thread.ref, tmp_path / "f").path.read_text()
        assert "— 2 réponses —" in text and "décision validée en comité" in text
        assert "Autre sujet" not in text  # le fil n'est pas mélangé à la journée
        assert thread.location == "Slack › #general" and thread.ref.external_id == f"{gen}:{parent}"
        assert c.external_link(thread.ref) == f"https://demo.slack.com/archives/{gen}/p{parent.replace('.', '')}"
        assert c.scan_report() == {"canaux": 1, "fils": 1, "journees": 2, "tronque": False}


def test_modification_signalee_et_historique_borne(fake, tmp_path):
    alice = fake.user("Alice", "alice@cabinet.test")
    gen = fake.channel("general", [alice])
    ts = fake.post(gen, alice, "Version 1")
    fake.edit(gen, ts, "Version 2")
    with connector(fake) as c:
        (doc,) = c.list_documents()
        assert "(modifié) : Version 2" in c.fetch_content(doc.ref, tmp_path).path.read_text()
    fake.base -= 400 * 86400
    fake.post(gen, alice, "Message très ancien")
    with connector(fake, days=365) as c:
        assert len(list(c.list_documents())) == 1  # au-delà de l'historique demandé : non lu


def test_debit_limite_attendu_puis_abandonne(fake, monkeypatch):
    alice = fake.user("Alice", "alice@cabinet.test")
    gen = fake.channel("general", [alice])
    fake.post(gen, alice, "Bonjour")
    fake.throttle_once = True
    with connector(fake) as c:
        assert len(list(c.list_documents())) == 1  # 429 + Retry-After : attente, puis reprise
    monkeypatch.setattr(slack, "MAX_RETRY_AFTER", -1)
    fake.throttle_once = True
    with connector(fake) as c, pytest.raises(TransientError):
        list(c.list_documents())


def test_jeton_jamais_ailleurs(fake):
    fake.channel("general", [])
    with connector(fake) as c:
        list(c.list_documents())
    assert fake.calls and all("." in call for call in fake.calls)  # le faux refuse tout hôte autre que slack.com


# ---------------------------------------------------------------------- droits


def test_droits_suivent_les_membres_du_canal(fake):
    alice = fake.user("Alice Martin", "Alice@Cabinet.test")
    bob = fake.user("Bob", None)  # adresse illisible
    robot = fake.user("Robot", "robot@cabinet.test", bot=True)
    old = fake.user("Ancien", "ancien@cabinet.test", deleted=True)
    gen = fake.channel("direction", [alice, bob, robot, old], private=True)
    fake.post(gen, alice, "Budget 2027 confidentiel")
    with connector(fake) as c:
        refs = [d.ref for d in c.list_documents()]
        snap = c.list_principals()
        (access,) = c.get_access(refs)
    group = ExternalPrincipalRef("group", f"channel:{gen}")
    alice_ref = ExternalPrincipalRef("user", "alice@cabinet.test")
    assert access.complete and [e.principal for e in access.entries] == [group]  # jamais « tout l'espace »
    assert snap.memberships == ((group, alice_ref),)  # robot, compte supprimé, sans adresse : rien
    assert snap.info[alice_ref].email == "alice@cabinet.test"
    fake.members_denied.add(gen)
    with connector(fake) as c:
        (access,) = c.get_access(refs)
    assert not access.complete and access.entries == () and "illisibles" in access.reason


# ---------------------------------------------------------------------- mémoire de parcours (ADR-0120)


def test_un_document_ne_fait_pas_relire_tout_l_espace(fake, tmp_path):
    alice = fake.user("Alice Martin", "alice@cabinet.test")
    general = fake.channel("general", [alice])
    for n in range(12):
        ts = fake.post(general, alice, f"Question {n}")
        fake.reply(general, ts, alice, f"Réponse {n}")
    with connector(fake) as c:
        docs = list(c.list_documents())
    fake.calls.clear()
    for i, d in enumerate(docs):  # l'indexation rouvre le connecteur pour chaque document
        with connector(fake) as c:
            text = c.fetch_content(d.ref, tmp_path / str(i)).path.read_text(encoding="utf-8")
        assert text.startswith(f"# {d.title}")
    assert fake.calls == []
    # Autre jeton, ou contenu modifié depuis : rien de la mémoire n'est rendu.
    with pytest.raises(AuthenticationError), SlackConnector({"channels": []}, {"token": "xoxb-autre"}) as c:
        c.fetch_content(docs[0].ref, tmp_path / "autre")
    with connector(fake) as c:
        c.fetch_content(DocumentRef(docs[0].ref.external_id, "version-inconnue"), tmp_path / "neuf")
    assert "conversations.history" in fake.calls


def test_message_vide_ne_bloque_pas_le_canal(fake):
    alice = fake.user("Alice Martin", "alice@cabinet.test")
    general = fake.channel("general", [alice])
    ts = fake.post(general, alice, "   ")
    fake.reply(general, ts, alice, "Réponse à un message sans texte")
    with connector(fake) as c:
        (doc,) = c.list_documents()
    assert "fil de Alice Martin" in doc.title


def test_lien_d_une_journee_sans_relire_l_espace(fake):
    alice = fake.user("Alice Martin", "alice@cabinet.test")
    general = fake.channel("general", [alice])
    fake.post(general, alice, "Bonjour")
    with connector(fake) as c:
        (doc,) = c.list_documents()
    fake.calls.clear()
    with connector(fake) as c:
        assert "/archives/" in c.external_link(doc.ref)
    assert fake.calls == ["conversations.history", "chat.getPermalink"]
