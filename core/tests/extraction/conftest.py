"""Documents de test générés à la volée (aucun fichier binaire dans le dépôt)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

TABLEAU = [
    ["Service", "Dossiers", "Mètres linéaires"],
    ["Finances", "400", "12,5"],
    ["RH", "850", "20"],
]


@pytest.fixture(scope="session")
def docs_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("documents")
    _docx(d / "rapport.docx")
    _xlsx(d / "inventaire.xlsx")
    _pptx(d / "presentation.pptx")
    _html(d / "page.html")
    _pdf_natif(d / "note.pdf")
    _pdf_tableau_et_scan(d / "tableau_scan.pdf")
    (d / "corrompu.pdf").write_bytes(b"%PDF-1.4\nceci n'est pas un PDF valide\n%%EOF")
    return d


def _docx(path: Path) -> None:
    from docx import Document

    d = Document()
    d.add_heading("Rapport annuel 2025", 0)
    d.add_heading("1. Activités", 1)
    d.add_paragraph("Le service des archives a traité 1 250 dossiers.")
    d.add_heading("1.1 Versements", 2)
    d.add_paragraph("Trois versements ont été reçus.", style="List Bullet")
    t = d.add_table(rows=len(TABLEAU), cols=len(TABLEAU[0]))
    for r, row in enumerate(TABLEAU):
        for c, v in enumerate(row):
            t.cell(r, c).text = v
    d.add_heading("2. Perspectives", 1)
    d.add_paragraph("Numérisation des registres en 2026.")
    d.save(path)


def _xlsx(path: Path) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Inventaire"
    for row in TABLEAU:
        ws.append(row)
    wb.save(path)


def _pptx(path: Path) -> None:
    from pptx import Presentation

    p = Presentation()
    slide = p.slides.add_slide(p.slide_layouts[1])
    slide.shapes.title.text = "Plan de classement"
    slide.placeholders[1].text = "Série W : versements administratifs"
    p.save(path)


def _html(path: Path) -> None:
    lignes = "".join(
        "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in TABLEAU[1:]
    )
    entetes = "".join(f"<th>{v}</th>" for v in TABLEAU[0])
    path.write_text(
        "<html><body><h1>Tableau de gestion</h1>"
        "<p>Durées d'utilité administrative.</p>"
        f"<table><tr>{entetes}</tr>{lignes}</table></body></html>",
        encoding="utf-8",
    )


def _pdf_natif(path: Path) -> None:
    """Trois pages : texte, texte, page vide (simule un scan sans couche texte)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, 780, "Note de service")
    c.setFont("Helvetica", 11)
    c.drawString(72, 750, "Objet : calendrier de conservation des pieces comptables.")
    c.showPage()
    c.setFont("Helvetica", 11)
    c.drawString(72, 780, "Page deux : duree d'utilite administrative de 10 ans.")
    c.showPage()
    c.showPage()
    c.save()


def _pdf_tableau_et_scan(path: Path) -> None:
    """Page 1 : un vrai tableau dessiné. Page 2 : le même texte en image (scan)."""
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table
    from reportlab.platypus.flowables import Image as RLImage

    img = Image.new("L", (1600, 400), 255)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 56)
    except OSError:
        font = ImageFont.load_default()
    draw.text((40, 150), "Registre des deliberations 1998", fill=0, font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    styles = getSampleStyleSheet()
    table = Table(TABLEAU)
    table.setStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)])
    SimpleDocTemplate(str(path), pagesize=A4).build(
        [
            Paragraph("Inventaire des fonds", styles["Heading1"]),
            Spacer(1, 12),
            table,
            PageBreak(),
            RLImage(buf, width=450, height=112),
        ]
    )
