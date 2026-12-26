# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le calcul refait par Ragoria (ADR-0103) : opérations, origine des chiffres, corrections, lecture du flux."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from urag_core.ai import ChatMessage, ModelSpec, messages_for
from urag_core.calculs import (
    CALCULATION_RULE,
    CALCULATION_RULE_LOCAL,
    Calculation,
    CalculationReader,
    add_months,
    asks_calculation,
    calculation_rule,
    number,
    show_number,
)
from urag_core.citations import validate
from urag_core.retrieval import Passage

CATALOGUE = (
    "Excel, de la saisie au tableau de bord. Durée : 3 jours. Prix : 95 000 FCFA par personne. Remise de 10 % à partir "
    "de 5 inscrits d'une même organisation, et de 15 % à partir de 10 inscrits."
)
PROCEDURE = (
    "Un acompte de 30 % est versé au plus tard 10 (dix) jours avant le début. La session commence le 15 mars 2027. "
    "Entre 7 jours et 2 jours avant le début, la moitié de l'acompte est retenue."
)
NNB = "\u202f"


def calc(*lines: str, question: str = "combien pour 12 personnes ?", english: bool = False) -> Calculation:
    c = Calculation(question, [CATALOGUE, PROCEDURE], english)
    for line in lines:
        assert c.add(line), line
    return c


def origins(c: Calculation, i: int = 0) -> list[tuple[str, int | None]]:
    return [(t.origin, t.rank) for t in c.lines[i].terms if not t.is_sign]


def test_chaque_chiffre_retrouve_son_origine():
    c = calc(
        "Prix pour 12 personnes : 95 000 × 12 = 1 140 000 FCFA [1]",
        "Remise de 15 % : 1 140 000 × 15 % = 171 000 FCFA [1]",
        "**Total** : 1 140 000 − 171 000 = 969 000 FCFA",
    )
    assert [x.state for x in c.lines] == ["juste"] * 3
    assert origins(c, 0) == [("document", 1), ("question", None)]
    assert origins(c, 1) == [("resultat", None), ("document", 1)]
    assert origins(c, 2) == [("resultat", None), ("resultat", None)]
    assert c.lines[2].label == "Total" and c.lines[2].result == f"969{NNB}000" and c.lines[2].unit == "FCFA"
    assert c.verified and c.ranks == {1: True}


def test_un_resultat_faux_est_corrige_partout():
    c = calc(
        "- Prix : 95 000 FCFA × 12 personnes = 1 104 000 FCFA [1]",
        "Remise : 1 104 000 x 15% = 165 600 FCFA",
        "Total : 1 104 000 - 165 600 = 938 400 FCFA",
    )
    assert [x.state for x in c.lines] == ["corrige"] * 3
    assert [x.result for x in c.lines] == [f"1{NNB}140{NNB}000", f"171{NNB}000", f"969{NNB}000"]
    assert c.lines[0].stated == f"1{NNB}104{NNB}000"
    said = c.correct("Le total est de 938 400 FCFA pour 12 personnes, remise de 165 600 comprise.")
    assert said == f"Le total est de 969{NNB}000 FCFA pour 12 personnes, remise de 171{NNB}000 comprise."


def test_un_chiffre_des_documents_n_est_jamais_reecrit():
    c = calc("Total : 95 000 + 0 = 95 100")  # faux, mais voisin d'un vrai chiffre
    c.corrections = [(Decimal(95000), "1")]
    assert c.correct("Le prix est de 95 000 FCFA.") == "Le prix est de 95 000 FCFA."


