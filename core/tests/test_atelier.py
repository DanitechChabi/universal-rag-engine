# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Atelier de code (ADR-0100) : gestes sûrs, vérifiés sans modèle ni base."""

from __future__ import annotations

import uuid

import pytest
from urag_core.atelier import (
    CodeFile,
    Join,
    apply_edits,
    broken,
    change_request,
    cite_examples,
    closed_rules,
    code_files,
    code_ranks,
    controls,
    defects,
    doubtful,
    example_queries,
    fill,
    fill_request,
    has_code,
    in_block,
    invented,
    looping,
    mend_links,
    misquoted,
    missing_targets,
    outline,
    page_facts,
    parse_edits,
    pick_files,
    prove,
    publishable,
    recite,
    recolor,
    renumber,
    replace_file,
    rgb,
    skeleton,
    this_year,
    trim_cut,
)
from urag_core.citations import validate
from urag_core.retrieval import Passage
from urag_core.site_socle import SOCLE_JS

REPONSE = """Voici le calcul [1].

```python
# fichier : conges.py
JOURS = 24  # source 1
print(JOURS)
```

### style.css
```css
body { color: rgb(20, 20, 20); }
```

```html index.html
<!DOCTYPE html><title>Essai</title>
```
"""


def passage(text: str, title: str = "Règlement") -> Passage:
    return Passage(
        chunk_id=uuid.uuid4(), document_id=uuid.uuid4(), version_id=uuid.uuid4(), title=title, source_id=uuid.uuid4(),
        source_name="Documents", text=text, page_start=1, page_end=1, section_path=(), source_version=None, score=1.0,
    )  # fmt: skip


def test_fichiers_nommes_et_remplaces_sans_toucher_au_reste():
    files = code_files(REPONSE)
    assert [f.name for f in files] == ["conges.py", "style.css", "index.html"]
    changed = replace_file(REPONSE, "style.css", "body { color: rgb(0, 0, 0); }")
    assert "rgb(0, 0, 0)" in changed and "/* fichier : style.css */" in changed
    assert changed.split("```css")[0] == REPONSE.split("```css")[0]  # avant : au caractère près
    assert changed.split("```html")[1] == REPONSE.split("```html")[1]
    assert [f.name for f in code_files(replace_file(REPONSE, "app.js", "let a = 1;"))][-1] == "app.js"
    # Jamais de dossier ni de fichier caché.
    assert code_files("```sh\n# fichier : ../../.bashrc\nls\n```")[0].name == "bashrc"


def test_code_coupe_raccorde_sans_doublon():
    before = trim_cut("Voici.\n```python\ndef a():\n    return 1\n\ndef b():\n    ret")
    assert before.endswith("def b():\n") and in_block(before)
    join = Join(before)
    # Le modèle rouvre un bloc, redonne le nom du fichier et répète la dernière ligne.
    out = (
        "".join(join.feed(x) for x in ["Je continue.\n```python\n", "def b():\n    return 2\n", "```\nFin."])
        + join.flush()
    )
    assert before + out == "Voici.\n```python\ndef a():\n    return 1\n\ndef b():\n    return 2\n```\nFin."
    # Une suite propre n'est pas modifiée.
    clean = Join(before)
    assert clean.feed("    return 2\n```") + clean.flush() == "    return 2\n```"
    assert trim_cut("sans retour") == "sans retour"


