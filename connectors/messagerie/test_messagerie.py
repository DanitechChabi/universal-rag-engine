# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Outlook et Gmail reliés en un clic (ADR-0096), contre des services simulés d'après leur documentation."""

from __future__ import annotations

import httpx
import pytest
import urag_connector_messagerie.commun as commun
import urag_connector_messagerie.gmail as gmail
import urag_connector_messagerie.outlook as outlook
from fake_messagerie import MARC, MOI, FakeGmail, FakeOutlook, FakeRelay, Msg, mailbox
from urag_connectors_base import AuthenticationError, DocumentRef, Known, NotFoundError, TransientError, relais

CONFIG = {"address": MOI[1], "mode": "personal"}


@pytest.fixture(params=["outlook", "gmail"])
def box(request, monkeypatch):
    relay = FakeRelay()
    fake = (FakeOutlook if request.param == "outlook" else FakeGmail)(mailbox(), relay)
    fake.kind = request.param
    fake.waits = []
    monkeypatch.setattr(relais, "TRANSPORT", httpx.MockTransport(relay))
    monkeypatch.setattr(commun, "TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(commun, "SLEEP", fake.waits.append)
    relais.configure("https://relais.exemple.fr")
    yield fake
    relais.configure(relais.DEFAULT)


def make(box, **config):
    cls = outlook.OutlookConnector if box.kind == "outlook" else gmail.GmailConnector
    return cls({**CONFIG, **config}, {"relais": box.kind, "refresh_token": "r-0"})


def remember(connector, documents, previous=None, failed=()):
    """Ce que le cœur donnera au passage suivant."""
    known = {}
    for d in documents:
        x = d.ref.external_id
        known[x] = previous[x] if d.same else Known(d.ref.version, d.source_metadata, x not in failed)
    connector.known, connector.memory = known, dict(connector.memory)
    return known


def titles(documents):
    return sorted(d.title for d in documents if not d.same)


def test_conversations_et_pieces_jointes(box, tmp_path):
    with make(box) as c:
        assert c.test_connection().ok
        documents = list(c.list_documents())
        assert titles(documents) == [
            "Devis toiture",
            "Réunion de chantier",
            f"devis-toiture — de Marc Petit, {_day(5)}",
        ]
        by = {d.title: d for d in documents}
        fetched = c.fetch_content(by["Devis toiture"].ref, tmp_path / "a")
        text = fetched.path.read_text(encoding="utf-8")
        assert text.startswith("# Devis toiture\n\nDernier message : envoyé par Vous le")
        assert "voici le devis : 4 850 euros" in text and "accord pour 4 850 euros" in text
        assert "Pièces jointes : devis-toiture.pdf" in text and "logo.png" not in text
        reunion = c.fetch_content(by["Réunion de chantier"].ref, tmp_path / "b").path.read_text(encoding="utf-8")
        assert "reçu de Marc Petit" in reunion and "vous n'avez pas encore répondu" in reunion
        piece = c.fetch_content(next(d.ref for d in documents if d.extension == "pdf"), tmp_path / "c")
        assert piece.path.read_bytes() == b"%PDF-1.4 devis 4850" and piece.path.suffix == ".pdf"
        access = c.get_access([d.ref for d in documents])
        assert all(a.complete and [e.principal.external_id for e in a.entries] == [MOI[1]] for a in access)


def _day(ago):
    from urag_connector_imap.mails import date_label

    return date_label(Msg("x", "x", "", MOI, [], "", ago).date)


def test_deuxieme_passage_sans_changement_ne_redemande_aucun_detail(box):
    with make(box) as c:
        first = list(c.list_documents())
        remember(c, first)
        box.calls.clear()
        second = list(c.list_documents())
    assert {d.ref.external_id for d in second} == {d.ref.external_id for d in first}
    assert all(d.same for d in second)
    assert box.paths(r"/attachments|/threads/") == 0


def test_seul_ce_qui_change_est_relu(box):
    with make(box) as c:
        known = remember(c, list(c.list_documents()))
        box.messages.append(
            Msg("m8", "t2", "RE: Réunion de chantier", MOI, [MARC], "Entendu.", 0.1, folder="sent", reply_to="m3")
        )
        if box.kind == "gmail":
            box.marks["t2"] = 2
            box.marks["t1"] = 5  # simple changement de libellé : relu, mais le document ne change pas
        box.calls.clear()
        changed = {d.ref.external_id: d for d in c.list_documents() if not d.same}
        reunion = next(d for d in changed.values() if d.title == "Réunion de chantier")
        assert reunion.ref.version != known[reunion.ref.external_id].version
        assert all(d.ref.version == known[x].version for x, d in changed.items() if d is not reunion)
        # Conversation supprimée : absente de la liste, donc retirée de l'index.
        box.messages = [m for m in box.messages if m.thread != "t2"]
        assert reunion.ref.external_id not in {d.ref.external_id for d in c.list_documents()}


def test_piece_en_echec_redonnee_en_entier(box):
    with make(box) as c:
        first = list(c.list_documents())
        piece = next(d.ref.external_id for d in first if d.extension == "pdf")
        remember(c, first, failed={piece})
        again = {d.ref.external_id: d for d in c.list_documents()}
    assert not again[piece].same and again[piece].filename == "devis-toiture.pdf"
    assert again[next(x for x in again if again[x].same)].same


def test_premiere_lecture_par_passages_les_plus_recents_d_abord(box, monkeypatch):
    box.messages = [
        Msg(f"n{i}", f"f{i}", f"Dossier {i}", MARC, [MOI], "texte", i + 1, [(f"piece{i}.pdf", b"%PDF", False)])
        for i in range(7)
    ]
    monkeypatch.setattr(outlook, "DETAILS_PER_PASS", 3)
    monkeypatch.setattr(gmail, "UNITS_PER_PASS", 3 * 120)
    with make(box) as c:
        first = list(c.list_documents())
        assert [d.title for d in first if d.extension == "md"] == ["Dossier 0", "Dossier 1", "Dossier 2"]
        assert c.remaining == 4
        known = remember(c, first)
        second = list(c.list_documents())
        assert c.remaining == 1 and sum(d.same for d in second) == 6
        remember(c, second, known)
        third = list(c.list_documents())
        assert c.remaining == 0 and len(third) == 14


def test_document_en_echec_jamais_pris_pour_disparu_quand_le_budget_est_epuise(box, monkeypatch):
    with make(box) as c:
        first = list(c.list_documents())
        remember(c, first, failed={d.ref.external_id for d in first})
        monkeypatch.setattr(outlook, "DETAILS_PER_PASS", 0)
        monkeypatch.setattr(gmail, "UNITS_PER_PASS", 0)
        assert {d.ref.external_id for d in c.list_documents()} == {d.ref.external_id for d in first}


def test_lettres_d_information(box):
    with make(box, newsletters=True) as c:
        assert "Nos promotions" in titles(c.list_documents())
    with make(box) as c:
        list(c.list_documents())
        if box.kind == "gmail":  # écartée une fois, plus jamais redemandée
            assert set(c.memory["ecartes"]) == {"t3", "t5"}
            box.calls.clear()
            list(c.list_documents())
            assert box.paths("/threads/(t3|t5)") == 0


def test_occupe_puis_disponible(box):
    box.busy = 2
    with make(box) as c:
        assert c.test_connection().ok
    assert box.waits == ([3, 3] if box.kind == "outlook" else [2, 8])
    box.busy = 99
    with make(box) as c, pytest.raises(TransientError, match="occupé"):
        list(c.list_documents())


def test_jeton_renouvele_enregistre_et_rejoue(box):
    saved = {"relais": box.kind, "refresh_token": "r-0", "access_token": "perime", "expires_at": 9_999_999_999}
    with make(box) as c:
        c.secrets = dict(saved)

        def refresh(update):
            saved.update(update(dict(saved)))
            return dict(saved)

        c.refresh_secrets = refresh
        assert c.test_connection().ok  # refusé une fois (401), renouvelé, rejoué
    assert box.relay.refreshed == [{"service": box.kind, "refresh_token": "r-0"}]
    assert (saved["access_token"], saved["refresh_token"]) == ("acces-1", "renouvellement-1")


def test_accord_retire_ou_relais_eteint(box):
    box.relay.refused = True
    with make(box) as c, pytest.raises(AuthenticationError, match="reconnectez"):
        list(c.list_documents())
    box.relay.refused, box.relay.down = False, True
    with make(box) as c, pytest.raises(TransientError, match="nouvel essai"):
        list(c.list_documents())
    relais.configure("")
    with make(box) as c, pytest.raises(AuthenticationError, match="désactivées"):
        list(c.list_documents())


def test_introuvable(box, tmp_path):
    with make(box) as c:
        ref = next(d.ref for d in c.list_documents() if d.title == "Réunion de chantier")
        box.messages = []
        with pytest.raises(NotFoundError):
            c.fetch_content(ref, tmp_path)
        with pytest.raises(NotFoundError):
            c.fetch_content(DocumentRef("c:inconnu"), tmp_path)


def test_outlook_sans_en_tetes_de_liste(box):
    if box.kind != "outlook":
        pytest.skip("propre à Outlook")
    box.headers_in_list = False
    with make(box) as c:
        assert "Nos promotions" in titles(c.list_documents())  # impossible à reconnaître : gardée, jamais perdue


def test_gmail_version_mise_en_forme_quand_le_texte_est_vide(box, tmp_path):
    if box.kind != "gmail":
        pytest.skip("propre à Gmail")
    box.messages = [Msg("h1", "h", "Facture", MARC, [MOI], "Voir en HTML", 1,
                        html="<p>Montant dû : <b>320 euros</b> avant le 5 janvier, par virement.</p>")]  # fmt: skip
    with make(box) as c:
        (d,) = c.list_documents()
        assert "320 euros" in c.fetch_content(d.ref, tmp_path).path.read_text(encoding="utf-8")


def test_adresse_etrangere_refusee(box):
    from urag_connectors_base import ConnectorError

    with make(box) as c, pytest.raises(ConnectorError, match="refusée"):
        c._get("https://pirate.example/v1.0/me/messages")


@pytest.mark.parametrize("url", ["http://relais.exemple.fr", "ftp://x", "relais"])
def test_relais_toujours_chiffre(url):
    with pytest.raises(ValueError):
        relais.configure(url)
