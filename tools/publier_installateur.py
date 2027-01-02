# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Publie l'installateur Windows dans le dépôt public de téléchargement (ADR-0102), après tous les essais.

L'installateur part en morceaux, par un envoi Git ordinaire ; le dépôt public le rassemble, vérifie son empreinte
et crée la version (tools/depot-telechargements/.github/workflows/publier.yml). Une version déjà publiée est
laissée telle quelle : publier, c'est monter le numéro.

    python tools/publier_installateur.py chemin/vers/Ragoria_0.3.1_x64-setup.exe

Droit d'écrire : JETON_TELECHARGEMENTS (jeton GitHub limité à ce seul dépôt, « Contents : Read and write »), sinon les
réglages Git de l'ordinateur.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

DEPOT = os.environ.get("RAGORIA_DEPOT_TELECHARGEMENTS", "DanitechChabi/ragoria-telechargements")
PAGE = f"https://github.com/{DEPOT}"
ORIGINE = os.environ.get("RAGORIA_DEPOT_GIT", f"{PAGE}.git")
MORCEAU = 45_000_000  # GitHub prévient au-delà de 50 Mo par fichier et refuse au-delà de 100
ATTENTE = 600
NOUVEAUTES = Path(__file__).resolve().parents[1] / "core" / "src" / "urag_core" / "nouveautes.json"
# Dépôt public : adresse masquée fournie par GitHub, jamais une adresse personnelle.
AUTEUR = "170830430+DanitechChabi@users.noreply.github.com"


def lire(url: str, **entetes: str) -> bytes:
    demande = urllib.request.Request(url, headers={k.replace("_", "-"): v for k, v in entetes.items()})  # noqa: S310
    with urllib.request.urlopen(demande, timeout=300) as r:  # noqa: S310 - adresses fixes en https
        return r.read()


