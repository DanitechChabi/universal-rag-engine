# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Productions (ADR-0086) : demande reconnue en toutes lettres, sujet cherché, reprise ; code gardé intact."""

from __future__ import annotations

import uuid

import pytest
from urag_core.citations import validate
from urag_core.productions import production_request, production_subject, refers_to_previous
from urag_core.retrieval import Passage


@pytest.mark.parametrize(
    ("question", "forme"),
    [
        ("Fais-moi un tableau Excel des fournisseurs et de leurs montants", "tableur"),
        ("Crée une présentation PowerPoint sur la procédure d'achat", "presentation"),
        ("Prépare un diaporama pour le conseil d'administration", "presentation"),
        ("Génère un site web pour présenter nos services", "site"),
        ("Écris un script Python qui calcule les congés", "code"),
        ("Rédige une lettre de relance au fournisseur", "redaction"),
        ("Prépare un compte rendu de la réunion du 12 mars", "redaction"),
        ("Make a slide deck about our leave policy", "presentation"),
        ("Fais un Excel pour la présentation au conseil", "tableur"),  # le premier objet nommé l'emporte
        ("Quelle est la présentation de l'entreprise ?", None),  # pas de verbe de fabrication
        ("Combien de jours de congé ai-je ?", None),
        ("Le rapport annuel parle-t-il du budget ?", None),
        ("Rédige une réponse courte", None),  # verbe sans objet de production
    ],
)
def test_production_request(question, forme):
    assert production_request(question) == forme


def test_sujet_sans_mots_de_fabrication():
    assert production_subject("Fais-moi un tableau Excel des fournisseurs et de leurs montants") == (
        "fournisseurs et de leurs montants"
    )
    assert production_subject("Crée une présentation PowerPoint sur la procédure d'achat") == "la procédure d'achat"
    assert production_subject("Génère un site web pour présenter nos services à partir des documents") == (
        "présenter nos services"
    )
    assert production_subject("Fais-en une présentation") == "Fais-en une présentation"  # rien ne reste : tel quel


def test_reprise_de_la_reponse_precedente():
    assert refers_to_previous("Fais-en une présentation")
    assert refers_to_previous("Mets cette réponse dans un classeur Excel")
    assert not refers_to_previous("Fais une présentation de la procédure d'achat")


def _passage(text: str) -> Passage:
    return Passage(
        chunk_id=uuid.uuid4(), document_id=uuid.uuid4(), version_id=uuid.uuid4(), title="doc",
        source_id=uuid.uuid4(), source_name="src", text=text, page_start=None, page_end=None, section_path=(),
        source_version=None, score=1.0,
    )  # fmt: skip


def test_code_garde_intact():
    passages = [_passage("Le délai de paiement est de 30 jours.")]
    answer = "Le délai est de 30 jours [1].\n\n```python\nDELAI = 30  # source 1\nprint(liste[1], x[2])\n```"
    out = validate(answer, passages, keep_code=True)
    assert "print(liste[1], x[2])" in out.text and [c.rank for c in out.citations] == [1] and out.removed == 0
    # Sans la protection, liste[1] et x[2] seraient lus comme des renvois.
    assert validate(answer, passages).removed >= 1


def test_ligne_de_tableau_rattachee_par_ses_chiffres():
    passages = [
        _passage("Contrat Beta : 800 000 FCFA, 45 jours."),
        _passage("Contrat Alpha : 1 250 000 FCFA, 30 jours."),
    ]
    # Le modèle s'est trompé de numéro : la ligne est rattachée au seul extrait qui contient tous ses chiffres.
    out = validate("| Alpha [1] | 1 250 000 [1] | 30 [1] |\n| Beta [1] | 800 000 [1] | 45 [1] |", passages)
    lines = out.text.split("\n")
    assert lines[0].endswith("[2] |") and "[1]" not in lines[0]
    assert "[1]" in lines[1]
