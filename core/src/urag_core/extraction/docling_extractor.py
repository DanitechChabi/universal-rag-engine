"""Extracteur fondé sur Docling (ADR-0017).

Deux modes :

- ``complet`` : modèle de mise en page, TableFormer et OCR RapidOCR (moteur ONNX).
  Les modèles sont lus dans un dossier local (``artifacts_path``) : aucun
  téléchargement à l'exécution. Préparation, une fois à l'installation ::

      docling-tools models download layout tableformer rapidocr \\
          --rapidocr-backend-lang onnxruntime:fr -o /chemin/des/modeles

- ``leger`` : aucun modèle. Les PDF sont lus par le pipeline natif de Docling
  (texte et pages, sans titres ni tableaux) ; les pages sans texte sont signalées
  pour l'étape OCR. Les formats Office, HTML, CSV et Markdown gardent leur
  structure dans les deux modes.

Docling n'est importé qu'à la construction du convertisseur : ``urag_core`` reste
importable sans la dépendance facultative ``urag-core[docling]``.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .base import ExtractionError, UnsupportedFormatError
from .models import Block, BlockKind, ExtractedDocument, PageInfo, Table


class ExtractionMode(StrEnum):
    COMPLET = "complet"
    LEGER = "leger"


# Types MIME lus sans modèle (lecteurs déclaratifs de Docling), dans les deux modes.
_MIME_SANS_MODELE: dict[str, str] = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "XLSX",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PPTX",
    "text/html": "HTML",
    "application/xhtml+xml": "HTML",
    "text/csv": "CSV",
    "text/markdown": "MD",
}
_MIME_PDF = "application/pdf"
# Images : uniquement en mode complet (il faut l'OCR).
_MIME_IMAGES = frozenset(
    {"image/png", "image/jpeg", "image/tiff", "image/bmp", "image/webp"}
)

# Étiquettes Docling -> nature du bloc. Les en-têtes et pieds de page sont exclus
# (ils répètent du bruit sur chaque page) ; les illustrations n'ont pas de texte.
_KIND_BY_LABEL: dict[str, BlockKind] = {
    "title": BlockKind.TITLE,
    "section_header": BlockKind.HEADING,
    "text": BlockKind.PARAGRAPH,
    "paragraph": BlockKind.PARAGRAPH,
    "reference": BlockKind.PARAGRAPH,
    "handwritten_text": BlockKind.PARAGRAPH,
    "key_value_region": BlockKind.PARAGRAPH,
    "list_item": BlockKind.LIST_ITEM,
    "table": BlockKind.TABLE,
    "document_index": BlockKind.TABLE,
    "caption": BlockKind.CAPTION,
    "footnote": BlockKind.FOOTNOTE,
    "code": BlockKind.CODE,
    "formula": BlockKind.FORMULA,
}


def _normalise_mime(mime: str) -> str:
    return mime.split(";", 1)[0].strip().lower()


@dataclass(frozen=True, slots=True)
class DoclingConfig:
    """Réglages de l'extracteur. Voir ``from_env`` pour les variables."""

    mode: ExtractionMode = ExtractionMode.COMPLET
    artifacts_path: Path | None = None
    num_threads: int = 4
    device: str = "auto"  # auto | cpu | cuda | mps
    document_timeout: float | None = None  # secondes, par document
    max_num_pages: int | None = None
    max_file_size: int | None = None  # octets
    table_mode: str = "accurate"  # accurate | fast
    ocr_lang: tuple[str, ...] = ("fr",)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> DoclingConfig:
        """Lit ``URAG_EXTRACTION_MODE``, ``URAG_DOCLING_ARTIFACTS_PATH``,
        ``URAG_DOCLING_THREADS``, ``URAG_DOCLING_DEVICE``,
        ``URAG_DOCLING_TIMEOUT_SECONDS`` et ``URAG_DOCLING_MAX_PAGES``.

        Sans ``URAG_EXTRACTION_MODE``, le mode suit ``URAG_MODE`` : ``leger`` en
        desktop, ``complet`` sinon.
        """
        e = os.environ if env is None else env
        mode_txt = e.get("URAG_EXTRACTION_MODE") or (
            "leger" if e.get("URAG_MODE") == "desktop" else "complet"
        )
        try:
            mode = ExtractionMode(mode_txt.strip().lower())
        except ValueError as exc:
            raise ValueError(
                f"URAG_EXTRACTION_MODE invalide : {mode_txt!r} (complet | leger)"
            ) from exc
        artifacts = e.get("URAG_DOCLING_ARTIFACTS_PATH")
        timeout = e.get("URAG_DOCLING_TIMEOUT_SECONDS")
        max_pages = e.get("URAG_DOCLING_MAX_PAGES")
        return cls(
            mode=mode,
            artifacts_path=Path(artifacts) if artifacts else None,
            num_threads=int(e.get("URAG_DOCLING_THREADS", "4")),
            device=e.get("URAG_DOCLING_DEVICE", "auto"),
            document_timeout=float(timeout) if timeout else None,
            max_num_pages=int(max_pages) if max_pages else None,
        )


