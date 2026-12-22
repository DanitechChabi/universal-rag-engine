"""Fichiers des productions (ADR-0086) : classeur Excel, présentation, page web, code et texte rédigé.

Chaque fichier est fabriqué au téléchargement à partir de la réponse telle que la personne a le droit de la
voir maintenant (``conversation_view`` : droits revérifiés, réponse masquée si un document cité n'est plus
accessible). Rien n'est stocké.

Touche propre à Ragoria : l'information garde son origine jusque dans le fichier. Dans le classeur, chaque
cellule tirée d'un document porte en commentaire l'extrait exact, le document et la page, et chaque ligne
indique ses sources ; dans la présentation, les notes de l'orateur de chaque diapositive reprennent les
extraits ; le code est livré avec un LISEZMOI qui relie chaque constante à sa source. Chaque fichier contient
aussi sa fiche de traçabilité (qui l'a produit, quand, à partir de quels documents et de quelles versions),
écrite avec les mots de l'archiviste. La page web, elle, existe en deux versions : à publier (aucune référence
interne, aucun extrait) et de relecture (sources et extraits) : un document interne ne se retrouve pas en
ligne par oubli.
"""

from __future__ import annotations

import html
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime

from .export import INK, LINE, MARK, MUTED, NOTE, TINT, readable, word_document, word_mark, word_table

CITE = re.compile(r"\s?\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")
FIELD = re.compile(r"\[\[([^\[\]\n]{1,80})\]\]")
PAPER = "FFFFFF"
PRODUCER = "Ragoria"
CODE_WARNING = (
    "Code préparé automatiquement à partir des documents : Ragoria ne l'a pas exécuté. Relisez-le, complétez les "
    "valeurs marquées « À COMPLÉTER » et testez-le avant tout usage."
)


# --- Lecture du Markdown de la réponse -------------------------------------------------------------------


@dataclass
class Block:
    kind: str  # heading, para, bullets, table, code
    text: str = ""
    level: int = 0
    items: list[tuple[int, str]] = field(default_factory=list)  # puces : (niveau, texte)
    rows: list[list[str]] = field(default_factory=list)  # tableau : en-têtes puis lignes
    lang: str = ""


_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_BULLET = re.compile(r"^(\s*)(?:[-*•]|\d{1,2}[.)])\s+(.*)$")


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def parse(markdown: str) -> list[Block]:
    """Blocs d'une réponse : titres, paragraphes, listes, tableaux, code. Lecture tolérante : ce qui n'est pas
    reconnu devient un paragraphe, rien n'est perdu."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    para: list[str] = []
    i = 0

    def flush() -> None:
        if para:
            blocks.append(Block("para", " ".join(p.strip() for p in para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            flush()
            lang = stripped[3:].strip().split(" ")[0].lower()
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            blocks.append(Block("code", "\n".join(body), lang=lang))
            i += 1
            continue
        if not stripped:
            flush()
            i += 1
            continue
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", stripped)
        if heading:
            flush()
            blocks.append(Block("heading", heading.group(2).strip(), level=len(heading.group(1))))
            i += 1
            continue
        if "|" in stripped and i + 1 < len(lines) and _TABLE_RULE.match(lines[i + 1]):
            flush()
            rows = [_cells(stripped)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            width = len(rows[0])
            rows = [(r + [""] * width)[:width] for r in rows]
            blocks.append(Block("table", rows=rows))
            continue
        bullet = _BULLET.match(line)
        if bullet:
            flush()
            items: list[tuple[int, str]] = []
            while i < len(lines):
                m = _BULLET.match(lines[i])
                if m:
                    items.append((min(len(m.group(1).replace("\t", "  ")) // 2, 2), m.group(2).strip()))
                elif lines[i].strip() and lines[i].startswith((" ", "\t")) and items:
                    level, text = items[-1]
                    items[-1] = (level, f"{text} {lines[i].strip()}")
                else:
                    break
                i += 1
            blocks.append(Block("bullets", items=items))
            continue
        para.append(stripped.lstrip("> "))
        i += 1
    flush()
    return blocks


def cites(text: str) -> tuple[str, list[int]]:
    """Texte sans ses renvois [n], et les rangs cités dans l'ordre."""
    ranks: list[int] = []
    for group in CITE.findall(text):
        for n in re.split(r"\s*[,;]\s*", group):
            if int(n) not in ranks:
                ranks.append(int(n))
    clean = CITE.sub("", text)
    clean = re.sub(r"[ \t]+([.,)])", r"\1", clean)
    return clean.strip(), ranks


def plain(text: str) -> str:
    """Sans mise en forme Markdown (gras, italique, code en ligne)."""
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _clean(text: str) -> str:
    return _CONTROL.sub("", text or "")


@dataclass
class Material:
    """Ce dont chaque fichier a besoin : la réponse visible, sa question, ses sources, qui et quand."""

    question: str
    answer: str
    citations: list[dict]
    forme: str
    organization: str
    author: str
    produced: datetime
    conversation_id: str

    def __post_init__(self) -> None:
        # Caractères de contrôle (OCR, documents abîmés) retirés : Word, Excel et PowerPoint refuseraient le
        # fichier. Sauts de ligne et tabulations gardés.
        self.question, self.answer = _clean(self.question), _clean(self.answer)
        self.organization, self.author = _clean(self.organization), _clean(self.author)
        self.citations = [{k: _clean(v) if isinstance(v, str) else v for k, v in c.items()} for c in self.citations]

    @property
    def sources(self) -> dict[int, dict]:
        return {c["rank"]: c for c in self.citations if c.get("accessible", True)}

    @property
    def title(self) -> str:
        for b in parse(self.answer):
            if b.kind == "heading" and b.level == 1:
                return cites(plain(b.text))[0][:120]
        return (self.question.strip() or "Production Ragoria")[:120]


