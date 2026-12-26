# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mention de propriété (ADR-0119) : présente partout, posée une seule fois, sans casser les scripts."""

from tools import mention_propriete as m


def test_chaque_fichier_source_porte_la_mention():
    manquants = [str(f.relative_to(m.RACINE)) for f in m.fichiers() if f.is_file() and not m.a_la_mention(m.lire(f))]
    assert not manquants, "lancer : python tools/mention_propriete.py\n" + "\n".join(manquants)


def test_la_ligne_d_execution_reste_premiere():
    assert m.ajouter("#!/bin/sh\necho ok\n", ".sh").splitlines() == ["#!/bin/sh", m.DIESE, "echo ok"]


def test_la_mention_n_est_posee_qu_une_fois():
    une = m.ajouter("const a = 1;\n", ".ts")
    assert m.ajouter(une, ".ts") == une


def test_le_code_de_tiers_garde_sa_licence():
    assert not [f for f in m.fichiers() if "swagger" in f.as_posix()]
