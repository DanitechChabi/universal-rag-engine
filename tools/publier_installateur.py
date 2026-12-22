# ruff: noqa: S310 - adresses fixes en https (site, stockage, GitHub)
"""Publie l'installateur Windows sur le site (ADR-0098). Lancé par GitHub après tous les essais.

GitHub signe un jeton d'identité (OIDC) ; le site le vérifie et prête une place limitée à ce seul fichier.
Aucun secret à créer. Une version déjà publiée est laissée telle quelle : publier, c'est monter le numéro.

    python tools/publier_installateur.py chemin/vers/Ragoria_0.2.0_x64-setup.exe
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SITE = os.environ.get("RAGORIA_SITE", "https://ragoria.vercel.app")
STOCKAGE = os.environ.get("RAGORIA_STOCKAGE", "https://vercel.com/api/blob")
PART = 16 * 1024 * 1024


def requete(url: str, methode: str = "GET", corps: bytes | None = None, essais: int = 4, **entetes: str) -> bytes:
    """Requête HTTP ; les pannes passagères (réseau, 5xx, 429) sont réessayées."""
    for essai in range(1, essais + 1):
        demande = urllib.request.Request(url, data=corps, method=methode)
        for nom, valeur in entetes.items():
            demande.add_header(nom.replace("_", "-"), valeur)
        try:
            with urllib.request.urlopen(demande, timeout=300) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if essai == essais or (e.code < 500 and e.code != 429):
                raise SystemExit(f"{methode} {url.split('?')[0]} : {e.code} {detail}") from None
        except OSError as e:
            if essai == essais:
                raise SystemExit(f"{methode} {url.split('?')[0]} : {e}") from None
        time.sleep(3 * essai)
    raise AssertionError


def identite() -> str:
    """Jeton d'identité signé par GitHub pour cette fabrication (quelques minutes)."""
    url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.parse.quote("https://ragoria.vercel.app")
    r = requete(url, authorization=f"Bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}")
    return json.loads(r)["value"]


def site(etape: str, **corps: object) -> dict:
    r = requete(
        f"{SITE}/api/telechargement",
        "PUT",
        json.dumps({"etape": etape, **corps}).encode(),
        authorization=f"Bearer {identite()}",
        content_type="application/json",
    )
    return json.loads(r)


def envoyer(fichier: Path, chemin: str, jeton: str) -> None:
    """Envoi en plusieurs parties (protocole du kit officiel @vercel/blob)."""
    url = f"{STOCKAGE}/mpu?{urllib.parse.urlencode({'pathname': chemin})}"
    communs = {
        "authorization": f"Bearer {jeton}",
        "x_api_version": "13",
        "x_vercel_blob_access": "private",
        "x_content_type": "application/vnd.microsoft.portable-executable",
        "x_add_random_suffix": "0",
        "x_allow_overwrite": "1",
        "x_cache_control_max_age": "2592000",
    }
    ouvert = json.loads(requete(url, "POST", b"", **communs, x_mpu_action="create"))
    suite = {**communs, "x_mpu_key": urllib.parse.quote(ouvert["key"], safe=""), "x_mpu_upload_id": ouvert["uploadId"]}
    nombre = -(-fichier.stat().st_size // PART)

    def partie(n: int) -> dict:
        with fichier.open("rb") as f:
            f.seek((n - 1) * PART)
            donnees = f.read(PART)
        r = json.loads(requete(url, "POST", donnees, **suite, x_mpu_action="upload", x_mpu_part_number=str(n)))
        print(f"  partie {n}/{nombre}", flush=True)
        return {"etag": r["etag"], "partNumber": n}

    with ThreadPoolExecutor(3) as groupe:
        parties = list(groupe.map(partie, range(1, nombre + 1)))
    fin = json.dumps(parties).encode()
    requete(url, "POST", fin, **suite, x_mpu_action="complete", content_type="application/json")


def verifier(lien: str, taille: int) -> None:
    """Le lien remis aux visiteurs donne bien un exécutable Windows, et la reprise de téléchargement marche."""
    demande = urllib.request.Request(lien, headers={"Range": "bytes=0-1"})
    with urllib.request.urlopen(demande, timeout=60) as r:
        debut, total = r.read(2), r.headers.get("content-range", "") or r.headers.get("content-length", "")
        print(f"Lien : {r.status}, {total}, {r.headers.get('content-disposition', 'sans nom imposé')}")
    if debut != b"MZ":
        raise SystemExit("Le lien ne donne pas un exécutable Windows.")
    if "/" in total and int(total.rsplit("/", 1)[1]) != taille:
        raise SystemExit(f"Taille en ligne inattendue : {total}")


def main() -> None:
    fichier = Path(sys.argv[1])
    trouve = re.fullmatch(r"Ragoria_(\d+\.\d+\.\d+)_x64-setup\.exe", fichier.name)
    if not trouve:
        raise SystemExit(f"Nom inattendu : {fichier.name}")
    version, taille = trouve[1], fichier.stat().st_size
    etat = json.loads(requete(f"{SITE}/api/telechargement"))
    if etat.get("ferme"):
        raise SystemExit("L'espace de stockage du site ne répond pas : version en ligne inconnue, rien n'est publié.")
    ligne = etat.get("windows") or {}
    nombres = [tuple(map(int, v.split("."))) for v in (version, ligne.get("version", "0.0.0"))]
    if nombres[0] <= nombres[1]:
        print(f"Version {version} : déjà publiée ({ligne['version']} en ligne). Rien à faire.")
        return
    with fichier.open("rb") as f:
        sha256 = hashlib.file_digest(f, "sha256").hexdigest()
    print(f"Publication de Ragoria {version} ({taille / 1e6:.0f} Mo, sha256 {sha256})")
    place = site("ouvrir", version=version, taille=taille)
    envoyer(fichier, place["chemin"], place["jeton"])
    verifier(site("annoncer", version=version, taille=taille, sha256=sha256)["lien"], taille)
    print(f"Ragoria {version} est en ligne.")


if __name__ == "__main__":
    main()
