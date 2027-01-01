# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Données personnelles masquées avant l'IA en ligne, remises dans la réponse (ADR-0117). Personnes fictives."""

from __future__ import annotations

import re

import pytest
from urag_core import atelier, rag
from urag_core.ai import ChatMessage, ChatResult, DataKind, ModelRouter, ModelSpec, Policy, ProviderError
from urag_core.ai.masking import LOST, Cover, Mark, Masker, counts
from urag_core.rag import merge_usage

BAIL = """Entre les soussignés :
Monsieur Koffi Romuald DOSSOU, né le 12 mars 1985 à Cotonou, titulaire du NPI n° 1234567890, demeurant à Cotonou,
quartier Zogbo, carré 1234, maison AKPO, téléphone : 97 12 34 56 / 95 00 11 22, ci-après « le bailleur »,
Et Mme Afi d'ALMEIDA épouse HOUNKPÈ, matricule 45213, courriel afi.dalmeida@exemple.bj, tél. +229 01 96 45 78 12.
Le loyer mensuel est de 450 000 FCFA, soit 5 400 000 FCFA par an. Caution : 1 350 000 F CFA.
Le paiement est versé sur le compte n° BJ66 BJ06 1010 0100 1443 9000 0769 ouvert à la BOA.
M. Dossou remet les clés le 1er avril 2024. Mahougnon AGBODJAN est témoin. Le Code OHADA s'applique."""


def seen(text: str, masker: Masker | None = None, **more) -> str:
    return (masker or Masker()).cover([text], **more).texts[0]


def test_un_bail_ne_laisse_voir_ni_personne_ni_coordonnees() -> None:
    cover = Masker().cover([BAIL])
    out = cover.texts[0]
    for secret in ("DOSSOU", "Dossou", "Koffi", "ALMEIDA", "HOUNKPÈ", "AGBODJAN", "12 mars", "Zogbo", "1234567890",
                   "97 12 34 56", "95 00 11 22", "45213", "exemple.bj", "96 45 78 12", "1443"):  # fmt: skip
        assert secret not in out, secret
    # Ce qui sert à répondre reste : montants, dates, année de naissance, lieux, lois.
    for kept in (
        "450 000 FCFA",
        "5 400 000 FCFA",
        "1 350 000 F CFA",
        "1985 à Cotonou",
        "1er avril 2024",
        "OHADA",
        "BOA",
    ):
        assert kept in out, kept
    assert counts(cover.marks) == {
        "personne": 4, "courriel": 1, "telephone": 3, "compte": 1, "identite": 2, "naissance": 1, "adresse": 1,
    }  # fmt: skip
    assert cover.restored(out).split() == BAIL.split()


def test_la_meme_personne_garde_le_meme_repere_dans_toute_la_demande() -> None:
    cover = Masker().cover(["M. Koffi DOSSOU a signé.", "Dossou est absent.", "Que doit Koffi Dossou ?"])
    names = {m.value: m.name for m in cover.marks}
    assert names == {"Koffi DOSSOU": "PERSONNE_1", "Dossou": "PERSONNE_1C", "Koffi Dossou": "PERSONNE_1B"}
    assert "PERSONNE_1B désigne la même personne que PERSONNE_1" in cover.note


def test_les_numeros_suivent_l_ordre_alphabetique_des_noms_de_famille() -> None:
    cover = Masker().cover(["Présents : ZINSOU Marc, Koffi DOSSOU, Afi AKPO."])
    assert cover.texts[0] == "Présents : PERSONNE_3, PERSONNE_2, PERSONNE_1."
    assert "ordre alphabétique" in cover.note


def test_plus_de_neuf_personnes_restent_classables_comme_du_texte() -> None:
    names = [
        "Akpovi",
        "Bio",
        "Codjia",
        "Dossou",
        "Ezin",
        "Fassinou",
        "Gbaguidi",
        "Hounsou",
        "Kpade",
        "Lokossou",
        "Zinsou",
    ]
    cover = Masker().cover(["\n".join(f"M. {n}" for n in reversed(names))])
    by_mark = sorted((m.name, m.value) for m in cover.marks)
    assert [value for _, value in by_mark] == names
    assert cover.restored(cover.texts[0]) == "\n".join(f"M. {n}" for n in reversed(names))


