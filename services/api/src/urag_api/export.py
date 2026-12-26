# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Export des réponses en Markdown, Word et PDF (cahier des charges §8.4 et §10.4).

Le contenu exporté est exactement celui que l'utilisateur peut voir à cet instant
(``conversation_view``) : droits revérifiés, réponse masquée si un document cité n'est plus
accessible, extraits retirés des sources devenues inaccessibles. Les références [n] du texte
renvoient à la liste « Sources » qui suit chaque réponse.
"""

from __future__ import annotations

import io
import re
from datetime import datetime
from xml.sax.saxutils import escape

NOTE = "Réponses générées à partir des documents de l'organisation : vérifiez-les dans les sources citées."
MAX_EXCERPT = 400


def _excerpt(text: str | None) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= MAX_EXCERPT else text[: MAX_EXCERPT - 1].rstrip() + "…"


def _source_line(c: dict) -> str:
    if not c["accessible"]:
        return f"[{c['rank']}] document devenu inaccessible"
    if c.get("web"):  # source web (ADR-0056) : page publique, adresse en toutes lettres
        when = f"publié le {'/'.join(reversed(c['modified'].split('-')))}" if c.get("modified") else ""
        parts = [c["title"] or "page", c.get("url") or "", when]
        return f"[{c['rank']}] Source web — " + " — ".join(p for p in parts if p)
    parts = [c["title"] or "document", c.get("pages") or "", c.get("source") or ""]
    date = ""
    if c.get("modified"):
        y, m, d = c["modified"].split("-")
        date = f"modifié le {d}/{m}/{y}"
    warning = f"attention : {c['warning']}" if c.get("warning") else ""
    return f"[{c['rank']}] " + " — ".join(p for p in [*parts, date, warning] if p)


def readable(answer: str) -> str:
    """Reconstitutions (ADR-0046) écrites en toutes lettres : lisibles dans tout format et toute police."""
    answer = re.sub(r"⟦\s*illisible\s*⟧", "[illisible]", answer)
    return re.sub(r"⟦([^⟦⟧]*)⟧", r"[reconstitué : \1]", answer)


UNPROVEN = "Aucun passage des documents ne confirme cette réponse : vérifiez-la avant de vous en servir."


def calculation(answer: dict) -> tuple[str, list[tuple[str, str]]] | None:
    """Calcul refait par le serveur (ADR-0103) : (titre, [(opération, résultat)]), ou ``None``."""
    sheet = answer.get("analysis") or {}
    if sheet.get("type") != "calcul":
        return None
    rows = []
    for x in sheet["lignes"]:
        operation = " ".join(t["t"] for t in x["termes"]).replace("( ", "(").replace(" )", ")")
        result = f"{x['resultat']} {x.get('unite', '')}".rstrip()
        rows.append((f"{x['libelle']} : {operation} = " if x["libelle"] else f"{operation} = ", result))
    checked = "opérations refaites et vérifiées par Ragoria" if sheet["verifie"] else "à vérifier"
    return f"Le calcul ({checked})", rows


def unproven(answer: dict) -> bool:
    return (answer.get("analysis") or {}).get("type") == "sans_source"


def turns(view: dict) -> list[tuple[str, dict | None]]:
    """(question, réponse) dans l'ordre de la conversation."""
    out: list[tuple[str, dict | None]] = []
    for m in view["messages"]:
        if m["role"] == "user":
            out.append((m["content"], None))
        else:
            m = {**m, "content": readable(m["content"])}
            if out and out[-1][1] is None:
                out[-1] = (out[-1][0], m)
            else:
                out.append(("", m))
    return out


def header(view: dict, organization: str, author: str) -> list[str]:
    return [
        view["title"] or "Conversation",
        f"{organization} — {author} — exporté le {datetime.now().strftime('%d/%m/%Y à %H:%M')}",
        NOTE,
    ]


