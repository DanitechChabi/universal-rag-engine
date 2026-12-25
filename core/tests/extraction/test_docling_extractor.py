"""Tests de l'extracteur Docling (TESTING.md §2, ligne « Extraction »)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("docling")

from urag_core.extraction import (  # noqa: E402
    BlockKind,
    DoclingConfig,
    DoclingExtractor,
    ExtractionError,
    ExtractionMode,
    Extractor,
    UnsupportedFormatError,
)

from .conftest import TABLEAU  # noqa: E402

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
PDF = "application/pdf"


@pytest.fixture(scope="module")
def leger() -> DoclingExtractor:
    return DoclingExtractor(DoclingConfig(mode=ExtractionMode.LEGER))


def test_respecte_l_interface(leger: DoclingExtractor) -> None:
    assert isinstance(leger, Extractor)


# -- Formats Office et HTML : structure complète, sans modèle ----------------


def test_docx_titres_et_contexte(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "rapport.docx", DOCX)

    titres = [(b.level, b.text) for b in doc.blocks if b.level is not None]
    assert titres == [
        (0, "Rapport annuel 2025"),
        (1, "1. Activités"),
        (2, "1.1 Versements"),
        (1, "2. Perspectives"),
    ]
    puce = next(b for b in doc.blocks if b.kind is BlockKind.LIST_ITEM)
    assert puce.text == "Trois versements ont été reçus."
    assert puce.heading_path == ("Rapport annuel 2025", "1. Activités", "1.1 Versements")
    dernier = doc.blocks[-1]
    assert dernier.heading_path == ("Rapport annuel 2025", "2. Perspectives")
    # DOCX n'est pas paginé.
    assert doc.page_count is None and dernier.page is None


def test_docx_tableau_restitue(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "rapport.docx", DOCX)
    (table,) = doc.tables
    assert [list(r) for r in table.rows] == TABLEAU
    assert table.header_rows == 1
    assert "| Finances" in table.markdown and "12,5" in table.markdown
    bloc = next(b for b in doc.blocks if b.kind is BlockKind.TABLE)
    assert bloc.text == table.markdown


def test_xlsx_tableau(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "inventaire.xlsx", XLSX)
    (table,) = doc.tables
    assert [list(r) for r in table.rows] == TABLEAU


def test_pptx_texte(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "presentation.pptx", PPTX)
    assert "Plan de classement" in doc.text
    assert "Série W : versements administratifs" in doc.text


def test_html_avec_parametre_charset(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "page.html", "text/html; charset=utf-8")
    assert any(b.kind in (BlockKind.TITLE, BlockKind.HEADING) and b.text == "Tableau de gestion"
               for b in doc.blocks)
    (table,) = doc.tables
    assert [list(r) for r in table.rows] == TABLEAU


# -- PDF en mode léger ---------------------------------------------------------


def test_pdf_leger_pages_conservees(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "note.pdf", PDF)
    assert doc.page_count == 3
    par_texte = {b.text: b.page for b in doc.blocks}
    assert par_texte["Note de service"] == 1
    assert par_texte["Page deux : duree d'utilite administrative de 10 ans."] == 2
    assert doc.mode == "leger" and doc.extractor == "docling"


def test_pdf_page_sans_texte_demande_ocr(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "note.pdf", PDF)
    assert doc.pages_needing_ocr == (3,)


def test_pdf_scan_detecte(leger: DoclingExtractor, docs_dir: Path) -> None:
    doc = leger.extract(docs_dir / "tableau_scan.pdf", PDF)
    assert doc.page_count == 2
    assert doc.pages_needing_ocr == (2,)


def test_pdf_corrompu_leve_une_erreur_propre(leger: DoclingExtractor, docs_dir: Path) -> None:
    with pytest.raises(ExtractionError):
        leger.extract(docs_dir / "corrompu.pdf", PDF)


def test_fichier_absent(leger: DoclingExtractor, tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="introuvable"):
        leger.extract(tmp_path / "absent.pdf", PDF)


# -- Formats et configuration ------------------------------------------------


def test_formats_refuses(leger: DoclingExtractor, docs_dir: Path) -> None:
    assert not leger.supports("application/msword")  # DOC : Tika (ADR-0008)
    assert not leger.supports("image/png")  # images : mode complet seulement
    with pytest.raises(UnsupportedFormatError):
        leger.extract(docs_dir / "rapport.docx", "application/msword")


def test_mode_complet_exige_les_modeles(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="modèles"):
        DoclingExtractor(DoclingConfig(mode=ExtractionMode.COMPLET))
    with pytest.raises(ExtractionError, match="modèles"):
        DoclingExtractor(
            DoclingConfig(mode=ExtractionMode.COMPLET, artifacts_path=tmp_path / "absent")
        )


def test_configuration_par_environnement(tmp_path: Path) -> None:
    assert DoclingConfig.from_env({"URAG_MODE": "desktop"}).mode is ExtractionMode.LEGER
    assert DoclingConfig.from_env({"URAG_MODE": "server"}).mode is ExtractionMode.COMPLET
    cfg = DoclingConfig.from_env(
        {
            "URAG_EXTRACTION_MODE": "Complet",
            "URAG_DOCLING_ARTIFACTS_PATH": str(tmp_path),
            "URAG_DOCLING_THREADS": "2",
            "URAG_DOCLING_TIMEOUT_SECONDS": "120",
            "URAG_DOCLING_MAX_PAGES": "500",
        }
    )
    assert cfg.artifacts_path == tmp_path and cfg.num_threads == 2
    assert cfg.document_timeout == 120.0 and cfg.max_num_pages == 500
    with pytest.raises(ValueError):
        DoclingConfig.from_env({"URAG_EXTRACTION_MODE": "turbo"})


# -- Mode complet : nécessite les modèles téléchargés --------------------------

ARTIFACTS = os.environ.get("URAG_DOCLING_ARTIFACTS_PATH")


@pytest.mark.modeles
@pytest.mark.skipif(not ARTIFACTS, reason="URAG_DOCLING_ARTIFACTS_PATH non défini")
def test_complet_tableau_pdf_et_ocr(docs_dir: Path) -> None:
    ext = DoclingExtractor(
        DoclingConfig(mode=ExtractionMode.COMPLET, artifacts_path=Path(ARTIFACTS or ""))
    )
    doc = ext.extract(docs_dir / "tableau_scan.pdf", PDF)
    (table,) = doc.tables
    assert [list(r) for r in table.rows] == TABLEAU
    assert next(b for b in doc.blocks if b.kind is BlockKind.TABLE).page == 1
    # La page scannée est lue par l'OCR.
    scan = " ".join(b.text for b in doc.blocks if b.page == 2)
    assert "deliberations" in scan.lower()
    assert doc.pages_needing_ocr == ()
