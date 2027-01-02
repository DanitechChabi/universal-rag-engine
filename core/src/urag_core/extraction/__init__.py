# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Extraction du texte, de la structure et des numéros de page (ADR-0008).

PDF (pypdfium2, OCR des pages sans texte), images PNG / JPEG (OCR), DOCX (python-docx),
XLSX (openpyxl), PPTX (python-pptx), HTML (analyseur de la bibliothèque standard),
TXT / MD / CSV, TIFF, ODT / ODS / ODP et EML (ADR-0121). Formats anciens (DOC, XLS, PPT, RTF) : Tika (ADR-0008).
"""

from __future__ import annotations

import logging
import re
import zipfile
from dataclasses import dataclass, field
from importlib.metadata import version as _version
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from . import bureautique

if TYPE_CHECKING:
    from ..ocr import OcrPage

BlockKind = Literal["heading", "paragraph", "table", "list"]

MIN_TEXT_CHARS_PER_PAGE = 20
FAITHFUL = "+fidele"  # lecture bureautique complète (ADR-0121) : un document lu avant elle est relu une fois
WITH_TABLES = "+tableaux"  # nom de l'extracteur quand les tableaux ont été cherchés : pas à relire
log = logging.getLogger("urag.extraction")


@dataclass(frozen=True)
class Block:
    text: str
    kind: BlockKind = "paragraph"
    page: int | None = None
    level: int = 0  # niveau de titre (1 = le plus haut)
    ocr: bool = False  # texte issu de la reconnaissance optique
    caption: str | None = None  # légende d'un tableau, rappelée en tête de chacun de ses passages


@dataclass
class ExtractedDocument:
    blocks: list[Block]
    page_count: int | None = None
    pages_without_text: list[int] = field(default_factory=list)
    extractor: str = ""
    warnings: list[str] = field(default_factory=list)
    ocr_engine: str | None = None
    ocr_min_confidence: float | None = None
    meta_title: str | None = None  # titre déclaré dans le fichier (propriétés PDF, Word…)
    context: str | None = None  # titre et date du document, rappelés en tête de chaque passage (ADR-0021)

    @property
    def text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


class ExtractionError(Exception):
    pass


class UnsupportedFormatError(ExtractionError):
    pass


class PageMemory(Protocol):
    """Pages scannées déjà reconnues d'un document (ADR-0145) : une lecture interrompue reprend à la suivante.

    ``keep`` reçoit les pages dans l'ordre. ``step`` dit la part du document déjà lue, et si une page de plus vient
    d'être gardée ; elle peut lever une exception pour interrompre la lecture."""

    def known(self, page: int) -> OcrPage | None: ...

    def keep(self, page: int, read: OcrPage) -> None: ...

    def step(self, share: float, gained: bool) -> None: ...


