# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ce que Ragoria sait de l'ordinateur où il est installé (ADR-0095) : où sont les papiers de la personne, quels
disques existent, quels dossiers ne regardent pas Ragoria.

La plupart des gens ne savent pas « ajouter une source ». Ils savent que leurs papiers sont dans
Téléchargements ou sur le Bureau : Ragoria va voir, compte, et propose.
"""

from __future__ import annotations

import os
import string
import sys
import time
from pathlib import Path

from urag_connector_local_files import DEFAULT_EXTENSIONS, IGNORED_DIRS, excluded_folders, is_ignored_name, online_only

COUNT_MAX = 5000  # au-delà, le compte exact n'aide plus à choisir
COUNT_SECONDS = 1.2  # par dossier : l'écran d'accueil ne doit pas attendre un disque lent
KINDS = {
    "pdf": (".pdf",),
    "word": (".docx", ".doc", ".rtf", ".odt"),
    "excel": (".xlsx", ".xls", ".csv", ".ods"),
    "powerpoint": (".pptx", ".ppt", ".odp"),
    "photos": (".png", ".jpg", ".jpeg", ".tif", ".tiff"),
    "textes": (".txt", ".md", ".html", ".htm", ".eml"),
}
_KIND_OF = {ext: kind for kind, exts in KINDS.items() for ext in exts}

# Dossiers connus de Windows (documentation Microsoft, KNOWNFOLDERID) : ils peuvent avoir été déplacés sur un
# autre disque ou dans OneDrive, leur nom ne suffit donc pas.
_KNOWN = {
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "telechargements": "374DE290-123F-4565-9164-39C4925E467B",
    "bureau": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
}
_NAMES = {
    "documents": ("Documents",),
    "telechargements": ("Downloads", "Téléchargements"),
    "bureau": ("Desktop", "Bureau"),
}
_CLOUDS = {"onedrive": "OneDrive", "dropbox": "Dropbox", "googledrive": "Google Drive", "nextcloud": "Nextcloud"}


def _windows_folder(guid: str) -> Path | None:
    import ctypes
    import uuid
    from ctypes import wintypes

    raw = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    out = wintypes.LPWSTR()
    shell, ole = ctypes.windll.shell32, ctypes.windll.ole32  # type: ignore[attr-defined]
    if shell.SHGetKnownFolderPath(ctypes.byref(raw), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value) if out.value else None
    finally:
        ole.CoTaskMemFree(ctypes.cast(out, ctypes.c_void_p))


def known_folders(home: Path | None = None) -> list[tuple[str, Path]]:
    """Où les gens rangent leurs papiers : dossiers habituels, puis espaces synchronisés. Ceux qui existent."""
    home = home or Path.home()
    found: list[tuple[str, Path]] = []
    for kind, guid in _KNOWN.items():
        path = _windows_folder(guid) if sys.platform == "win32" else None
        if path is None or not path.is_dir():
            path = next((home / n for n in _NAMES[kind] if (home / n).is_dir()), None)
        if path is not None:
            found.append((kind, path))
    for kind, name in _CLOUDS.items():
        path = home / name
        if kind == "onedrive" and os.environ.get("OneDrive"):  # noqa: SIM112 - nom fixé par Windows
            path = Path(os.environ["OneDrive"])  # noqa: SIM112
        if path.is_dir():
            found.append((kind, path))
    # Un dossier déjà contenu dans un autre de la liste serait lu deux fois (Documents dans OneDrive).
    resolved = [(k, p, p.resolve()) for k, p in found]
    return [
        (k, p) for k, p, r in resolved
        if not any(r != other and r.is_relative_to(other) for _, _, other in resolved)
    ]  # fmt: skip


def drives() -> list[Path]:
    """Racines des disques présents : une personne range souvent ses papiers sur D: ou une clé USB."""
    if sys.platform == "win32":
        return [p for letter in string.ascii_uppercase[2:] if (p := Path(f"{letter}:\\")).exists()]
    return [Path.home(), *(p for p in (Path("/media"), Path("/mnt")) if p.is_dir())]


def private_folders(data: Path) -> list[Path]:
    """Jamais lus : Windows, les logiciels, leurs réglages, et les données de Ragoria."""
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")
    found = [Path(os.environ[n]) for n in names if os.environ.get(n)] if sys.platform == "win32" else []
    return [data, *found]


def survey(folder: Path) -> dict:
    """Compte ce que Ragoria saurait lire dans un dossier, sans rien ouvrir et sans dépasser une seconde."""
    counts: dict[str, int] = {}
    total, cloud, newest, complete = 0, 0, 0.0, True
    never, deadline = excluded_folders(), time.monotonic() + COUNT_SECONDS
    root = folder.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in IGNORED_DIRS and not d.startswith(".") and (here / d) not in never
        ]  # fmt: skip
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext not in DEFAULT_EXTENSIONS or is_ignored_name(name):
                continue
            try:
                st = os.stat(os.path.join(dirpath, name))
            except OSError:
                continue
            if online_only(st):  # resté dans le cloud : Ragoria ne le téléchargera pas
                cloud += 1
                continue
            total += 1
            newest = max(newest, st.st_mtime)
            kind = _KIND_OF.get(ext, "textes")
            counts[kind] = counts.get(kind, 0) + 1
        if total >= COUNT_MAX or time.monotonic() > deadline:
            complete = False
            break
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
    return {"count": total, "complete": complete, "cloud": cloud, "kinds": dict(top), "newest": newest or None}


class Poste:
    """Donné à l'API par le lanceur : l'API ne connaît l'ordinateur que par cet objet."""

    def __init__(self, data: Path, home: Path | None = None) -> None:
        self.data = data
        self.home = home

    def folders(self) -> list[dict]:
        out = []
        for kind, path in known_folders(self.home):
            try:
                found = survey(path)
            except OSError:
                continue
            if found["count"]:
                out.append({"kind": kind, "name": path.name or str(path), "path": str(path), **found})
        return out

    survey = staticmethod(survey)