def test_modifications_ciblees():
    files = {
        "app.js": "function a() {\n  return 1;\n}\nfunction b() {\n  return 2;\n}",
        "style.css": "a { color: red }",
    }
    reply = (
        "Le bouton est ajouté.\n\nfichier : app.js\n<<<<<<< AVANT\nfunction b() {\nreturn 2;\n=======\n"
        "function b() {\nreturn 3;\n>>>>>>> APRÈS\n\nfichier : style.css\n<<<<<<< AVANT\nintrouvable\n=======\nx\n"
        ">>>>>>> APRÈS\n\n```js\n// fichier : menu.js\nlet m = 1;\n```"
    )
    edits = parse_edits(reply)
    assert edits.said == "Le bouton est ajouté."
    out, touched, missed = apply_edits(files, edits)
    assert "  return 3;" in out["app.js"] or "return 3;" in out["app.js"]
    assert "function a() {\n  return 1;" in out["app.js"]
    assert out["style.css"] == files["style.css"] and missed == 1
    assert set(touched) == {"menu.js", "app.js"}
    # Sans nom de fichier : celui qui contient le passage ; ajout en fin de fichier quand AVANT est vide.
    out, touched, _ = apply_edits(
        files, parse_edits("<<<<<<< AVANT\na { color: red }\n=======\na { color: blue }\n>>>>>>> APRES")
    )
    assert out["style.css"] == "a { color: blue }" and touched == ["style.css"]
    out, _, _ = apply_edits(
        files, parse_edits("fichier : style.css\n<<<<<<< AVANT\n=======\nb { top: 0 }\n>>>>>>> APRÈS")
    )
    assert out["style.css"].endswith("b { top: 0 }")


@pytest.mark.parametrize(
    ("name", "text", "found"),
    [
        ("a.py", "def f(:\n    pass", "syntaxe"),
        ("a.py", "def f():\n    ...\n", None),
        ("a.py", "def f():\n    # ... reste du code\n    pass", "laissée de côté"),
        ("a.js", "const a = [1, 2;\nlet b = 1;", "refermé"),
        ("a.js", "const r = /[({]/g; const s = `x ${a.map((x) => `<b>${x}</b>`).join('')}`; // {\nf();", None),
        ("a.js", "const s = 'l\\'été (';\nif (a) { b(); }", None),
        ("a.js", "return x / 2; const u = `(`;", None),
        ("a.css", "a { color: red }\nb { top: 0;", "refermé"),
        ("a.css", "a::after { content: '}' } /* { */ @media (min-width: 40rem) { a { top: 0 } }", None),
        ("a.json", '{"a": 1,}', "JSON"),
        ("a.html", '<link rel="stylesheet" href="style.css"><img src="data:image/png;base64,x">', "style.css"),
        ("a.html", '<a href="contact.html">x</a><script src="a.html"></script>', None),
    ],
)
def test_defauts_vus_sans_executer(name, text, found):
    said = " ".join(d.said() for d in defects(code_files(f"```\n# fichier : {name}\n{text}\n```")))
    assert (found in said) if found else said == ""


def test_ressource_exterieure_signalee_pour_un_site():
    page = code_files(
        '```html\n<!-- fichier : index.html -->\n<script src="https://cdn.exemple.com/x.js"></script>\n```'
    )
    assert not defects(page)
    assert "Internet" in defects(page, site=True)[0].message


def test_origine_de_chaque_information():
    passages = [
        passage("Le délai de paiement des factures est de 30 jours. Le montant annuel est de 1 250 000 FCFA."),
        passage("Le service est ouvert du lundi au vendredi, de 8 h à 17 h 30, au siège de Cotonou."),
    ]
    page = """<!DOCTYPE html><html><head><title>Contrat</title><style>a{top:1px}</style></head><body>
<h1>Bienvenue</h1>
<p class="lead" data-source="1">Le délai de paiement est de <strong>30 jours</strong>.</p>
<p data-source="2">Le montant annuel est de 1 250 000 FCFA.</p>
<p data-source="1">Une remise de 15 % est accordée.</p>
<p>Le service est ouvert du lundi au vendredi au siège de Cotonou.</p>
<li data-source="7">Téléphone : [[numéro à compléter]]</li>
<a href="#x">En savoir plus sur nos services proposés</a>
<footer>© 2026</footer></body></html>"""
    out, origin = prove(page, passages)
    assert '<p class="lead" data-source="1">Le délai' in out
    assert '<p data-source="1">Le montant annuel' in out  # le bon extrait est cité à la place
    assert '<p data-source="1" data-origine="a-verifier">Une remise de 15 %' in out  # absent des documents
    assert '<p data-source="2">Le service est ouvert' in out  # source retrouvée
    assert "<li>Téléphone" in out  # extrait inexistant : renvoi retiré
    assert "<footer>© 2026" in out
    assert (origin.sourced, origin.unsure, origin.blanks) == (3, 1, 1) and set(origin.ranks) == {1, 2}
    # Version à publier : plus aucune trace des documents internes.
    clean = publishable("index.html", out + "<!-- source 2 : règlement --><!-- menu -->")
    assert "data-source" not in clean and "data-origine" not in clean and "source 2" not in clean
    assert "<!-- menu -->" in clean and 'class="lead"' in clean
    assert (
        publishable("a.js", "const A = 3; // source 1\n// menu\n/* extrait 2 */ let b;")
        == "const A = 3;\n// menu\nlet b;"
    )
    assert prove("<p>Bonjour à toutes et à tous</p>", [])[1].free == 1


