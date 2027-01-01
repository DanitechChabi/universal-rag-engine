# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lecture fidèle des documents bureautiques (ADR-0121).

Un texte oublié ou un montant coupé en deux ne se voit pas : Ragoria répondrait « ce n'est pas dans vos
documents », ou pire, donnerait un chiffre faux. Ce module lit ce que les lecteurs courants laissent de côté :
modifications suivies, champs de formulaire, zones de texte et notes d'un Word, groupes d'une présentation,
séparateur et encodage d'un CSV français, documents LibreOffice, courriels enregistrés.
"""

from __future__ import annotations

import codecs
import csv
import io
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

# ------------------------------------------------------------------ texte et CSV

_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),  # avant UTF-16 : même début
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
_META_CHARSET = re.compile(rb"""<(?:meta|\?xml)[^>]{0,300}?(?:charset|encoding)\s*=\s*["']?\s*([\w.:-]{2,40})""", re.I)
MAX_CELL = 1_000_000


def decode(raw: bytes, *, html: bool = False) -> str:
    """Texte d'un fichier : marque d'ordre des octets, encodage déclaré (HTML), UTF-8, puis Windows occidental."""
    for bom, name in _BOMS:
        if raw.startswith(bom):
            return raw.decode(name, "replace")
    start = raw[:400]
    if start.count(0) > len(start) // 4:  # « Unicode » de Windows sans sa marque
        return raw.decode("utf-16-be" if start[:1] == b"\0" else "utf-16-le", "replace")
    names = ["utf-8", "cp1252"]
    if html and (m := _META_CHARSET.search(raw[:4096])):
        names.insert(0, m.group(1).decode("ascii"))
    for name in names:
        try:
            return raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("latin-1")


