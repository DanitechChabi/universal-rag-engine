# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une journée avec l'application Windows (ADR-0033, ADR-0095), sur les ressources de l'installateur.

    python -I tools/desktop_smoke.py RESSOURCES DONNEES [--ia-locale] [--models-from DOSSIER]

Lance le lanceur comme le fait la fenêtre (secret par variable d'environnement, événements JSON sur la sortie
standard), puis vit ce que vit une personne : faire lire un dossier, chercher, ouvrir un papier depuis
l'Explorateur, retirer la clé USB, sauvegarder, subir un arrêt brutal, relancer, quitter.
``--ia-locale`` : installe aussi la vraie IA de l'ordinateur (1,2 Go) et lui pose une question.
Rien n'est simulé. Sortie 0 si tout est conforme.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

SECRET = secrets.token_urlsafe(32)
PAPERS = {
    "facture d'électricité.txt": "Facture d'électricité SBEE. Montant à payer : 12 500 FCFA, avant le 30/12/2026.",
    "contrat de location.txt": "Contrat de location. Le loyer mensuel est de 85 000 FCFA, payable le 5 de chaque mois.",
    "réunion.md": "# Réunion de quartier\n\nLa réunion aura lieu à la mairie le 14 janvier 2027 à 17 heures.",
}
results: list[bool] = []


def check(name: str, passed: bool, detail: object = "") -> bool:
    print("OK   " if passed else "ÉCHEC", name, "" if passed else f"— {detail}", flush=True)
    results.append(passed)
    return passed


class Failure(Exception):
    """Impossible de continuer."""


