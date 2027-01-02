# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les fenêtres vues par Windows lui-même, pour l'essai de l'installateur et de l'application (ADR-0141).

    python -I tools/fenetres.py appuyer PROCESSUS BOUTON SECONDES
    python -I tools/fenetres.py tient PROCESSUS
    python -I tools/fenetres.py cachee PROCESSUS

``appuyer`` attend, parmi les fenêtres visibles de ce processus, un bouton actif dont le texte commence ainsi, puis
l'actionne ; sortie 1 s'il n'apparaît pas, avec la liste des boutons vus. Les outils d'accessibilité de PowerShell 7 ne
reconnaissent pas ceux d'un installateur. ``tient`` : une fenêtre est ouverte, et aucune ne déborde de l'écran, ni sous
la barre des tâches. ``cachee`` : aucune fenêtre n'est montrée (lancement avec Windows).
"""

from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Callable, Iterator
from ctypes import wintypes

WM_COMMAND, WM_GETTEXT, IF_IT_ANSWERS = 0x0111, 0x000D, 0x0002
EACH = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def listed(walk: Callable, *parent: wintypes.HWND) -> list[wintypes.HWND]:
    found: list[wintypes.HWND] = []
    walk(*parent, EACH(lambda window, _: found.append(wintypes.HWND(window)) or True), wintypes.LPARAM(0))
    return found


def windows(user32, process: int) -> Iterator[wintypes.HWND]:
    for window in listed(user32.EnumWindows):
        owner, edge = wintypes.DWORD(), wintypes.RECT()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        user32.GetWindowRect(window, ctypes.byref(edge))
        # Une fenêtre transparente de quelques pixels sert au programme à recevoir ses messages : personne ne la voit.
        seen = max(edge.right - edge.left, edge.bottom - edge.top) > 50
        if owner.value == process and seen and user32.IsWindowVisible(window):
            yield window


def buttons(user32, process: int) -> list[tuple[wintypes.HWND, str]]:
    """Boutons visibles et actifs des fenêtres de ce processus, avec leur texte."""
    found = []
    for window in windows(user32, process):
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


class Screen(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.DWORD),
        ("whole", wintypes.RECT),
        ("room", wintypes.RECT),  # sans la barre des tâches
        ("flags", wintypes.DWORD),
    )


def hidden(process: int) -> bool:
    shown = len(list(windows(ctypes.WinDLL("user32"), process)))
    print(f"{shown} fenêtre(s) montrée(s)", flush=True)
    return shown == 0


def fits(process: int) -> bool:
    user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    user32.SetProcessDPIAware()  # de vrais pixels, comme ceux de l'écran
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    seen = []
    for window in windows(user32, process):
        edge, screen = wintypes.RECT(), Screen(size=ctypes.sizeof(Screen))
        # Le bord visible : agrandie, une fenêtre déclare quelques pixels hors de l'écran que personne ne voit.
        if dwm.DwmGetWindowAttribute(window, 9, ctypes.byref(edge), ctypes.sizeof(edge)) != 0:
            user32.GetWindowRect(window, ctypes.byref(edge))
        user32.GetMonitorInfoW(wintypes.HMONITOR(user32.MonitorFromWindow(window, 2)), ctypes.byref(screen))
        here = (edge.left, edge.top, edge.right, edge.bottom)
        room = (screen.room.left, screen.room.top, screen.room.right, screen.room.bottom)
        inside = all(a >= b for a, b in zip(here[:2], room[:2], strict=True))
        inside = inside and all(a <= b for a, b in zip(here[2:], room[2:], strict=True))
        print(f"fenêtre {here}, place disponible {room} : {'tient' if inside else 'DÉBORDE'}", flush=True)
        seen.append(inside)
    return bool(seen) and all(seen)


if __name__ == "__main__":
    action, number, *more = sys.argv[1:]
    actions = {"appuyer": lambda p: press(p, more[0], float(more[1])), "tient": fits, "cachee": hidden}
    sys.exit(0 if actions[action](int(number)) else 1)
