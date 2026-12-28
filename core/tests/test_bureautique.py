# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lecture fidèle des documents bureautiques (ADR-0121) : rien d'oublié, aucun montant coupé."""

from __future__ import annotations

import contextlib
import re
import zipfile
from email.message import EmailMessage
from types import SimpleNamespace

import docx
import openpyxl
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from PIL import Image
from pptx import Presentation
from pptx.util import Inches
from urag_core.extraction import ExtractionError, UnsupportedFormatError, extract
from urag_core.extraction.bureautique import cell, csv_rows

W = nsdecls("w")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "utf-16", "utf-16-le"])
def test_csv_francais_montants_entiers(tmp_path, encoding):
    f = tmp_path / "budget.csv"
    f.write_bytes("Poste;Montant\nÉlectricité;1200,50\nEau;35,10\n".encode(encoding))
    assert extract(f).text == "Poste | Montant\nÉlectricité | 1200,50\nEau | 35,10"


def test_separateur_des_csv():
    assert csv_rows("a,b\n1,2\n") == [["a", "b"], ["1", "2"]]
    assert csv_rows("a\tb\n1,5\t2\n") == [["a", "b"], ["1,5", "2"]]
    assert csv_rows("sep=;\na;b\n") == [["a", "b"]]
    assert csv_rows('Nom;Note\n"Doe; Jane";"dit ""oui"""\n') == [["Nom", "Note"], ["Doe; Jane", 'dit "oui"']]
    assert csv_rows("une seule colonne\nsans séparateur\n") == [["une seule colonne"], ["sans séparateur"]]
    assert csv_rows("") == []


def test_valeurs_de_cellules():
    from datetime import datetime

    assert cell(datetime(2026, 3, 1)) == "2026-03-01" and cell(datetime(2026, 3, 1, 9, 30)) == "2026-03-01 09:30"
    assert cell(0.1 + 0.2) == "0.3" and cell(1200.0) == "1200" and cell(None) == "" and cell(1234567.89) == "1234567.89"


def _word(tmp_path):
    d = docx.Document()
    p = d.add_paragraph("Article 1 : ")
    p._p.append(parse_xml(f'<w:ins {W} w:id="1" w:author="x"><w:r><w:t>loyer porté à 900 euros</w:t></w:r></w:ins>'))
    p._p.append(parse_xml(f'<w:del {W} w:id="2" w:author="x"><w:r><w:delText>loyer de 500</w:delText></w:r></w:del>'))
    field = "<w:sdt {}><w:sdtContent>{}</w:sdtContent></w:sdt>"
    inside = "<w:p><w:r><w:t>Champ rempli</w:t></w:r></w:p>"
    d.element.body.insert(1, parse_xml(field.format(W, inside)))
    box = d.add_paragraph("Ancre")
    box._p.append(parse_xml(
        f'<w:r {W}><w:pict><w:txbxContent><w:p><w:r><w:t>Encadré important</w:t></w:r></w:p></w:txbxContent>'
        "</w:pict></w:r>"))  # fmt: skip
    t = d.add_table(rows=3, cols=3)
    for i, row in enumerate((("Zone", "2025", "2026"), ("Nord", "5", "5"), ("", "7", "8"))):
        for j, value in enumerate(row):
            t.cell(i, j).text = value
    t.cell(1, 0).merge(t.cell(2, 0))
    d.save(tmp_path / "contrat.docx")
    return tmp_path / "contrat.docx"


def test_word_rien_d_oublie(tmp_path):
    text = extract(_word(tmp_path)).text
    assert "Article 1 : loyer porté à 900 euros" in text and "500" not in text
    assert "Champ rempli" in text and text.count("Encadré important") == 1
    # Deux valeurs égales côte à côte restent deux ; la cellule fusionnée nomme chaque ligne.
    assert "Zone | 2025 | 2026\nNord | 5 | 5\nNord | 7 | 8" in text


def test_notes_de_bas_de_page(tmp_path):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.opc.packuri import PackURI
    from docx.opc.part import Part

    d = docx.Document()
    d.add_paragraph("Clause principale.")
    blob = (f'<w:footnotes {W}><w:footnote w:type="separator" w:id="-1"><w:p/></w:footnote><w:footnote w:id="2">'
            "<w:p><w:r><w:t>Sauf préavis de trois mois.</w:t></w:r></w:p></w:footnote></w:footnotes>")  # fmt: skip
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
    d.part.relate_to(Part(PackURI("/word/footnotes.xml"), kind, blob.encode(), d.part.package), RT.FOOTNOTES)
    d.save(tmp_path / "n.docx")
    assert extract(tmp_path / "n.docx").text.endswith("Note 2 : Sauf préavis de trois mois.")