class App:
    """Une exécution de l'application, comme la lance la fenêtre."""

    def __init__(self, resources: Path, data: Path, extra: list[str]) -> None:
        self.data, self.events, self.ready = data, [], threading.Event()
        python = resources / "python" / ("python.exe" if os.name == "nt" else "bin/python3")
        args = [str(python), "-I", "-m", "urag_desktop", "serve", "--resources", str(resources), "--data", str(data)]
        self.proc = subprocess.Popen(  # noqa: S603
            [*args, *extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", env=dict(os.environ, URAG_DESKTOP_SECRET=SECRET, PYTHONUTF8="1"),
        )  # fmt: skip
        threading.Thread(target=self._read, daemon=True).start()
        if not self.ready.wait(1800):
            self.proc.kill()
            raise Failure("pas prêt après 30 minutes")
        last = next(e for e in self.events if e.get("event") in ("ready", "error"))
        if last["event"] != "ready":
            self.proc.kill()
            raise Failure(f"démarrage en échec : {last}")
        self.web = httpx.Client(base_url=last["url"], trust_env=False, timeout=60)
        self.token_at = float("-inf")  # l'horloge part de l'allumage : zéro serait récent

    def _read(self) -> None:
        assert self.proc.stdout is not None
        try:
            for line in self.proc.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                self.events.append(event)
                print("événement :", event, flush=True)
                if event.get("event") in ("ready", "error"):
                    self.ready.set()
        finally:  # quoi qu'il arrive, ne jamais laisser l'essai attendre
            self.events.append({"event": "error", "message": f"lanceur arrêté (code {self.proc.wait()})"})
            self.ready.set()

    def window(self, method: str, path: str, **kw) -> httpx.Response:
        """Appel de la fenêtre elle-même, avec son secret."""
        return self.web.request(method, f"/api/v1/desktop{path}", headers={"X-Urag-Desktop-Secret": SECRET}, **kw)

    def login(self) -> int:
        code = self.window("POST", "/handoff").json()["code"]
        return self.web.get("/api/v1/desktop/session", params={"code": code}).status_code

    def call(self, method: str, path: str, **kw) -> httpx.Response:
        """Appel de la page ; la session est renouvelée comme le fait l'interface."""
        if time.monotonic() - self.token_at > 300:
            token = self.web.post("/api/v1/auth/refresh").json()["access_token"]
            self.web.headers["Authorization"], self.token_at = f"Bearer {token}", time.monotonic()
        r = self.web.request(method, f"/api/v1{path}", **kw)
        if r.status_code >= 400:
            raise Failure(f"{method} {path} : {r.status_code} {r.text[:300]}")
        return r

    def wait(self, path: str, good, seconds: float):
        """Attend que la réponse convienne ; renvoie la dernière lue, conforme ou non."""
        deadline = time.monotonic() + seconds
        while not good(value := self.call("GET", path).json()) and time.monotonic() < deadline:
            time.sleep(1)
        return value

    def health(self, documents: int, seconds: float = 180) -> dict:
        return self.wait(
            "/admin/entretien",
            lambda h: h["documents"] == documents and not h["pending"] and not h["index"]["lost"],
            seconds,
        )

    def ask(self, question: str) -> dict:
        """Une vraie question à l'assistant : texte, citations et modèle, ou l'erreur."""
        out = {"text": "", "citations": [], "model": None, "error": None}
        with self.web.stream("POST", "/api/v1/chat", json={"question": question}, timeout=300) as r:
            name = ""
            for line in r.iter_lines():
                if line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
                    if name == "token":
                        out["text"] += data.get("text", "")
                    elif name == "meta":
                        out["model"] = data.get("model")
                    elif name == "error":
                        out["error"] = data
                    elif name == "citations":
                        out["citations"] = data["items"]
        return out

    def close(self) -> bool:
        assert self.proc.stdin is not None
        self.proc.stdin.close()  # comme « Quitter »
        try:
            self.proc.wait(120)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return False
        return (
            any(e.get("event") == "stopped" for e in self.events)
            and not (self.data / "pgdata" / "postmaster.pid").exists()
        )


def day(resources: Path, data: Path, extra: list[str], local_ai: bool) -> None:
    papers = data.parent / "Papiers de Zoé"
    papers.mkdir(parents=True, exist_ok=True)
    for name, content in PAPERS.items():
        (papers / name).write_text(content, encoding="utf-8")

    app = App(resources, data, extra)
    refused = app.web.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "x"})
    check("secret refusé", refused.status_code == 403, refused.status_code)
    check("session ouverte", app.login() == 303)
    me = app.web.get("/api/v1/auth/me")
    check("compte local administrateur", me.status_code == 200 and "org_admin" in me.json()["roles"], me.text[:200])
    if os.name == "nt":  # autorités de l'ordinateur (ADR-0114) : seul un vrai Windows peut le montrer
        import certifi

        def known(p: Path) -> int:
            return p.read_text(encoding="ascii", errors="ignore").count("BEGIN CERTIFICATE") if p.exists() else 0

        ours, public = known(data / "autorites.pem"), known(Path(certifi.where()))
        check("autorités de Windows reprises", ours > public, f"{ours} pour {public} publiques")
        print(f"     {ours - public} autorités de Windows ajoutées aux {public} publiques")
    page = app.web.get("/")
    check("interface servie", page.status_code == 200 and '<div id="root">' in page.text, page.status_code)
    spaces = app.call("GET", "/spaces").json()["items"]
    check("espace « Mes documents »", any(s["name"] == "Mes documents" for s in spaces), spaces)

    found = app.call("GET", "/desktop/folders").json()["items"]
    check("dossiers de l'ordinateur parcourus", isinstance(found, list))
    source = app.call("POST", "/desktop/folders", json={"paths": [str(papers)]}).json()["added"][0]
    state = app.health(documents=3)
    check("un dossier lu, accents et disque compris", state["documents"] == 3, state)
    hits = app.call("POST", "/search", json={"query": "Combien coûte le loyer chaque mois ?"}).json()
    first = json.dumps((hits.get("items") or hits.get("passages") or [None])[0], ensure_ascii=False)
    check("recherche par le sens", "85 000" in first, first[:300])

    paper = papers / "facture d'électricité.txt"
    app.window("POST", "/opened", json={"paths": [str(paper)]})
    opened = app.call("GET", "/desktop/opened").json()["files"]
    check("papier ouvert depuis l'Explorateur, reconnu", len(opened) == 1 and bool(opened[0]["document_id"]), opened)
    body = app.call("GET", f"/desktop/opened/{opened[0]['id']}").content.decode("utf-8")
    check("son contenu est transmis", "12 500 FCFA" in body, body[:100])
    check("rappel du matin", app.window("GET", "/reminder").status_code == 200)

    away = papers.with_name("Clé USB retirée")
    papers.rename(away)
    app.call("POST", f"/sources/{source}/sync")
    state = app.wait("/admin/entretien", lambda h: h["away"] and not h["pending"], 120)
    check("disque retiré : signalé, rien n'est oublié", bool(state["away"]) and state["documents"] == 3, state)
    away.rename(papers)
    app.call("POST", f"/sources/{source}/sync")
    state = app.wait("/admin/entretien", lambda h: not h["away"] and not h["pending"], 120)
    check("disque remis : la lecture reprend", not state["away"] and state["documents"] == 3, state)

    app.call("POST", "/admin/backup")
    last = app.wait("/admin/backups", lambda b: b["items"][0]["status"] not in ("requested", "running"), 120)
    check("sauvegarde faite", last["items"][0]["status"] == "succeeded", last["items"][0])

    # Un long document scanné est en train de se lire quand le courant coupe (ADR-0145).
    write_scan(papers / "registre scanné.pdf", SCAN_PAGES)
    app.call("POST", f"/sources/{source}/sync")

    def started(seen: dict) -> bool:
        return any((r["progress"] or 0) >= 0.2 for r in seen["running"])

    reading = app.wait("/indexing", started, 180)
    check("avancement visible, page après page", started(reading), reading)

    address = app.web.base_url
    app.proc.kill()  # arrêt brutal : la base et l'index restent seuls en marche
    app.proc.wait()
    app = App(resources, data, extra)
    # Le thème, le menu replié, la visite déjà vue : la fenêtre les range sous cette adresse (ADR-0141).
    check("même adresse à la réouverture", app.web.base_url == address, f"{address} puis {app.web.base_url}")
    app.login()
    state = app.health(documents=4, seconds=400)
    check("relancé après un arrêt brutal, rien de perdu", state["documents"] == 4 and not state["index"]["lost"], state)
    kept = re.search(r"(\d+) page\(s\) déjà reconnue", (data / "logs" / "backend.log").read_text("utf-8", "replace"))
    check("la lecture reprend à la page où elle s'était arrêtée", kept is not None and int(kept[1]) >= 1, kept)
    if kept:
        print(f"     {kept[1]} page(s) sur {SCAN_PAGES} n'ont pas été relues", flush=True)
    hits = app.call("POST", "/search", json={"query": "clôture du registre à Tanguiéta"}).json()["items"]
    check("la dernière page scannée répond", any(f"{SCAN_PAGES}" in (h["pages"] or "") for h in hits), hits[:2])

    added = time.monotonic()
    write_pdf(papers / "convocation.pdf", "Convocation à la mairie le 8 février 2027 à 9 heures, guichet 4.")
    if local_ai:
        offline(app)
    state = app.health(documents=5, seconds=max(60, 420 - (time.monotonic() - added)))
    check(f"nouveau papier lu tout seul ({time.monotonic() - added:.0f} s au plus)", state["documents"] == 5, state)
    shown_page(app)
    computer(app)
    check("arrêt propre (base arrêtée)", app.close())


