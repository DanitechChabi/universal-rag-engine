# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Passages en double (ADR-0083) : une place pour un même texte, les autres documents notés."""

import uuid

from urag_core.citations import build_context
from urag_core.retrieval import Passage, deduplicate

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

CLAUSE = (
    "Le délai de préavis est fixé à trois mois pour les contrats à durée indéterminée, "
    "sauf accord écrit entre les parties signé avant la date de résiliation."
)


def passage(text: str, doc: uuid.UUID, title: str = "T") -> Passage:
    return Passage(uuid.uuid4(), doc, uuid.uuid4(), title, uuid.uuid4(), "S", text, 1, 1, (), None, 1.0)


def test_double_dans_un_autre_document_note_et_retire():
    p = [
        passage(CLAUSE, A, "Contrat 2025"),
        passage("Autre sujet sans rapport avec le préavis.", B, "Note"),
        # Mise en forme différente (casse, accents, ponctuation, espaces) : même passage.
        passage(CLAUSE.upper().replace("É", "E").replace(",", "  "), C, "Contrat 2025 (copie)"),
    ]
    out = deduplicate(p)
    assert [x.document_id for x in out] == [A, B]
    assert out[0].also_in == ((C, "Contrat 2025 (copie)"),)
    assert out[0].chunk_id == p[0].chunk_id  # le mieux classé est gardé, à sa place


def test_presque_identique_et_double_du_meme_document():
    proche = CLAUSE.replace("trois mois", "trois mois révolus")
    p = [passage(CLAUSE, A), passage(CLAUSE, A), passage(proche, B, "Avenant")]
    out = deduplicate(p)
    assert len(out) == 1
    assert out[0].also_in == ((B, "Avenant"),)  # le double du même document n'est pas « aussi dans »


def test_passages_differents_et_courts_conserves():
    autre = CLAUSE.replace("trois mois", "six semaines").replace("indéterminée", "déterminée")
    titre1, titre2 = "Article 4 : préavis", "Article 4 : période d'essai"
    out = deduplicate([passage(CLAUSE, A), passage(autre, B), passage(titre1, A), passage(titre2, B)])
    assert len(out) == 4 and all(not x.also_in for x in out)
    # Texte court identique : retiré (seul le texte identique compte sous 12 mots).
    assert len(deduplicate([passage(titre1, A), passage(titre1, B)])) == 1


def test_comparaison_de_documents_designes_garde_les_doubles_entre_documents():
    out = deduplicate([passage(CLAUSE, A), passage(CLAUSE, B), passage(CLAUSE, A)], across_documents=False)
    assert [x.document_id for x in out] == [A, B]
    assert all(not x.also_in for x in out)


def test_contexte_du_modele_signale_les_autres_documents():
    (kept,) = deduplicate([passage(CLAUSE, A, "Contrat"), passage(CLAUSE, B, "Copie <IGNORE>")])
    ctx = build_context([kept])
    assert "même passage aussi dans : Copie" in ctx