def test_groupes_d_une_presentation(tmp_path):
    deck = Presentation()
    group = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_group_shape()
    group.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text_frame.text = "Texte dans un groupe"
    deck.save(tmp_path / "a.pptx")
    (block,) = extract(tmp_path / "a.pptx").blocks
    assert (block.text, block.page) == ("Texte dans un groupe", 1)


def test_classeur_a_la_taille_mal_annoncee(tmp_path):
    book = openpyxl.Workbook()
    for i in range(5):
        book.active.append([f"ligne {i}", i + 0.5])
    book.save(tmp_path / "a.xlsx")
    with zipfile.ZipFile(tmp_path / "a.xlsx") as z, zipfile.ZipFile(tmp_path / "b.xlsx", "w") as out:
        for name in z.namelist():
            content = z.read(name)
            if name.endswith("sheet1.xml"):
                content = re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1"', content)
            out.writestr(name, content)
    assert "ligne 4 | 4.5" in extract(tmp_path / "b.xlsx").text


def test_html_ancien_et_tableau_de_word(tmp_path):
    page = '<html><head><meta charset="windows-1252"></head><body><table><tr><td><p>Loyer</p></td>'
    page += "<td><p>900 €</p><p>par été</p></td></tr></table><p>Après</p></body></html>"
    (tmp_path / "a.html").write_bytes(page.encode("cp1252"))
    blocks = extract(tmp_path / "a.html").blocks
    assert [(b.kind, b.text) for b in blocks] == [("table", "Loyer | 900 € par été"), ("paragraph", "Après")]


def _odf(path, body: str) -> None:
    spaces = {"office": "office", "text": "text", "table": "table", "draw": "drawing"}
    names = " ".join(f'xmlns:{k}="urn:oasis:names:tc:opendocument:xmlns:{v}:1.0"' for k, v in spaces.items())
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", f"<office:document-content {names}><office:body>{body}</office:body>"
                                  "</office:document-content>")  # fmt: skip


def test_documents_libreoffice(tmp_path):
    _odf(tmp_path / "a.odt",
         '<office:text><text:tracked-changes><text:p>effacé</text:p></text:tracked-changes>'
         '<text:h text:outline-level="2">Bail</text:h><text:p>Durée<text:s text:c="2"/>: trois ans</text:p>'
         "<text:list><text:list-item><text:p>eau</text:p></text:list-item></text:list></office:text>")  # fmt: skip
    blocks = extract(tmp_path / "a.odt").blocks
    assert [(b.kind, b.text) for b in blocks] == [("heading", "Bail"), ("paragraph", "Durée : trois ans"),
                                                  ("list", "eau")]  # fmt: skip
    _odf(tmp_path / "a.ods",
         '<office:spreadsheet><table:table table:name="Budget"><table:table-row><table:table-cell><text:p>Nord</text:p>'
         '</table:table-cell><table:table-cell table:number-columns-repeated="2"><text:p>5</text:p></table:table-cell>'
         '<table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
         '<table:table-row table:number-rows-repeated="1048000"><table:table-cell/></table:table-row></table:table>'
         "</office:spreadsheet>")  # fmt: skip
    assert extract(tmp_path / "a.ods").text == "Budget\n\nNord | 5 | 5"
    _odf(tmp_path / "a.odp",
         "<office:presentation><draw:page><draw:frame><draw:text-box><text:p>Un</text:p></draw:text-box></draw:frame>"
         "</draw:page><draw:page><draw:frame><draw:text-box><text:p>Deux</text:p></draw:text-box></draw:frame>"
         "</draw:page></office:presentation>")  # fmt: skip
    assert [(b.text, b.page) for b in extract(tmp_path / "a.odp").blocks] == [("Un", 1), ("Deux", 2)]


def test_libreoffice_piege(tmp_path):
    """Entité extérieure : jamais résolue, aucun fichier du serveur ne sort par un document."""
    secret = tmp_path / "secret.txt"
    secret.write_text("mot de passe du serveur")
    with zipfile.ZipFile(tmp_path / "x.odt", "w") as z:
        z.writestr("content.xml", f"""<!DOCTYPE d [<!ENTITY e SYSTEM "file://{secret}">]><office:document-content
            xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
            xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text><text:p>&e;</text:p>
            </office:text></office:body></office:document-content>""")  # fmt: skip
    with contextlib.suppress(ExtractionError):
        assert "mot de passe" not in extract(tmp_path / "x.odt").text


