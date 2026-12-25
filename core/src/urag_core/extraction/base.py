"""Interface commune des extracteurs."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from .models import ExtractedDocument


class ExtractionError(Exception):
    """L'extraction a échoué : le document passe en erreur, avec ce message."""


class UnsupportedFormatError(ExtractionError):
    """Le format n'est pas pris en charge par cet extracteur (ou dans ce mode)."""


@runtime_checkable
class Extractor(Protocol):
    """Extrait texte, structure et pages d'un fichier local."""

    name: str

    def supports(self, mime: str) -> bool:
        """Vrai si ce type MIME est pris en charge dans la configuration courante."""
        ...

    def extract(self, path: Path, mime: str) -> ExtractedDocument:
        """Extrait le document. Lève ``ExtractionError`` en cas d'échec."""
        ...