def en_ligne() -> dict:
    """Version proposée aujourd'hui ; {} si aucune. Une panne de GitHub arrête tout : on ne publie pas à l'aveugle."""
    try:
        return json.loads(lire(f"{PAGE}/releases/latest/download/version.json", cache_control="no-cache"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise


def nombres(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def git(dossier: Path, *commande: str) -> None:
    """Le jeton passe par l'environnement : ni dans la commande, ni dans le journal, ni dans le dossier."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if jeton := env.pop("JETON_TELECHARGEMENTS", ""):
        code = base64.b64encode(f"x-access-token:{jeton}".encode()).decode()
        env |= {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": f"http.{PAGE}.extraheader",
            "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {code}",
        }
    qui = ("-c", "user.name=Archivexa", "-c", f"user.email={AUTEUR}", "-c", "gc.auto=0")
    subprocess.run(["git", *qui, *commande], cwd=dossier, env=env, check=True)  # noqa: S603, S607


def nouveautes(version: str) -> list[str]:
    """Ce que cette version apporte : montré dans les Ragoria déjà installés, avant de télécharger (ADR-0141)."""
    dit = json.loads(NOUVEAUTES.read_text("utf-8")).get(version)
    if not dit:
        raise SystemExit(f"Rien n'est dit de la version {version} dans {NOUVEAUTES.name}.")
    return [*dit.get("tous", []), *dit.get("administrateur", [])]


def notes(fiche: dict) -> str:
    apporte = "".join(f"- {x}\n" for x in fiche.get("nouveautes", []))
    return (
        f"Installateur de Ragoria {fiche['version']} pour Windows 10 et 11, 64 bits "
        f"({fiche['taille'] / 1e6:.0f} Mo).\n\n"
        f"Ce qui change :\n\n{apporte}\n"
        f"Empreinte SHA-256 :\n\n```\n{fiche['sha256']}\n```\n"
    )


def deposer(fichier: Path, fiche: dict, travail: Path) -> None:
    """Un envoi par morceau : une coupure ne fait perdre que celui en cours. « version.json » part en dernier."""
    branche = f"publication/v{fiche['version']}"
    git(travail, "clone", "-q", "--depth", "1", ORIGINE, "depot")
    depot = travail / "depot"
    git(depot, "checkout", "-q", "-B", branche)
    dossier = depot / "publication"
    dossier.mkdir()
    total = -(-fiche["taille"] // MORCEAU)

    def envoyer(quoi: str, force: bool = False) -> None:
        git(depot, "add", "publication")
        git(depot, "commit", "-q", "-m", f"Ragoria {fiche['version']} : {quoi}")
        for essai in range(1, 5):
            try:
                git(depot, "push", "-q", *(["--force"] if force else []), "origin", branche)
                break
            except subprocess.CalledProcessError:
                if essai == 4:
                    raise
                time.sleep(3 * essai)
        print(f"  {quoi}", flush=True)

    with fichier.open("rb") as f:
        for n in range(1, total + 1):
            (dossier / f"partie-{n:03d}").write_bytes(f.read(MORCEAU))
            # Le premier remplace ce qu'un envoi interrompu aurait laissé sur cette branche.
            envoyer(f"morceau {n} sur {total}", force=n == 1)
    (dossier / "notes.md").write_text(notes(fiche), encoding="utf-8")
    (dossier / "version.json").write_text(json.dumps(fiche, indent=1) + "\n", encoding="utf-8")
    envoyer("version")


def verifier(fiche: dict) -> None:
    """Attend la version, puis télécharge l'installateur comme un visiteur : c'est bien ce fichier-ci."""
    limite = time.monotonic() + ATTENTE
    while (vue := en_ligne()).get("version") != fiche["version"]:
        if time.monotonic() > limite:
            raise SystemExit(f"Version toujours absente après {ATTENTE // 60} minutes : voir {PAGE}/actions")
        time.sleep(10)
    lien = f"{PAGE}/releases/download/v{fiche['version']}/Ragoria_{fiche['version']}_x64-setup.exe"
    recu = hashlib.sha256(lire(lien)).hexdigest()
    if vue != fiche or recu != fiche["sha256"]:
        raise SystemExit("Le fichier en ligne n'est pas celui qui a été fabriqué.")
    print(f"Ragoria {fiche['version']} est en ligne et vérifié : {lien}")


def main() -> None:
    fichier = Path(sys.argv[1])
    trouve = re.fullmatch(r"Ragoria_(\d+\.\d+\.\d+)_x64-setup\.exe", fichier.name)
    if not trouve:
        raise SystemExit(f"Nom inattendu : {fichier.name}")
    version = trouve[1]
    if os.environ.get("GITHUB_ACTIONS") and not os.environ.get("JETON_TELECHARGEMENTS"):
        print("::notice::Installateur prêt, non publié : secret JETON_TELECHARGEMENTS absent (docs/DESKTOP.md).")
        return
    actuelle = en_ligne().get("version", "0.0.0")
    if nombres(version) <= nombres(actuelle):
        print(f"Version {version} : déjà publiée ({actuelle} en ligne). Rien à faire.")
        return
    with fichier.open("rb") as f:
        if f.read(2) != b"MZ":
            raise SystemExit("Ce fichier n'est pas un exécutable Windows.")
        f.seek(0)
        sha256 = hashlib.file_digest(f, "sha256").hexdigest()
    fiche = {
        "version": version,
        "taille": fichier.stat().st_size,
        "sha256": sha256,
        "date": datetime.now(UTC).strftime("%Y-%m-%d"),
        "nouveautes": nouveautes(version),
    }
    print(f"Publication de Ragoria {version} ({fiche['taille'] / 1e6:.0f} Mo, sha256 {sha256})", flush=True)
    with tempfile.TemporaryDirectory() as travail:
        deposer(fichier, fiche, Path(travail))
    verifier(fiche)


if __name__ == "__main__":
    main()
