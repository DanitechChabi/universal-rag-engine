# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mémoire encore libre, avant un travail qui en demande beaucoup et qui peut attendre (ADR-0133)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

CGROUP, PROC = Path("/sys/fs/cgroup"), Path("/proc/meminfo")


def _windows() -> int | None:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]  # fmt: skip

    status = Status(dwLength=ctypes.sizeof(Status))
    ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
    return status.ullAvailPhys if ok else None


def _container() -> int | None:
    """Ce qu'il reste au conteneur (cgroup v2) ; le cache de fichiers compte comme libre, le système le reprend."""
    try:
        limit = (CGROUP / "memory.max").read_text().strip()
        if limit == "max":
            return None
        cache = re.search(r"^inactive_file (\d+)$", (CGROUP / "memory.stat").read_text(), re.MULTILINE)
        used = int((CGROUP / "memory.current").read_text()) - (int(cache[1]) if cache else 0)
        return max(0, int(limit) - used)
    except (OSError, ValueError):
        return None


def _machine() -> int | None:
    try:
        found = re.search(r"^MemAvailable:\s+(\d+) kB$", PROC.read_text(), re.MULTILINE)
    except OSError:
        return None
    return int(found[1]) * 1024 if found else None


def free_memory() -> int | None:
    """En octets ; ``None`` si le système ne le dit pas."""
    if sys.platform == "win32":
        return _windows()
    known = [n for n in (_container(), _machine()) if n is not None]
    return min(known) if known else None
