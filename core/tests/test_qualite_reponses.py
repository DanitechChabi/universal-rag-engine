# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Qualité des réponses (décembre 2026) : mise en page conservée, canal plein texte utile sur une question
naturelle, raisonnement des modèles retiré, réponse partielle non classée « insuffisante »."""

import uuid

import pytest
from urag_core.ai import ChatMessage, DataKind, ModelRouter, ModelSpec, Policy, strip_reasoning
from urag_core.citations import INSUFFICIENT, validate
from urag_core.rag import (
    SYSTEM_PROMPT,
    catalogue_block,
    inventory_request,
    looks_like_follow_up,
    social_intent,
    web_fallback_ok,
)
from urag_core.retrieval import Passage, lexical_query


def _passage(n: int, text: str) -> Passage:
    return Passage(
        uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), f"Doc {n}", uuid.uuid4(), "Source", text, n, n, (), "1", 1.0
    )


BAIL = _passage(
    1,
    "Le préavis est de trois mois. Le contrat de location a été signé le 4 mars 2023 pour un loyer mensuel "
    "de 250 000 FCFA.",
)


def test_listes_et_paragraphes_conserves():
    reponse = (
        "Voici les points clés :\n\n1. Le préavis est de trois mois [1].\n2. Le bail a été signé le 4 mars 2023 [1]."
        "\n\nEn résumé, le loyer est de 250 000 FCFA [1]."
    )
    assert validate(reponse, [BAIL]).text == reponse


def test_attribution_automatique_garde_les_sauts_de_ligne():
    v = validate("Le préavis est de trois mois.\n\nLe contrat de location a été signé le 4 mars 2023.", [BAIL])
    assert v.text == "Le préavis est de trois mois.\n\nLe contrat de location a été signé le 4 mars 2023 [1]."
    assert [c.inferred for c in v.citations] == [True]


def test_citation_corrigee_garde_la_mise_en_page():
    autre = _passage(2, "Le dossier est clos.")
    v = validate("- Préavis : trois mois [1].\nLe loyer mensuel est de 250 000 FCFA [2].", [BAIL, autre])
    assert v.text.startswith("- Préavis : trois mois [1].\n")
    assert v.text.endswith("Le loyer mensuel est de 250 000 FCFA [1].")  # la citation [2] ne contenait pas le montant


def test_reponse_partielle_pas_insuffisante():
    v = validate(
        "Le préavis est de trois mois [1]. Les documents disponibles ne permettent pas de répondre pour la caution.",
        [BAIL],
    )
    assert not v.insufficient and [c.rank for c in v.citations] == [1]
    assert validate(INSUFFICIENT, [BAIL]).insufficient


def test_requete_plein_texte_d_une_question():
    q = lexical_query("Quel est le montant de la pénalité de retard prévue dans le contrat ?")
    assert q == "montant or pénalité or retard or prévue or contrat"
    assert lexical_query("Combien de jours de congé a un salarié ?") == "jours or congé or salarié"
    assert lexical_query("Que dit l'article 7 ?") == "article or 7"
    assert lexical_query("What is the notice period?") == "notice or period"
    assert lexical_query('"mise en demeure"') == '"mise en demeure"'  # expression exacte : inchangée
    assert lexical_query("quel est ?") == "quel est ?"  # rien de significatif : question d'origine


def test_raisonnement_retire_du_flux():
    def run(chunks):
        return "".join(strip_reasoning(iter(chunks)))

    assert run(["<thi", "nk>je réfléchis</th", "ink>\n\nLe préavis est de trois mois [1]."]) == (
        "Le préavis est de trois mois [1]."
    )
    assert run(["A <think>x</think>B"]) == "A B"
    assert run(["Taille < 3 et <b>gras</b>"]) == "Taille < 3 et <b>gras</b>"
    assert run(["fin coupée <th"]) == "fin coupée <th"
    assert run(["<think>jamais fermé"]) == ""


def test_routeur_retire_le_raisonnement():
    class Penseur:
        def chat(self, model, messages, result):
            yield "<think>Le contexte parle"
            yield " du bail.</think>"
            yield "Trois mois [1]."
            result.finish_reason = "stop"

    model = ModelSpec(id="m", name="qwen3", provider="p", locality="local")
    router = ModelRouter({"p": Penseur()}, [model])
    _, stream = router.chat(Policy(), {DataKind.QUESTION}, [ChatMessage("user", "?")])
    assert "".join(stream) == "Trois mois [1]."


def test_consigne_numerotee_sans_trou():
    numeros = [int(line.split(".")[0]) for line in SYSTEM_PROMPT.splitlines() if line[:2].rstrip(".").isdigit()]
    assert numeros == list(range(1, len(numeros) + 1))


# Exemples tirés de vraies conversations (décembre 2026), sans aucune donnée de client.
@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Hello rago", "salutation"),
        ("hzllo", "salutation"),
        ("bonjoue", "salutation"),
        ("Hello qui est tu ?", "salutation"),
        ("Qui suis-je ?", "identite"),
        ("Qui suis je", "identite"),
        ("Who am I?", "identite"),
        (".", "autre"),
        ("comment tu veux", "autre"),
        ("t'es nul", "critique"),
        ("c'est n'importe quoi", "critique"),
    ],
)
def test_echanges_reconnus(message, intent):
    assert social_intent(message) == intent


@pytest.mark.parametrize(
    "message",
    ["Le marché ?", "Qui est Awa Kossou ?", "Quels sont mes dossiers ?", "Pourquoi ?", "drogues"],
)
def test_vraies_questions_gardees(message):
    assert social_intent(message) is None


def test_question_de_suite_reconnue():
    assert looks_like_follow_up("Qui est le chargé de chacun des dossiers ?")
    assert looks_like_follow_up("Je veux des informations sur chacuns des dossiers .")
    assert looks_like_follow_up("Pourquoi le dernier a-t-il été refusé par le comité de crédit ?")


@pytest.mark.parametrize(
    ("question", "attendu"),
    [
        ("Quels sont mes dossiers ?", True),
        ("Quels sont les archives dont je dispose ?", True),
        ("Fais moi un résumé de tous les documents qui sont avec toi ?", True),
        ("liste tous les documents", True),
        ("Combien de documents ai-je ?", True),
        ("Quel est le montant du loyer ?", False),
        ("Quel est le délai prévu dans le dossier de la société Lumière ?", False),
    ],
)
def test_question_d_inventaire(question, attendu):
    assert inventory_request(question) is attendu


@pytest.mark.parametrize(
    ("question", "reformulee", "attendu"),
    [
        ("Lumière Industrie est spécialisée dans quoi ?", None, True),
        ("Quel est le taux directeur de la BCEAO ?", None, True),
        ("Pourquoi ?", None, False),
        ("Et maintenant ?", None, False),
        ("drogues", None, False),
        ("Qui est le chargé de chacun des dossiers ?", "Qui est le chargé du dossier Lumière ?", False),
        ("Quels sont mes dossiers ?", None, False),
        ("Qui a signé le contrat de bail du document ?", None, False),
    ],
)
def test_web_de_secours_seulement_pour_une_question_generale(question, reformulee, attendu):
    assert web_fallback_ok(question, reformulee) is attendu


def test_catalogue_presente_au_modele():
    bloc = catalogue_block(3, ["Contrat de bail (Partage)", "Règlement intérieur (Partage)"])
    assert bloc.startswith("CATALOGUE (3 documents accessibles")
    assert "- Contrat de bail (Partage)" in bloc and "… et 1 autres" in bloc