@pytest.mark.parametrize(
    ("line", "result"),
    [
        ("Net : 95 000 − 15 % = 80 750", f"80{NNB}750"),  # retirer 15 %, pas 0,15
        ("Part : 100 000 / 3 = 33 333 FCFA", f"33{NNB}333"),  # arrondi du modèle gardé
        ("Parenthèses : (95 000 + 5 000) × 2 = 200 000", f"200{NNB}000"),
        ("Priorité : 95 000 + 5 000 × 2 = 105 000", f"105{NNB}000"),
        ("Points : 95.000 × 12 = 1.140.000 FCFA", f"1{NNB}140{NNB}000"),
        ("Décimales : 12,5 × 3 = 37,5", "37,5"),
        ("Égal = 95 000 × 2 = 190 000", f"190{NNB}000"),
        ("Avant : 15 mars 2027 − 10 jours = 5 mars 2027", "5 mars 2027"),
        ("Mois : 31/01/2027 + 1 mois = 28 février 2027", "28 février 2027"),
        ("Écart : 15 mars 2027 − 5 mars 2027 = 10 jours", "10"),
        ("Semaines : lundi 15 mars 2027 + 2 semaines = lundi 29 mars 2027", "29 mars 2027"),
    ],
)
def test_operations_justes(line, result):
    c = calc(line)
    assert (c.lines[0].state, c.lines[0].result) == ("juste", result)


def test_dates_fausses_corrigees_y_compris_dans_la_reponse():
    c = calc("Dernier jour : 15 mars 2027 − 10 jours = 6 mars 2027 [2]", question="avant quand payer ?")
    assert c.lines[0].state == "corrige" and c.lines[0].result == "5 mars 2027"
    assert origins(c) == [("document", 2), ("document", 2)]
    assert c.correct("Payez au plus tard le 6 mars 2027.") == "Payez au plus tard le 5 mars 2027."


@pytest.mark.parametrize(
    "line",
    [
        "Ouvrés : 15 mars 2027 − 10 jours ouvrés = 1er mars 2027",  # jours fériés inconnus
        "Zéro : 5 / 0 = 0",
        "Impossible : 31/02/2027 + 1 jour = 1 mars 2027",
        "Incomplet : 95 000 × = 190 000",
        "Deux dates : 15 mars 2027 + 5 mars 2027 = 10 jours",
        "Puissance : 2 ^ 3 = 8",
    ],
)
def test_une_ligne_illisible_n_est_jamais_verifiee(line):
    c = calc(line)
    assert c.lines[0].state == "non_verifie" and not c.verified and not c.corrections


def test_un_chiffre_introuvable_empeche_la_verification():
    c = calc("Total : 95 000 × 12 + 45 000 = 1 185 000")
    assert c.lines[0].state == "juste" and not c.verified
    assert origins(c)[-1] == ("inconnu", None)


def test_un_petit_chiffre_ne_passe_pas_pour_une_preuve():
    assert origins(calc("Retenu : 95 000 ÷ 2 = 47 500"))[1] == ("usuel", None)
    # « 5 jours » n'est pas prouvé par « 5 inscrits ».
    c = calc("Fin : 15 mars 2027 + 5 jours = 20 mars 2027", question="quand ?")
    assert origins(c)[1] == ("inconnu", None)


def test_nombres_en_lettres_et_anglais():
    assert origins(calc("Prix : 95 000 × 12 = 1 140 000", question="pour douze personnes"))[1] == ("question", None)
    c = calc("Total: 1,250 × 4 = 5,000 USD", question="how much for 4", english=True)
    assert c.lines[0].state == "juste" and c.lines[0].result == "5,000"
    assert number("1,250") == Decimal("1.250") and number("1,250", english=True) == 1250
    assert show_number(Decimal("1234567.50")) == f"1{NNB}234{NNB}567,50"


def test_quantieme():
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2027, 3, 31), -1) == date(2027, 2, 28)


def test_questions_qui_peuvent_demander_un_calcul():
    for q in ("combien ca coute pour 12 personnes", "avant quand payer", "how much for 4", "et avec 20 % de remise ?"):
        assert asks_calculation(q)
    assert not asks_calculation("qui signe le contrat ?")


def test_consigne_selon_la_question_et_l_ia():
    """Mesuré avec l'IA d'un ordinateur : la consigne complète lui fait recopier l'exemple ou répéter la question."""
    assert calculation_rule("Quand a lieu la réunion de quartier ?") == ""
    assert calculation_rule("Quel est le montant de la facture d'électricité ?", local=True) == ""
    assert calculation_rule("Avant quand faut-il payer l'électricité ?", local=True) == ""
    assert calculation_rule("Combien reste-t-il à payer ?") == CALCULATION_RULE
    assert calculation_rule("Combien reste-t-il à payer ?", local=True) == ""
    assert calculation_rule("Quel est le prix pour 12 personnes ?") == CALCULATION_RULE
    assert calculation_rule("Quel est le prix pour 12 personnes ?", local=True) == CALCULATION_RULE_LOCAL
    assert calculation_rule("Que dit l'article 12 ?") == ""