def test_un_tableau_du_personnel_est_masque_par_colonne() -> None:
    table = (
        "Matricule | Nom | Prénoms | Téléphone | Date de naissance | Salaire\n"
        "A102 | AKPOVI | Sènami | 0197001122 | 03/05/1990 | 250 000\n"
        "A103 | BIO | Sabi | 0196221100 | 14/12/1987 | 310 000"
    )
    lines = seen(table).split("\n")
    assert lines[0] == table.split("\n")[0]
    assert [line.split(" | ")[-1] for line in lines[1:]] == ["250 000", "310 000"]
    assert lines[1].split(" | ")[4].endswith("/1990")
    assert not any(v in "\n".join(lines) for v in ("AKPOVI", "Sènami", "BIO", "Sabi", "0197001122", "03/05", "A103"))


@pytest.mark.parametrize(
    "text",
    [
        "Le budget 2024 passe de 12 500 000 à 14 250 000 FCFA, soit 14 %.",
        "La loi n° 2017-20 du 20 avril 2018 et le décret 2022-692 fixent le SMIG à 52 000 F.",
        "Article 45 : la CNSS 2024 est due avant le 15/04/2024. Voir pages 12 et 13.",
        "Le Conseil des Ministres de l'UEMOA a adopté le Règlement à Ouagadougou.",
        "Monsieur le Président du Tribunal de Première Instance de Cotonou",
        "L'Agence nationale gère la SONEB et la SBEE. L'exécution du contrat est suspendue.",
        "Total des ventes : 1 250 435 ; stock : 97 125 ; référence FA-2024-00118.",
        "Rue Jean Jaurès, avenue Steinmetz, lycée Béhanzin, Banque Mondiale, Chambre de Commerce",
    ],
)
def test_montants_dates_lois_et_institutions_restent(text: str) -> None:
    assert seen(text) == text


def test_annuaire_et_mots_de_l_organisation() -> None:
    masker = Masker(["Adéwalé Zinsou-Bodé", "Service Achats"], ["Projet Baobab"])
    out = seen("Le Service Achats suit le projet baobab avec Zinsou-Bodé Adéwalé.", masker)
    assert out == "Le Service Achats suit le CONFIDENTIEL_1 avec PERSONNE_1."


def test_une_question_de_culture_generale_garde_son_personnage() -> None:
    masker = Masker(["Adéwalé Zinsou-Bodé"])
    for q in ("Qui est Victor Hugo ?", "Compare les politiques de Thomas Sankara et de Félix Houphouët-Boigny"):
        assert seen(q, masker, open_question=q) == q
        assert "PERSONNE_1" in seen(q, masker)  # la même phrase, posée sur les documents, est masquée
    for q in ("Qui est Adéwalé Zinsou-Bodé ?", "Quel est le salaire de Koffi Dossou ?", "Qui est M. Hugo ?",
              "Rédige une lettre pour Afi Hounkpè", "Parle-moi de Koffi Dossou, tél 97 12 34 56"):  # fmt: skip
        assert "PERSONNE_1" in seen(q, masker, open_question=q), q


def test_requete_web_sans_coordonnees() -> None:
    masker = Masker([], ["Projet Baobab"])
    said = masker.without_details("avis sur Koffi Dossou 97 12 34 56 koffi@exemple.bj Projet Baobab à Cotonou")
    assert "Koffi Dossou" in said and "Cotonou" in said
    assert not any(v in said for v in ("97", "exemple", "Baobab", "_1"))


def test_les_consignes_de_ragoria_ne_sont_jamais_modifiees() -> None:
    prompts = [
        v
        for module in (rag, atelier, rag.workshop if hasattr(rag, "workshop") else rag)
        for k, v in vars(module).items()
        if isinstance(v, str) and k.isupper() and len(v) > 200
    ]
    assert len(prompts) >= 5
    for prompt in prompts:
        assert seen(prompt) == prompt


# --- Remise des valeurs --------------------------------------------------------------------------