class DoclingExtractor:
    """Implémente ``Extractor`` avec Docling.

    Le convertisseur (et les modèles en mode complet) est construit au premier
    usage puis réutilisé : créer un extracteur par processus de traitement.
    """

    name = "docling"

    def __init__(self, config: DoclingConfig | None = None) -> None:
        self.config = config or DoclingConfig()
        if self.config.mode is ExtractionMode.COMPLET:
            path = self.config.artifacts_path
            if path is None or not path.is_dir():
                # Fermé par défaut : pas de téléchargement implicite depuis un
                # serveur client.
                raise ExtractionError(
                    "Mode complet : dossier des modèles Docling absent "
                    f"({path or 'URAG_DOCLING_ARTIFACTS_PATH non défini'}). "
                    "Le préparer avec « docling-tools models download layout "
                    "tableformer rapidocr --rapidocr-backend-lang onnxruntime:fr "
                    "-o <dossier> », ou passer en mode léger."
                )
        self._converter: Any = None
        self._lock = threading.Lock()

    # -- Interface Extractor ------------------------------------------------

    def supports(self, mime: str) -> bool:
        m = _normalise_mime(mime)
        if m in _MIME_SANS_MODELE or m == _MIME_PDF:
            return True
        return m in _MIME_IMAGES and self.config.mode is ExtractionMode.COMPLET

    def extract(self, path: Path, mime: str) -> ExtractedDocument:
        m = _normalise_mime(mime)
        if not self.supports(m):
            raise UnsupportedFormatError(
                f"Format non pris en charge par Docling en mode "
                f"{self.config.mode.value} : {m}"
            )
        path = Path(path)
        if not path.is_file():
            raise ExtractionError(f"Fichier introuvable : {path}")

        from docling.datamodel.base_models import ConversionStatus

        kwargs: dict[str, Any] = {"raises_on_error": False}
        if self.config.max_num_pages is not None:
            kwargs["max_num_pages"] = self.config.max_num_pages
        if self.config.max_file_size is not None:
            kwargs["max_file_size"] = self.config.max_file_size

        try:
            result = self._get_converter().convert(path, **kwargs)
        except Exception as exc:  # erreurs de lecture internes à Docling
            raise ExtractionError(f"Échec de l'extraction de {path.name} : {exc}") from exc

        errors = tuple(
            str(getattr(err, "error_message", err)) for err in (result.errors or [])
        )
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            detail = "; ".join(errors) or result.status.value
            raise ExtractionError(f"Échec de l'extraction de {path.name} : {detail}")

        warnings = list(errors)
        if result.status is ConversionStatus.PARTIAL_SUCCESS:
            warnings.insert(0, "extraction partielle")
        return self._to_extracted(result.document, tuple(warnings))

    # -- Construction du convertisseur -----------------------------------------

    def _get_converter(self) -> Any:
        with self._lock:
            if self._converter is None:
                self._converter = self._build_converter()
            return self._converter

    def _build_converter(self) -> Any:
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.document_converter import DocumentConverter
        except ImportError as exc:  # pragma: no cover - dépend de l'installation
            raise ExtractionError(
                "Docling n'est pas installé : installer « urag-core[docling] »."
            ) from exc

        allowed = [InputFormat[f] for f in sorted(set(_MIME_SANS_MODELE.values()))]
        allowed.append(InputFormat.PDF)
        if self.config.mode is ExtractionMode.COMPLET:
            allowed.append(InputFormat.IMAGE)
            format_options = self._options_complet(InputFormat)
        else:
            format_options = self._options_leger(InputFormat)
        return DocumentConverter(allowed_formats=allowed, format_options=format_options)

    def _accelerator(self) -> Any:
        from docling.datamodel.accelerator_options import AcceleratorOptions

        return AcceleratorOptions(num_threads=self.config.num_threads, device=self.config.device)

    def _options_leger(self, InputFormat: Any) -> dict[Any, Any]:
        from docling.datamodel.pipeline_options import NativePdfPipelineOptions
        from docling.document_converter import NativePdfFormatOption

        options = NativePdfPipelineOptions(
            accelerator_options=self._accelerator(),
            document_timeout=self.config.document_timeout,
            generate_page_images=False,
            generate_picture_images=False,
            enable_remote_services=False,
            allow_external_plugins=False,
        )
        return {InputFormat.PDF: NativePdfFormatOption(pipeline_options=options)}

    def _options_complet(self, InputFormat: Any) -> dict[Any, Any]:
        from docling.datamodel.pipeline_options import (
            PdfPipelineOptions,
            RapidOcrOptions,
            TableFormerMode,
            TableStructureOptions,
        )
        from docling.document_converter import ImageFormatOption, PdfFormatOption

        options = PdfPipelineOptions(
            artifacts_path=self.config.artifacts_path,
            accelerator_options=self._accelerator(),
            document_timeout=self.config.document_timeout,
            enable_remote_services=False,
            allow_external_plugins=False,
            do_ocr=True,
            ocr_options=RapidOcrOptions(backend="onnxruntime", lang=list(self.config.ocr_lang)),
            do_table_structure=True,
            table_structure_options=TableStructureOptions(
                do_cell_matching=True,
                mode=TableFormerMode(self.config.table_mode),
            ),
        )
        return {
            InputFormat.PDF: PdfFormatOption(pipeline_options=options),
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
        }

    # -- Conversion vers le modèle normalisé ----------------------------------

    def _to_extracted(self, doc: Any, warnings: tuple[str, ...]) -> ExtractedDocument:
        blocks: list[Block] = []
        headings: list[tuple[int, str]] = []  # pile (niveau, titre)
        pages_with_text: set[int] = set()

        for item, _depth in doc.iterate_items():
            label = getattr(getattr(item, "label", None), "value", None)
            kind = _KIND_BY_LABEL.get(label or "")
            if kind is None:
                continue
            page = next((p.page_no for p in getattr(item, "prov", None) or []), None)

            table: Table | None = None
            level: int | None = None
            if kind is BlockKind.TABLE:
                table = self._table(item, doc)
                if table is None:
                    continue
                text = table.markdown
            else:
                text = (getattr(item, "text", "") or "").strip()
                if not text:
                    continue

            if kind is BlockKind.TITLE:
                level = 0
            elif kind is BlockKind.HEADING:
                level = int(getattr(item, "level", 1) or 1)

            # Contexte : titres englobants, hors titre courant.
            if level is not None:
                while headings and headings[-1][0] >= level:
                    headings.pop()
            path = tuple(t for _, t in headings)
            blocks.append(Block(kind, text, page, path, level, table))
            if level is not None:
                headings.append((level, text))
            if page is not None:
                pages_with_text.add(page)

        pages = tuple(
            PageInfo(number=n, has_text=n in pages_with_text) for n in sorted(doc.pages)
        )
        return ExtractedDocument(
            blocks=tuple(blocks),
            pages=pages,
            extractor=self.name,
            extractor_version=_docling_version(),
            mode=self.config.mode.value,
            warnings=warnings,
        )

    @staticmethod
    def _table(item: Any, doc: Any) -> Table | None:
        data = getattr(item, "data", None)
        grid = getattr(data, "grid", None) or []
        rows = tuple(tuple((cell.text or "").strip() for cell in row) for row in grid)
        if not any(any(c for c in r) for r in rows):
            return None
        header_rows = 0
        for row in grid:
            if row and all(getattr(c, "column_header", False) for c in row):
                header_rows += 1
            else:
                break
        markdown = item.export_to_markdown(doc=doc).strip()
        return Table(rows=rows, header_rows=header_rows, markdown=markdown)


def _docling_version() -> str:
    try:
        return version("docling")
    except PackageNotFoundError:  # pragma: no cover
        return "inconnue"
