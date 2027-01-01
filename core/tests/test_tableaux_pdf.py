# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Tableaux des PDF (ADR-0116) : chaque nombre reste dans sa colonne, aucun mot n'est perdu."""

import os
from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from urag_core.chunking import ChunkingProfile, chunk_document
from urag_core.extraction import WITH_TABLES, extract
from urag_core.extraction import tableaux as t

MODEL = Path(os.environ.get("URAG_TEST_TABLES_MODEL_DIR", "/var/tmp/ragoria-models/docling-layout-heron-onnx"))


class Everywhere:
    """À la place du modèle : tout ce qui est entre deux hauteurs est un tableau."""

    def __init__(self, top: float = 0, bottom: float = 842, captions: list[t.Box] | None = None) -> None:
        self.box = t.Box(0, top, 595, bottom)
        self.captions = captions or []
        self.pages = 0
        self.released = 0

    def find(self, page):
        self.pages += 1
        return [self.box], self.captions

    def release(self) -> None:
        self.released += 1


def _drawn(path: Path, rows: list[list[str]], xs: list[int], before: str = "", after: str = "") -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 10)
    c.drawString(60, 780, before)
    for n, row in enumerate(rows):
        for x, value in zip(xs, row, strict=True):
            c.drawString(x, 740 - 18 * n, value)
    c.drawString(60, 740 - 18 * len(rows) - 40, after)
    c.save()
    return path


FONDS = [
    ["Service", "Dossiers 2024", "Metres 2024", "Dossiers 2025", "Metres 2025"],
    ["Finances", "400", "12,5", "", "14"],
    ["Archives", "1 250", "31", "1 300", "33"],
    ["Personnel", "", "9", "310", "9,5"],
]


def _tables(doc):
    return [b for b in doc.blocks if b.kind == "table"]


def _signs(text: str) -> list[str]:
    return sorted(c for c in text if c.isalnum())


def test_une_case_vide_garde_sa_place(tmp_path):
    path = _drawn(
        tmp_path / "a.pdf", FONDS, [60, 150, 250, 340, 440], "Inventaire des fonds", "Source : service courrier"
    )
    plain, read = extract(path), extract(path, tables=(finder := Everywhere(95, 170)))
    assert "Finances 400 12,5 14" in plain.text  # avant : on ne sait plus à quelle colonne appartient 14
    (table,) = _tables(read)
    assert table.text.split("\n") == [
        "Service | Dossiers 2024 | Metres 2024 | Dossiers 2025 | Metres 2025",
        "Finances | 400 | 12,5 | | 14",
        "Archives | 1 250 | 31 | 1 300 | 33",
        "Personnel | | 9 | 310 | 9,5",
    ]
    # Le texte autour reste à sa place, et aucun caractère ne se perd.
    assert [b.kind for b in read.blocks] == ["paragraph", "table", "paragraph"]
    assert read.blocks[0].text == "Inventaire des fonds" and read.blocks[2].text == "Source : service courrier"
    assert _signs(plain.text) == _signs(read.text)
    assert read.extractor.endswith(WITH_TABLES) and not plain.extractor.endswith(WITH_TABLES)
    assert finder.released == 1  # la mémoire du modèle est rendue après chaque document


def test_titres_communs_a_plusieurs_colonnes(tmp_path):
    c = canvas.Canvas(str(tmp_path / "b.pdf"), pagesize=A4)
    c.setFont("Helvetica", 10)
    c.drawCentredString(215, 740, "Exercice 2024")
    c.drawCentredString(405, 740, "Exercice 2025")
    for n, row in enumerate([["Service", "Dossiers", "Metres", "Dossiers", "Metres"], *FONDS[1:]], start=1):
        for x, value in zip([60, 165, 250, 350, 440], row, strict=True):
            c.drawString(x, 740 - 18 * n, value)
    c.save()
    (table,) = _tables(extract(tmp_path / "b.pdf", tables=Everywhere()))
    head, first = table.text.split("\n")[:2]
    years = [f"Exercice {y} – {name}" for y in (2024, 2025) for name in ("Dossiers", "Metres")]
    assert head == " | ".join(["Service", *years])
    assert first == "Finances | 400 | 12,5 | | 14"


def _long(path: Path, rows: int, repeat: int) -> Path:
    style = getSampleStyleSheet()["BodyText"]
    body = [
        [
            str(n),
            Paragraph(f"Copie de la décision numéro {n} rendue par le tribunal compétent", style),
            f"{n}.000 FCFA",
            "48 heures",
        ]
        for n in range(1, rows + 1)
    ]
    table = Table([["N°", "Acte", "Cout", "Delai"], *body], colWidths=[40, 220, 100, 100], repeatRows=repeat)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    SimpleDocTemplate(str(path), pagesize=A4).build([table])
    return path


