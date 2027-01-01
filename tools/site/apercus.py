# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Images montrées quand on partage une page du site sur WhatsApp ou LinkedIn (1200 × 630) : la question du métier, la
réponse, la page qui la prouve. Documents lus dans site/essai-fr.js et site/essai-en.js (ADR-0123).

    pip install playwright pillow && playwright install chromium
    python tools/site/apercus.py            # écrit site/media/apercu/<page>-<langue>.jpg
    node tools/site/pages.mjs               # les pages les annoncent
"""

import html
import json
import os
import re
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[2]
SITE = RACINE / "site"
# page → (métier de l'essai, question montrée, réponse courte)
FR = {
    "accueil": ("archives", "Qui a obtenu le marché du dispensaire ?", "Sèdjro Bâtiment, pour 18 450 000 FCFA"),
    "archivistes": ("archives", "Où est rangé le dossier du dispensaire ?", "Boîte 5, magasin 2, travée 5"),
    "administrations": (
        "mairie",
        "Quelles pièces pour un acte de naissance ?",
        "Une pièce d’identité et le numéro de l’acte",
    ),
    "notaires-avocats": ("notaire", "Quel est le loyer en 2027 ?", "495 000 FCFA par mois"),
    "banques-microfinance": (
        "banque",
        "Quelle garantie couvre le prêt 2041 ?",
        "La machine d’impression, donnée en gage",
    ),
    "ressources-humaines": ("rh", "Combien de jours de congé après deux ans ?", "25 jours ouvrables"),
    "ecoles-universites": ("ecole", "Combien coûte une année en 4e ?", "115 000 FCFA, inscription comprise"),
    "cliniques-sante": ("sante", "Qui appeler si la coupure dure ?", "Le technicien d’astreinte, après deux heures"),
    "ong-projets": ("ong", "Combien de forages restent à terminer ?", "Quatre forages sur douze"),
}
EN = {
    "accueil": ("archives", "Who won the health centre contract?", "Sèdjro Bâtiment, for 18,450,000 FCFA"),
    "archivistes": ("archives", "Where is the health centre file kept?", "Box 5, room 2, bay 5"),
    "administrations": (
        "mairie",
        "What is needed for a birth certificate?",
        "An identity document and the certificate number",
    ),
    "notaires-avocats": ("notaire", "What is the rent in 2027?", "495,000 FCFA a month"),
    "banques-microfinance": ("banque", "What collateral covers loan 2041?", "The printing machine, pledged"),
    "ressources-humaines": ("rh", "How many days of leave after two years?", "25 working days"),
    "ecoles-universites": ("ecole", "How much does Year 9 cost?", "115,000 FCFA, registration included"),
    "cliniques-sante": ("sante", "Who do we call if the cut lasts?", "The on-call technician, after two hours"),
    "ong-projets": ("ong", "How many boreholes are left to finish?", "Four boreholes out of twelve"),
}
ACCROCHE = {
    "fr": ("Posez la question, voyez la page", "Essayez sans inscription", "page"),
    "en": ("Ask the question, see the page", "Try without signing up", "page"),
}

STYLE = """
@font-face { font-family: Inter; src: url("file://%s/fonts/inter-latin-wght-normal.woff2"); font-weight: 100 900; }
* { box-sizing: border-box; margin: 0; }
body { width: 1200px; height: 630px; overflow: hidden; font-family: Inter; color: #111113; background: #fffaed; -webkit-font-smoothing: antialiased; }
.g { position: absolute; left: 60px; top: 0; width: 620px; height: 630px; display: flex; flex-direction: column; justify-content: center; }
.g img { width: 186px; margin-bottom: 30px; margin-left: -4px; }
.pour { font-size: 25px; font-weight: 620; color: #8a5f00; margin-bottom: 18px; }
.q { align-self: flex-start; max-width: 600px; padding: 20px 28px; border-radius: 28px 28px 28px 8px; background: #111113; color: #fff; font-size: 33px; font-weight: 540; line-height: 1.25; letter-spacing: -.015em; }
.r { margin-top: 30px; font-size: 56px; font-weight: 700; line-height: 1.1; letter-spacing: -.035em; text-wrap: balance; }
.b { margin-top: 32px; font-size: 24px; color: #44444b; }
.b b { color: #111113; font-weight: 640; }
.f { position: absolute; left: 736px; top: 84px; width: 412px; min-height: 620px; padding: 34px 34px 40px; border: 1px solid #e6dfcc; border-radius: 10px; background: #fff; box-shadow: 0 40px 90px -30px rgb(60 40 0 / .38), 0 2px 6px rgb(60 40 0 / .08); transform: rotate(1.6deg); font-size: 21.5px; line-height: 1.55; color: #33333a; }
.f header { display: flex; justify-content: space-between; padding-bottom: 14px; margin-bottom: 20px; border-bottom: 1.5px solid #eaeaee; font-size: 18px; color: #6b6b74; }
.f h4 { margin: 18px 0 4px; font-size: 21px; font-weight: 700; color: #111113; }
.f p + p { margin-top: 10px; }
.f mark { background: #ffd76a; color: inherit; padding: 2px 3px; border-radius: 3px; -webkit-box-decoration-break: clone; }
.f table { width: 100%%; border-collapse: collapse; font-size: 17px; line-height: 1.4; }
.f th, .f td { padding: 10px 8px 10px 4px; text-align: left; vertical-align: top; border-bottom: 1px solid #dcdce2; }
.f tr.vu td { background: #ffd76a; }
.ici { position: absolute; left: 676px; top: 250px; width: 74px; }
.ici path { fill: none; stroke: #c98a0e; stroke-width: 5; stroke-linecap: round; stroke-linejoin: round; }
"""


def insecable(texte: str) -> str:
    """« 2027 ? » et « magasin 2 » restent sur la même ligne."""
    return re.sub(r" (?=[?:;»]|\d+\b(?! \d))", "\u00a0", nombres(texte))


def nombres(texte: str) -> str:
    """« 18 450 000 FCFA » ne se coupe pas."""
    return re.sub(r"(?<=\d) (?=\d{3}(?!\d)|FCFA|%)", "\u00a0", html.escape(texte))


def essai(langue: str) -> dict:
    """Les documents fictifs du site, lus par Node comme le fait la page."""
    code = f"const w={{}};new Function('window',require('fs').readFileSync('{SITE}/essai-{langue}.js','utf8'))(w);process.stdout.write(JSON.stringify(w.RAGORIA_ESSAI))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def feuille(metier: dict, question: str, mot_page: str) -> str:
    fait = next(f for f in metier["faits"] if f["q"] == question)
    cle, page, vus = fait["src"][0]
    doc = metier["docs"][cle]
    blocs = doc["p"][str(page)]
    # La page commence au titre qui précède le passage : il se voit même sur la petite image d'un message.
    vu = next(
        i
        for i, b in enumerate(blocs)
        if (b[0] == "p" and b[1] in vus) or (b[0] == "t" and any(ligne[0] in vus for ligne in b[2]))
    )
    debut = max((i for i in range(vu + 1) if blocs[i][0] in "ht"), default=0)
    corps = ""
    for bloc in blocs[debut:]:
        if bloc[0] == "h":
            corps += f"<h4>{nombres(bloc[1])}</h4>"
        elif bloc[0] == "p":
            texte = nombres(bloc[2])
            corps += f"<p>{f'<mark>{texte}</mark>' if bloc[1] in vus else texte}</p>"
        else:
            lignes = "".join(
                f"<tr{' class=vu' if ligne[0] in vus else ''}>"
                + "".join(f"<td>{html.escape(c)}</td>" for c in ligne[1:])
                + "</tr>"
                for ligne in bloc[2]
            )
            corps += "<table><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in bloc[1]) + f"</tr>{lignes}</table>"
    return f'<div class="f"><header><span>{html.escape(doc["t"])}</span><span>{mot_page.capitalize()} {page}</span></header>{corps}</div>'


def pour(page: str, langue: str) -> str:
    """La ligne « Pour les… » de la page du métier."""
    if page == "accueil":
        return ACCROCHE[langue][0]
    source = (SITE / ("en" if langue == "en" else "") / page / "index.html").read_text(encoding="utf-8")
    return source.split('<p class="kicker">')[1].split("</p>")[0]


def photographier(ecran, fichier: Path, contenu: str) -> None:
    fichier.write_text(f"<!doctype html><meta charset=utf-8>{contenu}", encoding="utf-8")
    ecran.goto(f"file://{fichier}")
    ecran.evaluate("document.fonts.ready")
    ecran.screenshot(path=str(fichier.with_suffix(".jpg")), type="jpeg", quality=84)
    fichier.unlink()


def installer(langue: str) -> str:
    """La page « Installer » : son titre, l'avertissement de Windows et le téléphone, tels qu'elle les dessine."""
    source = (SITE / ("en" if langue == "en" else "") / "installer" / "index.html").read_text(encoding="utf-8")
    titre = source.split("<h1>")[1].split("</h1>")[0]
    vues = {
        nom: source.split(f'id="{nom}"')[1].split('<div class="in-vue" aria-hidden="true">')[1].split("</div></li>")[0]
        for nom in ("windows-3", "android-3")
    }
    fenetre = '<div class="ec ec-bleu">' + vues["windows-3"].split('<div class="ec ec-bleu">')[2].rsplit("</div>", 1)[0]
    appareils = "Windows, Android, iPhone, Mac"
    dessins = (fenetre, vues["android-3"])
    vue = "".join(f'<div class="v{i}">{d}</div>' for i, d in enumerate(dessins)).replace(
        'src="/', f'src="file://{SITE}/'
    )
    return f"""<link rel="stylesheet" href="file://{SITE}/style.css"><link rel="stylesheet" href="file://{SITE}/installer.css">
<style>{STYLE % SITE}
.titre {{ font-size: 66px; font-weight: 720; line-height: 1.06; letter-spacing: -.04em; text-wrap: balance; }}
.g {{ width: 520px; }} .ec-l i {{ animation: none; }} .ec-ici {{ animation: none; }}
.v0 {{ position: absolute; left: 600px; top: 104px; width: 372px; zoom: 1.1; }} .v1 {{ position: absolute; left: 912px; top: 196px; zoom: 1.02; }}
.v0 .ec {{ padding: 24px 24px 8px; }} .v0 .ec-bas {{ justify-content: flex-start; }} .v0 .ec > b {{ font-size: 21px; }} .v0 .ec-btn {{ font-size: 14px; padding: 7px 12px; }}</style>
<body><div class="g"><img src="file://{SITE}/wordmark-encre.svg"><p class="titre">{titre}</p><p class="b">{appareils}<br><b>ragoria.vercel.app</b></p></div>{vue}"""


def main() -> None:
    sortie = SITE / "media" / "apercu"
    sortie.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        navigateur = p.chromium.launch(executable_path=os.environ.get("CHROME"))
        ecran = navigateur.new_page(viewport={"width": 1200, "height": 630})
        for langue, pages in (("fr", FR), ("en", EN)):
            metiers = {m["id"]: m for m in essai(langue)["metiers"]}
            for page, (metier, question, reponse) in pages.items():
                _, invitation, mot = ACCROCHE[langue]
                corps = f"""<div class="g"><img src="file://{SITE}/wordmark-encre.svg"><p class="pour">{pour(page, langue)}</p>
<p class="q">{insecable(question)}</p><p class="r">{insecable(reponse)}</p><p class="b"><b>{invitation}</b> · ragoria.vercel.app</p></div>
{feuille(metiers[metier], question, mot)}
<svg class="ici" viewBox="0 0 74 40"><path d="M4 28C22 10 44 8 66 20M52 8l15 12-17 9"/></svg>"""
                fichier = sortie / f"{page}-{langue}.html"
                photographier(ecran, fichier, f"<style>{STYLE % SITE}</style><body>{corps}")
            photographier(ecran, sortie / f"installer-{langue}.html", installer(langue))
        navigateur.close()
    for langue in ("fr", "en"):
        print(langue, [f"{f.name} {f.stat().st_size // 1024} Ko" for f in sorted(sortie.glob(f"*-{langue}.jpg"))])


if __name__ == "__main__":
    main()