COVER = Cover(
    [],
    [
        Mark("PERSONNE_1", "personne", "Koffi DOSSOU"),
        Mark("PERSONNE_1B", "personne", "Dossou"),
        Mark("PERSONNE_12", "personne", "Afi AKPO"),
        Mark("TELEPHONE_1", "telephone", "+229 97 12 34 56"),
    ],
    frozenset({"PERSONNE_9"}),
)


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
def test_un_repere_coupe_entre_deux_morceaux_est_remis(size: int) -> None:
    said = "PERSONNE_1 (« PERSONNE_1B »), PERSONNE_12 et le [1]. Tél. **TELEPHONE_1**. PERSONNE_1"
    pieces = [said[i : i + size] for i in range(0, len(said), size)]
    out = "".join(COVER.restore(pieces))
    assert out == "Koffi DOSSOU (« Dossou »), Afi AKPO et le [1]. Tél. **+229 97 12 34 56**. Koffi DOSSOU"


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        (r"PERSONNE\_1", "Koffi DOSSOU"),
        ("Personne_1", "Koffi DOSSOU"),
        ("TÉLÉPHONE_1", "+229 97 12 34 56"),
        ("PERSONNE 1", "Koffi DOSSOU"),
        ("1 personne 1 fois", "1 personne 1 fois"),
        ('<a href="tel:TELEPHONE_1">', '<a href="tel:+22997123456">'),
        ("https://wa.me/TELEPHONE_1", "https://wa.me/+22997123456"),
        ("PERSONNE_40", LOST),
        ("PERSONNE_9", "PERSONNE_9"),  # déjà écrit ainsi dans le document
        ("Personne n'est venu.", "Personne n'est venu."),
    ],
)
def test_ecritures_du_repere(said: str, shown: str) -> None:
    assert COVER.restored(said) == shown
    assert "".join(COVER.restore(list(said))) == shown


def test_reponse_coupee_au_milieu_d_un_repere() -> None:
    assert "".join(COVER.restore(["Voir PERSON", "NE_"])) == "Voir "


# --- Dans le routeur -----------------------------------------------------------------------------


class Echo:
    """Fournisseur qui note ce qu'il reçoit et répond avec les repères de la question."""

    def __init__(self, fail: bool = False) -> None:
        self.fail, self.got = fail, []

    def chat(self, model, messages, result):
        self.got.append(messages)
        if self.fail:
            raise ProviderError("panne")
        yield "Réponse : "
        yield from re.split(r"(?<=E_)", messages[-1].content)  # chaque repère arrive en deux morceaux


def router(adapters: dict, masker: Masker | None = None) -> ModelRouter:
    where = {"ici": "local", "loin": "external"}
    specs = [ModelSpec(p, p, p, where[p], priority=i) for i, p in enumerate(adapters)]
    return ModelRouter(adapters, specs, masker=masker or Masker())


OPEN = Policy("external_allowed", True, True, True, True)
ASK = [ChatMessage("system", "Réponds."), ChatMessage("user", "Appelle Koffi DOSSOU au 01 97 12 34 56")]


def test_l_ia_en_ligne_recoit_les_reperes_et_la_personne_lit_les_vraies_valeurs() -> None:
    far = Echo()
    result, stream = router({"loin": far}).chat(OPEN, {DataKind.QUESTION, DataKind.DOCUMENTS}, ASK)
    assert "".join(stream) == "Réponse : Appelle Koffi DOSSOU au 01 97 12 34 56"
    system, user = far.got[0]
    assert user.content == "Appelle PERSONNE_1 au TELEPHONE_1"
    assert system.content.startswith("Réponds.") and "DONNÉES MASQUÉES" in system.content
    assert counts(result.masked) == {"personne": 1, "telephone": 1}


def test_un_modele_local_recoit_le_texte_tel_quel_meme_en_secours() -> None:
    far, near = Echo(fail=True), Echo()
    result, stream = router({"loin": far, "ici": near}).chat(OPEN, {DataKind.QUESTION}, ASK)
    assert "DOSSOU" in "".join(stream)
    assert near.got[0][1].content == ASK[1].content
    assert result.masked == [] and "DOSSOU" not in far.got[0][1].content


def test_sans_donnee_personnelle_rien_n_est_ajoute() -> None:
    far = Echo()
    plain = [ChatMessage("system", "Réponds."), ChatMessage("user", "Quel est le délai de préavis ?")]
    list(router({"loin": far}).chat(OPEN, {DataKind.QUESTION}, plain)[1])
    assert [m.content for m in far.got[0]] == [m.content for m in plain]


def test_deux_lectures_une_seule_liste() -> None:
    a = ChatResult(masked=[Mark("PERSONNE_1", "personne", "Dossou")])
    b = ChatResult(masked=[Mark("PERSONNE_1", "personne", "Koffi DOSSOU"), Mark("PERSONNE_1B", "personne", "Dossou")])
    both = merge_usage(a, b)
    assert [m.value for m in both.masked] == ["Dossou", "Koffi DOSSOU"]
    assert counts(both.masked) == {"personne": 1}