def test_chaque_ia_recoit_sa_consigne():
    models = {x: ModelSpec(x, x, "f", x) for x in ("local", "external")}
    asked = [ChatMessage("system", "s"), ChatMessage("user", "longue", local="courte"), ChatMessage("user", "x")]
    assert [m.content for m in messages_for(models["external"], asked)] == ["s", "longue", "x"]
    assert [(m.content, m.local) for m in messages_for(models["local"], asked)] == [
        ("s", None),
        ("courte", None),
        ("x", None),
    ]


BLOCK = "[CALCUL]\nPrix : 95 000 × 12 = 1 140 000 FCFA [1]\nTotal : 1 140 000 − 15 % = 969 000 FCFA\n[/CALCUL]\n\n"


@pytest.mark.parametrize("size", [1, 2, 3, 7, 500])
@pytest.mark.parametrize(
    ("said", "shown"),
    [
        (BLOCK + "Il faut 969 000 FCFA [1].", "Il faut 969 000 FCFA [1]."),
        ("**[CALCUL]**\n* A : 2 × 3 = 6\n**[/CALCUL]**\nVoici [1] et [2].", "Voici [1] et [2]."),
        ("Il faut 969 000 FCFA [1].\n\n" + BLOCK, "Il faut 969 000 FCFA [1]."),  # bloc placé après la réponse
        (BLOCK + "**969 000 FCFA** [1]", "**969 000 FCFA** [1]"),
        ("Sans calcul [1], avec [un crochet] et [2].", "Sans calcul [1], avec [un crochet] et [2]."),
        # « [CALCUL] » oublié par l'IA en ligne (constaté en vrai) : ni les lignes ni la fermeture ne s'affichent.
        (
            "Prix : 60 000 FCFA [2]\nAcompte : 60 000 × 30 % = 18 000 FCFA\n[/CALCUL]\n\nVersez 18 000 FCFA.",
            "Versez 18 000 FCFA.",
        ),
        # Une réponse qui commence par des faits chiffrés n'est pas un calcul : elle reste entière.
        ("Prix : 95 000 FCFA [1]\nDurée : 3 jours [1]", "Prix : 95 000 FCFA [1]\nDurée : 3 jours [1]"),
        (
            "Prix : 95 000 FCFA [1]\nVoici ce que dit le catalogue, rien de plus.",
            "Prix : 95 000 FCFA [1]\nVoici ce que dit le catalogue, rien de plus.",
        ),
        ("Oui [1].", "Oui [1]."),
        # Un fait sans opération, en tête du bloc, n'en fait pas sortir.
        (
            "[CALCUL]\nPrix de la formation Gestion de projet : 150 000 FCFA [1]\nTotal : 150 000 × 4 = 600 000 FCFA\n"
            "[/CALCUL]\nIl faut 600 000 FCFA.",
            "Il faut 600 000 FCFA.",
        ),
        # Bloc jamais refermé : la réponse n'est pas perdue.
        ("[CALCUL]\nA : 2 × 3 = 6\nIl faut donc six jours en tout.", "Il faut donc six jours en tout."),
    ],
)
def test_le_bloc_ne_s_affiche_jamais(said, shown, size):
    r = CalculationReader("pour 12 personnes", [CATALOGUE, PROCEDURE])
    pieces = [said[i : i + size] for i in range(0, len(said), size)]
    assert "".join(r.read(iter(pieces))).strip() == shown


@pytest.mark.parametrize("size", [1, 4, 500])
def test_un_resultat_faux_n_est_jamais_affiche(size):
    said = BLOCK.replace("969 000", "986 000") + "Il faut 986 000 FCFA [1]."
    r = CalculationReader("pour 12 personnes", [CATALOGUE])
    out = list(r.read(said[i : i + size] for i in range(0, len(said), size)))
    assert not any("986" in x for x in out)
    assert "".join(out).strip() == f"Il faut 969{NNB}000 FCFA [1]."


