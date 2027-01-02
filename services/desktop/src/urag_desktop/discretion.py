# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ragoria laisse passer les autres logiciels quand il lit (ADR-0144).

Lire les papiers d'une personne occupe tous les cœurs, parfois des heures le premier jour. À priorité égale, son
traitement de texte et son navigateur ralentiraient d'autant. Pendant une lecture, Ragoria :

- passe derrière les autres logiciels : il prend ce qui est libre, et rend la place dès qu'un autre en a besoin ;
- ne garde que la moitié des cœurs tant que quelqu'un se sert de l'ordinateur. Passer derrière ne suffit pas : deux
  calculs menés sur un même cœur se freinent l'un l'autre, quelle que soit leur priorité.

Une question posée à Ragoria, ou une page qu'on lui demande, lui rend toute la place le temps de répondre.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import NamedTuple

log = logging.getLogger("urag.desktop")


class Place(NamedTuple):
    """Ce que Ragoria prend de l'ordinateur : sa priorité face aux autres logiciels, et tous les cœurs ou la moitié."""

    priorite: int
    moitie: bool = False


EGALITE = Place(0x20)  # NORMAL_PRIORITY_CLASS
DERRIERE = Place(0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
MOITIE = Place(0x4000, moitie=True)
SERVI_DEPUIS_MS = 60_000  # une touche ou la souris depuis moins d'une minute : quelqu'un s'en sert
PLEIN_ECRAN = (2, 3, 4)  # SHQueryUserNotificationState : film, jeu ou présentation, regardés sans rien toucher


def moitie_des_coeurs(masque: int) -> int:
    """La seconde moitié des processeurs d'un masque. Les deux fils d'un même cœur se suivent : ils restent ensemble.
    Sur les processeurs récents, la seconde moitié contient les cœurs économes ; les rapides restent aux autres."""
    rangs = [i for i in range(masque.bit_length()) if masque >> i & 1]
    return sum(1 << i for i in rangs[(len(rangs) + 1) // 2 :]) or masque


def regler(place: Place) -> None:
    """Donne cette place à ce programme. Hors de Windows, baisser sa priorité est souvent sans retour : rien n'est
    touché."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    masque = ctypes.c_size_t
    kernel.GetProcessAffinityMask.argtypes = (wintypes.HANDLE, ctypes.POINTER(masque), ctypes.POINTER(masque))
    kernel.SetProcessAffinityMask.argtypes = (wintypes.HANDLE, masque)
    nous, ici, tous = kernel.GetCurrentProcess(), masque(), masque()
    fait = kernel.SetPriorityClass(nous, place.priorite)
    # Plus de 64 processeurs : ``tous`` vaut zéro, et il y a de la place pour tout le monde.
    if fait and kernel.GetProcessAffinityMask(nous, ctypes.byref(ici), ctypes.byref(tous)) and tous.value:
        voulu = moitie_des_coeurs(tous.value) if place.moitie else tous.value
        fait = voulu == ici.value or kernel.SetProcessAffinityMask(nous, voulu)
    if not fait:
        log.warning("place inchangée : erreur %s de Windows", ctypes.get_last_error())


def quelqu_un() -> bool:
    """Une personne se sert-elle de l'ordinateur en ce moment ? Seul le temps écoulé depuis la dernière touche ou le
    dernier mouvement est lu : jamais ce qui est tapé, ni dans quel logiciel."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class Derniere(ctypes.Structure):
        _fields_ = [("taille", wintypes.UINT), ("instant", wintypes.DWORD)]

    derniere = Derniere(ctypes.sizeof(Derniere), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(derniere)):
        return False
    if (ctypes.windll.kernel32.GetTickCount() - derniere.instant) & 0xFFFFFFFF < SERVI_DEPUIS_MS:
        return True
    ecran = ctypes.c_int()
    lu = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(ecran)) == 0
    return lu and ecran.value in PLEIN_ECRAN


class Discretion:
    """Règle la place de Ragoria : en retrait tant qu'une lecture est en cours et que personne n'attend de réponse."""

    RELEVE_S = 1.0

    def __init__(
        self, regler: Callable[[Place], None] = regler, quelqu_un: Callable[[], bool] | None = quelqu_un
    ) -> None:
        self._regler, self._quelqu_un = regler, quelqu_un
        self._lock = threading.Condition()
        self._lectures = self._demandes = 0
        self._servi = False
        self._place = EGALITE
        self._veille: threading.Thread | None = None

    @contextmanager
    def lecture(self) -> Iterator[None]:
        self._compter(lectures=1)
        try:
            yield
        finally:
            self._compter(lectures=-1)

    @contextmanager
    def demande(self) -> Iterator[None]:
        self._compter(demandes=1)
        try:
            yield
        finally:
            self._compter(demandes=-1)

    def _compter(self, lectures: int = 0, demandes: int = 0) -> None:
        servi = lectures > 0 and self._present()
        with self._lock:
            self._lectures += lectures
            self._demandes += demandes
            if lectures > 0:
                self._servi = servi
                if self._veille is None and self._quelqu_un is not None:
                    self._veille = threading.Thread(target=self._veiller, name="discretion", daemon=True)
                    self._veille.start()
                self._lock.notify()
            self._appliquer()

    def _present(self) -> bool:
        try:
            return self._quelqu_un is not None and self._quelqu_un()
        except Exception:  # noqa: BLE001 - dans le doute, la lecture passe derrière mais garde tous les cœurs
            log.exception("présence inconnue")
            self._quelqu_un = None
            return False

    def _appliquer(self) -> None:
        place = EGALITE if self._demandes or not self._lectures else MOITIE if self._servi else DERRIERE
        if place != self._place:
            self._place = place
            self._regler(place)

    def _veiller(self) -> None:
        """Une lecture dure : la personne part, revient. Relevé à chaque seconde, seulement pendant qu'on lit."""
        while self._quelqu_un is not None:
            servi = self._present()
            with self._lock:
                self._servi = servi
                self._appliquer()
                self._lock.wait(self.RELEVE_S if self._lectures else None)


class Egalite:
    """Autour de l'API : une demande de la personne compte jusqu'à la fin de sa réponse, écrite mot après mot comprise.

    Les simples relèves de l'écran (GET) ne comptent pas : elles reviennent sans cesse, même quand la personne
    travaille ailleurs. Une page à dessiner, si : quelqu'un la regarde se faire.
    """

    def __init__(self, app, discretion: Discretion) -> None:
        self.app, self.discretion = app, discretion

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and (scope["method"] not in ("GET", "HEAD", "OPTIONS") or "/page" in scope["path"]):
            with self.discretion.demande():
                await self.app(scope, receive, send)
        else:
            await self.app(scope, receive, send)
