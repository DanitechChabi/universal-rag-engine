# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Sur batterie, les longues lectures attendent le courant (ADR-0151).

Étudier les documents d'une personne occupe le processeur pendant des heures : de quoi vider un portable en une heure ou
deux. Là où le courant coupe chaque jour, c'est la batterie dont elle a besoin pour finir sa journée. Sur batterie,
Ragoria lit donc ce qu'elle vient d'ajouter et les documents courts, qui répondent aussitôt par leurs mots ; les pages
scannées et l'étude du sens attendent. L'écran le dit, et la personne peut décider de continuer, jusqu'à la réserve.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import NamedTuple

log = logging.getLogger("urag.desktop")

RESERVE = 20  # pour cent : en dessous, la batterie est gardée pour le travail de la personne, même si elle a dit oui


class Releve(NamedTuple):
    """Ce que Windows dit de l'alimentation : branché ou non, et la charge si elle est connue."""

    branche: bool = True
    charge: int | None = None


def lire() -> Releve:
    """Un ordinateur sans batterie, ou dont Windows ne sait rien, est tenu pour branché : il lit comme avant."""
    if os.name != "nt":
        return Releve()
    import ctypes
    from ctypes import wintypes

    class Etat(ctypes.Structure):  # SYSTEM_POWER_STATUS
        _fields_ = [
            ("secteur", ctypes.c_ubyte),  # 0 : débranché ; 1 : branché ; 255 : inconnu
            ("batterie", ctypes.c_ubyte),  # 128 : aucune batterie ; 255 : inconnue
            ("charge", ctypes.c_ubyte),  # 0 à 100 ; 255 : inconnue
            ("economiseur", ctypes.c_ubyte),
            ("reste", wintypes.DWORD),
            ("plein", wintypes.DWORD),
        ]

    etat = Etat()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetSystemPowerStatus.argtypes = (ctypes.POINTER(Etat),)
    if not kernel.GetSystemPowerStatus(ctypes.byref(etat)):
        return Releve()
    return Releve(etat.secteur != 0 or bool(etat.batterie & 128), etat.charge if etat.charge <= 100 else None)


class Courant:
    """Faut-il garder la batterie ? Demandé avant chaque tâche et entre deux pages : la réponse suit le câble."""

    def __init__(self, lire: Callable[[], Releve] = lire) -> None:
        self._lire = lire
        self._continuer = False

    def _releve(self) -> Releve:
        try:
            releve = self._lire()
        except Exception:  # noqa: BLE001 - dans le doute, Ragoria lit comme avant
            log.exception("alimentation inconnue")
            self._lire = Releve
            return Releve()
        if releve.branche:
            self._continuer = False  # la prochaine coupure reposera la question
        return releve

    def etat(self) -> dict | None:
        """``None`` : tout se lit. Sinon, ce que l'écran en dit."""
        branche, charge = self._releve()
        basse = charge is not None and charge < RESERVE
        if branche or (self._continuer and not basse):
            return None
        return {"charge": charge, "low": basse}

    def a_garder(self) -> bool:
        return self.etat() is not None

    def continuer(self) -> None:
        """La personne préfère que ses documents soient étudiés : sa batterie, sa décision. Vaut pour cette coupure."""
        self._continuer = True
