# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Socle des sites codés (ADR-0100) : toujours lisible, quoi que le modèle écrive."""

from __future__ import annotations

import re

import pytest
from urag_core.atelier import CodeFile, defects, rgb
from urag_core.site_socle import (
    SOCLE_CSS,
    SOCLE_JS,
    VOCABULARY,
    asleep,
    contrast,
    dress,
    enliven,
    in_rgb,
    repaint,
)

VALUES = re.compile(r"(--[\w-]+): ([^;]+);")


def values(css: str) -> dict[str, str]:
    return dict(VALUES.findall(css[: css.index("}")]))


def test_socle_sans_defaut_ni_ressource_exterieure():
    files = [CodeFile("style.css", "css", dress("")), CodeFile("script.js", "javascript", enliven(""))]
    assert defects(files, True) == []
    assert "url(" not in SOCLE_CSS and "http" not in SOCLE_CSS + SOCLE_JS
    assert "prefers-reduced-motion" in SOCLE_CSS and "@media print" in SOCLE_CSS
    named = set(re.findall(r"\b(?:section|div|ul|ol|form|output|header|footer|p|a|button|span)\.([a-z-]+)", VOCABULARY))
    missing = {n for n in named if f".{n}" not in SOCLE_CSS}
    assert not missing, missing


def test_palette_du_modele_gardee_et_rendue_lisible():
    css = dress(":root { --accent: rgb(122, 74, 42); --fond: #faf8f5; --discret: rgb(200, 200, 200); --rayon: 4px; }")
    chosen = values(css)
    assert chosen["--accent"] == "rgb(122, 74, 42)" and chosen["--rayon"] == "4px"
    assert chosen["--fond"] == "rgb(250, 248, 245)"  # écrite en rgb, comme toutes les couleurs
    assert contrast(rgb(chosen["--discret"]), rgb(chosen["--fond"])) >= 4.5
    assert css.count(":root {") == 1


@pytest.mark.parametrize(
    "root",
    [
        "--accent: rgb(0, 70, 120); --sur-accent: color-mix(in srgb, var(--accent) 12%, transparent)",
        "--accent: rgb(250, 240, 120); --sur-accent: rgb(255, 255, 255)",
        "--voile: rgb(40, 40, 40); --texte: rgb(120, 120, 120)",
        "--fond: rgb(18, 18, 20); --texte: rgb(30, 30, 30); --accent: rgb(60, 40, 10)",
        "--fond: var(--accent); --texte: inherit",
    ],
)
def test_aucune_palette_ne_rend_le_texte_illisible(root):
    chosen = {n: rgb(v) for n, v in values(dress(f":root {{ {root}; }}")).items()}
    for ground in ("--fond", "--voile"):
        for text in ("--texte", "--discret", "--accent"):
            assert contrast(chosen[text], chosen[ground]) >= 4.4, (text, ground)
    assert contrast(chosen["--sur-accent"], chosen["--accent"]) >= 4.5


def test_le_modele_n_ecrit_que_les_blocs_propres_a_la_page():
    css = dress(
        "@import url(https://exemple.org/a.css);\n:root { --accent: rgb(20, 90, 60); }\n"
        "/* accroche */\n.accroche { background: var(--accent); }\nmain > section { padding: 0; }\n"
        "/* frise */\n.frise { display: grid; background: rgba(var(--accent), 0.1); }\n"
        "@media (max-width: 600px) { .carte { padding: 0; } .frise { display: block; } }"
    )
    own = css.split("/* Propre à ce site */")[1]
    assert ".accroche" not in own and "main > section" not in own and ".carte" not in own and "@import" not in css
    assert "/* frise */" in own and "/* accroche */" not in own
    assert "color-mix(in srgb, var(--accent) 10%, transparent)" in own
    assert own.count(".frise") == 2


def test_couleurs_hexadecimales_ecrites_en_rgb():
    assert in_rgb("a{color:#fff;background:#1f4e79}") == "a{color:rgb(255, 255, 255);background:rgb(31, 78, 121)}"
    assert in_rgb("a{color:#00000080}") == "a{color:rgba(0, 0, 0, 0.5)}"


def test_script_du_socle_puis_celui_de_la_page():
    js = enliven("// fichier : script.js\nconst a = 1;")
    assert js.startswith(SOCLE_JS) and js.endswith("const a = 1;") and js.count("fichier :") == 1
    assert enliven("") == SOCLE_JS


def test_palette_modifiee_reste_lisible():
    css = dress(":root { --accent: rgb(20, 90, 60); }\n.frise { display: grid; }")
    pale = css.replace("--accent: rgb(20, 90, 60)", "--accent: rgb(120, 190, 230)")
    seen = {n: rgb(v) for n, v in values(repaint(pale, "Change la palette")).items()}
    assert contrast(seen["--accent"], seen["--fond"]) >= 4.4
    assert repaint(css, "Change la palette") == css  # rien à reprendre : rien ne bouge
    # Une couleur demandée noir sur blanc est respectée ; le texte posé dessus s'y adapte.
    seen = {n: rgb(v) for n, v in values(repaint(pale, "Mets l'accent en rgb(120, 190, 230)")).items()}
    assert seen["--accent"] == (120, 190, 230) and contrast(seen["--sur-accent"], seen["--accent"]) >= 4.5
    assert repaint("a { color: red }") == "a { color: red }"


def test_page_dont_le_filtre_attend_son_script():
    page = CodeFile("index.html", "html", '<select id="duree"><option>2</option></select><button class="menu-bouton">')
    seen = lambda js, html=page: [d.file for d in asleep([html, CodeFile("script.js", "js", js)])]  # noqa: E731
    assert seen(enliven("")) == ["script.js"] and seen(enliven("// rien")) == ["script.js"]
    assert seen(enliven("document.title = 'x';")) == []
    plain = CodeFile("index.html", "html", '<button class="menu-bouton"></button><p>Texte</p>')
    form = CodeFile("index.html", "html", '<form action="mailto:a@b.c"><input id="nom"></form>')
    assert seen(enliven(""), plain) == [] == seen(enliven(""), form)