def test_les_lignes_arrivent_une_par_une():
    r = CalculationReader("pour 12 personnes", [CATALOGUE])
    seen = [len(s["lignes"]) for _ in r.read(iter([*BLOCK.splitlines(keepends=True), "Fini."])) if (s := r.fresh())]
    assert seen == [1, 2]


def passage(text: str) -> Passage:
    return Passage(
        chunk_id=uuid.uuid4(), document_id=uuid.uuid4(), version_id=uuid.uuid4(), title="Catalogue", source_name="s",
        source_id=uuid.uuid4(), source_version=None, text=text, page_start=None, page_end=None, section_path=(),
        score=1.0,
    )  # fmt: skip


def test_un_resultat_calcule_garde_sa_citation():
    said = "Le coût total est de 969 000 FCFA après la remise de 15 % [1]."
    assert validate(said, [passage(CATALOGUE)]).citations == []  # le défaut d'origine
    kept = validate(said, [passage(CATALOGUE)], computed=["969 000", "12"])
    assert [c.rank for c in kept.citations] == [1] and "[1]" in kept.text
    # Un autre chiffre absent du document fait toujours tomber le renvoi.
    assert (
        validate("Il faut 969 000 FCFA et 450 jours [1].", [passage(CATALOGUE)], computed=["969 000"]).citations == []
    )


@pytest.mark.parametrize(
    ("line", "answer", "agrees"),
    [
        ("Total : 95 000 × 12 = 1 140 000", "Il faut 1 200 000 FCFA.", False),
        ("Total : 95 000 × 12 = 1 140 000", "Il faut 1 140 000 FCFA [1].", True),
        ("Moyenne : 2 460 ÷ 187 ≈ 13,16 participants", "En moyenne, environ 13 participants par session.", True),
        ("Moyenne : 2 460 ÷ 187 ≈ 13,16 participants", "En moyenne, 18 participants par session.", False),
        ("Dernier jour : 15 mars 2027 − 10 jours = 5 mars 2027", "Avant le 5 mars 2027.", True),
        ("Dernier jour : 15 mars 2027 − 10 jours = 5 mars 2027", "Avant le 8 mars 2027.", False),
        ("Total : 95 000 × 12 = 1 140 000", "La remise s'ajoute pour 12 personnes.", True),  # rien ne contredit
    ],
)
def test_la_reponse_qui_contredit_le_calcul_est_signalee(line, answer, agrees):
    c = calc(line)
    c.compare(answer)
    assert ("ecart" not in c.to_json()) is agrees


def test_l_unite_du_resultat_n_est_pas_repetee():
    c = calc("Prix : 95 000 FCFA × 12 personnes = 1 140 000 FCFA [1]")
    assert [t.text for t in c.lines[0].terms] == ["95 000", "×", "12 personnes"]


def test_operation_apres_une_fleche():
    c = calc("Annulation 3 jours avant : moitié de l'acompte retenue → 180 000 ÷ 2 = 90 000 FCFA [2]")
    assert (c.lines[0].state, c.lines[0].label) == ("juste", "Annulation 3 jours avant, moitié de l'acompte retenue")
    assert [t.text for t in c.lines[0].terms] == ["180 000", "÷", "2"]


@pytest.mark.parametrize(
    ("answer", "label", "result"),
    [
        ("Date limite : 5 mars 2027 (15 mars 2027 − 10 jours) [2].", "Date limite", "5 mars 2027"),
        ("Le total est de 1 140 000 FCFA (95 000 FCFA × 12) [1].", "Le total est de", f"1{NNB}140{NNB}000"),
        ("On obtient 95 000 × 12 = 1 140 000 FCFA.", "On obtient", f"1{NNB}140{NNB}000"),
    ],
)
def test_operation_ecrite_dans_la_reponse(answer, label, result):
    c = Calculation("pour 12 personnes à partir du 15 mars 2027", [CATALOGUE, PROCEDURE])
    c.read_answer(answer)
    assert [(x.label, x.result, x.state) for x in c.lines] == [(label, result, "juste")] and c.verified


