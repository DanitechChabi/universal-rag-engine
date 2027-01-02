# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ragoria laisse passer les autres logiciels quand il lit (ADR-0144).

Lire les papiers d'une personne occupe tous les cœurs, parfois des heures le premier jour. À priorité égale, son
traitement de texte et son navigateur ralentiraient d'autant. Pendant une lecture, le programme passe donc derrière
eux : il prend tout ce qui est libre, et rend la place dès qu'un autre en a besoin. Une question posée à Ragoria, ou
une page qu'on lui demande, le remet à égalité le temps de répondre.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

log = logging.getLogger("urag.desktop")

EGALITE, DERRIERE = 0x20, 0x4000  # NORMAL_PRIORITY_CLASS, BELOW_NORMAL_PRIORITY_CLASS


def regler(classe: int) -> None:
    """Priorité de ce programme. Hors de Windows, la baisser est souvent sans retour : rien n'est touché."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), classe):
        log.warning("priorité inchangée : erreur %s de Windows", ctypes.get_last_error())


class Discretion:
    """Derrière les autres logiciels tant qu'une lecture est en cours et que personne n'attend de réponse."""

    def __init__(self, regler: Callable[[int], None] = regler) -> None:
        self._regler = regler
        self._lock = threading.Lock()
        self._lectures = self._demandes = 0
        self._classe = EGALITE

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
        with self._lock:
            self._lectures += lectures
            self._demandes += demandes
            classe = DERRIERE if self._lectures and not self._demandes else EGALITE
            if classe != self._classe:
                self._classe = classe
                self._regler(classe)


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
