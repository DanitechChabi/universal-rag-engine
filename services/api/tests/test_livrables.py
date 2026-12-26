# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Fichiers des productions (ADR-0086), sans base : lecture du Markdown, valeurs du classeur, page web sans
HTML actif, noms de fichiers de code sûrs."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime

import pytest
from openpyxl import load_workbook
from urag_api.livrables import (
    FORMATS,
    Material,
    cell_value,
    cites,
    filename,
    parse,
    parse_colors,
    preview,
    revealed,
    runnable_page,
    shared_page,
    subject,
)
from urag_core.atelier import safe_name as _safe_name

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


def test_apercu_conforme_a_l_ecran():
    """Les données d'aperçu restent celles que l'écran attend (apps/web, productionPreview.fixture.json)."""
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[3] / "apps/web/src/components/productionPreview.fixture.json"
    expected = json.loads(fixture.read_text(encoding="utf-8"))
    cits = [
        {"rank": 1, "title": "Procédure d'achat 2026", "pages": "page 3", "source": "Achats", "modified": "2026-09-14",
         "excerpt": "Au-delà de 2 000 000 FCFA, trois devis sont obligatoires.", "accessible": True},
        {"rank": 2, "title": "Tableau des seuils", "pages": "page 2", "source": "Direction", "modified": "2026-06-30",
         "excerpt": "Seuil 1 : jusqu'à 500 000 FCFA, chef de service.", "accessible": True},
    ]  # fmt: skip
    answers = {
        "classeur": ("tableur", "### Feuille : Seuils\n| Seuil | Montant (FCFA) | Qui valide |\n|---|---|---|\n"
                     "| Seuil 1 | 500 000 [2] | Chef de service [2] |\n"
                     "| Seuil 2 | 2 000 000 [1] | Directeur <b>admin</b> |\n\nSeuils de validation [2]."),
        "diapositives": ("presentation", "# Achats\n## Qui valide\n- Le chef de service valide [2].\n## Seuils\n"
                         "| Montant | Qui |\n|---|---|\n| 500 000 | Chef [2] |"),
        "code": ("code", "Calcul du seuil [1].\n```python\n# fichier : seuils.py\nSEUIL = 2000000  # source 1\n"
                 "print(liste[1])\n```"),
        "document": ("redaction", "# Note de service\nObjet : **achats** [[date]] [1].\n- Trois devis [1]"),
        # Site codé (ADR-0100) : la page, ses fichiers, et ce qui reste à vérifier.
        "page": ("site", '```html\n<!-- fichier : index.html -->\n<title>Achats</title>\n<style>:root { --accent: '
                 'rgb(138, 98, 12); }</style>\n<p data-source="1">Trois devis au-delà de 2 000 000 FCFA.</p>\n'
                 '<p data-origine="a-verifier">Réponse en deux jours.</p>\n<p>[[téléphone]]</p>\n```'),
    }  # fmt: skip
    for view, (forme, answer) in answers.items():
        m = Material("Demande", answer, cits, forme, "Société Démo", "Daniel", datetime(2026, 12, 21, 10), "c1")
        if view == "page":
            m.analysis = {"origine": {"sourcees": 1, "a_verifier": 1, "libres": 0, "a_completer": 1}}
        got = json.loads(json.dumps(preview(m, view), ensure_ascii=False))
        assert got == expected[view], view


def test_champs_a_completer_surlignes_sans_crochets():
    """Le trou laissé par l'assistant se voit au premier coup d'œil, et jamais avec sa notation interne."""
    answer = "# Bail\nMontant : [[à confirmer]] par mois [1].\n\n| Poste | Prix |\n|---|---|\n| Loyer | [[montant]] |"
    for fmt, part, mark in (("pptx", "ppt/slides/slide2.xml", "a:highlight"), ("docx", "word/document.xml", "FFE9A3")):
        with zipfile.ZipFile(io.BytesIO(FORMATS[fmt][0](_m(answer)))) as z:
            folder = part.rsplit("/", 1)[0] + "/"
            names = [n for n in z.namelist() if n.startswith(folder) and n.endswith(".xml")]
            xml = "".join(z.read(n).decode() for n in names)
            assert part in z.namelist() and "[[" not in xml and mark in xml and "à confirmer" in xml


def test_word_a_la_charte_sans_bleu():
    from docx import Document

    doc = Document(io.BytesIO(FORMATS["docx"][0](_m("# Titre\nTexte.\n\n## Partie\n| a | b |\n|---|---|\n| 1 | 2 |"))))
    assert {str(doc.styles[n].font.color.rgb) for n in ("Title", "Heading 1", "Heading 2", "Heading 3")} == {"0F0F11"}
    tags = [e.tag.rsplit("}", 1)[-1] for e in doc.tables[0]._tbl.tblPr]
    assert tags.index("tblBorders") < tags.index("tblLook")  # Word refuse un autre ordre


SITE = """Le site des congés [1].

```html
<!-- fichier : index.html -->
<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Congés &amp; absences</title>
<link rel="stylesheet" href="style.css"><script src="script.js" defer></script>
<script src="https://cdn.exemple/x.js"></script></head>
<body><h1>Congés</h1><!-- source 1 -->
<p data-source="1">Le congé annuel est de 24 jours ouvrables.</p>
<p data-origine="a-verifier">Une prime de 50 000 F est versée.</p>
<p title="[[adresse]]">Écrire à [[adresse]]</p>
</body></html>
```

```css
/* fichier : style.css */
:root { --accent: rgb(138, 98, 12); --fond: #fff; }
```

```js
// fichier : script.js
const a = 1;
a.b.c();
```"""


