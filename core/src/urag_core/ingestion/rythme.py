# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le rythme d'une lecture (ADR-0145) : ce qui peut déjà répondre d'abord, et rien à refaire après un arrêt.

- ``Pace`` : ce que le travailleur sait pendant qu'un document se lit. Il note où l'on en est et interrompt une longue
  lecture quand une personne attend, ou quand Ragoria se ferme.
- ``ScannedPages`` : les pages scannées déjà reconnues. Une lecture interrompue, même par une coupure de courant,
  reprend à la page suivante.
"""

from __future__ import annotations

import logging
import uuid
from typing import Protocol

from sqlalchemy import text

from .. import page_words
from ..ocr import OcrPage
from ..page_image import on_grid
from ..storage import Database

log = logging.getLogger(__name__)


class Pace(Protocol):
    deep: bool  # lecture longue, déjà remise une fois derrière les courtes

    def step(self, share: float, gained: bool) -> None:
        """Part déjà faite (0 à 1) ; ``gained`` : du travail vient d'être gardé. Lève ``Paused`` pour interrompre."""

    def others(self) -> bool:
        """D'autres documents attendent leur première lecture."""


class Gone(Exception):
    """Document retiré pendant sa lecture : rien ne sert de la finir."""


class ScannedPages:
    """Mémoire des pages reconnues d'un contenu précis, par un moteur précis (``extraction.PageMemory``)."""

    def __init__(
        self, db: Database, org_id: uuid.UUID, document_id: uuid.UUID, digest: bytes, engine: str, pace: Pace
    ) -> None:
        self._db, self._org_id, self._pace = db, org_id, pace
        self._key = {"d": document_id, "h": digest, "e": engine}
        self._known: dict[int, OcrPage] | None = None

    def known(self, page: int) -> OcrPage | None:
        if self._known is None:
            with self._db.org(self._org_id) as conn:
                rows = conn.execute(
                    text("""SELECT page, text, confidence, read_online FROM page_readings
                            WHERE document_id = :d AND sha256 = :h AND engine = :e"""),
                    self._key,
                ).all()
            self._known = {r.page: OcrPage(r.text, round(r.confidence, 3), r.read_online) for r in rows}
            if rows:
                log.info("document %s : %s page(s) déjà reconnue(s), reprises", self._key["d"], len(rows))
        return self._known.get(page)

    def keep(self, page: int, read: OcrPage) -> None:
        with self._db.org(self._org_id) as conn:
            there = conn.execute(
                text("""
                INSERT INTO page_readings (org_id, document_id, sha256, engine, page, text, confidence, read_online)
                SELECT d.org_id, d.id, :h, :e, :n, :t, :c, :r FROM documents d
                WHERE d.id = :d AND d.deleted_at IS NULL AND NOT d.excluded
                ON CONFLICT (document_id, sha256, engine, page) DO UPDATE SET text = EXCLUDED.text RETURNING page"""),
                {
                    **self._key,
                    "n": page,
                    "t": read.text.replace("\x00", ""),
                    "c": min(max(read.confidence, 0.0), 1.0),
                    "r": read.read_online,
                },
            ).scalar_one_or_none()
            if there is not None:  # pour surligner la preuve sans relire la page (ADR-0147)
                page_words.remember(conn, self._key["d"], self._key["h"], page, on_grid(read.places))
        if there is None:
            raise Gone

    def step(self, share: float, gained: bool) -> None:
        self._pace.step(share, gained)
