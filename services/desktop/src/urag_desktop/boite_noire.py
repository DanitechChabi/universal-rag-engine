# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Boîte noire du mode hébergé : après un arrêt brutal, dire quand il a eu lieu et dans quel état était la machine.

Un hébergeur arrête une application qui dépasse sa mémoire ou son disque sans lui laisser le temps d'écrire. Le lanceur
note donc son état toutes les vingt secondes, dans un seul petit fichier ; un arrêt normal l'efface. S'il existe encore
au démarrage suivant, l'arrêt a été brutal et la console le raconte. Aucun nom de document, aucun compte.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger("urag.desktop")
EVERY_S = 20
CGROUP = Path("/sys/fs/cgroup")


def _number(path: Path) -> int | None:
    try:
        value = int(path.read_text())
    except (OSError, ValueError):
        return None
    return value if value < 1 << 50 else None  # « aucune limite » selon les systèmes


def _memory() -> tuple[int | None, int | None]:
    """Mémoire occupée et limite du conteneur (cgroup v2 puis v1), sans le cache de fichiers, que le système reprend."""
    for used, limit, stat, cache in (
        ("memory.current", "memory.max", "memory.stat", "inactive_file"),
        ("memory/memory.usage_in_bytes", "memory/memory.limit_in_bytes", "memory/memory.stat", "total_inactive_file"),
    ):
        if (now := _number(CGROUP / used)) is not None:
            try:
                found = re.search(rf"^{cache} (\d+)$", (CGROUP / stat).read_text(), re.MULTILINE)
            except OSError:
                found = None
            return now - (int(found[1]) if found else 0), _number(CGROUP / limit)
    try:  # hébergeur sans cgroup visible : au moins ce processus
        pages = int(Path("/proc/self/statm").read_text().split()[1])
    except (OSError, ValueError, IndexError):
        return None, None
    return pages * os.sysconf("SC_PAGE_SIZE"), None


class BlackBox:
    def __init__(self, data: Path) -> None:
        self.data, self.file = data, data / "logs" / "dernier-etat.json"
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="boite-noire", daemon=True)

    def note(self) -> dict:
        used, limit = _memory()
        mb = lambda n: None if n is None else round(n / 1_048_576)  # noqa: E731
        state = {
            "heure": datetime.now(UTC).isoformat(timespec="seconds"),
            "memoire_mo": mb(used),
            "memoire_limite_mo": mb(limit),
            "disque_libre_mo": mb(shutil.disk_usage(self.data).free),
        }
        part = self.file.with_suffix(".part")
        part.write_text(json.dumps(state), encoding="utf-8")
        part.replace(self.file)
        return state

    def previous(self) -> dict | None:
        """État noté juste avant un arrêt brutal ; ``None`` après un arrêt normal ou au premier démarrage."""
        try:
            state = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    def start(self) -> None:
        if (last := self.previous()) is not None:
            log.warning("arrêt brutal la dernière fois : dernier état connu", extra={"etat": last})
        self._thread.start()

    def _run(self) -> None:
        while True:
            try:
                self.note()
            except OSError as e:  # disque plein : c'est justement ce qu'il faut savoir
                log.warning("boîte noire : %s", e.strerror)
            if self._stop.wait(EVERY_S):
                return

    def close(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)  # une note en cours ne doit pas réapparaître après l'effacement
        self.file.unlink(missing_ok=True)