def test_renvois_du_code_lus_et_renumerotes():
    answer = (
        "```python\nTAUX = 3  # source 2\nX = 4  # sources 1, 4\n```\n"
        '```html\n<p data-source="3,9">a</p>\n```\nDélai [2], taux [9].'
    )
    assert code_ranks(answer, 4) == [2, 1, 4, 3]
    moved = renumber(answer, {2: 1, 1: 2, 3: 3})
    assert "# source 1\n" in moved and "# source 2\n" in moved and 'data-source="3"' in moved
    assert moved.endswith("Délai [1], taux.")


def test_structure_d_une_page_sans_son_texte():
    text = skeleton(
        '<body><main id="m" class="a b"><p data-source="1">secret 45</p><p>autre</p>'
        '<button aria-controls="n">x</button></main>'
    )
    assert "main#m.a.b" in text and "secret" not in text and "aria-controls=n" in text
    assert text.count("p\n") == 1  # éléments répétés une seule fois


def test_requetes_sans_information_de_l_organisation():
    demande = "Écris un tableau de bord Chart.js des ventes de la société Kossou pour Awa"
    reply = (
        "1. chart.js responsive dashboard Kossou\n- accessible bar chart javascript 1250000\nVoici mes requêtes :\ntrop"
    )
    assert example_queries(reply, demande) == ["chart.js responsive dashboard", "accessible bar chart javascript"]
    assert example_queries("aucune", demande) == []


def test_exemple_repris_devient_une_adresse():
    pages = [{"url": "https://a.exemple/x"}, {"url": "https://b.exemple/y"}]
    out, used = cite_examples("Repris (exemple E2).\n```js\n// exemple E2\nlet a; // exemple E9\n```", pages)
    assert out == "Repris.\n```js\n// d'après https://b.exemple/y\nlet a; // \n```" and used == {2}


@pytest.mark.parametrize(
    ("message", "change"),
    [
        ("Ajoute un bouton pour imprimer", True),
        ("Peux-tu changer la couleur du titre ?", True),
        ("ça ne marche pas", True),
        ("Erreur : x is not defined (ligne 4)", True),
        ("maintenant mets le menu à gauche", True),
        ("Quel est le délai de paiement ?", False),
        ("Écris un script qui calcule les congés", False),
        ("Explique ce code", False),
    ],
)
def test_demande_de_changement(message, change):
    assert change_request(message) is change


def test_fichiers_montres_dans_la_place_disponible():
    files = code_files(
        "```css\n/* fichier : style.css */\nh1 { top: 0 }\n```\n```js\n// fichier : app.js\n" + "x();\n" * 400 + "```"
    )
    assert [f.name for f in pick_files(files, "change la couleur du titre", 500)] == ["style.css"]
    assert {f.name for f in pick_files(files, "ajoute un bouton", 5000)} == {"style.css", "app.js"}
    assert len(pick_files(files, "le bouton de app.js", 300)[0].text) <= 300
    assert "def calcul(a):" in outline(code_files("```python\n# fichier : a.py\ndef calcul(a):\n    return a\n```"))


def test_couleurs():
    assert rgb("#fff") == (255, 255, 255) and rgb("rgb(1, 2, 3)") == (1, 2, 3) and rgb("rgb(300,0,0)") is None
    css = "a{color:#E9B949;background:rgba(233, 185, 73, .5);border:1px solid #abc}"
    assert recolor(css, {(233, 185, 73): (10, 20, 30)}) == (
        "a{color:#0a141e;background:rgba(10, 20, 30, .5);border:1px solid #abc}"
    )


