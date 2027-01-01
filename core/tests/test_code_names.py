# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Noms employés sans exister (ADR-0100) : réparés quand un seul nom leur ressemble, signalés sinon."""

from __future__ import annotations

import pytest
from urag_core.code_names import check_names, plain_js


def _js(text: str, page: str = "") -> tuple[str, list[str]]:
    fixed, unknown = check_names([("script.js", text)], page)
    return fixed.get("script.js", text), [n for _, n, _ in unknown]


def test_faute_de_frappe_reparee():
    code = (
        "const cartesVisibles = [];\n// carteVisibles dans un commentaire\ntrier(carteVisibles); function trier(x) {}"
    )
    fixed, unknown = _js(code)
    assert "trier(cartesVisibles)" in fixed and "// carteVisibles dans" in fixed and unknown == []


def test_nom_inconnu_signale_avec_sa_ligne():
    assert check_names([("script.js", "const a = 1;\n\nafficher(total);")]) == (
        {},
        [("script.js", "afficher", 3), ("script.js", "total", 3)],
    )
    # Deux noms aussi proches l'un que l'autre : on ne choisit pas à la place de l'auteur.
    assert _js("const ligneA = 1, ligneB = 2; alert(ligneC);")[1] == ["ligneC"]


@pytest.mark.parametrize(
    "code",
    [
        "const { a, b: c = 2, ...reste } = document; alert(a, c, reste);",
        "for (const [cle, v] of Object.entries({})) console.log(cle, v);",
        "let i = 0, total = 5; const f = (x, { y } = {}) => x + y + i + total; f(1);",
        "try { f(); } catch (erreur) { alert(erreur); } function f() {}",
        "class A { champ; static n = 1; methode(p) { return p + this.champ; } } new A();",
        "const t = `${1 + `${window.x} inconnu`} encore inconnu`; alert(t);",
        "const r = /inconnu[/]x/gi, d = 4 / 2 / 1; alert(r, d);",
        "import { lire as ouvrir } from './x.js'; ouvrir();",
        "boucle: for (;;) { break boucle; }",
        "if (typeof jQuery2 !== 'undefined') alert({ cle: 1, methode() { return 2; } });",
        "new IntersectionObserver(() => {}); requestAnimationFrame(() => {});",
        "element?.dataset.duree; var element;",
    ],
)
def test_code_juste_jamais_signale(code):
    assert _js(code) == (code, [])


def test_element_de_la_page_et_script_dans_la_page():
    page = '<select id="duree"></select><script>const taux = 2;</script>'
    assert _js("alert(duree.value * taux);", page)[1] == []


def test_python():
    code = "import csv\n\ndef lire(chemin):\n    return csv.reader(open(chemin))\n\n\nprint(lire(chemn))\n"
    assert check_names([("a.py", code)]) == ({}, [("a.py", "chemn", 7)])
    clean = "from datetime import date\nX = [n for n in range(3)]\nclass A:\n    y = X\n    f = lambda self: date\n"
    assert check_names([("a.py", clean)]) == ({}, [])
    assert check_names([("a.py", "from x import *\nfoo()\n")]) == ({}, []) == check_names([("a.py", "def (")])


def test_blanchi_garde_les_lignes():
    code = "const a = 'x\\'y'; // z\nlet b = `1${a}\n2`;"
    assert plain_js(code).count("\n") == code.count("\n") and len(plain_js(code)) == len(code)
