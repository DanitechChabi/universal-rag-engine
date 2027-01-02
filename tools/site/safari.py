# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le site dans WebKit, le moteur de Safari : chaque page à trois largeurs, puis un document à soi.

    apt-get install webkit2gtk-driver xvfb && pip install selenium       # Ubuntu ou Debian
    xvfb-run -a python tools/site/safari.py                              # dit ce qui ne va pas, et sort en erreur
    xvfb-run -a python tools/site/safari.py / /en/installer/             # ces pages seulement

Sert le site lui-même, avec la politique de sécurité de vercel.json. Une page de téléphone est vue dans un cadre de
390 pixels : la fenêtre de ce moteur ne descend pas au-dessous de 447.
"""

import json
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.webkitgtk.options import Options
from selenium.webdriver.webkitgtk.service import Service

SITE = Path(__file__).resolve().parents[2] / "site"
ENTETES = {h["key"]: h["value"] for h in json.loads((SITE / "vercel.json").read_text("utf8"))["headers"][0]["headers"]}
CADRE = b"""<!doctype html><meta charset=utf-8><style>body{margin:0}iframe{border:0}</style><body><script>
const f=document.createElement('iframe');f.id='f';f.width=390;f.height=844;f.src=location.hash.slice(1);document.body.append(f)
</script>"""
NOTE = (
    "Note de service\n\nLa réunion du comité aura lieu le mardi 12 mai 2026 à 10 heures, salle B.\n\n"
    "Chaque service remet son bordereau avant le 30 avril 2026. La location de la salle coûte 45 000 FCFA.\n"
)
MESURE = """
const c = document.getElementById('f'), doc = c ? c.contentDocument : document, w = c ? c.contentWindow : window;
const menu = [...doc.querySelectorAll('.nav-links > *')].map((e) => e.getBoundingClientRect().height);
return { large: w.innerWidth, contenu: doc.documentElement.scrollWidth, titre: !!doc.querySelector('h1'), menu: Math.max(0, ...menu),
         mal: [...doc.querySelectorAll('a.btn, button')].filter((e) => e.scrollWidth > e.clientWidth + 2 && e.clientWidth)
              .map((e) => e.textContent.trim().slice(0, 40)) };