CATALOGUE = passage(
    "Excel : 3 jours, 95 000 FCFA par personne. Remise de 10 % à partir de 5 inscrits, 15 % à partir de 10. "
    "Un entretien précise les besoins avant chaque session. Un suivi est proposé trois mois après.",
    "Catalogue",
)
INSCRIPTION = passage("Un acompte de 30 % est versé 10 jours avant le début.", "Inscription")


def script(text: str) -> CodeFile:
    return CodeFile("script.js", "javascript", text)


def test_valeurs_inventees_dans_le_script_d_un_site():
    good = "const REMISES = [{ min: 5, taux: 0.10 }, { min: 10, taux: 0.15 }];\nconst prix = 95000;"
    assert invented([script(good)], [CATALOGUE]) == []
    bad = "const remise = nb >= 3 ? 0.05 : 0;\nconst total = `${prix} €`;\nsetTimeout(() => prix(), 300);"
    said = " ; ".join(d.message for d in invented([script(bad)], [CATALOGUE]))
    assert "5 %" in said and "€" in said and "300" not in said


def test_elements_cherches_et_liens_sans_destination():
    page = CodeFile("index.html", "html", '<a href="#contact">Écrire</a>\n<p id="total"></p>\n<footer></footer>')
    found = missing_targets([page, script('getElementById("total"); document.querySelector(".absent");')])
    assert [d.message for d in found] == [
        "le lien « #contact » ne mène à aucune section",
        "le script cherche « absent », absent de la page",
    ]
    # Le script du socle se passe de l'en-tête quand la page n'en a pas : pas d'alerte sur le code de Ragoria.
    assert missing_targets([CodeFile("index.html", "html", "<p>Texte</p>"), script(SOCLE_JS)]) == []
    mended = mend_links(page.text)
    assert '<footer id="contact">' in mended and missing_targets([CodeFile("index.html", "html", mended)]) == []
    menu = '<ul><li><a href="#a">A</a></li><li><a href="#b">B</a></li></ul><h2 id="a">A</h2>'
    assert mend_links(menu) == '<ul><li><a href="#a">A</a></li></ul><h2 id="a">A</h2>'


def test_matiere_donnee_au_script():
    page = (
        '<button class="menu-bouton">Menu</button><select id="formation"><option value="95000">Excel</option></select>'
        '<p>Texte sans chiffre.</p><p>Le 3 mars</p><p class="prix">95 000 FCFA</p>'
    )
    facts = page_facts(page).split("\n")
    assert facts[0].startswith("- option[value=95000] : Excel") and "FCFA" in facts[1] and "3 mars" in facts[2]
    assert len(facts) == 3 and controls(page) == ["select#formation"]


def test_promesses_que_les_documents_ne_disent_pas():
    page = (
        "<h1>Formez vos équipes</h1>"
        "<p>Des programmes modernes, une équipe passionnée et une ambiance chaleureuse.</p>"
        '<p data-source="1">Des formations certifiées, un entretien avant la session, un suivi trois mois après.</p>'
        "<p>Un entretien précise les besoins avant chaque session.</p>"
        "<footer><p>© 2026 Horizon Formation, tous droits réservés.</p></footer>"
    )
    html, origin = prove(page, [CATALOGUE])
    said = doubtful(f"```html\n<!-- fichier : index.html -->\n{html}\n```")
    assert [s.split(",")[0] for s in said] == ["Des programmes modernes", "Des formations certifiées"]
    assert origin.unsure == 2 and '<p data-source="1">Un entretien précise' in html


