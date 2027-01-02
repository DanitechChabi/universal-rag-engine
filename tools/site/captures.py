# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Captures de l'application montrées sur le site (ADR-0146) : la vraie application, sur une base neuve, avec les papiers
inventés de la page d'accueil. À refaire à chaque version, pour que le site montre ce que l'on télécharge.

Le modèle de démonstration récite la réponse déjà affichée par l'essai du site ; tout le reste est vrai : la lecture (scans
compris), la recherche, le contrôle des sources, la page du document et la phrase surlignée. Si l'extrait qui prouve la réponse
n'est pas retrouvé, rien n'est capturé.

L'application est en français : la page anglaise du site montre les mêmes images.

    uv run python tools/site/captures.py --dossier /tmp/captures
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from datetime import timedelta
from pathlib import Path

from papiers_fictifs import ROOT, fabriquer, metiers
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

LIEU, SOURCE = "Commune de Rivemar", "Papiers de la commune"
METIERS = ("archives", "mairie")
# La réponse est celle que l'essai du site donne au même fait.
QUESTION = "Quelle entreprise a obtenu le marché du dispensaire ?"
FAIT = "Qui a obtenu le marché du dispensaire ?"


def nu(t: str) -> str:
    """Sans accents, ponctuation ni casse : un scan relu n'a pas toujours la bonne apostrophe."""
    t = unicodedata.normalize("NFKD", t.replace("’", "'")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"\w+", t))


class Recitant:
    """Répond ce que l'essai du site répond déjà, avec le numéro de l'extrait qui le prouve."""

    def __init__(self, choisis: list[dict], delai: float) -> None:
        self.delai = delai
        self.faits = [(nu(f["q"]), f, m["docs"]) for m in choisis for f in m["faits"] if f.get("src")]
        self.faits += [(nu(QUESTION), f, docs) for _, f, docs in self.faits if f["q"] == FAIT]

    def health(self) -> bool:
        return True

    def chat(self, modele, messages, resultat):
        contenu = messages[-1].content
        extraits = [nu(e) for e in re.findall(r"<<<EXTRAIT\n(.*?)\nEXTRAIT>>>", contenu, flags=re.S)]
        demande = nu(contenu.rsplit("QUESTION :", 1)[-1].splitlines()[0])
        fait, docs = next(((f, d) for q, f, d in self.faits if q and q in demande), (None, None))
        if fait is None:
            raise RuntimeError(f"question absente de l'essai : {demande}")
        reponse = fait["r"]
        for rang, (cle, page, passages) in enumerate(fait["src"], start=1):
            ou = self._numero(docs[cle]["p"][str(page)], passages, extraits)
            reponse = reponse.replace(f"[{rang}]", f" [{ou}]")
        # Chaque phrase porte son renvoi, comme le demande la consigne donnée aux vrais modèles.
        if len(fait["src"]) == 1:
            reponse = re.sub(r"(?<![\]\d])\. (?=[A-ZÀ-Ý])", f" [{ou}]. ", reponse)
        resultat.tokens_in, resultat.tokens_out, resultat.finish_reason = len(contenu) // 4, len(reponse) // 4, "STOP"
        for mot in re.findall(r"\S+\s*", reponse):
            time.sleep(self.delai)
            yield mot

    @staticmethod
    def _numero(blocs: list, passages: list[str], extraits: list[str]) -> int:
        """Le numéro de l'extrait qui contient le premier passage cité."""
        textes = {b[1]: b[2] for b in blocs if b[0] == "p"}
        for b in blocs:
            if b[0] == "t":
                textes.update({ligne[0]: " ".join(map(str, ligne[1:3])) for ligne in b[2]})
        voulu = set(nu(textes[passages[0]]).split())
        notes = [len(voulu & set(e.split())) / len(voulu) for e in extraits]
        if not notes or max(notes) < 0.85:
            raise RuntimeError(f"passage introuvable dans les extraits : {textes[passages[0]]}")
        return notes.index(max(notes)) + 1


