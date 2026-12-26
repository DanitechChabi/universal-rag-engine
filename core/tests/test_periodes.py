# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Questions sur plusieurs périodes : décomposition et place garantie à chaque période (ADR-0044)."""

from __future__ import annotations

import uuid

import pytest
from urag_core.retrieval import Passage, cover
from urag_core.retrieval.periodes import periods_in, sub_queries


@pytest.mark.parametrize(
    ("question", "attendu"),
    [
        (
            "Comparez le taux brut de dégradation du portefeuille des IMF à fin juin 2025 et à fin décembre 2025.",
            [
                "Comparez le taux brut de dégradation du portefeuille des IMF à fin juin 2025.",
                "Comparez le taux brut de dégradation du portefeuille des IMF à fin décembre 2025.",
            ],
        ),
        (
            "Comment ont évolué les dépôts au quatrième trimestre 2024 et au quatrième trimestre 2025 ?",
            [
                "Comment ont évolué les dépôts au quatrième trimestre 2024 ?",
                "Comment ont évolué les dépôts au quatrième trimestre 2025 ?",
            ],
        ),
        (
            "Évolution du résultat net 2023, 2024 et 2025",
            ["Évolution du résultat net 2023", "Évolution du résultat net 2024", "Évolution du résultat net 2025"],
        ),
        (
            "Compare credit growth in Q1 2024 vs Q1 2025",
            ["Compare credit growth in Q1 2024", "Compare credit growth Q1 2025"],
        ),
        ("Nombre d'IMF en décembre 2024 et en décembre 2024", []),  # une seule période, répétée
    ],
)
def test_une_sous_requete_par_periode(question, attendu):
    assert sub_queries(question) == attendu


@pytest.mark.parametrize(
    "question",
    [
        "Quel est le loyer mensuel du bail ?",
        "Quel est le loyer en 2025 ?",
        "Le bail court du 1er janvier 2024 au 31/12/2026",  # l'année d'une date chiffrée n'est pas une période
        "Échéances 2026-03-01 et 2027-03-01",
        "Référence CTR-2024-0153 et CTR-2025-0001",
        "Résultats 2020, 2021, 2022, 2023 et 2024",  # plus de 4 périodes : question trop large, inchangée
    ],
)
def test_pas_de_decomposition(question):
    assert sub_queries(question) == []


def test_periodes_reconnues():
    q = "fin juin 2025, T3 2024, premier semestre 2023, end of December 2022 et mi-2021"
    assert [m.group(0) for m in periods_in(q)] == [
        "fin juin 2025",
        "T3 2024",
        "premier semestre 2023",
        "end of December 2022",
        "mi-2021",
    ]


def _p(name: str) -> Passage:
    return Passage(
        uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), name, uuid.uuid4(), "s", name, 1, 1, (), "1", 0.1, ("dense",)
    )


def test_chaque_periode_garde_une_place_en_tete():
    a, b, c, d, e = (_p(x) for x in "abcde")
    # Reclassement : a, b, c, d, e ; la meilleure trouvaille de la 2e période (e) était en dernier.
    out = cover([a, b, c, d, e], [[b.chunk_id], [uuid.uuid4(), e.chunk_id]])
    assert [p.title for p in out] == ["a", "b", "e", "c", "d"]


def test_rien_n_est_ajoute():
    a, b = _p("a"), _p("b")
    absent = uuid.uuid4()  # passage retiré par le contrôle des droits : jamais réintroduit
    assert cover([a, b], [[absent], [b.chunk_id]]) == [a, b]
    assert cover([], [[absent]]) == []
