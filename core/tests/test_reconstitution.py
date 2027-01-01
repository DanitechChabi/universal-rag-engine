# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Reconstitution signalée du texte mal reconnu (ADR-0046)."""

from urag_core.rag import RECONSTRUCTION_RULE, SYSTEM_PROMPT, guard_reconstructions, strip_reconstructions


def test_reconstitution_de_mots_gardee():
    texte = "Le dossier doit être ⟦transmis au⟧ service juridique [2]."
    assert guard_reconstructions(texte) == texte


def test_valeurs_jamais_devinees():
    texte = "Le montant est de ⟦4 812 000⟧ FCFA, signé le ⟦12 mars 2024⟧ par ⟦Kouassi⟧ [1]."
    assert guard_reconstructions(texte) == "Le montant est de ⟦illisible⟧ FCFA, signé le ⟦illisible⟧ par ⟦Kouassi⟧ [1]."


def test_reglage_desactive_retire_les_reconstitutions():
    texte = "Le dossier doit être ⟦transmis⟧ au service [2]."
    assert strip_reconstructions(texte) == "Le dossier doit être au service [2]."


def test_consigne():
    assert "⟦" not in SYSTEM_PROMPT
    assert "⟦illisible⟧" in RECONSTRUCTION_RULE and "jamais un chiffre" in RECONSTRUCTION_RULE