@pytest.mark.parametrize("repeat", [0, 1])
def test_un_tableau_se_poursuit_d_une_page_a_l_autre(tmp_path, repeat):
    tables = _tables(extract(_long(tmp_path / "c.pdf", 44, repeat), tables=Everywhere()))
    assert [b.page for b in tables] == list(range(1, len(tables) + 1)) and len(tables) >= 2
    assert all(b.text.startswith("N° | Acte | Cout | Delai\n") for b in tables)  # les noms suivent, une seule fois
    assert tables[0].caption is None
    assert tables[1].caption == (None if repeat else "Suite du tableau commencé page 1")
    rows = [r for b in tables for r in b.text.split("\n")[1:]]
    assert len(rows) == 44
    # Le texte sur deux lignes reste dans sa case.
    assert rows[7] == "8 | Copie de la décision numéro 8 rendue par le tribunal compétent | 8.000 FCFA | 48 heures"


def test_un_autre_tableau_ne_prend_pas_les_noms_du_precedent(tmp_path):
    c = canvas.Canvas(str(tmp_path / "d.pdf"), pagesize=A4)
    for rows in (
        FONDS,
        [
            ["Ville", "Rue", "Code", "Tel", "Fax"],
            ["Cotonou", "12", "229", "21", "22"],
            ["Parakou", "4", "229", "23", "24"],
        ],
    ):
        for n, row in enumerate(rows):
            for x, value in zip([60, 150, 250, 340, 440], row, strict=True):
                c.drawString(x, 740 - 18 * n, value)
        c.showPage()
    c.save()
    first, second = _tables(extract(tmp_path / "d.pdf", tables=Everywhere()))
    assert second.text.startswith("Ville | Rue | Code | Tel | Fax\n") and second.caption is None


def test_legende_rappelee_dans_chaque_passage(tmp_path):
    rows = [FONDS[0], *([f"Service {n}", str(n * 10), str(n), str(n * 11), str(n + 1)] for n in range(1, 36))]
    path = _drawn(tmp_path / "e.pdf", rows, [60, 150, 250, 340, 440], "Tableau 3 : inventaire des fonds")
    doc = extract(path, tables=Everywhere(75, 842, [t.Box(50, 45, 300, 72)]))
    parts = [c for c in chunk_document(doc, ChunkingProfile(max_chars=400)) if c.kind == "table"]
    assert len(parts) > 2
    assert all(c.text.startswith("Tableau 3 : inventaire des fonds\nService | Dossiers 2024 |") for c in parts)


def test_texte_ordinaire_justifie_ou_en_colonnes_ne_passe_pas_par_le_modele(tmp_path):
    sentence = "Le present contrat est conclu entre les parties pour une duree de trois ans renouvelable par ecrit. "
    c = canvas.Canvas(str(tmp_path / "f.pdf"), pagesize=A4)
    text = c.beginText(60, 780)
    for n in range(30):
        text.setWordSpace(3 + (n * 7) % 9)  # texte justifié : espaces inégaux
        text.textLine((sentence * 2)[n % 9 : n % 9 + 70])
    c.drawText(text)
    c.showPage()
    for n in range(40):  # deux colonnes de texte
        c.drawString(50, 780 - 14 * n, sentence[:44])
        c.drawString(310, 780 - 14 * n, sentence[44:88])
    c.save()
    finder = Everywhere()
    doc = extract(tmp_path / "f.pdf", tables=finder)
    assert finder.pages == 0 and not _tables(doc)
    assert doc.blocks == extract(tmp_path / "f.pdf").blocks


def test_une_panne_du_modele_n_empeche_pas_la_lecture(tmp_path):
    class Broken(Everywhere):
        def find(self, page):
            raise RuntimeError("modèle abîmé")

    path = _drawn(tmp_path / "g.pdf", FONDS, [60, 150, 250, 340, 440])
    doc = extract(path, tables=Broken())
    assert doc.blocks == extract(path).blocks
    assert doc.extractor.endswith(WITH_TABLES)  # noté comme cherché : jamais relu en boucle


def test_actif_des_que_le_modele_arrive(tmp_path):
    reader = t.TableReader(tmp_path)
    assert reader.finder() is None
    (tmp_path / t.MODEL_FILE).write_bytes(b"onnx")
    assert reader.finder() is not None
    assert t.TableReader(tmp_path, enabled=False).finder() is None and t.TableReader(None).finder() is None


@pytest.mark.skipif(not (MODEL / t.MODEL_FILE).is_file(), reason="modèle des tableaux non téléchargé")
def test_le_vrai_modele_trouve_le_tableau(tmp_path):
    path = _long(tmp_path / "h.pdf", 44, 0)
    tables = _tables(extract(path, tables=t.TableFinder(MODEL)))
    assert len(tables) >= 2 and sum(len(b.text.split("\n")) - 1 for b in tables) == 44
