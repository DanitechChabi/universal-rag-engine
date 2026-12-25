"""Extraction : texte, structure et pages d'un document (ARCHITECTURE.md §3)."""

from .base import ExtractionError, Extractor, UnsupportedFormatError
from .docling_extractor import DoclingConfig, DoclingExtractor, ExtractionMode
from .models import Block, BlockKind, ExtractedDocument, PageInfo, Table

__all__ = [
    "Block",
    "BlockKind",
    "DoclingConfig",
    "DoclingExtractor",
    "ExtractedDocument",
    "ExtractionError",
    "ExtractionMode",
    "Extractor",
    "PageInfo",
    "Table",
    "UnsupportedFormatError",
]
