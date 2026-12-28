# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Notion : contrat commun et comportements propres, contre un faux Notion."""

from __future__ import annotations

import pytest
import urag_connector_notion as notion
from fake_notion import FakeNotion
from urag_connector_notion import NotionConnector, page_id
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AuthenticationError,
    DocumentRef,
    UnsupportedError,
)
from urag_connectors_base.conformance import ConformanceSuite, Harness


@pytest.fixture
def fake(monkeypatch):
    f = FakeNotion()
    monkeypatch.setattr(notion, "TRANSPORT", f.transport())
    monkeypatch.setattr(notion.time, "sleep", lambda _s: None)
    return f


def connector(f: FakeNotion, *roots: str, **config) -> NotionConnector:
    return NotionConnector({"root_pages": list(roots), **config}, {"token": f.token})


class NotionHarness(Harness):
    def __init__(self, f: FakeNotion) -> None:
        self.f = f
        self.root = f.add_root("Wiki")
        self.pages: dict[str, str] = {}
        self.texts: dict[str, str] = {}
        for n in "abc":
            self.add(n, f"Document {n.upper()}, version 1.")

    def connector(self):
        return connector(self.f, self.root)

    def external_id(self, name: str) -> str:
        return self.pages.get(name, f"00000000-0000-4000-8000-00000000000{len(name)}")

    def modify(self, name: str, text: str) -> None:
        self.f.edit(self.texts[name], text)

    def delete(self, name: str) -> None:
        self.f.remove(self.pages[name])

    def add(self, name: str, text: str) -> None:
        self.pages[name] = self.f.sub_page(self.root, f"Page {name}")
        self.texts[name] = self.f.text(self.pages[name], text)


class TestConformiteNotion(ConformanceSuite):
    @pytest.fixture
    def harness(self, fake):
        return NotionHarness(fake)


# ---------------------------------------------------------------------- configuration


def test_configuration_fermee_par_defaut(fake):
    with pytest.raises(UnsupportedError):  # aucune page désignée : rien n'est lu « par défaut »
        NotionConnector({}, {"token": fake.token})
    with pytest.raises(UnsupportedError):
        page_id("pas une page")
    raw = "d093f1d2-0046-4ce7-8b36-e58a3f0d8043"
    assert page_id("https://app.notion.com/p/Avocado-d093f1d200464ce78b36e58a3f0d8043") == raw
    assert page_id(raw.replace("-", "").upper()) == raw


def test_jeton_refuse_absent_et_jamais_ailleurs(fake):
    root = fake.add_root("Wiki")
    with NotionConnector({"root_pages": [root]}, {"token": "faux"}) as c:
        report = c.test_connection()
        assert not report.ok and "refusé" in report.message
    with NotionConnector({"root_pages": [root]}, {}) as c, pytest.raises(AuthenticationError):
        c.scan()
    with connector(fake, root) as c:
        assert c.test_connection().ok
    assert all(call.split()[1].startswith("/v1/") for call in fake.calls)  # rien hors de api.notion.com


def test_page_non_partagee_signalee(fake):
    secret = fake.add_root("Direction", shared=False)
    with connector(fake, secret) as c:
        report = c.test_connection()
        assert not report.ok and "non partagée avec l'intégration" in report.message
        with pytest.raises(AccessDeniedError):
            list(c.list_documents())


# ---------------------------------------------------------------------- parcours


def test_arbre_rendu_en_markdown(fake, tmp_path):
    root = fake.add_root("Wiki RH")
    fake.text(root, "Congés", "heading_1")
    fake.text(root, "Chaque salarié dispose de 25 jours ouvrés.")
    fake.text(root, "Demande sous 15 jours", "bulleted_list_item")
    t = fake.toggle(root, "Cas particuliers")
    fake.text(t, "Le congé parental est traité à part.")
    fake.unsupported(root)
    fake.database(root, "Annuaire")
    sub = fake.sub_page(root, "Télétravail")
    fake.text(sub, "Deux jours par semaine au plus.")
    deep = fake.sub_page(sub, "Matériel")
    fake.text(deep, "Un écran est prêté.")
    fake.hidden_from_search.add(root)
    with connector(fake, root) as c:
        docs = {d.title: d for d in c.list_documents()}
        assert set(docs) == {"Wiki RH", "Télétravail", "Matériel"}
        assert docs["Matériel"].location == "Wiki RH › Télétravail"
        assert docs["Wiki RH"].extension == "md" and docs["Wiki RH"].mime_type == "text/markdown"
        text = c.fetch_content(docs["Wiki RH"].ref, tmp_path).path.read_text()
        assert text.startswith("# Wiki RH\n")
        assert "# Congés" in text and "- Demande sous 15 jours" in text
        assert "Le congé parental est traité à part." in text  # enfants d'un bloc dépliant
        assert "Sous-page : Télétravail" in text and "Deux jours" not in text  # la sous-page est un document
        assert c.scan_report() == {"pages": 3, "copies_synchronisees": 0, "bases_non_lues": 1, "tronque": False}
        # Adresse de la page racine (lue sur la page) ; sous-page absente de la recherche : pas d'adresse supposée.
        assert c.external_link(docs["Wiki RH"].ref).startswith("https://app.notion.com/p/")
        assert c.external_link(docs["Matériel"].ref).startswith(
            "https://app.notion.com/"
        )  # demandée à la page elle-même