@pytest.mark.parametrize(
    "answer",
    [
        "Des groupes de 15 personnes (10 - 12 en moyenne).",  # une fourchette, pas une soustraction
        "Ouvert 8 heures (8 h 30 - 16 h 30).",
        "Le total est de 1 200 000 FCFA (95 000 FCFA × 12).",  # faux : ni montré comme juste, ni corrigé à l'aveugle
        "Le prix est de 95 000 FCFA (hors remise de 15 %).",
        "Session 2026 - 2027 = 2 ans.",
    ],
)
def test_une_parenthese_n_est_pas_toujours_un_calcul(answer):
    c = Calculation("combien ?", [CATALOGUE])
    c.read_answer(answer)
    assert not c.lines and not c.corrections


def test_une_ia_qui_n_ecrit_que_des_espaces_ne_bloque_rien():
    """Un modèle en boucle peut remplir sa réponse d'espaces : la lecture reste proportionnelle à la longueur."""
    import time

    start = time.perf_counter()
    said = "".join(CalculationReader("combien pour 12 ?", [CATALOGUE]).read(iter(["Prix 12", " " * 20_000, "fin."])))
    assert said.endswith("fin.") and time.perf_counter() - start < 1


@pytest.mark.parametrize("size", [1, 3, 8, 400])
@pytest.mark.parametrize(
    ("said", "shown", "states"),
    [
        (  # résultat faux après « = », chiffres du document et de la question : corrigé avant d'être vu
            "Le prix est de 95 000 FCFA [1]. Pour 12 personnes, le total est de 95 000 × 12 = 1 040 000 FCFA [1]. "
            "Prévoyez donc 1 040 000 FCFA.",
            "Le prix est de 95 000 FCFA [1]. Pour 12 personnes, le total est de 95 000 × 12 = "
            f"1{NNB}140{NNB}000 FCFA [1]. "
            f"Prévoyez donc 1{NNB}140{NNB}000 FCFA.",
            ["corrige"],
        ),
        ("Voici. Pour 12 : 95 000 × 12 = 1 140 000 FCFA.", "Voici. Pour 12 : 95 000 × 12 = 1 140 000 FCFA.", ["juste"]),
        (
            "Voici. Au plus tard : 15 mars 2027 − 10 jours = 6 mars 2027 [2].",
            "Voici. Au plus tard : 15 mars 2027 − 10 jours = 5 mars 2027 [2].",
            ["corrige"],
        ),
        # Chiffre venu de nulle part, ou fourchette : rien n'est réécrit.
        ("Voici. On compte 77 000 × 12 = 900 000 FCFA.", "Voici. On compte 77 000 × 12 = 900 000 FCFA.", []),
        ("Des groupes de 10 (10 - 12 en moyenne), 3 jours.", "Des groupes de 10 (10 - 12 en moyenne), 3 jours.", []),
        (
            "La session dure 3 jours, du 15 au 17 mars 2027 [2].",
            "La session dure 3 jours, du 15 au 17 mars 2027 [2].",
            [],
        ),
    ],
)
def test_operation_dans_une_phrase_corrigee_avant_d_etre_vue(said, shown, states, size):
    r = CalculationReader("combien pour 12 personnes ?", [CATALOGUE, PROCEDURE])
    out = ""
    for piece in r.read(said[i : i + size] for i in range(0, len(said), size)):
        out += piece
        assert "1 040 000" not in out and "6 mars" not in out
    assert out == shown and [x.state for x in r.calculation.lines] == states


def test_une_phrase_sans_operation_s_affiche_au_fil_de_l_eau():
    text = (
        "Le prix de la formation est de 95 000 FCFA par personne [1] et la formation Excel dure 3 jours en tout, " * 4
    )
    r, given, shown = CalculationReader("combien ?", [CATALOGUE]), 0, 0

    def stream():
        nonlocal given
        for i in range(0, len(text), 5):
            given += len(text[i : i + 5])
            yield text[i : i + 5]

    late = []
    for piece in r.read(stream()):
        shown += len(piece)
        late.append(given - shown)
    assert shown == len(text) and max(late) < 40  # jamais retenue jusqu'au point