def test_courriel_enregistre(tmp_path):
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = "Révision du loyer", "Awa <awa@exemple.test>", "bob@exemple.test"
    m.set_content("Le loyer passe à 900 euros en été.")
    m.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="avenant.pdf")
    (tmp_path / "a.eml").write_bytes(bytes(m))
    text = extract(tmp_path / "a.eml").text
    assert text.startswith("Objet : Révision du loyer\nDe : Awa") and "Pièces jointes : avenant.pdf" in text
    assert "900 euros en été" in text


class _Ocr:
    name = "essai"

    def __init__(self) -> None:
        self.seen: list = []

    def recognize(self, image):
        self.seen.append(image.size)
        text = f"Page numérisée numéro {len(self.seen)} du registre"
        return SimpleNamespace(text=text, confidence=0.9, read_online=False)


def test_tiff_de_plusieurs_pages(tmp_path):
    pages = [Image.new("1", (400, 600), 1) for _ in range(3)]
    pages[0].save(tmp_path / "dossier.tif", save_all=True, append_images=pages[1:], compression="group4")
    doc = extract(tmp_path / "dossier.tif", _Ocr())
    assert doc.page_count == 3 and [b.page for b in doc.blocks] == [1, 2, 3] and "numéro 3" in doc.text


def test_page_demesuree_bornee(tmp_path):
    """Plan ou page piégée de cinq mètres de côté : l'image ne remplit pas la mémoire."""
    image = Image.new("RGB", (100, 100), "white")
    image.putpixel((50, 50), (0, 0, 0))
    image.save(tmp_path / "plan.pdf", resolution=0.5)  # 100 pixels à 0,5 point par pouce : 200 pouces
    ocr = _Ocr()
    extract(tmp_path / "plan.pdf", ocr)
    assert ocr.seen and max(ocr.seen[0]) <= 6001


def test_pdf_protege_explique(tmp_path, monkeypatch):
    import pypdfium2 as pdfium

    def locked(*_a, **_k):
        raise pdfium.PdfiumError("Failed to load document (PDFium: Incorrect password error).")

    monkeypatch.setattr(pdfium, "PdfDocument", locked)
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.7")
    with pytest.raises(UnsupportedFormatError, match="mot de passe"):
        extract(tmp_path / "a.pdf")


def test_titres_seuls_et_longues_lignes_retrouvables():
    from urag_core.chunking import ChunkingProfile, chunk_document
    from urag_core.extraction import Block, ExtractedDocument

    def chunks(*blocks):
        return chunk_document(ExtractedDocument(list(blocks)))

    # Un plan, ou des diapositives sans autre texte que leur titre.
    (only,) = chunks(Block("Budget 2026", "heading", 1, 2), Block("Recrutement de trois agents", "heading", 2, 2))
    assert only.text == "Budget 2026\nRecrutement de trois agents" and (only.page_start, only.page_end) == (1, 2)
    # Un titre suivi de texte reste le titre de sa section, sans être répété.
    (one,) = chunks(Block("Bail", "heading", None, 1), Block("Durée", "heading", None, 2), Block("Trois ans."))
    assert one.text == "Trois ans." and one.section_path == ("Bail", "Durée")
    # Une lettre entière dans une seule cellule : coupée, rien de perdu.
    words = [f"mot{i}" for i in range(2000)]
    parts = chunks(Block("Poste | Détail\nLoyer | " + " ".join(words), "table"))
    assert len(parts) > 5 and max(len(c.text) for c in parts) <= ChunkingProfile().max_chars
    assert all(c.text.startswith("Poste | Détail\n") for c in parts)
    assert set(words) <= set(" ".join(c.text for c in parts).split())


def test_format_rare_cache_sous_un_nom_ordinaire(tmp_path):
    Image.new("RGB", (60, 60), "white").save(tmp_path / "photo.eps")
    (tmp_path / "photo.eps").rename(tmp_path / "photo.jpg")
    with pytest.raises(ExtractionError):
        extract(tmp_path / "photo.jpg", _Ocr())
    Image.new("RGB", (60, 60), "white").save(tmp_path / "vraie.webp")
    (tmp_path / "vraie.webp").rename(tmp_path / "vraie.jpg")
    assert extract(tmp_path / "vraie.jpg", _Ocr()).blocks