def servir(choisis: list[dict], port: int, dossier: Path, delai: float) -> dict:
    """La vraie API, sur une base neuve, avec les papiers lus. Rend les identifiants."""
    import uvicorn
    from fastapi.testclient import TestClient
    from urag_api import cli
    from urag_api.main import create_app
    from urag_api.state import AppState
    from urag_core.ai import ModelRouter, ModelSpec
    from urag_core.config import Settings
    from urag_core.embeddings import HashingEncoder
    from urag_core.security import SecretBox, TokenService
    from urag_core.storage import Database, VectorStore
    from urag_worker.main import Worker

    papiers = dossier / "papiers"
    for m in choisis:
        fabriquer(m, papiers)
    adresse = os.environ.get(
        "URAG_TEST_ADMIN_URL", "postgresql+psycopg://postgres:postgres-dev@127.0.0.1:5432/postgres"
    )
    nom = f"urag_captures_{uuid.uuid4().hex[:8]}"
    with create_engine(adresse, isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text(f'CREATE DATABASE "{nom}"'))
    base = make_url(adresse).set(database=nom).render_as_string(hide_password=False)
    cli.main(["--admin-url", base, "migrate"])
    role, secret = f"urag_run_{secrets.token_hex(6)}", secrets.token_urlsafe(18)
    mot_de_passe = secrets.token_urlsafe(14)
    cli.create_run_role(base, role, secret)
    vue = make_url(base).set(username=role, password=secret).render_as_string(hide_password=False)
    os.environ["URAG_LOCAL_FILES_ALLOWED_ROOTS"] = str(dossier)
    os.environ.setdefault("URAG_UPLOADS_DIR", str(dossier / "depots"))
    cli.bootstrap(base, LIEU, f"rivemar-{uuid.uuid4().hex[:6]}", "admin", mot_de_passe, "Awa Diallo")
    qdrant = os.environ.get("URAG_TEST_QDRANT_URL", "http://127.0.0.1:6333")
    reglages = Settings(
        database_url=vue, qdrant_url=qdrant, cookie_secure=False, tmp_dir=dossier / "tmp", boutique_url=None,
        connect_relay="", share_site="", assistance=False,
    )  # fmt: skip
    modele = ModelSpec("local-demo", "modèle de démonstration", "demo", "local", context_window=32_000)
    etat = AppState(
        reglages,
        Database(vue),
        VectorStore(qdrant, os.environ.get("URAG_TEST_QDRANT_KEY", "dev-qdrant-key")),
        TokenService(secrets.token_bytes(32), timedelta(minutes=15), timedelta(hours=12)),
        encoder_override=HashingEncoder(256),
        router_override=ModelRouter({"demo": Recitant(choisis, delai)}, [modele]),
        secrets=SecretBox(secrets.token_bytes(32)),
    )
    app = create_app(etat)
    client = TestClient(app)
    entree = client.post("/api/v1/auth/login", json={"login": "admin", "password": mot_de_passe}).json()
    h = {"Authorization": f"Bearer {entree['access_token']}"}
    alice = client.post("/api/v1/users", headers=h, json={"login": "alice", "display_name": "Alice Mensah",
                        "password": mot_de_passe, "roles": ["user"], "email": "alice@exemple.test"}).json()["id"]  # fmt: skip
    espace = client.post("/api/v1/spaces", headers=h, json={"name": SOURCE}).json()["id"]
    client.put(f"/api/v1/spaces/{espace}/grants", headers=h,
               json=[{"principal_type": "user", "principal_id": alice}]).raise_for_status()  # fmt: skip
    source = client.post("/api/v1/sources", headers=h, json={"kind": "local_files", "name": SOURCE, "space_id": espace,
                         "config": {"roots": [str(papiers)]}, "inherit_space_access": True}).json()["id"]  # fmt: skip
    client.post(f"/api/v1/sources/{source}/sync", headers=h).raise_for_status()
    Worker(etat.db, etat.ingestion).run_until_idle()
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=serveur.run, daemon=True).start()
    return {"login": "alice", "mot_de_passe": mot_de_passe, "base": nom, "serveur": serveur, "adresse": adresse}


# Chaque image du site : la capture d'où elle vient, son nom et sa taille.
IMAGES = (
    ("ordinateur-source", "app-ordinateur", (1400, 875)),
    ("ordinateur-source", "app-ordinateur-m", (760, 475)),
    ("telephone-source", "app-telephone", (640, 1247)),
)


def publier(dossier: Path) -> None:
    """Met les captures à la place des anciennes, et note de quelle version elles sont."""
    media = ROOT / "site" / "media"
    for capture, nom, taille in IMAGES:
        image = Image.open(dossier / f"{capture}.png").convert("RGB").resize(taille, Image.Resampling.LANCZOS)
        image.save(media / f"{nom}.jpg", quality=86, optimize=True, progressive=True)
        image.save(media / f"{nom}.webp", quality=84, method=6)
    nouveautes = json.loads((ROOT / "core" / "src" / "urag_core" / "nouveautes.json").read_text("utf-8"))
    version = next(iter(nouveautes)) if isinstance(nouveautes, dict) else nouveautes[0]["version"]
    (media / "captures.json").write_text(json.dumps({"version": version}) + "\n", "utf-8")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dossier", type=Path, required=True, help="où écrire les captures")
    p.add_argument("--publier", action="store_true", help="remplace aussi les images du site")
    p.add_argument("--port", type=int, default=8061)
    p.add_argument("--delai", type=float, default=0.02, help="délai entre deux mots de la réponse (s)")
    a = p.parse_args()
    a.dossier.mkdir(parents=True, exist_ok=True)
    travail = Path(tempfile.mkdtemp(prefix="ragoria-captures-"))
    choisis = [m for m in metiers("fr") if m["id"] in METIERS]
    acces = servir(choisis, a.port, travail, a.delai)
    web = ROOT / "apps" / "web"
    vite = subprocess.Popen(
        ["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(a.port + 1), "--strictPort"],
        cwd=web, env={**os.environ, "URAG_API_URL": f"http://127.0.0.1:{a.port}"}, stdout=subprocess.DEVNULL,
    )  # fmt: skip
    ordre = {"adresse": f"http://127.0.0.1:{a.port + 1}", "dossier": str(a.dossier.resolve()),
             "login": acces["login"], "mot_de_passe": acces["mot_de_passe"], "question": QUESTION}  # fmt: skip
    try:
        fait = subprocess.run(["node", "tools/site/captures.mjs"], cwd=ROOT, input=json.dumps(ordre), text=True)
    finally:
        vite.terminate()
        acces["serveur"].should_exit = True
        time.sleep(1)
        with create_engine(acces["adresse"], isolation_level="AUTOCOMMIT").connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{acces["base"]}" WITH (FORCE)'))
    if fait.returncode == 0 and a.publier:
        publier(a.dossier)
    return fait.returncode


if __name__ == "__main__":
    sys.exit(main())
