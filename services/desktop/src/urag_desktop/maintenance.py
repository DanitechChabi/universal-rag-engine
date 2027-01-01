# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Sauvegardes du poste (ADR-0095) : une par semaine sans rien demander, une autre dès qu'on la demande.

Sur un serveur, c'est ``backup.sh`` qui s'en charge. Sur un ordinateur personnel, personne ne le ferait :
Ragoria le fait seul, garde les trois dernières, et les remet lui-même si la base ne s'ouvre plus.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text

from .doctor import disk_full

log = logging.getLogger("urag.desktop")
EVERY = timedelta(days=7)
KEPT = 3
RETRY_S = 6 * 3600


def dumps(folder: Path) -> list[Path]:
    """Sauvegardes présentes, de la plus ancienne à la plus récente (date dans le nom)."""
    return sorted(p for p in folder.glob("urag-*.dump") if p.stat().st_size > 0)


def dump_date(path: Path) -> datetime:
    try:
        return datetime.strptime(path.stem.removeprefix("urag-"), "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


class Maintenance(threading.Thread):
    def __init__(self, superuser: str, folder: Path, backup: Callable[[], Path], every_s: float = 60) -> None:
        super().__init__(name="entretien", daemon=True)
        self.superuser = superuser
        self.folder = folder
        self.backup = backup
        self.every_s = every_s
        self.stopping = threading.Event()
        self.not_before = 0.0  # après un échec, la sauvegarde de la semaine attend quelques heures

    def run(self) -> None:
        try:
            self.forget_interrupted()
        except Exception:  # noqa: BLE001
            log.exception("historique des sauvegardes illisible")
        while not self.stopping.wait(self.every_s):
            try:
                self.turn()
            except Exception:  # noqa: BLE001 - une sauvegarde manquée ne doit jamais gêner la personne
                log.exception("sauvegarde automatique en échec ; nouvel essai plus tard")

    def forget_interrupted(self) -> None:
        """Une sauvegarde « en cours » au démarrage a été coupée : la garder ainsi interdirait la suivante."""
        engine = create_engine(self.superuser)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("""UPDATE backups SET status = 'failed', finished_at = now(),
                                     error = 'Interrompue par l''arrêt de Ragoria.' WHERE status = 'running'""")
                )
        finally:
            engine.dispose()

    def turn(self, now: datetime | None = None) -> str | None:
        """Un passage : sauvegarde demandée à l'écran, sinon celle de la semaine. Renvoie ce qui a été fait."""
        engine = create_engine(self.superuser)
        try:
            with engine.begin() as conn:
                asked = conn.execute(text("SELECT id, org_id FROM backups WHERE status = 'requested'")).all()
                if asked:
                    conn.execute(text("UPDATE backups SET status = 'running', started_at = now() "
                                      "WHERE status = 'requested'"))  # fmt: skip
                used = conn.execute(text("SELECT EXISTS (SELECT 1 FROM documents) OR "
                                         "EXISTS (SELECT 1 FROM conversations)")).scalar_one()  # fmt: skip
            if not asked:
                last = dumps(self.folder)
                if time.monotonic() < self.not_before:
                    return None
                if not used or (last and (now or datetime.now(UTC)) - dump_date(last[-1]) < EVERY):
                    return None
            target, error = None, None
            try:
                target = self.backup()
            except Exception as e:  # noqa: BLE001 - noté dans l'historique, avec un message lisible
                log.exception("sauvegarde en échec")
                error = "Le disque est plein." if disk_full(e) else "La copie de la base s'est interrompue."
                self.not_before = time.monotonic() + RETRY_S
            self._write(engine, asked, target, error)
            if error:
                return "failed"
            return "manual" if asked else "scheduled"
        finally:
            engine.dispose()

    def _write(self, engine, asked, target: Path | None, error: str | None) -> None:
        done = {"st": "failed" if error else "succeeded", "l": target.name if target else "",
                "z": target.stat().st_size if target else None, "e": error}  # fmt: skip
        with engine.begin() as conn:
            if asked:
                conn.execute(text("""UPDATE backups SET status = :st, location = :l, size_bytes = :z, error = :e,
                                     finished_at = now() WHERE status = 'running'"""), done)  # fmt: skip
            else:
                conn.execute(text("""INSERT INTO backups
                                         (org_id, kind, status, location, size_bytes, error, finished_at)
                                     SELECT id, 'scheduled', :st, :l, :z, :e, now() FROM organizations"""),
                             done)  # fmt: skip