def material(view: dict, message_id: str, organization: str, author: str) -> Material | None:
    """Réponse ``message_id`` et sa question, telles que visibles maintenant ; None si masquée ou absente."""
    messages = view["messages"]
    ids = [m["id"] for m in messages]
    if message_id not in ids:
        return None
    i = ids.index(message_id)
    msg = messages[i]
    if msg["role"] != "assistant" or msg.get("masked"):
        return None
    question = messages[i - 1]["content"] if i > 0 and messages[i - 1]["role"] == "user" else ""
    forme = (msg.get("analysis") or {}).get("forme") or ""
    return Material(
        question=question,
        answer=readable(msg["content"]),
        citations=msg.get("citations") or [],
        forme=forme,
        organization=organization,
        author=author,
        produced=datetime.now(),
        conversation_id=view["id"],
    )


def source_label(c: dict) -> str:
    if c.get("web"):
        return f"{c.get('title') or 'page web'} — {c.get('url') or ''}".strip(" —")
    parts = [c.get("title") or "document", c.get("pages") or "", c.get("source") or ""]
    if c.get("modified"):
        y, m, d = c["modified"].split("-")
        parts.append(f"modifié le {d}/{m}/{y}")
    return " — ".join(p for p in parts if p)


def _short(text: str | None, limit: int = 600) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def traceability(m: Material) -> list[tuple[str, str]]:
    """Fiche de traçabilité (métadonnées de description) jointe à chaque fichier."""
    documents = sorted({c.get("title") or "document" for c in m.sources.values()})
    return [
        ("Intitulé", m.title),
        ("Demande d'origine", m.question),
        ("Producteur", m.organization),
        ("Établi par", f"{m.author}, avec l'assistant {PRODUCER}"),
        ("Date de production", m.produced.strftime("%d/%m/%Y à %H:%M")),
        ("Nature", "Document de travail établi automatiquement à partir des documents de l'organisation"),
        ("Documents sources", f"{len(documents)} : " + " ; ".join(documents) if documents else "aucun"),
        ("Contrôle d'accès", "Établi avec les droits de la personne qui l'a téléchargé, vérifiés au téléchargement"),
        ("Avertissement", NOTE),
        ("Référence de la conversation", m.conversation_id),
    ]


# --- Classeur Excel ----------------------------------------------------------------------------------------

_NUMBER = re.compile(r"^[-+−]?\d{1,3}(?:[  \u202f ]?\d{3})*(?:[.,]\d+)?$|^[-+−]?\d+(?:[.,]\d+)?$")
_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_TOTALS = re.compile(
    r"montant|total|co[uû]t|prix|somme|quantit|nombre|effectif|budget|valeur|d[ée]pense|recette|"
    r"amount|cost|price|qty|quantity|count",
    re.I,
)


def cell_value(text: str):
    """Nombre, pourcentage ou date si la cellule n'est que cela ; sinon le texte tel quel.
    Un code à zéros de tête (« 0042 ») reste du texte."""
    t = text.strip()
    percent = t.endswith("%")
    core = t[:-1].strip() if percent else t
    if _NUMBER.match(core) and not re.match(r"^[-+−]?0\d", core):
        digits = re.sub(r"[  \u202f ]", "", core).replace("−", "-").replace(",", ".")
        if digits.count(".") <= 1 and len(digits.replace(".", "").lstrip("+-")) <= 15:
            number = float(digits)
            if percent:
                return number / 100, "0.##%"
            return (int(number) if number.is_integer() and "." not in digits else number), "#,##0.##"
    d = _DATE.match(t)
    if d:
        try:
            return date(int(d.group(3)), int(d.group(2)), int(d.group(1))), "DD/MM/YYYY"
        except ValueError:
            return t, None  # date impossible (mal lue) : gardée telle quelle, jamais corrigée
    return t, None


def workbook_tables(m: Material) -> tuple[list[tuple[str, list[list[str]]]], list[str]]:
    """Tableaux de la réponse avec le nom de leur feuille (titre « ### Feuille : … » qui précède), et le
    reste du texte (remarques)."""
    pending_name = ""
    tables: list[tuple[str, list[list[str]]]] = []
    notes: list[str] = []
    for b in parse(m.answer):
        if b.kind == "heading":
            name = re.sub(r"^(feuille|onglet|sheet)\s*\d*\s*[:–—-]\s*", "", plain(b.text), flags=re.I)
            pending_name = cites(name)[0]
        elif b.kind == "table":
            tables.append((pending_name or f"Tableau {len(tables) + 1}", b.rows))
            pending_name = ""
        elif b.kind == "para":
            notes.append(plain(b.text))
        elif b.kind == "bullets":
            notes += [plain(t) for _, t in b.items]
    return tables, notes


def summed(header: str, numbers: int, rows: int) -> bool:
    """Total par formule : colonne de montants ou de quantités, au moins deux nombres et deux lignes."""
    return numbers >= 2 and rows >= 2 and bool(_TOTALS.search(header))


def _sheet_name(raw: str, used: set[str]) -> str:
    name = re.sub(r"[\[\]:*?/\\]", " ", plain(raw)).strip()[:28] or "Feuille"
    base, n = name, 2
    while name.lower() in used:
        name = f"{base[:25]} {n}"
        n += 1
    used.add(name.lower())
    return name