def to_markdown(view: dict, organization: str, author: str) -> bytes:
    title, meta, note = header(view, organization, author)
    lines = [f"# {title}", "", f"_{meta}_", "", f"> {note}", ""]
    for question, answer in turns(view):
        if question:
            lines += [f"## Question : {question}", ""]
        if answer:
            lines += [answer["content"], ""]
            if calc := calculation(answer):
                lines += [f"**{calc[0]}**", "", *(f"- {operation}**{result}**" for operation, result in calc[1]), ""]
            if unproven(answer):
                lines += [f"> {UNPROVEN}", ""]
            if answer["citations"]:
                lines += ["**Sources**", ""]
                for c in answer["citations"]:
                    lines.append(f"- {_source_line(c)}")
                    if c.get("excerpt"):
                        lines.append(f"  > {_excerpt(c['excerpt'])}")
                lines.append("")
    return "\n".join(lines).encode("utf-8")


INK, MUTED, LINE, TINT, MARK = "0F0F11", "5D5E66", "DCDDE1", "F6F6F7", "FFE9A3"


def _xml(tag: str, **attributes: str):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    element = OxmlElement(tag)
    for name, value in attributes.items():
        element.set(qn(f"w:{name}"), value)
    return element


def word_document():
    """Document Word à la charte (ADR-0097) : encre sur blanc, une seule police, ni bleu ni filet décoratif."""
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    doc = Document()
    sizes = {"Normal": 11, "Title": 24, "Heading 1": 16, "Heading 2": 13.5, "Heading 3": 11.5}
    for name, size in sizes.items():
        style = doc.styles[name]
        style.font.name, style.font.size = "Calibri", Pt(size)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for slot in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{slot}"), None)  # sinon la police du thème l'emporte
        if name != "Normal":
            style.font.color.rgb, style.font.bold = RGBColor.from_string(INK), True
    title = doc.styles["Title"].element.get_or_add_pPr()
    for border in title.findall(qn("w:pBdr")):
        title.remove(border)
    doc.styles["Normal"].paragraph_format.space_after = Pt(8)
    return doc


def word_mark(run) -> None:
    """Le surligneur de Ragoria : la même teinte que dans l'application."""
    run._r.get_or_add_rPr().append(_xml("w:shd", val="clear", color="auto", fill=MARK))


def word_table(table) -> None:
    """Filets gris fins et en-tête légèrement teinté."""
    from docx.shared import Pt

    borders = _xml("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_xml(f"w:{side}", val="single", sz="4", space="0", color=LINE))
    properties = table._tbl.tblPr
    after = [e for e in properties if e.tag.rsplit("}", 1)[-1] in ("shd", "tblLayout", "tblCellMar", "tblLook")]
    after[0].addprevious(borders) if after else properties.append(borders)  # ordre imposé par le format
    for cell in table.rows[0].cells:
        cell._tc.get_or_add_tcPr().append(_xml("w:shd", val="clear", color="auto", fill=TINT))
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)


def to_docx(view: dict, organization: str, author: str) -> bytes:
    from docx.shared import Pt, RGBColor

    title, meta, note = header(view, organization, author)
    doc = word_document()
    doc.core_properties.title = title
    doc.core_properties.author = author
    doc.add_heading(title, level=0)
    p = doc.add_paragraph(meta)
    p.runs[0].italic = True
    p = doc.add_paragraph(note)
    p.runs[0].font.size = Pt(9)
    p.runs[0].font.color.rgb = RGBColor.from_string(MUTED)
    for question, answer in turns(view):
        if question:
            doc.add_heading(question, level=2)
        if answer:
            for para in answer["content"].split("\n"):
                if para.strip():
                    doc.add_paragraph(para)
            if calc := calculation(answer):
                doc.add_paragraph().add_run(calc[0]).bold = True
                for operation, result in calc[1]:
                    line = doc.add_paragraph(operation, style="List Bullet")
                    line.add_run(result).bold = True
            if unproven(answer):
                doc.add_paragraph().add_run(UNPROVEN).italic = True
            if answer["citations"]:
                doc.add_paragraph().add_run("Sources").bold = True
                for c in answer["citations"]:
                    doc.add_paragraph(_source_line(c), style="List Bullet")
                    if c.get("excerpt"):
                        q = doc.add_paragraph(_excerpt(c["excerpt"]))
                        q.paragraph_format.left_indent = Pt(18)
                        q.runs[0].font.size = Pt(9)
                        q.runs[0].italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# Signes courants absents des polices standard du PDF : l'espace fine des milliers sortait en « 969?000 ».
