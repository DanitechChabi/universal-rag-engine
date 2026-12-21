"""Fichiers des productions (ADR-0086), sans base : lecture du Markdown, valeurs du classeur, page web sans
HTML actif, noms de fichiers de code sûrs."""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime

from openpyxl import load_workbook
from urag_api.livrables import FORMATS, Material, _safe_name, cell_value, cites, parse

SOURCES = [
    {"rank": 1, "title": "Règlement intérieur", "pages": "page 4", "source": "RH", "modified": "2026-10-02",
     "excerpt": "Le congé annuel est de 24 jours ouvrables.", "accessible": True},
]  # fmt: skip


def _m(answer: str, question: str = "Demande") -> Material:
    return Material(question, answer, SOURCES, "", "Cabinet <Test>", "Awa", datetime(2026, 12, 21, 9), "c-1")


def test_lecture_du_markdown():
    blocks = parse(
        "# Titre\nUn paragraphe [1].\n\n- a\n  suite\n- b\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n```py\nz[1]\n```"
    )
    assert [b.kind for b in blocks] == ["heading", "para", "bullets", "table", "code"]
    assert blocks[2].items == [(0, "a suite"), (0, "b")] and blocks[3].rows == [["x", "y"], ["1", "2"]]
    assert blocks[4].text == "z[1]" and blocks[4].lang == "py"
    assert cites("Vingt-quatre jours [1][2] et plus [3, 4].") == ("Vingt-quatre jours et plus.", [1, 2, 3, 4])


def test_valeurs_du_classeur():
    assert cell_value("1 250 000") == (1250000, "#,##0.##")
    assert cell_value("12,5") == (12.5, "#,##0.##")
    assert cell_value("12,5 %") == (0.125, "0.##%")
    assert cell_value("02/10/2026") == (date(2026, 10, 2), "DD/MM/YYYY")
    assert cell_value("31/02/2026") == ("31/02/2026", None)  # date impossible : gardée telle quelle
    assert cell_value("0042") == ("0042", None)  # code à zéros de tête
    assert cell_value("2026-001") == ("2026-001", None)
    assert cell_value("12345678901234567890") == ("12345678901234567890", None)  # trop long pour un nombre exact


def test_classeur_formule_neutralisee_et_feuilles():
    # Une cellule qui commence par « = » venue d'un document n'est jamais une formule exécutée.
    wb = load_workbook(io.BytesIO(FORMATS["xlsx"][0](_m('| Nom | Valeur |\n|---|---|\n| =HYPERLINK("x") | 24 [1] |'))))
    ws = wb[wb.sheetnames[0]]
    assert ws["A2"].data_type == "s" and ws["A2"].value == '=HYPERLINK("x")'
    assert "24 jours" in ws["B2"].comment.text


def test_page_web_sans_html_actif():
    answer = (
        "# Titre <script>alert(1)</script>\nTexte <img src=x onerror=alert(1)> [1].\n"
        "## Partie\n- **gras** [[à compléter]]"
    )
    page = FORMATS["html"][0](_m(answer)).decode()
    assert "<script>" not in page and "<img" not in page and "&lt;script&gt;" in page
    assert "Cabinet &lt;Test&gt;" in page and "Règlement intérieur" not in page
    assert "<strong>gras</strong>" in page and '<mark title="à compléter">à compléter</mark>' in page
    review = FORMATS["html-relecture"][0](_m(answer)).decode()
    assert "Règlement intérieur" in review and "24 jours ouvrables" in review


def test_noms_de_fichiers_de_code():
    used: set[str] = set()
    assert _safe_name("../../etc/passwd", used) == "passwd"
    assert _safe_name(".env", used) == "env"
    assert _safe_name("LISEZMOI.md", used) == "LISEZMOI_2.md"  # jamais à la place du LISEZMOI de Ragoria
    assert _safe_name("passwd", used) == "passwd_2"
    z = zipfile.ZipFile(io.BytesIO(FORMATS["zip"][0](_m("Voici [1].\n```python\nprint(1)\n```\n```\nsans nom\n```"))))
    assert sorted(z.namelist()) == ["LISEZMOI.md", "SOURCES.md", "code_1.py", "code_2.txt"]
