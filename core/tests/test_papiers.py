# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Comprendre un papier » (ADR-0090) : relevé établi sans modèle, avec la phrase exacte du papier."""

from datetime import date

import pytest
from urag_core.papiers import alert_level, amounts, deadlines, letter_date, warning_signs

LETTRE = """Société Béninoise d'Énergie
Cotonou, le 3 décembre 2026

Objet : facture impayée

Madame, Monsieur,

Sauf erreur de notre part, la facture n° 45-2210 d'un montant de 45 500 FCFA reste impayée. Nous vous prions de
régler cette somme avant le 15 janvier 2027. Passé ce délai, votre compteur sera coupé.

Vous pouvez contester cette facture dans un délai de trente (30) jours à compter de la réception de la présente.

Votre abonnement expire le 31/03/2027.
"""


def test_dates_dans_l_ordre_du_calendrier_avec_leur_phrase():
    found = deadlines(LETTRE)
    assert [(d.kind, d.date, d.estimated) for d in found] == [
        ("reponse", date(2027, 1, 2), True),
        ("paiement", date(2027, 1, 15), False),
        ("expiration", date(2027, 3, 31), False),
    ]
    assert found[1].phrase == "Nous vous prions de régler cette somme avant le 15 janvier 2027."
    assert found[0].days == 30
    for d in found:
        assert d.phrase in LETTRE.replace("\n", " ").replace("  ", " ")


def test_date_du_papier():
    assert letter_date(LETTRE) == date(2026, 12, 3)
    assert letter_date("Date : 04/11/2026\nFacture") == date(2026, 11, 4)
    assert letter_date("Aucune date ici") is None


@pytest.mark.parametrize(
    ("phrase", "kind", "when"),
    [
        ("Date limite de paiement : 28/02/2027", "paiement", date(2027, 2, 28)),
        ("Vous êtes convoqué au commissariat le lundi 1er mars 2027 à 9 heures.", "rendez_vous", date(2027, 3, 1)),
        ("Passeport valable jusqu'au 12-08-2030.", "expiration", date(2030, 8, 12)),
        ("Dossier à déposer au plus tard le 5 mai 2027.", "reponse", date(2027, 5, 5)),
        ("Date d'expiration : 2028-06-30", "expiration", date(2028, 6, 30)),
        ("Please pay before 15 March 2027.", "paiement", date(2027, 3, 15)),
    ],
)
def test_formes_de_dates(phrase, kind, when):
    (found,) = deadlines(phrase)
    assert (found.kind, found.date) == (kind, when)


def test_une_date_ordinaire_n_est_pas_une_echeance():
    assert deadlines("Votre courrier du 12 mars 2026 nous est bien parvenu. Né le 4 mai 1985 à Parakou.") == []
    assert deadlines("Référence 45/13/2026, avant le 45/13/2026.") == []


def test_delai_sans_date_de_lettre_ni_evenement_connu():
    (found,) = deadlines("Le logement est rendu dans un délai de 15 jours après la fin des travaux.")
    assert found.date is None and found.days == 15 and not found.estimated


def test_annee_absente_prochaine_date_apres_la_lettre():
    (found,) = deadlines("Porto-Novo, le 20 décembre 2026\n\nMerci de répondre avant le 10 janvier.")
    assert found.date == date(2027, 1, 10)


def test_sommes():
    found = amounts(LETTRE + "\nFrais de relance : 1.500 FCFA\nNet à payer : 47 000 FCFA")
    assert [a.text for a in found][0] == "47 000 FCFA"
    assert {a.text for a in found} == {"47 000 FCFA", "45 500 FCFA", "1.500 FCFA"}
    assert amounts("Le capital de la société est de 10 000 000 FCFA.") == []


ARNAQUE = """MINISTÈRE DES FINANCES
Félicitations, vous avez gagné la somme de 25 000 000 FCFA à la loterie internationale.
Pour débloquer votre gain, réglez les frais de dossier de 85 000 FCFA par Western Union.
Envoyez-nous aussi votre code secret Mobile Money. N'en parlez à personne.
Contact : tresor.ministere@gmail.com
"""


def test_signes_d_arnaque_avec_leur_phrase():
    signs = warning_signs(ARNAQUE)
    assert {s.code for s in signs} == {
        "gain",
        "frais_avance",
        "paiement_insolite",
        "code_secret",
        "silence",
        "adresse_gratuite",
    }
    assert alert_level(signs) == "attention"
    assert next(s for s in signs if s.code == "silence").phrase == "N'en parlez à personne."


def test_une_vraie_lettre_ne_declenche_rien():
    assert warning_signs(LETTRE) == []
    assert alert_level([]) == "rien"
    conseil = "Votre banque vous rappelle : ne communiquez jamais votre code secret à qui que ce soit."
    assert warning_signs(conseil) == []


def test_signe_leger_seul_a_verifier():
    signs = warning_signs("Loyer de janvier : à régler par MTN MoMo au 01 97 00 00 00.")
    assert [s.code for s in signs] == ["numero_mobile"]
    assert alert_level(signs) == "verifier"


def test_photo_phrase_coupee_par_un_blanc():
    """La lecture d'une photo laisse souvent une ligne vide au milieu d'une phrase : le délai doit rester entier."""
    papier = (
        "Cotonou, le 16 décembre 2026\n\nVous pouvez contester cette facture par écrit dans un délai de\n\n"
        "15 jours à compter de sa réception.\n\nLe service clientèle"
    )
    (d,) = deadlines(papier)
    assert (d.kind, d.days, d.date, d.estimated) == ("reponse", 15, date(2026, 12, 31), True)
    assert "délai de 15 jours" in d.phrase


def test_signe_montre_la_phrase_plutot_que_le_titre():
    papier = "LOTERIE INTERNATIONALE\n\nVous avez gagné la somme de 25 000 000 FCFA."
    assert [s.phrase for s in warning_signs(papier)] == ["Vous avez gagné la somme de 25 000 000 FCFA."]
