# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une raison d'échec devient un code (ADR-0136).

La phrase d'une erreur dit tout à la personne qui la lit, mais elle peut citer un fichier ou une adresse. Le code ne dit
que la cause : il se compte, s'écrit au journal et se transmet à l'équipe sans rien révéler.
"""

from __future__ import annotations

import re

# Du plus précis au plus vague : la première tournure reconnue donne le code.
_REASONS = tuple(
    (code, re.compile(pattern, re.IGNORECASE))
    for code, pattern in (
        ("ocr_absent", r"ocr désactivé"),
        ("sans_texte", r"aucun texte|sans texte"),
        ("abime_ou_protege", r"abîmé ou protégé|chiffré ou corrompu"),
        ("mot_de_passe", r"mot de passe|password|encrypt|chiffré|protégé"),
        ("quota", r"quota|limite du jour|too many requests|\b429\b"),
        ("essai_termine", r"essai .{0,40}terminé"),
        ("licence_finie", r"licence .{0,60}(?:date de fin|expirée)"),
        ("acces_refuse", r"authentification|accès refusé|permission|denied|forbidden|unauthori[sz]ed|\b40[13]\b"),
        ("disque_plein", r"disque (?:est )?plein|no space left|errno 28"),
        ("memoire", r"memoryerror|out of memory|mémoire"),
        ("trop_gros", r"trop (?:volumineu|lourd|gros|longue?)|too (?:large|long)|taux de compression|\b413\b"),
        ("format", r"non pris en charge|format ancien|unsupported"),
        ("injoignable", r"injoignable|débranché|ne répond pas|time\s?d?\s?out|connect|network|réseau|\b50[0-4]\b"),
        ("introuvable", r"introuvable|not found|n'existe plus|\b404\b"),
        ("conversion", r"\btika\b"),
        ("interrompue", r"interrompu|interrupted"),
        ("abime", r"illisible|abîmé|corromp|corrupt|endommag|invalid|damaged|broken|not a (?:zip|pdf|word)|\beof\b"),
    )
)


def reason(said: str | None) -> str:
    """Code d'une raison d'échec, sans rien garder de la phrase ; ``autre`` si elle n'est pas reconnue."""
    return next((code for code, pattern in _REASONS if pattern.search(said or "")), "autre")