_SPACES = re.compile(r"[ \t ]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Normalisation : espaces, césures de fin de ligne, caractères de contrôle."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # césure en fin de ligne
    text = "".join(c for c in text if c == "\n" or c == "\t" or ord(c) >= 32)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _MANY_NEWLINES.sub("\n\n", text).strip()


def _paragraphs(text: str, page: int | None) -> list[Block]:
    blocks = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        # Lignes courtes successives d'un même paragraphe : on les recolle.
        # Les éléments de liste numérotée (« 1 BANGE BANK », « 2) Article ») restent sur leur ligne.
        joined = re.sub(r"(?<![.:;!?])\n(?=[a-zàâäéèêëîïôöùûüç]|[0-9](?!\d{0,2}[.)]?\s+[A-ZÀ-Ý]))", " ", para)
        blocks.append(Block(joined, "paragraph", page))
    return blocks


def _ocr_blocks(page_text: str, page: int | None) -> list[Block]:
    return [Block(b.text, "paragraph", page, ocr=True) for b in _paragraphs(clean_text(page_text), page)]


def _blank(page) -> bool:
    """Page vraiment vide : son image réduite n'a qu'une seule teinte. Un simple numéro de page suffit à la lire."""
    low, high = page.render(scale=0.3, grayscale=True).to_pil().convert("L").getextrema()
    return high - low <= 4


def _page_blocks(page, textpage, number: int, finder, previous) -> tuple[list[Block], object]:
    """Paragraphes et tableaux d'une page, dans l'ordre du fichier (ADR-0116), et son dernier tableau."""
    from . import tableaux

    found = tableaux.page_tables(page, textpage, finder)
    last = tableaux.follow(previous, found, number)
    if not found:
        return [], last
    blocks: list[Block] = []
    for part in tableaux.split_page(textpage, found):
        if isinstance(part, str):
            blocks += _paragraphs(clean_text(part), number)
        else:
            blocks.append(Block(clean_text(tableaux.table_text(part)), "table", number, caption=part.caption))
    return blocks, last


def _open_pdf(path: Path):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as e:
        if "password" in str(e).lower():
            raise UnsupportedFormatError(
                "PDF protégé par un mot de passe : enregistrez-en une copie sans mot de passe"
            ) from e
        raise ExtractionError(f"PDF illisible : {e}") from e


def scanned_pages(path: Path) -> int:
    """Nombre de pages d'un PDF qui n'ont pas de texte : ce qu'il faudra reconnaître, page après page."""
    pdf = _open_pdf(path)
    try:
        count = 0
        for page in pdf:
            textpage = page.get_textpage()
            count += len(clean_text(textpage.get_text_bounded())) < MIN_TEXT_CHARS_PER_PAGE
            textpage.close()
            page.close()
        return count
    finally:
        pdf.close()


def _keep_rest(pages: PageMemory, pending) -> None:
    for number, future in pending:
        if future.cancelled() or future.exception() is not None:
            return
        try:
            pages.keep(number, future.result())
        except Exception:  # la raison de l'interruption compte davantage : c'est elle qui doit remonter
            log.exception("page %s lue, mais pas gardée", number)
            return


def extract_pdf(path: Path, ocr=None, tables=None, pages: PageMemory | None = None) -> ExtractedDocument:
    """Texte de chaque page ; les pages sans texte passent par l'OCR.

    ``tables`` (``tableaux.TableFinder``) garde les tableaux en colonnes ; absent, la page se lit ligne par ligne.
    ``pages`` garde chaque page reconnue : une lecture interrompue reprend à la suivante.

    Les pages sont rendues une à une dans ce fil (pdfium n'accepte qu'un fil à la fois), puis
    lues par l'OCR en parallèle (``ocr_threads``), au plus quelques images en mémoire à la fois.
    Le résultat est identique à une lecture page par page : même texte, même ordre.
    """
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor

    from ..ocr import LOW_CONFIDENCE, RENDER_DPI, ocr_threads

    pdf = _open_pdf(path)
    page_blocks: dict[int, list[Block]] = {}
    ocr_results: dict[int, object] = {}  # numéro de page -> OcrPage
    threads = ocr_threads() if ocr is not None else 1
    pool = ThreadPoolExecutor(threads, thread_name_prefix="ocr") if ocr is not None and threads > 1 else None
    pending: deque = deque()  # (page, futur) ; au plus 2 × fils images rendues en attente
    finder, last_table = tables, None  # dernier tableau lu : il se poursuit peut-être page suivante

    def got(number: int, result) -> None:
        ocr_results[number] = result
        if pages is not None:
            pages.keep(number, result)

    def read_to(number: int) -> None:
        if pages is not None:
            pages.step(number / len(pdf), True)

    def collect_oldest() -> None:
        """La plus ancienne page en attente, et celles qui la suivent si elles sont prêtes aussi."""
        number, future = pending.popleft()
        got(number, future.result())
        while pending and pending[0][1].done():
            number, future = pending.popleft()
            got(number, future.result())
        read_to(number)

    try:
        for index in range(len(pdf)):
            if pages is not None:
                pages.step((index - len(pending)) / len(pdf), False)
            page = pdf[index]
            textpage = page.get_textpage()
            cleaned = clean_text(textpage.get_text_bounded())
            found: list[Block] = []
            if finder is not None and len(cleaned) >= MIN_TEXT_CHARS_PER_PAGE:
                try:
                    found, last_table = _page_blocks(page, textpage, index + 1, finder, last_table)
                except Exception:  # un tableau illisible ne doit jamais empêcher de lire le document
                    log.exception("tableaux non lus (page %s) : lecture ligne par ligne", index + 1)
                    finder = None
            textpage.close()
            if len(cleaned) >= MIN_TEXT_CHARS_PER_PAGE:
                page_blocks[index + 1] = found or _paragraphs(cleaned, index + 1)
            elif ocr is not None and pages is not None and (known := pages.known(index + 1)) is not None:
                ocr_results[index + 1] = known
            elif _blank(page):  # rien à lire, donc rien à signaler : ni image en grand, ni OCR
                page_blocks[index + 1] = []
            elif ocr is not None:
                # Plan grand format ou page démesurée : l'image reste bornée, sinon elle remplirait la mémoire.
                side = max(*page.get_size(), 1)
                image = page.render(scale=min(RENDER_DPI / 72, PAGE_MAX_SIDE / side)).to_pil()
                if pool is None:
                    got(index + 1, ocr.recognize(image))
                    read_to(index + 1)
                else:
                    pending.append((index + 1, pool.submit(ocr.recognize, image)))
                    if len(pending) >= 2 * threads:
                        collect_oldest()
            page.close()
        while pending:
            collect_oldest()
        count = len(pdf)
        meta_title = (pdf.get_metadata_dict() or {}).get("Title")
    finally:
        if pool is not None:
            for _, future in pending:
                future.cancel()
            pool.shutdown(wait=True)
        pdf.close()
        if tables is not None:
            tables.release()
        if pages is not None:  # interrompu : les pages que les autres fils venaient de lire sont gardées aussi
            _keep_rest(pages, pending)

    blocks: list[Block] = []
    empty: list[int] = []
    low: list[int] = []
    online: list[int] = []  # pages lues par l'IA de vision en ligne (ADR-0046)
    confidences: list[float] = []
    for number in range(1, count + 1):
        if number in page_blocks:
            blocks.extend(page_blocks[number])
        elif number in ocr_results:
            result = ocr_results[number]
            confidences.append(result.confidence)
            if result.read_online:
                online.append(number)
            elif result.confidence < LOW_CONFIDENCE:
                low.append(number)
            if len(result.text.strip()) >= MIN_TEXT_CHARS_PER_PAGE:
                blocks.extend(_ocr_blocks(result.text, number))
            else:
                empty.append(number)
        else:
            empty.append(number)
    warnings = []
    if empty:
        reason = "aucun texte reconnu" if ocr is not None else "OCR désactivé"
        warnings.append(f"{len(empty)} page(s) sans texte ({reason})")
    if low:
        warnings.append(f"qualité OCR insuffisante page(s) {', '.join(map(str, low))}")
    if online:
        warnings.append(f"{ONLINE_READ} page(s) {', '.join(map(str, online))}")
    return ExtractedDocument(
        blocks,
        count,
        empty,
        f"pypdfium2/{_version('pypdfium2')}{WITH_TABLES if tables is not None else ''}",
        warnings,
        ocr.name if confidences else None,
        min(confidences) if confidences else None,
        meta_title,
    )


def _docx_heading_level(style_name: str) -> int:
    m = re.match(r"(?:heading|titre)\s*(\d)", style_name.strip().lower())
    if m:
        return int(m.group(1))
    return 1 if style_name.strip().lower() in ("title", "titre") else 0


def extract_docx(path: Path) -> ExtractedDocument:
    import docx
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(str(path))
    except Exception as e:  # le format OOXML peut lever des erreurs variées
        raise ExtractionError(f"DOCX illisible : {e}") from e
    blocks: list[Block] = []

    def add(container) -> None:
        for child in bureautique.word_content(container):
            if child.tag.endswith("}tbl"):
                rows = bureautique.word_table(child, clean_text)
                if rows:
                    blocks.append(Block("\n".join(rows), "table"))
                continue
            text = clean_text(bureautique.word_text(child))
            if text:
                try:
                    found = Paragraph(child, document).style
                    style = (found.name if found is not None else "") or ""
                except (AttributeError, KeyError, ValueError):  # style absent du fichier : paragraphe ordinaire
                    style = ""
                level = _docx_heading_level(style)
                kind = "heading" if level else "list" if "list" in style.lower() else "paragraph"
                blocks.append(Block(text, kind, None, level))
            for box in bureautique.word_boxes(child):
                add(box)

    add(document.element.body)
    blocks += [Block(clean_text(note)) for note in bureautique.word_notes(document)]
    return ExtractedDocument(
        blocks,
        None,
        [],
        f"python-docx{FAITHFUL}",
        ["pas de numéros de page dans un fichier Word"] if blocks else [],
        meta_title=document.core_properties.title or None,
    )


def extract_text_file(path: Path) -> ExtractedDocument:
    text = bureautique.decode(path.read_bytes())
    if path.suffix.lower() == ".csv":
        rows = bureautique.csv_rows(text)
        body = "\n".join(" | ".join(clean_text(c).replace("\n", " ") for c in r) for r in rows)
        return ExtractedDocument([Block(body, "table")] if body else [], None, [], f"csv{FAITHFUL}")
    blocks: list[Block] = []
    for para in re.split(r"\n\s*\n", text):
        para = clean_text(para)
        if not para:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", para) if path.suffix.lower() == ".md" else None
        if m and "\n" not in para:
            blocks.append(Block(m.group(2), "heading", None, len(m.group(1))))
        else:
            blocks.append(Block(para, "paragraph"))
    return ExtractedDocument(blocks, None, [], f"text{FAITHFUL}")


PAGE_MAX_SIDE = 6000  # pixels : une page A3 garde ses 300 points par pouce
PHOTO_MAX_SIDE = 3500  # pixels : page A4 à 300 points par pouce


TIFF = {".tif", ".tiff"}
# Seuls formats ouverts, quel que soit le nom du fichier : un « .jpg » qui cache un format rare n'atteint pas son
# décodeur. WEBP et GIF : images du web mal nommées.
PICTURES = ("JPEG", "PNG", "TIFF", "WEBP", "GIF", "BMP")


def extract_image(path: Path, ocr=None, pages: PageMemory | None = None) -> ExtractedDocument:
    """Une photo, ou toutes les pages d'un TIFF de numérisation ; ``pages`` : comme pour ``extract_pdf``."""
    from PIL import Image, ImageOps, ImageSequence

    from ..ocr import LOW_CONFIDENCE

    if ocr is None:
        return ExtractedDocument([], 1, [1], "image", ["image : OCR désactivé"])
    results = []
    try:
        with Image.open(path, formats=PICTURES) as im:
            # Un TIFF de numérisation contient souvent toutes les pages d'un dossier.
            frames = ImageSequence.Iterator(im) if path.suffix.lower() in TIFF else (im,)
            count = getattr(im, "n_frames", 1) if path.suffix.lower() in TIFF else 1
            for number, frame in enumerate(frames, start=1):
                if pages is not None and (known := pages.known(number)) is not None:
                    results.append(known)
                    continue
                # Photo de téléphone : remise à l'endroit (l'appareil note la rotation à part), taille ramenée à celle
                # d'une page bien numérisée.
                photo = ImageOps.exif_transpose(frame).convert("RGB")
                photo.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
                results.append(ocr.recognize(photo))
                if pages is not None:
                    pages.keep(number, results[-1])
                    pages.step(number / count, True)
    except Image.DecompressionBombError as e:
        raise UnsupportedFormatError("image démesurée : trop de pixels pour être lue sans risque") from e
    except (OSError, SyntaxError) as e:  # SyntaxError : réponse de Pillow à un en-tête abîmé
        raise ExtractionError(f"image illisible : {e}") from e
    blocks: list[Block] = []
    empty, low, online = [], [], []
    for number, result in enumerate(results, start=1):
        if result.read_online:
            online.append(number)
        elif result.confidence < LOW_CONFIDENCE:
            low.append(number)
        if len(result.text.strip()) >= MIN_TEXT_CHARS_PER_PAGE:
            blocks += _ocr_blocks(result.text, number)
        else:
            empty.append(number)
    pages = f" page(s) {', '.join(map(str, low))}" if len(results) > 1 else ""
    warnings = [f"qualité OCR insuffisante{pages}"] if low else []
    if online:
        warnings.append(f"{ONLINE_READ} page(s) {', '.join(map(str, online))}")
    if empty and len(results) > 1:
        warnings.append(f"{len(empty)} page(s) sans texte (aucun texte reconnu)")
    confidence = min((r.confidence for r in results), default=0.0)
    return ExtractedDocument(blocks, len(results), empty, "image", warnings, ocr.name, confidence)


def extract_xlsx(path: Path) -> ExtractedDocument:
    """Une feuille = une section ; ses lignes forment un tableau (en-tête répété au découpage)."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - formats OOXML variés
        raise ExtractionError(f"XLSX illisible : {e}") from e
    blocks: list[Block] = []
    for sheet in wb.worksheets:
        rows = []
        sheet.reset_dimensions()  # taille annoncée souvent fausse (exports) : la feuille est lue jusqu'au bout
        for row in sheet.iter_rows(values_only=True):
            cells = [clean_text(bureautique.cell(v)).replace("\n", " ") for v in row]
            while cells and not cells[-1]:
                cells.pop()
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            blocks.append(Block(sheet.title, "heading", None, 1))
            blocks.append(Block("\n".join(rows), "table"))
    wb.close()
    return ExtractedDocument(blocks, None, [], f"openpyxl/{_version('openpyxl')}{FAITHFUL}")


def extract_pptx(path: Path) -> ExtractedDocument:
    """Une diapositive = une page (numéro de diapositive conservé pour les citations)."""
    from pptx import Presentation

    try:
        deck = Presentation(str(path))
    except Exception as e:  # noqa: BLE001
        raise ExtractionError(f"PPTX illisible : {e}") from e
    blocks: list[Block] = []
    for number, slide in enumerate(deck.slides, start=1):
        for shape in bureautique.shapes(slide.shapes):
            if shape.has_text_frame:
                text = clean_text(shape.text_frame.text)
                if text:
                    is_title = shape == getattr(slide.shapes, "title", None)
                    blocks.append(Block(text, "heading" if is_title else "paragraph", number, 2 if is_title else 0))
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = [" | ".join(clean_text(c.text) for c in r.cells) for r in shape.table.rows]
                blocks.append(Block("\n".join(rows), "table", number))
        if slide.has_notes_slide:
            notes = clean_text(slide.notes_slide.notes_text_frame.text)
            if notes:
                blocks.append(Block(notes, "paragraph", number))
    return ExtractedDocument(blocks, len(deck.slides), [], f"python-pptx/{_version('python-pptx')}{FAITHFUL}")


def extract_html(path: Path) -> ExtractedDocument:
    """Titres h1-h6, paragraphes, listes et tableaux ; scripts et styles ignorés."""
    blocks = _html_blocks(bureautique.decode(path.read_bytes(), html=True))
    return ExtractedDocument(blocks, None, [], f"html.parser{FAITHFUL}")


def _html_blocks(raw: str) -> list[Block]:
    from html.parser import HTMLParser

    blocks: list[Block] = []

    class Parser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.skip = 0
            self.buf: list[str] = []
            self.level = 0
            self.row: list[str] | None = None
            self.rows: list[str] = []

        def flush(self, kind: str = "paragraph") -> None:
            text = clean_text(" ".join(self.buf))
            self.buf = []
            if text:
                blocks.append(Block(text, "heading" if self.level else kind, None, self.level))

        def block(self, kind: str) -> None:
            if self.row is None:
                self.flush(kind)
            else:  # Word et Outlook mettent un paragraphe dans chaque cellule : il reste dans sa cellule
                self.buf.append(" ")

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "noscript", "template"):
                self.skip += 1
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.flush()
                self.level = int(tag[1])
            elif tag in ("p", "div", "li", "br", "section", "article"):
                self.block("list" if tag == "li" else "paragraph")
            elif tag == "tr":
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.buf = []

        def handle_endtag(self, tag):
            if tag in ("script", "style", "noscript", "template"):
                self.skip = max(0, self.skip - 1)
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.flush()
                self.level = 0
            elif tag in ("td", "th") and self.row is not None:
                self.row.append(clean_text(" ".join(self.buf)))
                self.buf = []
            elif tag == "tr" and self.row is not None:
                if any(self.row):
                    self.rows.append(" | ".join(self.row))
                self.row = None
            elif tag == "table":
                if self.rows:
                    blocks.append(Block("\n".join(self.rows), "table"))
                self.rows = []
            elif tag in ("p", "li", "div"):
                self.block("list" if tag == "li" else "paragraph")

        def handle_data(self, data):
            if not self.skip:
                self.buf.append(data)

    parser = Parser()
    parser.feed(raw)
    parser.close()
    parser.flush()
    return blocks


def extract_odf(path: Path) -> ExtractedDocument:
    """Document LibreOffice : texte, classeur ou présentation, sans service extérieur."""
    try:
        blocks = [Block(t, k, p, n) for t, k, p, n in bureautique.odf_blocks(path, clean_text)]  # type: ignore[arg-type]
    except Exception as e:  # noqa: BLE001 - archive, XML ou chiffrement : erreurs variées
        raise ExtractionError(f"document LibreOffice illisible (abîmé ou protégé par un mot de passe) : {e}") from e
    slides = max((b.page or 0 for b in blocks), default=0) or None
    return ExtractedDocument(blocks, slides, [], f"odf{FAITHFUL}")


def extract_eml(path: Path) -> ExtractedDocument:
    """Courriel enregistré : objet, correspondants, date et texte ; pièces jointes nommées, pas lues."""
    heads, body, rich = bureautique.mail(path)
    text = _html_blocks(body) if rich else _paragraphs(clean_text(body), None)
    blocks = [Block(clean_text("\n".join(heads)))] if heads else []
    return ExtractedDocument(blocks + text, None, [], f"eml{FAITHFUL}")


EXTRACTORS = {
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".xlsx": extract_xlsx,
    ".pptx": extract_pptx,
    ".html": extract_html,
    ".htm": extract_html,
    ".png": extract_image,
    ".jpg": extract_image,
    ".jpeg": extract_image,
    ".txt": extract_text_file,
    ".md": extract_text_file,
    ".csv": extract_text_file,
    ".tif": extract_image,
    ".tiff": extract_image,
    ".odt": extract_odf,
    ".ods": extract_odf,
    ".odp": extract_odf,
    ".eml": extract_eml,
}


LEGACY_FORMATS = {
    ".doc": "application/msword",
    ".xls": "application/vnd.ms-excel",
    ".ppt": "application/vnd.ms-powerpoint",
    ".rtf": "application/rtf",
}


def extract_with_tika(path: Path, tika_url: str, timeout: float = 120.0) -> ExtractedDocument:
    """Formats anciens via Apache Tika Server (Apache-2.0, service facultatif, ADR-0008).

    Interface documentée de Tika Server : ``PUT /tika`` avec le contenu, ``Accept: text/plain``.
    Le fichier ne quitte pas le réseau interne (service local).
    """
    import httpx

    base = tika_url.rstrip("/")
    try:
        response = httpx.put(
            f"{base}/tika",
            content=path.read_bytes(),
            headers={"Accept": "text/plain; charset=utf-8", "Content-Type": LEGACY_FORMATS[path.suffix.lower()]},
            timeout=timeout,
        )
        version = httpx.get(f"{base}/version", timeout=10).text.strip()
    except httpx.HTTPError as e:
        raise ExtractionError(f"service Tika injoignable : {e}") from e
    if response.status_code == 422:
        raise ExtractionError("document refusé par Tika (chiffré ou corrompu)")
    if response.status_code != 200:
        raise ExtractionError(f"Tika : erreur {response.status_code}")
    blocks = _paragraphs(clean_text(response.text), None)
    return ExtractedDocument(
        blocks, None, [], version.replace("Apache Tika ", "tika/") or "tika", ["pas de numéros de page (Tika)"]
    )


# Formats Office récents = archives ZIP : contrôlées avant ouverture (« bombe de décompression » :
# quelques Ko qui se décompressent en plusieurs Go et épuisent la mémoire du worker).
OOXML = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}
MAX_UNCOMPRESSED = 512 * 1024 * 1024
MAX_RATIO = 200  # compression au-delà de 200:1 sur un gros élément : anormale pour un document


ONLINE_READ = "manuscrit lu par IA en ligne"
_ONLINE = re.compile(ONLINE_READ + r" page\(s\) ([\d, ]+)")
_LOW_OCR = re.compile(r"qualité OCR insuffisante page\(s\) ([\d, ]+)")
_EMPTY = re.compile(r"(\d+) page\(s\) sans texte")


def passage_warning(warnings: list[str] | None, page_start: int | None, page_end: int | None) -> str | None:
    """Avertissement à montrer avec un passage (§8.2 : documents illisibles ou incomplets), d'après les
    avertissements d'extraction de sa version (format produit par ``extract_pdf`` ci-dessus)."""
    low: set[int] = set()
    online: set[int] = set()
    empty = 0
    for w in warnings or []:
        if m := _ONLINE.search(w):
            online |= {int(x) for x in m.group(1).replace(" ", "").split(",") if x}
        if m := _LOW_OCR.search(w):
            low |= {int(x) for x in m.group(1).replace(" ", "").split(",") if x}
        if m := _EMPTY.search(w):
            empty += int(m.group(1))
    if page_start is not None and low:
        pages = sorted(p for p in range(page_start, (page_end or page_start) + 1) if p in low)
        if pages:
            label = ", ".join(map(str, pages))
            return f"texte reconnu par OCR de qualité insuffisante (page {label}) : à vérifier dans l'original"
    if online:
        pages = sorted(p for p in range(page_start or 1, (page_end or page_start or 1) + 1) if p in online)
        if pages:
            label = ", ".join(map(str, pages))
            return f"écriture manuscrite lue par IA en ligne (page {label}) : à vérifier dans l'original"
    if empty:
        return f"document incomplet : {empty} page(s) illisible(s) n'ont pas pu être lues"
    return None


OLE = bytes.fromhex("d0cf11e0a1b11ae1")


def check_archive(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
    except zipfile.BadZipFile as e:
        with path.open("rb") as f:
            # Un fichier Office protégé n'est plus une archive, mais un conteneur OLE (MS-OFFCRYPTO §1.3) ; un ancien
            # format renommé aussi.
            if f.read(len(OLE)) == OLE:
                raise ExtractionError("fichier Office protégé par un mot de passe, ou ancien format renommé") from e
        raise ExtractionError(f"fichier Office illisible : {e}") from e
    total = sum(i.file_size for i in infos)
    if total > MAX_UNCOMPRESSED:
        raise UnsupportedFormatError(f"archive trop volumineuse une fois décompressée ({total // 2**20} Mo)")
    for i in infos:
        if i.file_size > 10 * 2**20 and i.file_size > MAX_RATIO * max(i.compress_size, 1):
            raise UnsupportedFormatError(f"archive suspecte : taux de compression anormal ({i.filename})")


def extract(
    path: Path, ocr=None, tika_url: str | None = None, tables=None, pages: PageMemory | None = None
) -> ExtractedDocument:
    """Extrait un document ; ``ocr`` (moteur OCR) est utilisé pour les pages et images sans texte,
    ``tika_url`` (service Tika) pour les formats anciens, ``tables`` pour les tableaux des PDF (ADR-0116),
    ``pages`` pour reprendre une longue lecture là où elle s'est arrêtée (ADR-0145)."""
    suffix = path.suffix.lower()
    extractor = EXTRACTORS.get(suffix)
    if suffix in OOXML:
        check_archive(path)
    if extractor is None and suffix in LEGACY_FORMATS:
        if not tika_url:
            raise UnsupportedFormatError(f"format ancien {suffix} : service Tika non configuré")
        doc = extract_with_tika(path, tika_url)
    elif extractor is None:
        raise UnsupportedFormatError(f"format non pris en charge : {path.suffix}")
    elif extractor is extract_pdf:
        doc = extract_pdf(path, ocr, tables, pages)
    elif extractor is extract_image:
        doc = extract_image(path, ocr, pages)
    else:
        doc = extractor(path)
    first = "\n".join(b.text for b in doc.blocks if b.page in (None, 1))[:3000]
    doc.context = document_context(doc.meta_title, first)
    return doc


_GENERIC_TITLES = {"image numérisée", "untitled", "sans titre", "document", "microsoft word", "présentation"}
_NOT_A_HEADING = re.compile(r"@|https?:|www\.|\bt[ée]l\b|\bfax\b|\bb\.?p\.?\s|boulevard|avenue|\brue\b|e-mail", re.I)


def document_context(meta_title: str | None, first_page: str) -> str | None:
    """Contexte d'un document : son titre déclaré s'il est parlant, puis les lignes de titre
    (majuscules) du début de la première page, sans coordonnées ni adresse.

    Exemple : « Situation de la microfinance à fin décembre 2025 — SITUATION DE LA
    MICROFINANCE DANS L'UMOA AU 31 DECEMBRE 2025 ». Sert à situer un passage qui ne
    rappelle ni le pays, ni la date, ni l'objet du document.
    """
    parts: list[str] = []
    title = re.sub(r"^microsoft (word|excel|powerpoint) - ", "", (meta_title or "").strip(), flags=re.I)
    title = re.sub(r"\.(docx?|pdf|xlsx?|pptx?)$", "", title, flags=re.I).replace("_", " ").strip()
    if len(title) >= 6 and sum(c.isalpha() for c in title) >= 4 and title.lower() not in _GENERIC_TITLES:
        parts.append(title)
    headings: list[str] = []
    for line in first_page.splitlines()[:40]:
        line = " ".join(line.split())
        letters = [c for c in line if c.isalpha()]
        if not (3 <= len(line) <= 90) or len(letters) < 3 or _NOT_A_HEADING.search(line):
            continue
        if sum(c.isupper() for c in letters) / len(letters) >= 0.7:
            headings.append(line)
        elif headings:
            break  # fin du bloc de titres
        if len(headings) == 4:
            break
    if headings:
        parts.append(" ".join(headings))
    context = " — ".join(dict.fromkeys(parts))
    return context[:240] or None


_FR = {"le", "la", "les", "des", "du", "de", "et", "est", "une", "un", "pour", "dans", "que", "qui", "au", "aux"}
_EN = {"the", "and", "of", "to", "is", "in", "for", "that", "with", "on", "by", "this", "are", "be"}


def detect_language(text: str) -> str:
    """Détection simple français / anglais (suffisante pour choisir l'analyse plein texte)."""
    words = re.findall(r"[a-zA-Zàâäéèêëîïôöùûüç']+", text.lower()[:5000])
    fr = sum(w in _FR for w in words)
    en = sum(w in _EN for w in words)
    return "en" if en > fr * 1.2 else "fr"