def test_sources_du_code_comparees_aux_extraits():
    text = (
        "ACOMPTE = Decimal('0.30')  # source 1\n"
        "PRIX_EXCEL = 95_000  # source 1\n"
        "SUIVI_MOIS = 3  # source 1\n"
        "PENALITE = 77  # source 1\n"
        "NOM_1 = 'salle 12'  # source 1"
    )
    passages = [CATALOGUE, INSCRIPTION]
    lines = recite(text, passages).split("\n")
    assert lines[0].endswith("source 2") and lines[1].endswith("source 1") and lines[2].endswith("source 1")
    found = misquoted([CodeFile("devis.py", "python", text)], passages)
    assert [(d.line, "77" in d.message) for d in found] == [(4, True)]


def test_reponse_en_boucle_et_fichier_vide():
    assert looping("let a = 1;\n" + "// fichier : data.json\n" * 14)
    assert not looping("\n".join(f"ligne {i}" for i in range(40)) + "\n")
    assert not looping("a = [\n" + "  0,\n" * 14)
    assert has_code("// note\nlet a = 1;") and not has_code("// fichier : script.js\n/* rien */\n")


def test_annee_du_pied_de_page():
    assert this_year("<p>© 2024 Horizon</p><p>Créé en 2011</p>", 2026) == "<p>© 2026 Horizon</p><p>Créé en 2011</p>"
    assert this_year("© 2011-2024", 2026) == "© 2011-2024"
    assert (
        this_year("© [[année actuelle]] Horizon, [[année de création]]", 2026)
        == "© 2026 Horizon, [[année de création]]"
    )


def test_un_extrait_de_fichier_ne_remplace_pas_le_fichier():
    whole = "\n".join(f"regle_{i} {{ color: red }}" for i in range(40))
    edits = parse_edits("```css\n/* fichier : style.css */\n.a { color: blue }\n```")
    files, touched, missed = apply_edits({"style.css": whole}, edits)
    assert files["style.css"] == whole and touched == [] and missed == 1


def test_plusieurs_renvois_ecrits_d_un_coup():
    said = validate("Les règles sont là [1-2].", [CATALOGUE, INSCRIPTION])
    assert "[1][2]" in said.text and len(said.citations) == 2


def test_champs_completes_mot_pour_mot():
    page = '<p>Appelez le <a href="tel:[[téléphone]]">[[téléphone]]</a></p><p>[[adresse : rue]]</p>'
    files = [
        CodeFile("index.html", "html", page),
        CodeFile("script.js", "javascript", "const a = '[[adresse : rue]]';"),
    ]
    said = "Complète le site :\n- Téléphone : +229 01 02 03\n- adresse : rue : 12, rue <b>de l'Étoile</b>"
    values = fill_request(said, files)
    assert values == {"téléphone": "+229 01 02 03", "adresse : rue": "12, rue <b>de l'Étoile</b>"}
    done = fill(files, values)
    assert '<a href="tel:+229010203">+229 01 02 03</a>' in done["index.html"]
    assert "<b>" not in done["index.html"] and "12, rue &lt;b&gt;" in done["index.html"]
    assert done["script.js"] == "const a = '12, rue <b>de l\\'Étoile</b>';"
    # Une demande ordinaire, ou une ligne qui n'est pas un champ : l'IA s'en charge.
    assert not fill_request("Complète le site avec les tarifs", files)
    assert not fill_request("Complète le site :\n- téléphone : 12\n- une page sur les tarifs", files)


def test_ce_que_la_personne_a_ecrit_n_est_pas_a_verifier():
    page = "<main><p>Téléphone : +229 01 02 03</p><p>Remise de 40 % pour tous les inscrits</p></main>"
    html, origin = prove(page, [CATALOGUE], ["+229 01 02 03"])
    assert origin.typed == 1 and origin.unsure == 1 and origin.data()["saisies"] == 1
    assert "<p>Téléphone" in html and html.count("data-origine") == 1


def test_fichier_arrete_au_milieu():
    cut = "const a = 1;\ndocument.addEventListener('x', () => {\n  // la suite manque\n"
    assert broken("script.js", cut) and not broken("script.js", cut + "});")
    assert not broken("index.html", "<p>(") and not broken("notes.md", "(")
    css = ".a { color: red; }\n@media print {\n  .b { color: red; }\n"
    assert broken("style.css", css) and closed_rules(css) == ".a { color: red; }\n"
    assert closed_rules(".a { color") == ""
