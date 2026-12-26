# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Quand Ragoria ne peut pas démarrer : dire ce qui se passe en mots simples, et quoi faire (ADR-0095).

Un message technique ne sert à personne sur cet écran. Le détail reste au journal, pour qui veut le lire.
"""

from __future__ import annotations

import errno
import sys
from datetime import datetime
from pathlib import Path

MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip


class StartupError(RuntimeError):
    """Panne déjà expliquée. ``action`` : geste proposé par l'écran de démarrage (« restore » ou rien)."""

    def __init__(self, message: str, action: str | None = None, label: str | None = None) -> None:
        super().__init__(message)
        self.action = action
        self.label = label


def day(moment: datetime) -> str:
    return f"{'1er' if moment.day == 1 else moment.day} {MONTHS[moment.month - 1]}"


def _chain(e: BaseException | None):
    while e is not None:
        yield e
        e = e.__cause__ or e.__context__


def disk_full(e: BaseException) -> bool:
    codes = {errno.ENOSPC}
    if isinstance(e, OSError) and (e.errno in codes or getattr(e, "winerror", None) in (39, 112)):
        return True
    said = str(e).lower()
    return "no space left" in said or "espace insuffisant sur le disque" in said or "not enough space" in said


def explain(error: BaseException, data: Path) -> dict[str, str | None]:
    """Champs de l'évènement « error » : ``message`` (lisible par tous), ``action`` et ``label`` du bouton."""
    chain = list(_chain(error))
    known = next((e for e in chain if isinstance(e, StartupError)), None)
    if known is not None:
        return {"message": str(known), "action": known.action, "label": known.label}
    if any(disk_full(e) for e in chain):
        return _say("Le disque est plein. Libérez au moins 2 Go (corbeille, téléchargements), puis réessayez. "
                    "Vos documents et vos conversations sont intacts.")  # fmt: skip
    if any(isinstance(e, FileNotFoundError) and "binaire" in str(e) for e in chain):
        return _say("Un composant de Ragoria a disparu. Un antivirus l'a peut-être mis en quarantaine. Réinstallez "
                    "Ragoria par-dessus : vos documents et vos conversations sont conservés.")  # fmt: skip
    if any(isinstance(e, PermissionError) for e in chain):
        where = "Windows" if sys.platform == "win32" else "Le système"
        return _say(f"{where} refuse à Ragoria l'accès à son propre dossier ({data}). Un antivirus ou une autre "
                    "session le bloque peut-être. Redémarrez l'ordinateur, puis réessayez.")  # fmt: skip
    if any(isinstance(e, TimeoutError) for e in chain):
        return _say("Le démarrage prend trop de temps : l'ordinateur est sans doute très occupé. Fermez quelques "
                    "applications, puis réessayez.")  # fmt: skip
    if "administrative permissions" in str(error):  # édition du Store seulement (ADR-0118)
        return _say("Ragoria ne peut pas s'ouvrir en tant qu'administrateur. Fermez-le, puis ouvrez-le normalement, "
                    "depuis le menu Démarrer.")  # fmt: skip
    if isinstance(error, RuntimeError) and str(error).startswith(("Téléchargement", "Espace disque", "Préparation")):
        return _say(str(error))  # messages du lanceur, déjà lisibles
    return _say("Ragoria n'a pas pu démarrer. Réessayez ; si cela se répète, redémarrez l'ordinateur. Le détail est "
                "dans le journal, utile à la personne qui vous aide.")  # fmt: skip


def _say(message: str) -> dict[str, str | None]:
    return {"message": message, "action": None, "label": None}