def computer(app: App) -> None:
    """Ce que l'assistance saurait de cet ordinateur (ADR-0136) et la recherche d'une nouvelle version (ADR-0141) : des
    questions que Ragoria pose à Windows, et que seul Windows peut vérifier."""
    sheet = app.call("GET", "/admin/assistance").json()["apercu"]
    post, works = sheet["poste"], {p["piece"]: p["etat"] for p in sheet["pieces"]}
    numbers = [post[k] for k in ("coeurs", "memoire_go", "memoire_libre_go", "disque_libre_go")]
    known = post["forme"] == "windows" and post["systeme"].startswith("Windows ") and all(numbers)
    check("ordinateur reconnu", known if os.name == "nt" else all(numbers), post)
    check("rien en panne vu de l'assistance", "panne" not in works.values() and sheet["documents"]["lus"] == 5, sheet)
    ask = [app.proc.args[0], "-I", "-c", "from urag_desktop.courant import lire; print(*lire())"]
    power = subprocess.run(ask, capture_output=True, text=True, timeout=60)  # noqa: S603
    check("alimentation lue", power.stdout.split()[:1] in (["True"], ["False"]), power.stdout + power.stderr[-300:])
    found = app.call("GET", "/mises-a-jour").json()
    check("une version plus récente serait annoncée", found["suivie"] and bool(found["verifie"]), found)


def write_pdf(path: Path, sentence: str) -> None:
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path))
    c.setFont("Helvetica", 12)
    c.drawString(60, 700, sentence)
    c.save()


PLACES = ("Adjarra", "Ouidah", "Savè", "Kandi", "Natitingou", "Parakou", "Bohicon", "Sègbana")
SCAN_PAGES = 16  # de quoi couper le courant au milieu, même sur un ordinateur rapide


