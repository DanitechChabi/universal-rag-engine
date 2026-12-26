# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Échanges ordinaires reconnus ; toute question sur les documents garde la voie documentaire."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from urag_core.rag import social_intent


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Bonjour", "salutation"),
        ("bonjour !", "salutation"),
        ("Salut, ça va ?", "salutation"),
        ("Hello", "salutation"),
        ("Bonsoir l'assistant", "salutation"),
        ("Merci beaucoup", "remerciement"),
        ("merci, c'est parfait", "remerciement"),
        ("Thanks!", "remerciement"),
        ("Au revoir", "au_revoir"),
        ("Bonne journée", "au_revoir"),
        ("Qui es-tu ?", "presentation"),
        ("Que peux-tu faire pour moi ?", "presentation"),
        ("Comment ça marche ?", "presentation"),
        ("What can you do?", "presentation"),
        ("Comment vas-tu ?", "politesse"),
    ],
)
def test_echanges_ordinaires(message, intent):
    assert social_intent(message) == intent


@pytest.mark.parametrize(
    "message",
    [
        "Bonjour, quel est le taux directeur de la BCEAO ?",
        "Merci, et pour les établissements financiers ?",
        "Qui a signé l'avis n°002-04-2023 ?",
        "Quel est le capital minimum ?",
        "Et sa durée ?",
        "Résume le rapport annuel",
        "Que dit le contrat sur le préavis ?",
    ],
)
def test_questions_documentaires(message):
    assert social_intent(message) is None


def test_aucune_question_d_evaluation_prise_pour_un_echange():
    corpus = Path(__file__).resolve().parents[2] / "eval" / "corpus" / "questions.json"
    questions = json.loads(corpus.read_text(encoding="utf-8"))["questions"]
    assert [q["id"] for q in questions if social_intent(q["question"])] == []


def test_avertissement_documents_illisibles_ou_incomplets():
    from urag_core.extraction import passage_warning

    warnings = ["2 page(s) sans texte (aucun texte reconnu)", "qualité OCR insuffisante page(s) 4, 7"]
    assert "page 4" in passage_warning(warnings, 3, 4) and "OCR" in passage_warning(warnings, 3, 4)
    assert passage_warning(warnings, 1, 2) == "document incomplet : 2 page(s) illisible(s) n'ont pas pu être lues"
    assert "page 4, 7" in passage_warning(["qualité OCR insuffisante page(s) 4, 7"], 4, 8)
    assert passage_warning(["qualité OCR insuffisante page(s) 4"], 5, 6) is None
    assert passage_warning([], 1, 1) is None and passage_warning(None, None, None) is None


@pytest.mark.parametrize(
    "message",
    [
        "Résume",
        "Résume ta réponse",
        "Plus simplement",
        "Explique plus simplement s'il te plaît",
        "En 3 points",
        "Fais une liste",
        "Traduis en anglais",
        "Plus court",
        "Summarize",
        "Make it simpler",
    ],
)
def test_demandes_de_reprise(message):
    from urag_core.rag import rework_request

    assert rework_request(message)


@pytest.mark.parametrize(
    "message",
    [
        "Résume le rapport annuel 2025",
        "Explique l'article 3 du contrat",
        "Traduis le titre du document",
        "Quel est le loyer ?",
        "Merci",
        "Et sa durée ?",
    ],
)
def test_nouvelles_questions_pas_des_reprises(message):
    from urag_core.rag import rework_request

    assert not rework_request(message)


def test_langue_demandee():
    from urag_core.rag import target_language

    assert target_language("Traduis en anglais") == "anglais"
    assert target_language("Translate into French") == "français"
    assert target_language("Résume") == "français"