_PDF_SIGNS = str.maketrans(
    {
        "\u202f": "\u00a0",
        "\u2009": "\u00a0",
        "\u2011": "-",
        "\u2212": "\u2013",
        "≥": ">=",
        "≤": "<=",
        "→": "->",
        "≈": "~",
    }
)


def _pdf_text(text: str) -> str:
    # Polices standard du PDF (WinAnsi) : les caractères hors de ce jeu sont remplacés, jamais perdus en silence.
    safe = text.translate(_PDF_SIGNS).encode("cp1252", errors="replace").decode("cp1252")
    return escape(safe).replace("\n", "<br/>")


def to_pdf(view: dict, organization: str, author: str) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    title, meta, note = header(view, organization, author)
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("t", parent=base["Title"], fontSize=17, spaceAfter=4),
        "meta": ParagraphStyle("m", parent=base["Normal"], fontSize=8.5, textColor=HexColor(f"#{MUTED}")),
        "q": ParagraphStyle("q", parent=base["Heading3"], spaceBefore=12, textColor=HexColor(f"#{INK}")),
        "a": ParagraphStyle("a", parent=base["Normal"], fontSize=10.5, leading=15),
        "calc": ParagraphStyle("c", parent=base["Normal"], fontSize=9.5, leading=13, leftIndent=8, spaceBefore=3),
        "src": ParagraphStyle("s", parent=base["Normal"], fontSize=8.5, leading=11, leftIndent=8, spaceBefore=3),
        "ex": ParagraphStyle(
            "e", parent=base["Italic"], fontSize=8, leading=10.5, leftIndent=16, textColor=HexColor(f"#{MUTED}")
        ),
    }
    story = [
        Paragraph(_pdf_text(title), styles["title"]),
        Paragraph(_pdf_text(meta), styles["meta"]),
        Paragraph(_pdf_text(note), styles["meta"]),
        Spacer(1, 6 * mm),
    ]
    for question, answer in turns(view):
        if question:
            story.append(Paragraph(_pdf_text(question), styles["q"]))
        if answer:
            story.append(Paragraph(_pdf_text(answer["content"]), styles["a"]))
            if calc := calculation(answer):
                story.append(Paragraph(f"<b>{_pdf_text(calc[0])}</b>", styles["calc"]))
                for operation, result in calc[1]:
                    story.append(Paragraph(f"{_pdf_text(operation)}<b>{_pdf_text(result)}</b>", styles["calc"]))
            if unproven(answer):
                story.append(Paragraph(_pdf_text(UNPROVEN), styles["src"]))
            if answer["citations"]:
                story.append(Paragraph("<b>Sources</b>", styles["src"]))
                for c in answer["citations"]:
                    story.append(Paragraph(_pdf_text(_source_line(c)), styles["src"]))
                    if c.get("excerpt"):
                        story.append(Paragraph(_pdf_text(_excerpt(c["excerpt"])), styles["ex"]))
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf, pagesize=A4, title=title, author=author, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm
    )
    pdf.build(story)
    return buf.getvalue()


FORMATS = {
    "md": (to_markdown, "text/markdown; charset=utf-8", "md"),
    "docx": (to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "pdf": (to_pdf, "application/pdf", "pdf"),
}


def filename(title: str | None, ext: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", (title or "conversation"), flags=re.UNICODE).strip()[:60] or "conversation"
    return f"{base.replace(' ', '_')}_{datetime.now():%Y%m%d}.{ext}"
