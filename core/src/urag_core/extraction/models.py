"""Modèle normalisé d'un document extrait, indépendant de l'extracteur utilisé.

Le reste du cœur (découpage, citations) ne manipule que ces types : aucun type
propre à Docling ou à une autre bibliothèque n'en sort.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class BlockKind(StrEnum):
    """Nature d'un bloc de contenu."""

    TITLE = "title"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    CAPTION = "caption"
    FOOTNOTE = "footnote"
    CODE = "code"
    FORMULA = "formula"


@dataclass(frozen=True, slots=True)
class Table:
    """Tableau restitué cellule par cellule.

    ``rows`` contient toutes les lignes, en-têtes compris ; ``header_rows`` indique
    combien de lignes du début sont des en-têtes. ``markdown`` sert au texte du
    fragment, ``rows`` aux traitements structurés.
    """

    rows: tuple[tuple[str, ...], ...]
    header_rows: int
    markdown: str

    @property
    def num_rows(self) -> int:
        return len(self.rows)

    @property
    def num_cols(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass(frozen=True, slots=True)
class Block:
    """Élément de contenu dans l'ordre de lecture.

    ``page`` vaut ``None`` pour les formats sans pagination (DOCX, HTML…).
    ``heading_path`` donne les titres englobants, du plus général au plus précis,
    pour que chaque fragment garde son contexte.
    """

    kind: BlockKind
    text: str
    page: int | None
    heading_path: tuple[str, ...] = ()
    level: int | None = None
    table: Table | None = None


@dataclass(frozen=True, slots=True)
class PageInfo:
    """Page d'un document paginé. ``has_text`` faux ⇒ OCR à demander."""

    number: int
    has_text: bool


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """Résultat d'une extraction."""

    blocks: tuple[Block, ...]
    pages: tuple[PageInfo, ...]
    extractor: str
    extractor_version: str
    mode: str
    warnings: tuple[str, ...] = field(default=())

    @property
    def page_count(self) -> int | None:
        """Nombre de pages, ``None`` si le format n'est pas paginé."""
        return len(self.pages) or None

    @property
    def pages_needing_ocr(self) -> tuple[int, ...]:
        """Numéros des pages sans texte extractible (scans, images)."""
        return tuple(p.number for p in self.pages if not p.has_text)

    @property
    def tables(self) -> tuple[Table, ...]:
        return tuple(b.table for b in self.blocks if b.table is not None)

    @property
    def text(self) -> str:
        """Texte complet, blocs séparés par une ligne vide."""
        return "\n\n".join(b.text for b in self.blocks)