def test_limites_de_securite(fake):
    root = fake.add_root("Wiki")
    parent = root
    for i in range(5):
        parent = fake.sub_page(parent, f"Niveau {i}")
    with connector(fake, root, max_pages=3) as c:
        assert len(list(c.list_documents())) == 3
        assert c.scan_report()["tronque"] is True


def test_limitation_de_debit_respectee(fake):
    root = fake.add_root("Wiki")
    fake.text(root, "Texte.")
    fake.throttle_once = True
    with connector(fake, root) as c:
        assert [d.title for d in c.list_documents()] == ["Wiki"]


def test_version_suit_le_contenu(fake):
    root = fake.add_root("Wiki")
    block = fake.text(root, "Première rédaction.")
    with connector(fake, root) as c:
        v1 = next(c.list_documents()).ref.version
    with connector(fake, root) as c:
        assert next(c.list_documents()).ref.version == v1  # rien n'a changé : même version
    fake.edit(block, "Seconde rédaction.")
    with connector(fake, root) as c:
        assert next(c.list_documents()).ref.version != v1


# ---------------------------------------------------------------------- blocs synchronisés (ADR-0068)


def test_bloc_synchronise_indexe_une_seule_fois(fake, tmp_path):
    root = fake.add_root("Wiki")
    charte = fake.sub_page(root, "Charte")
    original = fake.synced_original(charte)
    fake.text(original, "Le code d'accès au local serveur est confidentiel.")
    copies = [fake.sub_page(root, f"Équipe {n}") for n in ("A", "B", "C")]
    for page in copies:
        fake.text(page, "Présentation de l'équipe.")
        fake.synced_copy(page, original)
    with connector(fake, root) as c:
        docs = {d.title: d for d in c.list_documents()}
        texts = {t: c.fetch_content(d.ref, tmp_path / t).path.read_text() for t, d in docs.items()}
        assert c.scan_report()["copies_synchronisees"] == 3
    holders = [t for t, x in texts.items() if "local serveur" in x]
    assert holders == ["Charte"]  # une seule fois, dans la page de l'original
    for n in ("A", "B", "C"):
        assert "indexé une seule fois, dans « Charte »" in texts[f"Équipe {n}"]
    assert all("\x00" not in x for x in texts.values())


def test_original_hors_d_atteinte_lu_par_la_premiere_copie(fake, tmp_path):
    ailleurs = fake.add_root("Espace privé", shared=False)  # l'original n'est pas partagé
    original = fake.synced_original(ailleurs)
    fake.text(original, "Horaires d'ouverture : 8 h à 18 h.")
    root = fake.add_root("Wiki")
    first, second = fake.sub_page(root, "Accueil"), fake.sub_page(root, "Contact")
    for page in (first, second):
        fake.synced_copy(page, original)
    fake.shared.update({first, second})  # copies partagées (le faux suit le partage des copies)
    with connector(fake, root) as c:
        docs = {d.title: d for d in c.list_documents()}
        accueil = c.fetch_content(docs["Accueil"].ref, tmp_path / "a").path.read_text()
        contact = c.fetch_content(docs["Contact"].ref, tmp_path / "c").path.read_text()
    assert "8 h à 18 h" in accueil and "8 h à 18 h" not in contact
    assert "dans « Accueil »" in contact


# ---------------------------------------------------------------------- droits


def test_droits_de_l_espace_seulement(fake):
    root = fake.add_root("Wiki")
    with connector(fake, root) as c:
        (access,) = c.get_access([DocumentRef(root)])
    assert access.complete and access.entries == (AccessEntry("space"),)
    assert NotionConnector.capabilities.incremental is False


# ---------------------------------------------------------------------- mémoire de parcours (ADR-0120)


def test_un_document_ne_fait_pas_relire_tout_l_espace(fake, tmp_path):
    root = fake.add_root("Wiki")
    for n in range(8):
        fake.text(fake.sub_page(root, f"Page {n}"), f"Texte {n}")
    with connector(fake, root) as c:
        docs = list(c.list_documents())
    before = len(fake.calls)
    for i, d in enumerate(docs):  # l'indexation rouvre le connecteur pour chaque document
        with connector(fake, root) as c:
            assert d.title in c.fetch_content(d.ref, tmp_path / str(i)).path.read_text(encoding="utf-8")
    assert len(fake.calls) == before
    with connector(fake, root) as c:  # ouvrir une sous-page : une seule demande
        assert c.external_link(docs[-1].ref)
    assert len(fake.calls) == before + 1