def csv_rows(text: str) -> list[list[str]]:
    """Lignes d'un CSV. Le séparateur est celui qui donne des colonnes régulières : en français, « ; », parce que
    la virgule est décimale. Pris pour une virgule, « Loyer;1200,50 » deviendrait 1200 et 50."""
    text = text.replace("\0", "").lstrip("\ufeff")
    first, _, rest = text.partition("\n")
    forced = re.fullmatch(r'"?sep=(.)"?', first.strip(), re.IGNORECASE)  # indication laissée par Excel
    if forced:
        text = rest
    csv.field_size_limit(MAX_CELL)
    sample = "\n".join([line for line in text.splitlines() if line.strip()][:60])

    def regular(delimiter: str) -> tuple[int, int]:
        try:
            widths = Counter(len(r) for r in csv.reader(io.StringIO(sample), delimiter=delimiter) if r)
        except csv.Error:
            return 0, 0
        width, rows = max(widths.items(), key=lambda x: (x[0] > 1, x[1]), default=(1, 0))
        return (rows, width) if width > 1 else (0, 0)

    delimiter = forced.group(1) if forced else max(";\t,|", key=regular)
    try:
        return [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    except csv.Error:
        return [[line] for line in text.splitlines() if line.strip()]


# ------------------------------------------------------------------ Word

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MATH_T = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"  # copie pour vieux Word
_WRAPPERS = {f"{_W}{n}" for n in ("sdt", "sdtContent", "ins", "moveTo", "customXml", "smartTag")}
_REMOVED = {f"{_W}{n}" for n in ("del", "moveFrom", "pPr", "rPr", "sdtPr", "instrText", "delText")}


def word_text(element: Any) -> str:
    """Texte d'un paragraphe Word tel qu'on le lit à l'écran : ajouts suivis et champs compris, suppressions non.
    Les zones de texte sont lues à part."""
    out: list[str] = []

    def walk(node: Any) -> None:
        for child in node:
            tag = child.tag
            if tag in (f"{_W}t", _MATH_T):
                out.append(child.text or "")
            elif tag == f"{_W}tab":
                out.append("\t")
            elif tag in (f"{_W}br", f"{_W}cr"):
                out.append("" if child.get(f"{_W}type") in ("page", "column") else "\n")
            elif tag == f"{_W}noBreakHyphen":
                out.append("-")
            elif tag not in _REMOVED and tag not in (_FALLBACK, f"{_W}txbxContent"):
                walk(child)

    walk(element)
    return "".join(out)


def word_boxes(paragraph: Any) -> Iterator[Any]:
    """Zones de texte ancrées dans un paragraphe (cadre d'adresse, encadré, page de garde)."""
    for box in paragraph.iter(f"{_W}txbxContent"):
        if not any(a.tag in (_FALLBACK, f"{_W}txbxContent") for a in box.iterancestors()):
            yield box


def word_content(container: Any) -> Iterator[Any]:
    """Paragraphes et tableaux, dans l'ordre, y compris dans les contrôles de contenu et les ajouts suivis."""
    for child in container:
        if child.tag in (f"{_W}p", f"{_W}tbl"):
            yield child
        elif child.tag in _WRAPPERS:
            yield from word_content(child)


def _children(node: Any, name: str) -> Iterator[Any]:
    for child in node:
        if child.tag == f"{_W}{name}":
            yield child
        elif child.tag in _WRAPPERS:
            yield from _children(child, name)


def word_table(table: Any, clean: Any) -> list[str]:
    """Lignes d'un tableau. Une cellule fusionnée vers le bas répète son texte sur chaque ligne : la ligne se
    comprend alors seule. Deux cellules voisines identiques sont gardées toutes les deux."""
    rows, above = [], {}
    for row in _children(table, "tr"):
        if row.find(f"{_W}trPr/{_W}del") is not None:
            continue  # ligne supprimée en suivi des modifications
        cells, column = [], 0
        for cell in _children(row, "tc"):
            props = cell.find(f"{_W}tcPr")
            span = props.find(f"{_W}gridSpan") if props is not None else None
            merge = props.find(f"{_W}vMerge") if props is not None else None
            if merge is not None and merge.get(f"{_W}val") != "restart":
                text = above.get(column, "")
            else:
                parts = []
                for part in word_content(cell):
                    if part.tag == f"{_W}tbl":
                        parts += word_table(part, clean)
                    else:
                        parts.append(clean(word_text(part)))
                        parts += [clean(word_text(p)) for box in word_boxes(part) for p in box.iter(f"{_W}p")]
                text = " ".join(p.replace("\n", " ") for p in parts if p)
                above[column] = text
            cells.append(text)
            width = str(span.get(f"{_W}val") or "") if span is not None else ""
            column += int(width) if width.isdigit() else 1
        if any(cells):
            rows.append(" | ".join(cells))
    return rows


def word_notes(document: Any) -> Iterator[str]:
    """Notes de bas de page et de fin : une condition d'un contrat y est parfois cachée."""
    from docx.oxml import parse_xml

    for rel in document.part.rels.values():
        if rel.is_external or not rel.reltype.endswith(("/footnotes", "/endnotes")):
            continue
        for note in parse_xml(rel.target_part.blob):
            if note.get(f"{_W}type"):
                continue  # filets de séparation
            text = " ".join(t for p in note.iter(f"{_W}p") if (t := word_text(p).strip()))
            if text:
                yield f"Note {note.get(f'{_W}id')} : {text}"


# ------------------------------------------------------------------ présentation et tableur


def shapes(container: Any, depth: int = 0) -> Iterator[Any]:
    """Formes d'une diapositive, celles des groupes comprises."""
    for shape in container:
        if hasattr(shape, "shapes") and depth < 20:
            yield from shapes(shape.shapes, depth + 1)
        else:
            yield shape


def cell(value: Any) -> str:
    """Valeur d'une cellule telle qu'on la lit : une date sans son « 00:00:00 », un nombre sans erreur d'arrondi."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat(" ", "minutes")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else str(round(value, 9))
    return str(value)


# ------------------------------------------------------------------ LibreOffice (ODT, ODS, ODP)

_T = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_TAB = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_ODF_SKIP = {f"{_OFFICE}annotation", f"{_T}tracked-changes", f"{_T}note-citation", f"{_OFFICE}forms"}
MAX_REPEAT = 200  # une ligne vide « répétée » un million de fois termine presque chaque feuille


def _odf_text(node: Any) -> str:
    out = [node.text or ""]
    for child in node:
        if child.tag == f"{_T}s":
            count = str(child.get(f"{_T}c") or "1")
            out.append(" " * (min(int(count), 100) if count.isdigit() else 1))
        elif child.tag == f"{_T}tab":
            out.append("\t")
        elif child.tag == f"{_T}line-break":
            out.append("\n")
        elif child.tag == f"{_T}note":
            out.append(f" ({_odf_text(child).strip()})")
        elif isinstance(child.tag, str) and child.tag not in _ODF_SKIP:
            out.append(_odf_text(child))
        out.append(child.tail or "")
    return "".join(out)


def _repeat(node: Any, name: str) -> int:
    count = str(node.get(f"{_TAB}{name}") or "1")
    return min(int(count), MAX_REPEAT) if count.isdigit() else 1


def odf_blocks(path: Path, clean: Any) -> Iterator[tuple[str, str, int | None, int]]:
    """(texte, nature, page, niveau) d'un document LibreOffice ; page : numéro de diapositive d'une présentation."""
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    with zipfile.ZipFile(path) as z:
        body = etree.fromstring(z.read("content.xml"), parser).find(f"{_OFFICE}body")
    slide = 0

    def table(node: Any) -> list[str]:
        rows = []
        for row in node.iter(f"{_TAB}table-row"):
            if next(row.iterancestors(f"{_TAB}table")) is not node:
                continue  # ligne d'un tableau posé dans une cellule : lue avec sa cellule
            cells: list[str] = []
            for c in row:
                if c.tag in (f"{_TAB}table-cell", f"{_TAB}covered-table-cell"):
                    text = " ".join(clean(_odf_text(p)).replace("\n", " ") for p in c.iter(f"{_T}p", f"{_T}h"))
                    cells += [text.strip()] * _repeat(c, "number-columns-repeated")
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                rows += [" | ".join(cells)] * _repeat(row, "number-rows-repeated")
        return rows

    def walk(node: Any, listed: bool) -> Iterator[tuple[str, str, int | None, int]]:
        nonlocal slide
        for child in node:
            if not isinstance(child.tag, str) or child.tag in _ODF_SKIP:
                continue
            if child.tag == f"{_TAB}table":
                rows = table(child)
                name = str(child.get(f"{_TAB}name") or "")
                if rows and name and child.getparent().tag == f"{_OFFICE}spreadsheet":
                    yield name, "heading", None, 1
                if rows:
                    yield "\n".join(rows), "table", slide or None, 0
            elif child.tag in (f"{_T}p", f"{_T}h"):
                text = clean(_odf_text(child))
                if text and child.tag == f"{_T}h":
                    level = str(child.get(f"{_T}outline-level") or "1")
                    yield text, "heading", slide or None, min(int(level), 6) if level.isdigit() else 1
                elif text:
                    yield text, "list" if listed else "paragraph", slide or None, 0
            else:
                if child.tag == f"{_DRAW}page":
                    slide += 1
                yield from walk(child, listed or child.tag == f"{_T}list")

    if body is not None:
        yield from walk(body, False)


# ------------------------------------------------------------------ courriel enregistré (.eml)


def mail(path: Path) -> tuple[list[str], str, bool]:
    """En-têtes utiles, corps du message, et si ce corps est en HTML."""
    from email import policy
    from email.parser import BytesParser

    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    labels = (("Objet", "subject"), ("De", "from"), ("À", "to"), ("Copie", "cc"), ("Date", "date"))
    heads = [f"{label} : {message[name]}" for label, name in labels if message[name]]
    names = [n for part in message.iter_attachments() if (n := part.get_filename())]
    if names:
        heads.append("Pièces jointes : " + ", ".join(names))
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        return heads, "", False
    try:
        content = body.get_content()
    except (LookupError, UnicodeError):  # encodage inconnu ou faux
        content = decode(body.get_payload(decode=True) or b"")
    return heads, str(content), body.get_content_type() == "text/html"