def to_xlsx(m: Material) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    def safe(value):
        """Caractères de contrôle (OCR, documents abîmés) retirés : Excel refuserait le fichier."""
        return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value

    def clean_row(values):
        return [safe(v) for v in values]

    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    head_font = Font(bold=True, color=INK)
    head_fill = PatternFill("solid", fgColor=TINT)
    thin = Side(style="thin", color=LINE)
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    sources = m.sources

    def comment_for(ranks: list[int]) -> Comment | None:
        known = [r for r in ranks if r in sources]
        if not known:
            return None
        body = "\n\n".join(
            f"[{r}] {source_label(sources[r])}\n« {_short(sources[r].get('excerpt'), 300)} »" for r in known
        )
        comment = Comment(safe(body), PRODUCER)
        comment.width, comment.height = 360, min(420, 90 + 70 * len(known))
        return comment

    formulas: set[tuple[str, str]] = set()  # (feuille, cellule) : seules formules permises, les totaux
    tables, notes = workbook_tables(m)

    for name, rows in tables:
        ws = wb.create_sheet(_sheet_name(name, used))
        header = [cites(plain(h))[0] for h in rows[0]] + ["Sources"]
        ws.append(clean_row(header))
        for col in range(1, len(header) + 1):
            cell = ws.cell(row=1, column=col)
            cell.font, cell.fill, cell.border = head_font, head_fill, border
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        numeric_cols: dict[int, int] = {}
        for r_index, row in enumerate(rows[1:], start=2):
            row_ranks: list[int] = []
            for c_index, raw in enumerate(row, start=1):
                text, ranks = cites(plain(raw))
                value, fmt = cell_value(text)
                cell = ws.cell(row=r_index, column=c_index, value=safe(value) if text else None)
                cell.border = border
                cell.alignment = Alignment(vertical="top", wrap_text=isinstance(value, str))
                if fmt:
                    cell.number_format = fmt
                    if fmt != "DD/MM/YYYY":
                        numeric_cols[c_index] = numeric_cols.get(c_index, 0) + 1
                if comment := comment_for(ranks):
                    cell.comment = comment
                row_ranks += [r for r in ranks if r not in row_ranks]
            src = ws.cell(row=r_index, column=len(header), value=" ".join(f"[{r}]" for r in row_ranks) or None)
            src.border = border
            src.font = Font(color=MUTED, size=9)
            if comment := comment_for(row_ranks):
                src.comment = comment
        last = ws.max_row
        totals = {c: n for c, n in numeric_cols.items() if summed(header[c - 1], n, last - 1)}
        if totals:
            total_row = last + 1
            first_label = next((c for c in range(1, len(header)) if c not in totals), None)
            if first_label:
                ws.cell(row=total_row, column=first_label, value="Total").font = Font(bold=True)
            for c in totals:
                letter = get_column_letter(c)
                cell = ws.cell(row=total_row, column=c, value=f"=SUM({letter}2:{letter}{last})")
                formulas.add((ws.title, cell.coordinate))
                cell.font, cell.number_format = Font(bold=True), "#,##0.##"
            ws.cell(row=total_row, column=len(header), value="calculé par formule").font = Font(
                italic=True, color=MUTED, size=9
            )
        for col in range(1, len(header) + 1):
            letter = get_column_letter(col)
            longest = max((len(str(c.value)) for c in ws[letter] if c.value is not None), default=8)
            ws.column_dimensions[letter].width = max(10, min(48, longest + 2))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{last}"

    if not tables:  # aucune table : le contenu va sur une feuille, ligne par ligne
        ws = wb.create_sheet(_sheet_name("Contenu", used))
        ws.column_dimensions["A"].width = 100
        ws.column_dimensions["B"].width = 14
        ws.append(clean_row(["Contenu", "Sources"]))
        for col in (1, 2):
            ws.cell(row=1, column=col).font, ws.cell(row=1, column=col).fill = head_font, head_fill
        for line in notes:
            text, ranks = cites(line)
            ws.append(clean_row([text, " ".join(f"[{r}]" for r in ranks) or None]))
            ws.cell(row=ws.max_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
            if comment := comment_for(ranks):
                ws.cell(row=ws.max_row, column=1).comment = comment
        notes = []

    ws = wb.create_sheet(_sheet_name("Sources", used))
    ws.append(clean_row(["N°", "Document", "Pages", "Origine", "Modifié le", "Extrait cité"]))
    for col in range(1, 7):
        cell = ws.cell(row=1, column=col)
        cell.font, cell.fill = head_font, head_fill
    for rank, c in sorted(sources.items()):
        modified = None
        if c.get("modified"):
            y, mo, d = (int(x) for x in c["modified"].split("-"))
            modified = date(y, mo, d)
        ws.append(
            clean_row([rank, c.get("title") or "document", c.get("pages"), c.get("source") or c.get("url"), modified,
             _short(c.get("excerpt"), 1500)])
        )  # fmt: skip
        ws.cell(row=ws.max_row, column=5).number_format = "DD/MM/YYYY"
        ws.cell(row=ws.max_row, column=6).alignment = Alignment(wrap_text=True, vertical="top")
    for letter, width in zip("ABCDEF", (6, 40, 12, 20, 12, 90), strict=True):
        ws.column_dimensions[letter].width = width
    ws.freeze_panes = "A2"

    ws = wb.create_sheet(_sheet_name("Traçabilité", used))
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 100
    for label, value in traceability(m):
        ws.append(clean_row([label, value]))
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        ws.cell(row=ws.max_row, column=2).alignment = Alignment(wrap_text=True, vertical="top")
    if notes:
        ws.append(clean_row([]))
        ws.append(clean_row(["Remarques de la réponse", ""]))
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
        for line in notes:
            ws.append(clean_row(["", cites(line)[0]]))
            ws.cell(row=ws.max_row, column=2).alignment = Alignment(wrap_text=True)

    # Un texte venu d'un document qui commence par « = » reste du texte, jamais une formule exécutée.
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f" and (sheet.title, cell.coordinate) not in formulas:
                    cell.data_type = "s"
    props = wb.properties
    props.creator, props.title, props.subject = m.author, m.title, m.question[:250]
    props.keywords, props.description = PRODUCER, NOTE
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --- Présentation ------------------------------------------------------------------------------------------


@dataclass
class Slide:
    title: str
    bullets: list[tuple[int, str]] = field(default_factory=list)
    table: list[list[str]] | None = None
    ranks: list[int] = field(default_factory=list)


def slides_of(m: Material) -> tuple[str, list[Slide]]:
    title = m.title
    slides: list[Slide] = []
    current: Slide | None = None
    for b in parse(m.answer):
        if b.kind == "heading" and b.level == 1:
            continue
        if b.kind == "heading":
            current = Slide(cites(plain(b.text))[0])
            slides.append(current)
            continue
        if current is None:
            current = Slide("En bref")
            slides.append(current)
        if b.kind == "bullets":
            current.bullets += [(lvl, t) for lvl, t in b.items]
        elif b.kind == "para":
            current.bullets.append((0, b.text))
        elif b.kind == "table" and current.table is None:
            current.table = b.rows
        elif b.kind == "code":
            current.bullets += [(0, line) for line in b.text.splitlines()[:8] if line.strip()]
    for s in slides:
        for _, t in s.bullets:
            s.ranks += [r for r in cites(t)[1] if r not in s.ranks]
        for row in s.table or []:
            for c in row:
                s.ranks += [r for r in cites(c)[1] if r not in s.ranks]
    return title, [s for s in slides if s.bullets or s.table]


def to_pptx(m: Material) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Inches, Pt

    ink, paper, tint, muted = (RGBColor.from_string(c) for c in (INK, PAPER, TINT, MUTED))
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    sources = m.sources
    title, slides = slides_of(m)

    def background(slide, color) -> None:
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def write(p, text: str, size, color, bold=False) -> None:
        """Texte d'un paragraphe, morceau par morceau : les champs à compléter sont surlignés, sans crochets."""
        for k, piece in enumerate(FIELD.split(text)):
            if not piece:
                continue
            run = p.add_run()
            run.text = piece
            run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, color
            if k % 2:  # la partie capturée par FIELD
                mark = run._r.get_or_add_rPr().makeelement(qn("a:highlight"), {})
                mark.append(mark.makeelement(qn("a:srgbClr"), {"val": MARK}))
                run._r.rPr.find(qn("a:solidFill")).addnext(mark)

    def text_box(slide, left, top, width, height, text, size, color, bold=False, align=None):
        box = slide.shapes.add_textbox(left, top, width, height)
        frame = box.text_frame
        frame.word_wrap = True
        p = frame.paragraphs[0]
        write(p, text, size, color, bold)
        if align:
            p.alignment = align
        return box

    def notes(slide, ranks: list[int], extra: str = "") -> None:
        lines = [extra] if extra else []
        for r in ranks:
            if r in sources:
                lines.append(f"[{r}] {source_label(sources[r])}\n« {_short(sources[r].get('excerpt'), 700)} »")
        if lines:
            slide.notes_slide.notes_text_frame.text = "\n\n".join(lines)

    # Couverture.
    cover = prs.slides.add_slide(blank)
    background(cover, paper)
    bar = cover.shapes.add_shape(1, Inches(0.8), Inches(2.3), Inches(0.04), Inches(2.6))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ink
    bar.line.fill.background()
    bar.shadow.inherit = False
    text_box(cover, Inches(1.2), Inches(2.1), Inches(11), Inches(2), title, 40, ink, bold=True)
    text_box(
        cover, Inches(1.2), Inches(4.4), Inches(11), Inches(0.8),
        f"{m.organization} · {m.produced:%d/%m/%Y}", 18, muted,
    )  # fmt: skip
    text_box(
        cover, Inches(1.2), Inches(6.5), Inches(11.5), Inches(0.5),
        f"Établi avec {PRODUCER} à partir des documents de l'organisation : vérifiez les sources citées.", 11,
        muted,
    )  # fmt: skip
    notes(cover, [], "Fiche de traçabilité\n" + "\n".join(f"{k} : {v}" for k, v in traceability(m)))

    for s in slides:
        slide = prs.slides.add_slide(blank)
        background(slide, paper)
        text_box(slide, Inches(0.7), Inches(0.45), Inches(11.9), Inches(1.0), cites(plain(s.title))[0], 30, ink, True)
        rule = slide.shapes.add_shape(1, Inches(0.7), Inches(1.4), Inches(11.9), Emu(9525))
        rule.fill.solid()
        rule.fill.fore_color.rgb = RGBColor.from_string(LINE)
        rule.line.fill.background()
        rule.shadow.inherit = False
        top, height = Inches(1.75), Inches(4.7)
        if s.table:
            rows, cols = len(s.table), len(s.table[0])
            shape = slide.shapes.add_table(rows, cols, Inches(0.7), top, Inches(11.9), Inches(0.45) * rows)
            for r, row in enumerate(s.table):
                for c, raw in enumerate(row):
                    cell = shape.table.cell(r, c)
                    write(
                        cell.text_frame.paragraphs[0], cites(plain(raw))[0], 14 if rows <= 6 else 11, ink, bold=r == 0
                    )
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = tint if r == 0 else paper
            top = top + Inches(0.45) * rows + Inches(0.25)
            height = max(Inches(0.5), Inches(6.5) - top)
        if s.bullets:
            box = slide.shapes.add_textbox(Inches(0.7), top, Inches(11.9), height)
            frame = box.text_frame
            frame.word_wrap = True
            frame.vertical_anchor = MSO_ANCHOR.TOP
            words = sum(len(t.split()) for _, t in s.bullets)
            size = 24 if words <= 45 and len(s.bullets) <= 5 else 20 if words <= 80 else 16 if words <= 130 else 13
            if s.table:
                size = min(size, 16)
            for k, (level, raw) in enumerate(s.bullets):
                p = frame.paragraphs[0] if k == 0 else frame.add_paragraph()
                text, _ = cites(plain(raw))
                write(p, ("•  " if level == 0 else "–  ") + text, size - 3 * level, ink)
                p.level = level
                p.space_after = Pt(10)
        if s.ranks:
            known = [r for r in s.ranks if r in sources]
            footer = "Sources : " + " · ".join(
                f"[{r}] {sources[r].get('title') or 'document'}"
                + (f", {sources[r]['pages']}" if sources[r].get("pages") else "")
                for r in known
            )
            if known:
                text_box(slide, Inches(0.7), Inches(6.75), Inches(11.9), Inches(0.5), _short(footer, 230), 10, muted)
        notes(slide, s.ranks)

    if sources:
        slide = prs.slides.add_slide(blank)
        background(slide, paper)
        text_box(slide, Inches(0.7), Inches(0.45), Inches(11.9), Inches(1.0), "Sources", 30, ink, True)
        box = slide.shapes.add_textbox(Inches(0.7), Inches(1.6), Inches(11.9), Inches(5.4))
        frame = box.text_frame
        frame.word_wrap = True
        size = 16 if len(sources) <= 8 else 12
        for k, (rank, c) in enumerate(sorted(sources.items())):
            p = frame.paragraphs[0] if k == 0 else frame.add_paragraph()
            write(p, f"[{rank}] {source_label(c)}", size, ink)
            p.alignment = PP_ALIGN.LEFT
        notes(slide, sorted(sources))

    props = prs.core_properties
    props.author, props.title, props.subject = m.author, title, m.question[:250]
    props.keywords, props.comments = PRODUCER, NOTE
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# --- Page web ----------------------------------------------------------------------------------------------


def _inline(text: str, links: bool, sources: dict[int, dict]) -> str:
    """Texte échappé, gras et italique ; renvois [n] en appels de note (relecture) ou retirés (à publier)."""

    def cite(match: re.Match[str]) -> str:
        if not links:
            return ""
        ranks = [int(n) for n in re.split(r"\s*[,;]\s*", match.group(1))]
        return "".join(
            f'<sup><a href="#source-{r}" title="{html.escape(sources[r].get("title") or "document")}">{r}</a></sup>'
            for r in ranks
            if r in sources
        )

    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = FIELD.sub(r'<mark title="à compléter">\1</mark>', out)
    out = CITE.sub(cite, out)
    return re.sub(r"[ \t]+([.,)])", r"\1", out)


def _slug(text: str, used: set[str]) -> str:
    base = re.sub(
        r"[^a-z0-9]+",
        "-",
        "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c)),
    )
    base = base.strip("-")[:40] or "section"
    slug, n = base, 2
    while slug in used:
        slug = f"{base}-{n}"
        n += 1
    used.add(slug)
    return slug


SITE_CSS = """
:root{--ink:#0F0F11;--paper:#FFFFFF;--tint:#F6F6F7;--mark:#FFE9A3;--muted:#5D5E66;--line:#E6E7EA}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:17px/1.65 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);
background:var(--paper)}
header.hero{padding:88px 24px 48px}
.wrap{max-width:880px;margin:0 auto;padding:0 24px}
.hero h1{font-size:clamp(30px,6vw,48px);line-height:1.1;margin:0 0 16px;letter-spacing:-.01em}
.hero p{font-size:19px;color:var(--muted);margin:0;max-width:680px}
nav{position:sticky;top:0;background:var(--paper);border-bottom:1px solid var(--line);z-index:2}
nav .wrap{display:flex;gap:18px;overflow-x:auto;padding:12px 24px;white-space:nowrap}
nav a{color:var(--muted);text-decoration:none;font-size:15px}nav a:hover{color:var(--ink)}
main section{padding:40px 0;border-bottom:1px solid var(--line)}
h2{font-size:clamp(22px,4vw,30px);margin:0 0 14px}h3{font-size:20px;margin:24px 0 8px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:15px;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}th{background:var(--tint)}
sup a{color:var(--muted);text-decoration:none;font-size:12px;margin-left:1px}
mark{background:var(--mark);padding:0 3px;border-radius:3px}
code{background:var(--tint);padding:1px 5px;border-radius:4px;font-size:.92em}
pre{background:var(--tint);padding:14px;border-radius:8px;overflow-x:auto}
.sources{font-size:15px}.sources li{margin:8px 0}.sources details{color:var(--muted)}
.review{background:var(--tint);color:var(--ink);padding:10px 24px;font-size:14px;text-align:center}
footer{padding:28px 0 48px;color:var(--muted);font-size:14px}
"""


def to_html(m: Material, review: bool) -> bytes:
    """Page autonome (aucun script, aucune ressource extérieure). ``review`` : version de relecture avec les
    sources et leurs extraits ; sinon page à publier, sans aucune référence aux documents internes."""
    sources = m.sources
    blocks = parse(m.answer)
    title = m.title
    lead = ""
    rest = [b for b in blocks if not (b.kind == "heading" and b.level == 1)]
    if rest and rest[0].kind == "para":
        lead = rest.pop(0).text
    used: set[str] = set()
    sections: list[tuple[str, str, list[str]]] = []
    current: list[str] = []
    sections.append(("", "", current))
    for b in rest:
        if b.kind == "heading" and b.level == 2:
            heading = cites(plain(b.text))[0]
            current = []
            sections.append((heading, _slug(heading, used), current))
            continue
        if b.kind == "heading":
            current.append(f"<h3>{_inline(b.text, review, sources)}</h3>")
        elif b.kind == "para":
            current.append(f"<p>{_inline(b.text, review, sources)}</p>")
        elif b.kind == "bullets":
            current.append("<ul>" + "".join(f"<li>{_inline(t, review, sources)}</li>" for _, t in b.items) + "</ul>")
        elif b.kind == "table":
            head = "".join(f"<th>{_inline(c, review, sources)}</th>" for c in b.rows[0])
            body = "".join(
                "<tr>" + "".join(f"<td>{_inline(c, review, sources)}</td>" for c in row) + "</tr>" for row in b.rows[1:]
            )
            current.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
        elif b.kind == "code":
            current.append(f"<pre><code>{html.escape(b.text)}</code></pre>")
    nav = "".join(f'<a href="#{slug}">{html.escape(h)}</a>' for h, slug, _ in sections if slug)
    body = []
    for heading, slug, parts in sections:
        if not parts and not heading:
            continue
        open_tag = f'<section id="{slug}"><h2>{html.escape(heading)}</h2>' if heading else "<section>"
        body.append(open_tag + "".join(parts) + "</section>")
    if review and sources:
        items = "".join(
            f'<li id="source-{r}"><strong>[{r}]</strong> {html.escape(source_label(c))}'
            + (f"<details><summary>Extrait cité</summary>{html.escape(_short(c.get('excerpt'), 1200))}</details>"
               if c.get("excerpt") else "")
            + "</li>"
            for r, c in sorted(sources.items())
        )  # fmt: skip
        body.append(f'<section id="sources" class="sources"><h2>Sources</h2><ol>{items}</ol></section>')
    banner = (
        '<div class="review">Version de relecture : elle contient des références et des extraits de documents '
        "internes. Pour la mise en ligne, utilisez la version « à publier ».</div>"
        if review
        else ""
    )
    footer = (
        f"Page préparée le {m.produced:%d/%m/%Y} avec {PRODUCER} à partir des documents de "
        f"{html.escape(m.organization)}." + (" Vérifiez chaque information dans les sources citées." if review else "")
    )
    page = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<meta name="generator" content="{PRODUCER}">
{'<meta name="robots" content="noindex">' if review else ""}
<title>{html.escape(title)}</title>
<style>{SITE_CSS}</style>
</head>
<body>
{banner}
<header class="hero"><div class="wrap"><div class="bar"></div><h1>{html.escape(title)}</h1>
{f"<p>{_inline(lead, review, sources)}</p>" if lead else ""}</div></header>
{f'<nav aria-label="Sommaire"><div class="wrap">{nav}</div></nav>' if nav else ""}
<main class="wrap">{"".join(body)}</main>
<footer class="wrap">{footer}</footer>
</body>
</html>
"""
    return page.encode("utf-8")


# --- Code --------------------------------------------------------------------------------------------------

EXTENSIONS = {
    "python": "py", "py": "py", "javascript": "js", "js": "js", "typescript": "ts", "ts": "ts", "html": "html",
    "css": "css", "sql": "sql", "php": "php", "java": "java", "bash": "sh", "sh": "sh", "shell": "sh",
    "json": "json", "yaml": "yaml", "yml": "yml", "svg": "svg", "csharp": "cs", "cs": "cs", "c": "c",
    "cpp": "cpp", "go": "go", "htm": "html",
    "rust": "rs", "ruby": "rb", "vba": "bas", "vb": "vb", "powershell": "ps1", "r": "r", "kotlin": "kt",
    "dart": "dart", "xml": "xml", "markdown": "md", "md": "md", "jsx": "jsx", "tsx": "tsx",
}  # fmt: skip
_FILE_HINT = re.compile(
    r"^\s*(?:#|//|--|/\*|<!--|;|')\s*(?:fichier|file|nom du fichier)\s*:\s*([\w./ -]+?)\s*(?:\*/|-->)?\s*$", re.I
)


def _safe_name(name: str, used: set[str]) -> str:
    """Nom de fichier sans dossier ni caractère risqué ; jamais « ../ » ni fichier caché."""
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).lstrip("._")[:80] or "fichier"
    base, dot, ext = name.rpartition(".")
    if not dot:
        base, ext = name, ""
    candidate, n = name, 2
    while candidate.lower() in used or candidate.lower() in {"lisezmoi.md", "sources.md"}:
        candidate = f"{base}_{n}.{ext}" if ext else f"{base}_{n}"
        n += 1
    used.add(candidate.lower())
    return candidate


def code_files(m: Material) -> list[tuple[str, str]]:
    used: set[str] = set()
    files: list[tuple[str, str]] = []
    for k, b in enumerate((b for b in parse(m.answer) if b.kind == "code"), start=1):
        lines = b.text.split("\n")
        hint = _FILE_HINT.match(lines[0]) if lines else None
        name = hint.group(1).strip() if hint else f"code_{k}.{EXTENSIONS.get(b.lang, 'txt')}"
        files.append((_safe_name(name, used), b.text.rstrip() + "\n"))
    return files


def to_zip(m: Material) -> bytes:
    files = code_files(m)
    names = iter(name for name, _ in files)
    explained: list[str] = []
    for b in parse(m.answer):
        if b.kind == "code":
            explained.append(f"→ voir le fichier `{next(names, 'code')}`")
        elif b.kind == "heading":
            explained.append(f"{'#' * max(2, b.level)} {b.text}")
        elif b.kind == "para":
            explained.append(b.text)
        elif b.kind == "bullets":
            explained += [f"{'  ' * lvl}- {t}" for lvl, t in b.items]
        elif b.kind == "table":
            explained += ["| " + " | ".join(r) + " |" for r in b.rows[:1]]
            explained += ["|" + "---|" * len(b.rows[0])]
            explained += ["| " + " | ".join(r) + " |" for r in b.rows[1:]]
        explained.append("")
    readme = [f"# {m.title}", "", f"> {CODE_WARNING}", "", f"Demande : {m.question}", "", *explained]
    sources_md = ["# Sources", "", "Les commentaires « source n » du code renvoient à cette liste.", ""]
    for rank, c in sorted(m.sources.items()):
        sources_md += [f"## [{rank}] {source_label(c)}", "", f"> {_short(c.get('excerpt'), 1500)}", ""]
    sources_md += ["# Traçabilité", ""] + [f"- **{k}** : {v}" for k, v in traceability(m)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LISEZMOI.md", "\n".join(readme).strip() + "\n")
        z.writestr("SOURCES.md", "\n".join(sources_md).strip() + "\n")
        for name, content in files:
            z.writestr(name, content)
    return buf.getvalue()


# --- Texte rédigé (Word) -----------------------------------------------------------------------------------


def to_docx(m: Material) -> bytes:
    from docx.shared import Pt, RGBColor

    doc = word_document()
    sources = m.sources
    muted = RGBColor.from_string(MUTED)

    def runs(paragraph, text: str) -> None:
        """Gras, champs à compléter surlignés, renvois [n] en exposant."""
        pattern = re.compile(r"(\*\*.+?\*\*|\[\[[^\[\]\n]{1,80}\]\]|\s?\[\d{1,3}(?:\s*[,;]\s*\d{1,3})*\])")
        for piece in pattern.split(text):
            if not piece:
                continue
            if piece.startswith("**") and piece.endswith("**"):
                paragraph.add_run(plain(piece[2:-2])).bold = True
            elif FIELD.fullmatch(piece):
                word_mark(paragraph.add_run(piece[2:-2]))
            elif CITE.fullmatch(piece):
                run = paragraph.add_run("[" + piece.strip()[1:-1].replace(" ", "") + "]")
                run.font.superscript = True
                run.font.color.rgb = muted
            else:
                paragraph.add_run(plain(piece))

    for b in parse(m.answer):
        if b.kind == "heading":
            doc.add_heading(cites(plain(b.text))[0], level=0 if b.level == 1 else min(b.level - 1, 3))
        elif b.kind == "para":
            runs(doc.add_paragraph(), b.text)
        elif b.kind == "bullets":
            for level, text in b.items:
                runs(doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2"), text)
        elif b.kind == "table":
            table = doc.add_table(rows=len(b.rows), cols=len(b.rows[0]))
            word_table(table)
            for r, row in enumerate(b.rows):
                for c, raw in enumerate(row):
                    cell = table.cell(r, c)
                    cell.text = ""
                    runs(cell.paragraphs[0], raw)
                    if r == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif b.kind == "code":
            p = doc.add_paragraph(b.text)
            for run in p.runs:
                run.font.name, run.font.size = "Consolas", Pt(9)
    if FIELD.search(m.answer):
        p = doc.add_paragraph()
        r = p.add_run("Les passages surlignés sont à compléter : les documents ne les précisent pas.")
        r.italic, r.font.size, r.font.color.rgb = True, Pt(9), muted
    if sources:
        doc.add_heading("Sources", level=2)
        for rank, c in sorted(sources.items()):
            p = doc.add_paragraph(f"[{rank}] {source_label(c)}")
            p.runs[0].font.size = Pt(9)
    section = doc.sections[0]
    footer = section.footer.paragraphs[0]
    footer.text = f"Document de travail établi avec {PRODUCER} le {m.produced:%d/%m/%Y} à partir des documents de " + (
        f"{m.organization} — à relire avant diffusion."
    )
    footer.runs[0].font.size, footer.runs[0].font.color.rgb = Pt(8), muted
    props = doc.core_properties
    props.author, props.title, props.subject = m.author, m.title, m.question[:250]
    props.keywords, props.comments = PRODUCER, NOTE
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# --- Code exécuté dans l'aperçu (ADR-0088) ------------------------------------------------------------------

# Le code s'exécute dans une origine opaque, sans réseau : ni cookies, ni stockage de Ragoria, ni requête vers
# l'installation ou ailleurs (connect-src, img-src, font-src fermés), ni formulaire, ni fenêtre, ni navigation.
_PAGE_CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; "
    "font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none'; base-uri 'none'"
)
RUN_CSP = f"{_PAGE_CSP}; frame-ancestors 'self'; sandbox allow-scripts"  # en-tête HTTP (le <meta> ne peut pas tout)
_RUN_META = f'<meta http-equiv="Content-Security-Policy" content="{_PAGE_CSP}">'
_RUNNABLE_KIND = {"html": "html", "htm": "html", "svg": "svg", "css": "css", "js": "js", "mjs": "js"}
# Erreurs du code montrées dans le résultat, comme la console d'un éditeur (texte seul, jamais interprété).
_ERRORS = """<script>(function(){function show(m){var d=document.getElementById("__ragoria_erreurs");if(!d){\
d=document.createElement("pre");d.id="__ragoria_erreurs";d.setAttribute("style","position:fixed;left:8px;right:8px;\
bottom:8px;margin:0;padding:10px 12px;max-height:40%;overflow:auto;background:#3b1212;color:#ffd7d7;\
font:12px/1.5 ui-monospace,monospace;border-radius:8px;white-space:pre-wrap;z-index:2147483647");\
(document.body||document.documentElement).appendChild(d);}d.textContent+=m+"\\n";}\
window.addEventListener("error",function(e){show("Erreur : "+e.message+(e.lineno?" (ligne "+e.lineno+")":""));});\
window.addEventListener("unhandledrejection",function(e){show("Erreur : "+(e.reason&&e.reason.message||e.reason));});\
})();</script>"""


def _inline_safe(text: str, tag: str) -> str:
    """Contenu placé dans une balise <script> ou <style> : il ne peut pas la refermer."""
    return re.sub(rf"</(?={tag})", r"<\\/", text, flags=re.I)


def _tag(tag: str, content: str) -> str:
    return f"<{tag}>{_inline_safe(content, tag)}</{tag}>"


def runnable_page(m: Material) -> bytes | None:
    """Page qui exécute le code de la réponse : le fichier HTML (index.html d'abord) avec ses feuilles de
    style et scripts de la même réponse intégrés ; sinon une page qui accueille le SVG, le CSS et le
    JavaScript. None si la réponse ne contient rien d'exécutable dans un navigateur."""
    files = {n: c for n, c in code_files(m) if n.rsplit(".", 1)[-1].lower() in _RUNNABLE_KIND}
    if not files:
        return None
    by_kind: dict[str, list[tuple[str, str]]] = {}
    for name, content in files.items():
        by_kind.setdefault(_RUNNABLE_KIND[name.rsplit(".", 1)[-1].lower()], []).append((name, content))
    used: set[str] = set()
    pages = by_kind.get("html", [])
    if pages:
        name, page = next(((n, c) for n, c in pages if n.lower() == "index.html"), pages[0])
        used.add(name)

        def link(match: re.Match[str]) -> str:
            target = match.group(1).split("/")[-1]
            if target in files and target.endswith(".css"):
                used.add(target)
                return _tag("style", files[target])
            return ""  # feuille de style extérieure : jamais chargée (aucun réseau)

        def script(match: re.Match[str]) -> str:
            target = match.group(2).split("/")[-1]
            if target in files and target.rsplit(".", 1)[-1] in ("js", "mjs"):
                used.add(target)
                kind = ' type="module"' if "module" in match.group(1) else ""
                return f"<script{kind}>{_inline_safe(files[target], 'script')}</script>"
            return ""  # script extérieur (CDN) : jamais chargé

        page = re.sub(r"<link\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>", link, page, flags=re.I)
        page = re.sub(r"<script\b([^>]*?)src=[\"']([^\"']+)[\"'][^>]*>\s*</script>", script, page, flags=re.I)
        # Fichiers de la réponse que la page n'appelle pas : ajoutés quand même (souvent oubliés par le modèle).
        extra_css = "".join(_tag("style", c) for n, c in by_kind.get("css", []) if n not in used)
        extra_js = "".join(_tag("script", c) for n, c in by_kind.get("js", []) if n not in used)
        head = f"{_RUN_META}{_ERRORS}{extra_css}"
        if re.search(r"<head[^>]*>", page, flags=re.I):
            page = re.sub(r"(<head[^>]*>)", lambda x: x.group(1) + head, page, count=1, flags=re.I)
        else:
            page = head + page
        if re.search(r"</body>", page, flags=re.I):
            page = re.sub(r"</body>", lambda x: extra_js + x.group(0), page, count=1, flags=re.I)
        else:
            page += extra_js
        return page.encode("utf-8")
    svg = "".join(c for _, c in by_kind.get("svg", []))
    css = "".join(_tag("style", c) for _, c in by_kind.get("css", []))
    js = "".join(_tag("script", c) for _, c in by_kind.get("js", []))
    base = "body{margin:16px;font:16px/1.5 system-ui,sans-serif}svg{max-width:100%;height:auto}"
    shell = (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"{_RUN_META}{_ERRORS}<style>{base}</style>{css}</head><body>{svg}{js}</body></html>"
    )
    return shell.encode("utf-8")


# --- Aperçu dans l'application -----------------------------------------------------------------------------

VIEWS = ("classeur", "diapositives", "page", "code", "document")
DEFAULT_VIEW = {
    "tableur": "classeur",
    "presentation": "diapositives",
    "site": "page",
    "code": "code",
    "redaction": "document",
}


def _display(value, fmt: str | None) -> str:
    """Valeur telle qu'Excel l'afficherait en français (espaces de milliers, virgule décimale)."""
    if fmt == "DD/MM/YYYY" and isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if fmt == "0.##%":
        return _number(value * 100) + " %"
    if fmt:
        return _number(value)
    return str(value)


def _number(value: float) -> str:
    text = f"{value:,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"
    return text.replace(",", "\u202f").replace(".", ",")


def _cell(raw: str) -> dict:
    text, ranks = cites(plain(raw))
    value, fmt = cell_value(text)
    shown = _display(value, fmt) if text else ""
    return {"texte": shown, "nombre": bool(fmt and fmt != "DD/MM/YYYY"), "sources": ranks}


def preview(m: Material, view: str) -> dict:
    """Ce que l'application affiche sans téléchargement : le même contenu que le fichier, en données
    (jamais de HTML venu de la réponse, sauf la page web, servie à part et isolée)."""
    sources = [
        {"rang": r, "document": c.get("title") or "document", "reference": source_label(c),
         "extrait": _short(c.get("excerpt"), 900)}
        for r, c in sorted(m.sources.items())
    ]  # fmt: skip
    out: dict = {"vue": view, "titre": m.title, "sources": sources, "tracabilite": traceability(m)}
    if view == "classeur":
        tables, notes = workbook_tables(m)
        sheets = []
        for name, rows in tables:
            header = [cites(plain(h))[0] for h in rows[0]]
            body = [[_cell(c) for c in row] for row in rows[1:]]
            total = []
            for k, head in enumerate(header):
                values = [cell_value(cites(plain(r[k]))[0]) for r in rows[1:]]
                numbers = [v for v, f in values if f and f not in ("DD/MM/YYYY", "0.##%")]
                total.append(_number(sum(numbers)) if summed(head, len(numbers), len(body)) else None)
            sheets.append({
                "nom": name, "entetes": header, "lignes": body,
                "total": total if any(t is not None for t in total) else None,
            })  # fmt: skip
        if not tables:
            sheets.append({
                "nom": "Contenu", "entetes": ["Contenu"], "total": None,
                "lignes": [[{"texte": cites(n)[0], "nombre": False, "sources": cites(n)[1]}] for n in notes],
            })  # fmt: skip
            notes = []
        out["feuilles"] = sheets
        out["remarques"] = [cites(n)[0] for n in notes]
    elif view == "diapositives":
        title, slides = slides_of(m)
        out["couverture"] = {"titre": title, "sous_titre": f"{m.organization} · {m.produced:%d/%m/%Y}"}
        out["diapositives"] = [
            {
                "titre": cites(plain(sl.title))[0],
                "puces": [{"niveau": lvl, "texte": cites(plain(t))[0]} for lvl, t in sl.bullets],
                "tableau": [[cites(plain(c))[0] for c in row] for row in sl.table] if sl.table else None,
                "sources": sl.ranks,
            }
            for sl in slides
        ]
    elif view == "code":
        out["fichiers"] = [
            {"nom": name, "langage": name.rsplit(".", 1)[-1] if "." in name else "", "contenu": content}
            for name, content in code_files(m)
        ]
        out["explications"] = [
            cites(plain(b.text))[0] if b.kind != "bullets" else " · ".join(cites(plain(t))[0] for _, t in b.items)
            for b in parse(m.answer)
            if b.kind in ("para", "bullets")
        ]
        out["avertissement"] = CODE_WARNING
        out["executable"] = runnable_page(m) is not None
    elif view == "document":
        blocks = []
        for b in parse(m.answer):
            if b.kind == "table":
                blocks.append({"type": "tableau", "lignes": [[cites(plain(c))[0] for c in r] for r in b.rows]})
            elif b.kind == "bullets":
                items = [cites(t) for _, t in b.items]
                blocks.append({"type": "liste", "elements": [{"texte": t, "sources": r} for t, r in items]})
            elif b.kind == "code":
                blocks.append({"type": "code", "texte": b.text})
            else:
                text, ranks = cites(b.text)
                blocks.append({"type": "titre" if b.kind == "heading" else "paragraphe", "niveau": b.level,
                               "texte": text, "sources": ranks})  # fmt: skip
        out["blocs"] = blocks
    return out


# --- Catalogue des formats ---------------------------------------------------------------------------------

FORMATS = {
    "xlsx": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "pptx": (to_pptx, "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "html": (lambda m: to_html(m, review=False), "text/html; charset=utf-8"),
    "html-relecture": (lambda m: to_html(m, review=True), "text/html; charset=utf-8"),
    "zip": (to_zip, "application/zip"),
    "docx": (to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}
EXTENSION = {"html-relecture": "html"}


def filename(m: Material, fmt: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", m.title, flags=re.UNICODE).strip()[:60] or "production"
    suffix = "_relecture" if fmt == "html-relecture" else ""
    return f"{base.replace(' ', '_')}{suffix}_{m.produced:%Y%m%d}.{EXTENSION.get(fmt, fmt)}"