"""
# Y a-t-il de l'encre sur la page dessinée ? Sous le surligneur, quand il y en a un.
ENCRE = """
const toile = document.querySelector('.vo-papier canvas'), trait = arguments[0] && document.querySelector(arguments[0]);
if (!toile || (arguments[0] && !trait)) return false;
const t = toile.getBoundingClientRect(), z = (trait || toile).getBoundingClientRect(), e = toile.width / t.width;
const p = toile.getContext('2d').getImageData((z.left - t.left) * e, (z.top - t.top) * e, Math.max(1, z.width * e), Math.max(1, z.height * e)).data;
for (let i = 0; i < p.length; i += 4) if (p[i] < 140) return true;
return false;
"""


class Serveur(SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/__cadre"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(CADRE)))
            super().end_headers()
            self.wfile.write(CADRE)
        else:
            super().do_GET()

    def end_headers(self):
        for nom, valeur in ENTETES.items():
            if not (self.server.cadre and nom in ("Content-Security-Policy", "X-Frame-Options")):
                self.send_header(nom, valeur)
        super().end_headers()

    def log_message(self, *_):
        pass


def servir(cadre: bool) -> str:
    serveur = ThreadingHTTPServer(("127.0.0.1", 0), partial(Serveur, directory=str(SITE)))
    serveur.cadre = cadre
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{serveur.server_port}"


def main() -> int:
    options = Options()
    options.binary_location = "/usr/lib/x86_64-linux-gnu/webkit2gtk-4.1/MiniBrowser"
    options.add_argument("--automation")
    safari = webdriver.WebKitGTK(options=options, service=Service("/usr/bin/WebKitWebDriver"))
    pages = sorted("/" + str(p.parent.relative_to(SITE)).strip(".") for p in SITE.rglob("index.html"))
    pages = sys.argv[1:] or [p if p.endswith("/") else p + "/" for p in pages]
    plein, telephone = servir(False), servir(True)
    defauts: list[str] = []
    dossier = tempfile.TemporaryDirectory()
    try:
        for largeur in (1280, 1100, 390):
            safari.set_window_size(max(largeur, 700), 900)
            for page in pages:
                safari.get(f"{telephone}/__cadre#{page}" if largeur == 390 else plein + page)
                time.sleep(0.6)
                vu = safari.execute_script(MESURE)
                ou = f"{page} à {vu['large']} px"
                if vu["contenu"] > vu["large"]:
                    defauts.append(f"{ou} : la page déborde ({vu['contenu']} px)")
                if not vu["titre"]:
                    defauts.append(f"{ou} : pas de titre")
                if vu["menu"] > 45:
                    defauts.append(f"{ou} : le menu passe sur deux lignes")
                defauts += [f"{ou} : bouton coupé, « {b} »" for b in vu["mal"]]
        # Un document à soi : lu ici, interrogé, ouvert à la bonne ligne. Puis un PDF : sa vraie page, l'encre sous le surligneur.
        note = Path(dossier.name) / "note-de-service.txt"
        note.write_text(NOTE, "utf8")
        safari.set_window_size(1280, 900)
        safari.get(plein + "/")
        time.sleep(3)
        safari.find_element(By.ID, "votre-fichier").send_keys(str(note))
        time.sleep(3)
        champ = safari.find_element(By.ID, "votre-q")
        safari.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", champ)
        champ.click()
        champ.send_keys("Combien coûte la salle ?" + Keys.ENTER)
        time.sleep(1.5)
        lu = safari.find_element(By.CSS_SELECTOR, ".vo-carte").text.replace("\u202f", " ").replace("\u00a0", " ")
        if "coûte 45 000 FCFA" not in lu:
            defauts.append("le document choisi n'a pas répondu à la question")
        safari.find_element(By.ID, "votre-fichier").send_keys(str(SITE / "media/fiches/ragoria-archivistes-fr.pdf"))
        time.sleep(5)
        if not safari.execute_script(ENCRE, None):
            defauts.append("le PDF choisi ne montre pas sa première page")
        champ = safari.find_element(By.ID, "votre-q")
        safari.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", champ)
        champ.click()
        champ.send_keys("Qui décide de l’élimination ?" + Keys.ENTER)
        time.sleep(3)
        if not safari.execute_script(ENCRE, ".vo-papier i"):
            defauts.append("la vraie page du PDF n'est pas dessinée, ou sa phrase n'est pas surlignée")
        # L'assistant : sa carte à l'arrivée, qui se range dès qu'on lit ; une question et la phrase de la page ; l'équipe.
        safari.get(plein + "/securite/")
        safari.execute_script("sessionStorage.clear()")
        safari.refresh()
        time.sleep(3)
        if not safari.execute_script(
            "const r = document.querySelector('.as.bref[open]')?.getBoundingClientRect();"
            "return !!r && r.height > 150 && r.height < innerHeight * .55 && r.bottom <= innerHeight"
        ):
            defauts.append("la carte de l'assistant ne se montre pas à l'arrivée")
        if not safari.execute_script(
            "const v = document.querySelector('.as.bref .as-portrait svg'), r = v && v.getBoundingClientRect();"
            "return !!r && r.width > 90 && r.top < document.querySelector('.as').getBoundingClientRect().top"
        ):
            defauts.append("Dossi n'est pas dessinée dans la carte")
        safari.execute_script("scrollTo({top: 500, behavior: 'instant'})")
        time.sleep(1)
        if safari.execute_script("return !!document.querySelector('.as[open]')"):
            defauts.append("la carte de l'assistant reste devant la page qu'on lit")
        safari.find_element(By.ID, "aide").click()
        time.sleep(1)
        safari.find_element(By.CSS_SELECTOR, ".as-idees button:nth-child(2)").click()
        time.sleep(3)
        if not safari.execute_script(
            "const m = document.querySelector('.as[open] .as-page mark'), b = document.querySelector('.as-px b');"
            "return !!m && m.textContent.length > 8 && !!b"
        ):
            defauts.append("l'assistant n'ouvre pas la page qui prouve sa réponse")
        # Un prix : Dossi le calcule et tend sa feuille.
        safari.execute_script("RagoriaAssistant.ouvrir({question: 'Nous sommes 12, combien pour un an ?'})")
        time.sleep(2)
        if "144 000 FCFA" not in safari.execute_script(
            "return (document.querySelector('.co-feuille')?.textContent || '').replace(/\\s/g, ' ')"
        ):
            defauts.append("Dossi ne donne pas le prix pour douze personnes")
        safari.find_element(By.ID, "as-o1").click()
        time.sleep(0.5)
        if not safari.execute_script(
            "const b = document.querySelector('.as-form .btn'); return !!b && b.getBoundingClientRect().height > 40"
        ):
            defauts.append("l'assistant n'ouvre pas le formulaire pour écrire à l'équipe")
        print(f"{len(pages)} pages vues à 3 largeurs dans WebKit {safari.capabilities.get('browserVersion')}")
    finally:
        safari.quit()
        dossier.cleanup()
    print("\n".join(defauts) or "Rien à signaler.")
    return 1 if defauts else 0


if __name__ == "__main__":
    sys.exit(main())
