# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Fiches d'une page (PDF, A4), à imprimer ou à envoyer à un responsable : une par métier et une générale (ADR-0127).
Le texte vient des pages du site, l'exemple vient de l'essai. Rien n'est écrit deux fois.

    pip install playwright segno pillow fonttools brotli && playwright install chromium
    node tools/site/pages.mjs               # les pages d'abord : la fiche les relit
    python tools/site/fiches.py             # écrit site/media/fiches/ et tools/site/fiches.json
    python tools/site/fiches.py cliniques-sante   # seulement les fiches nommées
    node tools/site/pages.mjs               # les pages annoncent le poids des fiches
"""

import hashlib
import html
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import segno
from apercus import EN, FR, RACINE, SITE, essai, feuille, insecable
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image
from playwright.sync_api import sync_playwright

ADRESSE = "ragoria.vercel.app"
LIGNES = {"archivistes": (0, 1, 3, 4)}  # le renommage des fichiers, propre à Windows, reste sur la page
SORTIE = SITE / "media" / "fiches"
MOTS = {
    "fr": {
        "resume": "Vous posez la question avec vos mots. Ragoria la cherche dans vos fichiers, vous répond, puis ouvre le document à la bonne page.",
        "docs": "Vos documents",
        "question": "Votre question",
        "preuve": "La page qui le montre",
        "page": "page",
        "change": "Ce qui change",
        "main": "Vous gardez la main",
        "garde": [
            ("Chaque réponse montre sa page", "Vous vérifiez d’un coup d’œil, puis vous décidez."),
            ("Il dit quand il ne sait pas", "Vos documents n’en parlent pas ? Il l’écrit."),
            ("Chacun ne voit que ses documents", "Un contrat fermé à un collègue reste fermé dans ses réponses."),
            (
                "Vos fichiers restent chez vous",
                "L’IA en ligne reçoit la question et quelques extraits. L’IA installée sur place ne laisse rien sortir.",
            ),
        ],
        "essayer": "Essayez en une minute, sans inscription",
        "ecrire": "Une question ?",
        "pied": "Exemple fictif : personnes, lieux et montants sont inventés. Ragoria est un logiciel d’Archivexa. Fiche de janvier 2027.",
        "accueil": (
            "Pour les équipes qui cherchent dans leurs documents",
            ["administrations", "notaires-avocats", "banques-microfinance"],
        ),
    },
    "en": {
        "resume": "You ask the question in your own words. Ragoria looks for it in your files, answers, then opens the document at the right page.",
        "docs": "Your documents",
        "question": "Your question",
        "preuve": "The page that shows it",
        "page": "page",
        "change": "What changes",
        "main": "You stay in control",
        "garde": [
            ("Every answer shows its page", "You check at a glance, then you decide."),
            ("It tells you when it does not know", "Your documents do not mention it? It says so."),
            ("People see only their own documents", "A contract closed to a colleague stays closed in their answers."),
            (
                "Your files stay with you",
                "The online AI is sent the question and a few extracts. With the AI on site, nothing leaves.",
            ),
        ],
        "essayer": "Try it in a minute, without signing up",
        "ecrire": "A question?",
        "pied": "Fictional example. Ragoria is made by Archivexa. Its screens are in French for now. January 2027.",
        "accueil": (
            "For teams who search their documents",
            ["administrations", "notaires-avocats", "banques-microfinance"],
        ),
    },
}

STYLE = """
%s
@page { size: 210mm 297mm; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { width: 210mm; height: 297mm; padding: 11mm 15mm 9mm; display: flex; flex-direction: column; justify-content: space-between; font: 10.4pt/1.42 Inter; color: #111113; background: #fff; }
body > * { flex: none; }
.tete { display: flex; justify-content: space-between; align-items: center; padding-bottom: 3.2mm; border-bottom: .5mm solid #111113; }
.tete img { width: 31mm; margin-left: -.8mm; }
.tete p { font-size: 11pt; font-weight: 600; color: #8a5f00; }
h1 { margin-top: 6mm; font-size: 23pt; font-weight: 700; line-height: 1.12; letter-spacing: -.035em; text-wrap: balance; }
.resume { margin-top: 2.6mm; max-width: 172mm; font-size: 11.6pt; line-height: 1.42; color: #33333a; }
h2 { font-size: 12.8pt; font-weight: 700; letter-spacing: -.02em; }
.scene { margin-top: 5mm; padding: 5mm 6mm 5.6mm; border-radius: 5mm; background: #fff6de; display: grid; grid-template-columns: 39.5mm 50mm minmax(0, 1fr); gap: 0 6mm; overflow: hidden; }
.scene > div { position: relative; }
.scene h2 { display: flex; align-items: center; gap: 2mm; margin-bottom: 3mm; font-size: 11pt; white-space: nowrap; }
.scene h2 i { width: 5.6mm; height: 5.6mm; border-radius: 50%%; background: #f5b83a; font: 700 9pt/5.6mm Inter; text-align: center; }
.d { display: block; margin-bottom: 1.8mm; padding: 1.8mm 2.7mm; border-radius: 2.4mm; background: #fff; border: .25mm solid #eadfc2; font-size: 8.8pt; line-height: 1.28; font-weight: 600; }
.d small { display: block; margin-top: .6mm; font-size: 7.6pt; font-weight: 400; color: #5c5c66; }
.q { padding: 2.8mm 3.4mm; border-radius: 4mm 4mm 4mm 1mm; background: #111113; color: #fff; font-size: 10.6pt; font-weight: 500; line-height: 1.3; }
.r { margin-top: 4mm; font-size: 13.4pt; font-weight: 700; line-height: 1.16; letter-spacing: -.03em; text-wrap: balance; }
.r sup { display: inline-block; min-width: 4.4mm; height: 4.4mm; margin-left: 1mm; border-radius: 1.2mm; background: #c98a0e; color: #fff; font: 700 8pt/4.4mm Inter; text-align: center; vertical-align: 1mm; letter-spacing: 0; }
.f { position: absolute; inset: 8.8mm 0 -5.6mm; padding: 4mm 4.4mm 4.6mm; border-radius: 1.4mm 1.4mm 0 0; background: #fff; border: .25mm solid #e2d8bd; border-bottom: 0; font-size: 8.6pt; line-height: 1.5; color: #33333a; overflow: hidden; }
.f header { display: flex; justify-content: space-between; gap: 3mm; padding-bottom: 1.6mm; margin-bottom: 2.4mm; border-bottom: .25mm solid #e3e3e8; font-size: 7.8pt; color: #5c5c66; }
.f header span:last-child { white-space: nowrap; }
.f h4 { margin: 2mm 0 .6mm; font-size: 8.8pt; color: #111113; }
.f p + p { margin-top: 1.2mm; }
.f mark { background: #ffd76a; color: inherit; padding: .3mm .5mm; border-radius: .5mm; -webkit-box-decoration-break: clone; }
.f table { width: 100%%; border-collapse: collapse; font-size: 7.4pt; line-height: 1.35; }
.f th, .f td { padding: 1.3mm 1.2mm 1.3mm .6mm; text-align: left; vertical-align: top; border-bottom: .2mm solid #dcdce2; }
.f tr.vu td { background: #ffd76a; }
.change { margin-top: 6mm; }
.change table { width: 100%%; margin-top: 2mm; border-collapse: collapse; }
.change th { padding: 0 4mm 1.6mm 0; text-align: left; font-size: 9pt; font-weight: 500; color: #5c5c66; border-bottom: .3mm solid #111113; }
.change td { width: 33%%; padding: 1.9mm 4mm 1.9mm 0; vertical-align: top; font-size: 9.7pt; line-height: 1.38; border-bottom: .2mm solid #dcdce2; }
.change td:first-child { font-weight: 600; }
.change td:last-child { padding-right: 0; }
.change .long td { padding: 1.5mm 4mm 1.5mm 0; font-size: 9.2pt; line-height: 1.35; }
.change .long td { width: 42%%; }
.change .long td:first-child { width: 17%%; }
.change .long td:nth-child(2) { width: 41%%; }
.main { margin: 6mm 0 3mm; }
.main ul { margin-top: 2.2mm; list-style: none; display: grid; grid-template-columns: 1fr 1fr; gap: 2.6mm 8mm; }
.main li { padding-left: 6.4mm; position: relative; font-size: 9.3pt; line-height: 1.38; color: #44444b; }
.main li b { display: block; color: #111113; font-size: 10pt; font-weight: 600; }
.main svg { position: absolute; left: 0; top: .5mm; width: 4.2mm; fill: none; stroke: #c98a0e; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
.fin { padding-top: 4mm; border-top: .5mm solid #111113; display: flex; align-items: center; gap: 6mm; }
.fin svg { width: 23mm; height: 23mm; flex: none; }
.fin b { display: block; font-size: 14pt; font-weight: 700; letter-spacing: -.02em; }
.fin a { color: inherit; text-decoration: none; }
.fin .l { display: block; margin-top: .8mm; font-size: 12.5pt; font-weight: 600; color: #8a5f00; }
.fin .m { display: block; margin-top: 1mm; font-size: 10pt; color: #44444b; }
.pied { margin-top: 3mm; font-size: 7.6pt; line-height: 1.4; color: #5c5c66; }
"""


# Le passage surligné doit se voir en entier : sinon la feuille commence plus bas.
PASSAGE = """() => {
  const f = document.querySelector('.f'), bas = document.querySelector('.scene').getBoundingClientRect().bottom - 12;
  const vus = [...f.querySelectorAll('mark, tr.vu')];
  while (vus.length && vus.at(-1).getBoundingClientRect().bottom > bas) {
    const premier = f.querySelector('header').nextElementSibling;
    if (!premier || premier.contains(vus[0])) break;
    premier.remove();
  }
}"""


def polices(dossier: Path) -> str:
    """La police du site a une graisse variable, que le format PDF ne sait pas garder : on en tire les quatre employées ici."""
    regles = ""
    for graisse in (400, 500, 600, 700):
        police = instancer.instantiateVariableFont(
            TTFont(SITE / "fonts" / "inter-latin-wght-normal.woff2"), {"wght": graisse}
        )
        police.flavor = None
        police.save(dossier / f"inter-{graisse}.ttf")
        regles += f'@font-face {{ font-family: Inter; src: url("file://{dossier}/inter-{graisse}.ttf"); font-weight: {graisse}; }}\n'
    return regles


def nu(texte: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", texte)).strip()


def lire(page: str, langue: str) -> dict:
    """Le titre, le public et le tableau d'une page du site, tels qu'ils sont publiés."""
    dossier = SITE / ("en" if langue == "en" else "")
    source = (dossier / ("" if page == "accueil" else page) / "index.html").read_text(encoding="utf-8")
    titre = re.search(r"<h1[^>]*>(.*?)</h1>", source, re.S).group(1)
    if page == "accueil":
        public, choix = MOTS[langue]["accueil"]
        pages = [lire(p, langue) for p in choix]
        return {
            "public": public,
            "titre": re.sub(r"\s+", " ", nu(titre)),
            "tetes": pages[0]["tetes"],
            "lignes": [p["lignes"][0] for p in pages],
            "brut": titre + "".join(p["brut"] for p in pages),
        }
    public = re.search(r'<p class="kicker">(.*?)</p>', source).group(1)
    tetes = re.findall(r'<span role="columnheader">(.*?)</span>', source)[:3]
    brut = re.findall(r'<div class="diff-l" role="row">(.*?)</div>', source)
    lignes = [[nu(c) for c in re.findall(r"<(?:b|span)[^>]*>(.*?)</(?:b|span)>", ligne)] for ligne in brut]
    lignes = [lignes[i] for i in LIGNES.get(page, range(len(lignes)))]
    return {
        "public": nu(public),
        "titre": nu(titre),
        "tetes": [nu(t) for t in tetes],
        "lignes": lignes,
        "brut": public + titre + "".join(brut),
    }


def renvoi(reponse: str) -> str:
    """Le numéro du passage ne part jamais seul à la ligne."""
    debut, _, dernier = reponse.rpartition(" ")
    return f'{debut} <span style="white-space:nowrap">{dernier}<sup>1</sup></span>'


def empreinte(page: dict) -> str:
    return hashlib.sha256(page["brut"].encode()).hexdigest()[:12]


def fiche(page: str, langue: str, metiers: dict, exemple: tuple, police: str) -> str:
    m, p = MOTS[langue], lire(page, langue)
    cle, question, reponse = exemple
    metier = metiers[cle]
    adresse = f"{ADRESSE}/" + ("en/" if langue == "en" else "") + ("" if page == "accueil" else f"{page}/")
    docs = "".join(
        f'<span class="d">{html.escape(d["t"])}<small>{html.escape(d["s"])}</small></span>'
        for d in metier["docs"].values()
    )
    lignes = "".join("<tr>" + "".join(f"<td>{insecable(c)}</td>" for c in ligne) + "</tr>" for ligne in p["lignes"])
    garde = "".join(
        f'<li><svg viewBox="0 0 20 20"><path d="M3 11l4.6 4.6L17 5"/></svg><b>{t}</b>{x}</li>' for t, x in m["garde"]
    )
    qr = segno.make(f"https://{adresse}", error="m").svg_inline(
        scale=1, border=0, dark="#111113", light=None, omitsize=True
    )
    return f"""<!doctype html><html lang="{langue}"><meta charset="utf-8"><title>Ragoria. {html.escape(p["titre"])}</title><style>{STYLE % police}</style><body>
<div class="tete"><img src="file://{SITE}/wordmark-encre.svg" alt="Ragoria"><p>{html.escape(p["public"])}</p></div>
<div><h1>{insecable(p["titre"])}</h1><p class="resume">{m["resume"]}</p></div>
<div class="scene"><div><h2><i>1</i>{m["docs"]}</h2>{docs}</div>
<div><h2><i>2</i>{m["question"]}</h2><p class="q">{insecable(question)}</p><p class="r">{renvoi(insecable(reponse))}</p></div>
<div><h2><i>3</i>{m["preuve"]}</h2>{feuille(metier, question, m["page"])}</div></div>
<div class="change"><h2>{m["change"]}</h2><table{' class="long"' if len(p["lignes"]) > 3 else ""}><tr>{"".join(f"<th>{html.escape(t)}</th>" for t in p["tetes"])}</tr>{lignes}</table></div>
<div class="main"><h2>{m["main"]}</h2><ul>{garde}</ul></div>
<div class="bas"><div class="fin">{qr}<div><b>{m["essayer"]}</b><a class="l" href="https://{adresse}">{adresse.rstrip("/")}</a><span class="m">{m["ecrire"]} <a href="mailto:read.archicorp@gmail.com">read.archicorp@gmail.com</a></span></div></div>
<p class="pied">{m["pied"]}</p></div></body></html>"""


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    choix = sys.argv[1:]
    registre = RACINE / "tools" / "site" / "fiches.json"
    empreintes = json.loads(registre.read_text(encoding="utf-8")) if choix else {}
    with sync_playwright() as p, tempfile.TemporaryDirectory() as provisoire:
        police = polices(Path(provisoire))
        navigateur = p.chromium.launch(executable_path=os.environ.get("CHROME"))
        ecran = navigateur.new_page(viewport={"width": 794, "height": 1123})
        for langue, pages in (("fr", FR), ("en", EN)):
            metiers = {m["id"]: m for m in essai(langue)["metiers"]}
            for page, exemple in pages.items():
                if choix and page not in choix:
                    continue
                nom = f"ragoria-{page}-{langue}".replace("-accueil", "")
                brouillon = SORTIE / f"{nom}.html"
                brouillon.write_text(fiche(page, langue, metiers, exemple, police), encoding="utf-8")
                ecran.goto(f"file://{brouillon}")
                ecran.evaluate("document.fonts.ready")
                ecran.evaluate(PASSAGE)
                trop = ecran.evaluate("Math.round(document.body.scrollHeight - document.body.clientHeight)")
                trop = max(
                    trop,
                    ecran.evaluate(
                        "Math.round(document.querySelector('.pied').getBoundingClientRect().bottom - document.body.getBoundingClientRect().bottom + 34)"
                    ),
                )
                marge = ecran.evaluate(
                    "Math.round(document.querySelector('.bas').getBoundingClientRect().top - document.querySelector('.main').getBoundingClientRect().bottom)"
                )
                if trop > 0 or marge < 8:
                    raise SystemExit(f"{nom} : la fiche déborde de sa page (reste {marge} px, dépasse de {trop} px)")
                ecran.pdf(
                    path=str(SORTIE / f"{nom}.pdf"), prefer_css_page_size=True, print_background=True, tagged=True
                )
                ecran.screenshot(path=str(SORTIE / f"{nom}.png"))
                Image.open(SORTIE / f"{nom}.png").convert("RGB").resize((300, 424), Image.LANCZOS).save(
                    SORTIE / f"{nom}.webp", quality=74, method=6
                )
                (SORTIE / f"{nom}.png").unlink()
                brouillon.unlink()
                empreintes[nom] = empreinte(lire(page, langue))
                print(nom, f"{(SORTIE / f'{nom}.pdf').stat().st_size // 1024} Ko, reste {marge} px")
        navigateur.close()
    registre.write_text(json.dumps(empreintes, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