def _site(**kw) -> Material:
    m = _m(SITE)
    m.forme = "site"
    m.analysis = {"origine": {"sourcees": 1}, "exemples": [{"titre": "MDN", "url": "https://developer.mozilla.org/x"}]}
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def test_site_code_a_publier_sans_trace_interne():
    m = _site()
    assert m.title == "Congés & absences"
    page = FORMATS["html"][0](m).decode()
    assert "24 jours" in page and "--accent: rgb(138, 98, 12)" in page and "a.b.c();" in page
    assert page.index("a.b.c();") > page.index("Écrire à")  # « defer » : le script passe à la fin de la page
    for trace in (
        "data-source",
        "data-origine",
        "source 1",
        "Règlement intérieur",
        "cdn.exemple",
        "ragoria",
        "style.css",
    ):
        assert trace not in page, trace
    assert '<p title="adresse">Écrire à <mark title="à compléter">adresse</mark></p>' in page
    review = FORMATS["html-relecture"][0](m).decode()
    assert 'data-source="1" title="Règlement intérieur' in review and "noindex" in review
    assert "<li>Une prime de 50 000 F est versée.</li>" in review and "24 jours ouvrables.</details>" in review
    with zipfile.ZipFile(io.BytesIO(FORMATS["zip"][0](m))) as z:
        names = z.namelist()
        assert names[:2] == ["LISEZMOI.md", "SOURCES.md"] and all(n.startswith("site/") for n in names[2:])
        assert {"site/index.html", "site/style.css", "site/script.js", "site/404.html", "site/favicon.ico"} <= set(
            names
        )
        assert (
            'href="style.css"' in z.read("site/index.html").decode()
            and "data-source" not in z.read("site/index.html").decode()
        )
        assert "Une prime de 50 000 F" in z.read("LISEZMOI.md").decode()
        assert "https://developer.mozilla.org/x" in z.read("SOURCES.md").decode()
    data = preview(m, "page")
    assert data["codee"] is True and data["a_verifier"] == ["Une prime de 50 000 F est versée."]
    assert data["a_completer"] == ["adresse"] and [f["nom"] for f in data["fichiers"]][0] == "index.html"


def test_execution_situe_l_erreur_dans_son_fichier():
    page = runnable_page(_site()).decode()
    name, first, last = json.loads(page.split("var F=", 1)[1].split(",P=window", 1)[0])[0]
    lines = page.split("\n")
    assert name == "script.js" and lines[first - 1].endswith("// fichier : script.js") and lines[last - 1] == "a.b.c();"
    assert page.count("<script>(function(){var F=") == 1


def test_avertissement_selon_ce_qui_s_execute():
    page = preview(_m("Une page.\n\n- Ouvrir le fichier.\n- Regarder.\n\n```html\n<p>Bonjour</p>\n```"), "code")
    script = preview(_m("Un script.\n\n```python\nprint(1)\n```"), "code")
    assert page["executable"] and "ne l'a pas exécuté" not in page["avertissement"]
    assert not script["executable"] and "ne l'a pas exécuté" in script["avertissement"]
    assert page["explications"][1] == "Ouvrir le fichier · Regarder"


def test_couleurs_choisies():
    colors = parse_colors("138,98,12:20,60,160;255,255,255:250,250,250")
    page = FORMATS["html"][0](_site(colors=colors)).decode()
    assert "--accent: rgb(20, 60, 160)" in page and "--fond: #fafafa" in page
    assert parse_colors(None) == {} == parse_colors("")
    for bad in ("138,98,12", "1,2,3:1,2,256", "x", ";".join(["1,2,3:4,5,6"] * 31), "1,2,3:4,5,6<script>"):
        with pytest.raises(ValueError):
            parse_colors(bad)


@pytest.mark.parametrize(
    ("demande", "titre"),
    [
        ("Crée un site web sur les congés du règlement intérieur", "Les congés du règlement intérieur"),
        ("Peux-tu me créer un petit site internet pour notre école ?", "Notre école"),
        ("Rédige un rapport sur l'audit", "L'audit"),
        ("Crée un tableau de bord des ventes", "Crée un tableau de bord des ventes"),
        ("Quel est le délai du contrat Alpha ?", "Quel est le délai du contrat Alpha ?"),
        ("Crée un site web", "Crée un site web"),
        ("", ""),
    ],
)
def test_une_demande_n_est_pas_un_titre(demande, titre):
    assert subject(demande) == titre


def test_page_partagee_et_ce_qu_elle_revele():
    m = _site()
    page = shared_page(m)
    page = page.decode() if isinstance(page, bytes) else page
    assert "24 jours" in page and "data-source" not in page and "Règlement intérieur" not in page
    counts = dict(revealed(m))
    assert set(counts) == {"Règlement intérieur"} and counts["Règlement intérieur"] >= 1


def test_nom_du_fichier_d_un_site_decrit():
    """Nom sans accent ni espace : il sert de dossier chez l'hébergeur ; les autres productions gardent leur titre."""
    page = "```html\n<!-- fichier : index.html -->\n<!doctype html><title>Accueil</title><main></main>\n```"
    m = Material("Demande", page, [], "site", "Société Démo", "A", datetime(2026, 12, 21, 10), "c1")
    assert filename(m, "zip") == "Accueil_20261221.zip"
    m.analysis = {"site": {"description": {"name": "Les Épis d'Akpakpa"}}}
    assert [filename(m, f) for f in ("zip", "html")] == [
        "site-les-epis-d-akpakpa.zip", "site-les-epis-d-akpakpa.html"
    ]  # fmt: skip
