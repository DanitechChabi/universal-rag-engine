# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La place des mots d'une page scannée, gardée à la lecture (ADR-0147).

Le moteur qui lit un scan sait où se trouve chaque mot. L'oublier obligeait à relire la page, plusieurs secondes, chaque
fois que quelqu'un voulait voir la preuve, et à y renoncer sur un ordinateur à court de mémoire. Environ quatre
kilo-octets par page, à côté du texte déjà gardé, avec les mêmes droits. Un fichier modifié depuis sa lecture ne
correspond plus : rien n'est surligné d'après l'ancien.
"""

from __future__ import annotations

import hashlib
import json
import uuid
import zlib
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection


def remember(conn: Connection, document_id: uuid.UUID, digest: bytes, page: int, words: list[list]) -> None:
    """Garde les mots d'une page (``page_image.on_grid``) pour ce contenu précis du document."""
    if not words:
        return
    packed = zlib.compress(json.dumps(words, ensure_ascii=False, separators=(",", ":")).encode(), 6)
    conn.execute(
        text("""
        INSERT INTO page_words (org_id, document_id, sha256, page, words)
        SELECT d.org_id, d.id, :h, :n, :w FROM documents d WHERE d.id = :d AND d.deleted_at IS NULL AND NOT d.excluded
        ON CONFLICT (document_id, sha256, page) DO UPDATE SET words = EXCLUDED.words"""),
        {"d": document_id, "h": digest, "n": page, "w": packed},
    )


def kept(conn: Connection, document_id: uuid.UUID, page: int) -> dict[bytes, bytes]:
    """Les mots gardés de cette page, par contenu du fichier. À ouvrir avec ``of_file``."""
    rows = conn.execute(
        text("SELECT sha256, words FROM page_words WHERE document_id = :d AND page = :n"), {"d": document_id, "n": page}
    )
    return {bytes(r.sha256): bytes(r.words) for r in rows}


def of_file(words: dict[bytes, bytes], path: Path) -> list[list]:
    """Les mots de ce fichier-là, ou rien s'il a changé depuis sa lecture."""
    packed = words.get(digest_of(path)) if words else None
    return json.loads(zlib.decompress(packed)) if packed else []


def digest_of(path: Path) -> bytes:
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").digest()


def forget(conn: Connection, document_ids: list[uuid.UUID]) -> None:
    """Documents retirés : leurs mots partent avec eux."""
    conn.execute(
        text("DELETE FROM page_words WHERE document_id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": [str(i) for i in document_ids]},
    )


def keep_current(conn: Connection, document_id: uuid.UUID) -> None:
    """Après une lecture : seuls restent les mots du contenu qui répond aujourd'hui."""
    conn.execute(
        text("""
        DELETE FROM page_words w WHERE w.document_id = :d AND NOT EXISTS (
            SELECT 1 FROM documents d JOIN document_versions v ON v.id = d.current_version_id
            WHERE d.id = :d AND d.deleted_at IS NULL AND v.sha256 = w.sha256)"""),
        {"d": document_id},
    )


def tidy(conn: Connection) -> None:
    """Chaque jour : rien ne reste d'un document retiré ou exclu, quel que soit le chemin par lequel il l'a été."""
    conn.execute(
        text("""
        DELETE FROM page_words w USING documents d
        WHERE d.id = w.document_id AND (d.deleted_at IS NOT NULL OR d.excluded)""")
    )
