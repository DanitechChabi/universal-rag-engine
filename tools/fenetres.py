# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Appuie sur un bouton d'une fenêtre Windows, comme le ferait une personne : l'essai de l'installateur (ADR-0141).

    python -I tools/fenetres.py PROCESSUS BOUTON SECONDES

Attend, parmi les fenêtres visibles de ce processus, un bouton actif dont le texte commence ainsi, puis l'actionne.
Sortie 1 s'il n'apparaît pas, avec la liste des boutons vus. Les boutons sont demandés à Windows lui-même : les outils
d'accessibilité de PowerShell 7 ne reconnaissent pas ceux d'un installateur.
"""

from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Callable
from ctypes import wintypes

WM_COMMAND, WM_GETTEXT, IF_IT_ANSWERS = 0x0111, 0x000D, 0x0002
EACH = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def listed(walk: Callable, *parent: wintypes.HWND) -> list[wintypes.HWND]:
    found: list[wintypes.HWND] = []
    walk(*parent, EACH(lambda window, _: found.append(wintypes.HWND(window)) or True), wintypes.LPARAM(0))
    return found


def buttons(user32, process: int) -> list[tuple[wintypes.HWND, str]]:
    """Boutons visibles et actifs des fenêtres de ce processus, avec leur texte."""
    found = []
    for window in listed(user32.EnumWindows):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value != process or not user32.IsWindowVisible(window):
            continue
        for child in listed(user32.EnumChildWindows, window):
            kind, label = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
            done = wintypes.LPARAM()
            user32.GetClassNameW(child, kind, 200)
            if kind.value == "Button" and user32.IsWindowVisible(child) and user32.IsWindowEnabled(child):
                user32.SendMessageTimeoutW(
                    child, WM_GETTEXT, wintypes.WPARAM(200), label, IF_IT_ANSWERS, 2000, ctypes.byref(done)
                )
                found.append((child, label.value.replace("&", "")))
    return found


def press(process: int, name: str, seconds: float) -> bool:
    user32 = ctypes.WinDLL("user32")
    user32.GetParent.restype = wintypes.HWND
    deadline, seen = time.monotonic() + seconds, []
    while time.monotonic() < deadline:
        seen = buttons(user32, process)
        for button, label in seen:
            if label.startswith(name):
                number = wintypes.WPARAM(user32.GetDlgCtrlID(button))
                user32.PostMessageW(wintypes.HWND(user32.GetParent(button)), WM_COMMAND, number, button)
                print(f"bouton « {label} » actionné", flush=True)
                return True
        time.sleep(0.5)
    print(f"bouton « {name} » absent après {seconds:.0f} s ; vus : {[label for _, label in seen]}", flush=True)
    return False


if __name__ == "__main__":
    sys.exit(0 if press(int(sys.argv[1]), sys.argv[2], float(sys.argv[3])) else 1)