def write_scan(path: Path, pages: int) -> None:
    """Un registre numérisé : des images de pages bien remplies, sans aucun texte. Chaque page parle d'un autre lieu."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("arial.ttf" if os.name == "nt" else "LiberationSans-Regular.ttf", 25)
    sheets = []
    for n in range(pages):
        sheet = Image.new("L", (1240, 1754), 246)
        draw = ImageDraw.Draw(sheet)
        place = PLACES[n % len(PLACES)]
        lines = [f"Registre foncier, feuillet {n + 1}. Les parcelles de {place} sont bornées au nord par la route."]
        for row in range(30):
            paid = f"{(n + 2) * (row + 3)} 500 francs"
            lines.append(
                f"Ligne {row + 1} : le propriétaire de {place} a payé {paid} au receveur, le {row + 1} mars 1998."
            )
        if n == pages - 1:
            lines.append("Clôture du registre à Tanguiéta, le 30 décembre 1998.")
        for row, line in enumerate(lines):
            draw.text((90, 90 + row * 49), line, fill=30, font=font)
        sheets.append(sheet.rotate(0.3 if n % 2 else -0.2, fillcolor=246, resample=Image.Resampling.BICUBIC))
    sheets[0].save(path, save_all=True, append_images=sheets[1:], resolution=150, quality=85)


def shown_page(app: App) -> None:
    """La vraie page, dessinée par un programme à part (ADR-0133) : l'interpréteur livré doit savoir le lancer."""
    paper = next(d for d in app.call("GET", "/documents").json()["items"] if d["title"] == "convocation")
    start = time.monotonic()
    page = app.call("GET", f"/documents/{paper['id']}/pages/1").json()
    said = " ".join(w[0] for w in page.get("words", []))
    drawn = page.get("image", "").startswith("data:image/webp;base64,")
    check("page montrée, avec la place de ses mots", drawn and "8 février 2027" in said, str(page)[:300])
    print(f"     dessinée en {time.monotonic() - start:.1f} s, {len(page.get('image', '')) // 1024} Ko", flush=True)


def offline(app: App) -> None:
    """La vraie IA de l'ordinateur : téléchargée, vérifiée, essayée, puis choisie."""
    start = time.monotonic()
    status = app.call("GET", "/admin/ai/local").json()
    if not check("moteur de l'IA livré", status["available"], status):
        return
    print(f"mémoire {status['memory'] / 1024**3:.1f} Go, modèle conseillé : {status['recommended']}", flush=True)
    app.call("POST", "/admin/ai/local", json={"model": "legere"})
    status = app.wait("/admin/ai/local", lambda s: s["state"] in ("ready", "error"), 1500)
    if not check("IA de l'ordinateur prête", status["state"] == "ready", status.get("message")):
        return
    if status["careful"]:  # réussite, mais à savoir : le moteur habituel s'est arrêté sur cette machine
        print("::warning::IA hors ligne en mode prudent : le moteur s'arrête sur cette machine", flush=True)
    print(f"installée en {time.monotonic() - start:.0f} s, {status['speed']:.1f} mots par seconde", flush=True)
    app.call("PUT", "/admin/ai/choice", json={"choice": "computer"})
    for question, expected in (("Quel est le montant de la facture d'électricité ?", "12 500"),
                               ("Quand a lieu la réunion de quartier ?", "14 janvier")):  # fmt: skip
        start = time.monotonic()
        answer = app.ask(question)
        text = answer["text"].replace("\u202f", " ").replace("\xa0", " ")
        print(f"« {question} » → {text!r} ({time.monotonic() - start:.1f} s, {answer['model']})", flush=True)
        check(f"réponse sans Internet : {expected}", expected in text or expected.replace(" ", "") in text, answer)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows : jamais d'erreur d'encodage à l'affichage
        stream.reconfigure(encoding="utf-8", errors="replace")
    extra = sys.argv[3:]
    local_ai = "--ia-locale" in extra
    if local_ai:
        extra.remove("--ia-locale")
    try:
        day(Path(sys.argv[1]), Path(sys.argv[2]), extra, local_ai)
    except (Failure, httpx.HTTPError) as e:
        check("essai mené jusqu'au bout", False, e)
    print(f"{sum(results)} vérifications réussies sur {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
