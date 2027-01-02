# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les papiers inventés de la page d'accueil (``site/essai-fr.js`` et ``essai-en.js``), fabriqués pour de vrai : PDF, scans
tamponnés, Word, Excel. Les captures de l'application montrent ainsi les mêmes papiers que l'essai du site (ADR-0146)."""

from __future__ import annotations

import json
import random
import subprocess
import textwrap
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
POLICES = Path("/usr/share/fonts/truetype")
MACHINE = POLICES / "freefont" / "FreeMonoBold.ttf"  # une page de 1998 a été tapée à la machine
IMPRIMEE, IMPRIMEE_GRAS = (POLICES / "liberation" / f"LiberationSerif-{x}.ttf" for x in ("Regular", "Bold"))
LARGEUR, HAUTEUR, MARGE = 1654, 2339, 190  # A4 à 200 points par pouce


def metiers(langue: str) -> list[dict]:
    """Les métiers de l'essai, tels que la page d'accueil les lit."""
    lire = (
        "globalThis.window = {}; require(process.argv[1]);"
        "process.stdout.write(JSON.stringify(window.RAGORIA_ESSAI.metiers))"
    )
    fichier = str(ROOT / "site" / f"essai-{langue}.js")
    return json.loads(subprocess.run(["node", "-e", lire, fichier], check=True, capture_output=True, text=True).stdout)


def _paragraphes(blocs: list) -> list[tuple[str, str]]:
    return [("h", b[1]) if b[0] == "h" else ("p", b[2]) for b in blocs if b[0] in "hp"]


def _scan(titre: str, lieu: str, blocs: list, *, ancien: bool, page: str) -> Image.Image:
    """Une page passée au scanner : papier teinté, grain, légère rotation, tampon et paraphe."""
    hasard = random.Random(titre)  # noqa: S311 - décor, toujours le même
    feuille = Image.new("RGB", (LARGEUR, HAUTEUR), (247, 242, 229) if ancien else (251, 251, 248))
    d = ImageDraw.Draw(feuille)
    corps = ImageFont.truetype(str(MACHINE if ancien else IMPRIMEE), 33 if ancien else 36)
    gras = ImageFont.truetype(str(MACHINE if ancien else IMPRIMEE_GRAS), 33 if ancien else 38)
    encre = (48, 44, 52) if ancien else (28, 28, 32)
    colonnes = 62 if ancien else 78
    y = 150
    d.text((MARGE, y), lieu.upper() if ancien else lieu, font=gras, fill=encre)
    d.text((LARGEUR - MARGE - 120, y), page, font=corps, fill=encre)
    y += 150
    for sorte, texte in _paragraphes(blocs):
        y += 46 if sorte == "h" else 0
        for ligne in textwrap.wrap(texte, colonnes):
            d.text((MARGE, y), ligne, font=gras if sorte == "h" else corps, fill=encre)
            if sorte == "h" and ancien:
                d.line((MARGE, y + 40, MARGE + d.textlength(ligne, font=gras), y + 40), fill=encre, width=3)
            y += 50
        y += 26
    # Le tampon de la commune et un paraphe, à côté de la date.
    tampon = Image.new("RGBA", (330, 330), (0, 0, 0, 0))
    t = ImageDraw.Draw(tampon)
    bleu = (52, 62, 148, 170)
    t.ellipse((8, 8, 322, 322), outline=bleu, width=6)
    t.ellipse((58, 58, 272, 272), outline=bleu, width=3)
    petite = ImageFont.truetype(str(IMPRIMEE_GRAS), 40)
    for i, mot in enumerate(("RIVEMAR", "1998" if ancien else "2026")):
        t.text((165 - t.textlength(mot, font=petite) / 2, 118 + 48 * i), mot, font=petite, fill=bleu)
    tampon = tampon.rotate(13, expand=True, resample=Image.Resampling.BICUBIC)
    feuille.paste(tampon, (LARGEUR - MARGE - 420, y - 60), tampon)
    trait = [(LARGEUR - MARGE - 560 + 11 * i, y + 120 + hasard.randint(-46, 46) * (1 - i / 46)) for i in range(40)]
    d.line(trait, fill=(34, 42, 96), width=5, joint="curve")
    # Le scanner : un peu de flou, du grain, une feuille jamais posée tout à fait droite.
    feuille = feuille.filter(ImageFilter.GaussianBlur(0.7))
    grain = Image.effect_noise((LARGEUR, HAUTEUR), 15 if ancien else 7).convert("RGB")
    feuille = Image.blend(feuille, grain, 0.07)
    return feuille.rotate(0.45 if ancien else -0.2, resample=Image.Resampling.BICUBIC, fillcolor=(236, 231, 219))


def _pdf_scanne(doc: dict, lieu: str, chemin: Path) -> None:
    ancien = "19" in doc["s"]
    pages = []
    for n in range(1, doc["n"] + 1):
        blocs = doc["p"].get(str(n)) or [["h", doc["t"]]] * (n == 1)
        feuille = _scan(doc["t"], lieu, blocs, ancien=ancien, page=f"- {n} -")
        tampon = BytesIO()
        feuille.save(tampon, "JPEG", quality=82)
        pages.append(Image.open(tampon))
    pages[0].save(chemin, "PDF", resolution=200, save_all=True, append_images=pages[1:])


def _pdf_imprime(doc: dict, lieu: str, chemin: Path) -> None:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    for nom, fichier in (("Texte", IMPRIMEE), ("TexteGras", IMPRIMEE_GRAS)):
        pdfmetrics.registerFont(TTFont(nom, str(fichier)))
    corps = ParagraphStyle("corps", fontName="Texte", fontSize=12, leading=17, spaceAfter=8)
    article = ParagraphStyle("article", parent=corps, fontName="TexteGras", fontSize=12.5, spaceBefore=12, spaceAfter=4)
    tete = ParagraphStyle("tete", parent=corps, fontSize=9.5, textColor=HexColor("#55555f"), alignment=TA_RIGHT)
    titre = ParagraphStyle("titre", parent=article, fontSize=17, leading=22)
    suite: list = []
    for n in range(1, doc["n"] + 1):
        suite.append(Paragraph(f"{lieu} · {doc['t']} · {n}", tete))
        suite.append(Spacer(1, 8 * mm))
        if n == 1:
            suite.append(Paragraph(doc["t"], titre))
        for bloc in doc["p"].get(str(n), []):
            if bloc[0] == "t":
                lignes = [bloc[1]] + [ligne[1:] for ligne in bloc[2]]
                suite.append(
                    Table(
                        [
                            [Paragraph(str(c), article if i == 0 else corps) for c in ligne]
                            for i, ligne in enumerate(lignes)
                        ],
                        style=TableStyle(
                            [("GRID", (0, 0), (-1, -1), 0.5, HexColor("#8a8a94")), ("VALIGN", (0, 0), (-1, -1), "TOP")]
                        ),
                    )
                )
            else:
                suite.append(Paragraph(bloc[1] if bloc[0] == "h" else bloc[2], article if bloc[0] == "h" else corps))
        suite.append(PageBreak())
    marges = {"leftMargin": 24 * mm, "rightMargin": 24 * mm, "topMargin": 18 * mm}
    SimpleDocTemplate(str(chemin), pagesize=A4, title=doc["t"], **marges).build(suite[:-1])


def _word(doc: dict, chemin: Path) -> None:
    from docx import Document

    d = Document()
    d.add_heading(doc["t"], 0)
    for blocs in doc["p"].values():
        for sorte, texte in _paragraphes(blocs):
            d.add_heading(texte, 1) if sorte == "h" else d.add_paragraph(texte)
    d.save(chemin)


def _excel(doc: dict, chemin: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = doc["t"][:30]
    for blocs in doc["p"].values():
        for bloc in blocs:
            if bloc[0] == "t":
                feuille.append(bloc[1])
                for c in feuille[feuille.max_row]:
                    c.font = Font(bold=True)
                for ligne in bloc[2]:
                    feuille.append(ligne[1:])
            else:
                feuille.append([bloc[1] if bloc[0] == "h" else bloc[2]])
    for lettre in "ABCD":
        feuille.column_dimensions[lettre].width = 34
    classeur.save(chemin)


def fabriquer(metier: dict, dossier: Path) -> dict[str, Path]:
    """Écrit les papiers d'un métier. Rend le chemin de chacun, par son nom court dans l'essai."""
    dossier.mkdir(parents=True, exist_ok=True)
    chemins = {}
    for cle, doc in metier["docs"].items():
        chemin = chemins[cle] = dossier / f"{doc['t']}{Path(doc['f']).suffix}"  # un nom que tout le monde lit
        if chemin.suffix == ".docx":
            _word(doc, chemin)
        elif chemin.suffix == ".xlsx":
            _excel(doc, chemin)
        elif doc["g"] == "scan":
            _pdf_scanne(doc, metier["lieu"], chemin)
        else:
            _pdf_imprime(doc, metier["lieu"], chemin)
    return chemins
