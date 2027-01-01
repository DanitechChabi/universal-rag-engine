# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Fabrique le paquet MSIX du Microsoft Store (ADR-0118), sous Windows, après ``pnpm tauri build``.

Le paquet envoyé au Store n'est pas signé : Microsoft le signe après sa validation. L'identité vient de Partner Center
(« Identité du produit ») ; elle est publique et vit dans ``apps/desktop/msix/identite.json``.

    python tools/fabriquer_msix.py --exe <ragoria.exe> --ressources <backend> --sortie <dossier>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

RACINE = Path(__file__).resolve().parents[1]
MODELE = RACINE / "apps/desktop/msix"
CONF = RACINE / "apps/desktop/src-tauri/tauri.conf.json"

# « default-docx-template » : modèle Word décompressé, que python-docx n'ouvre jamais (il lit default.docx). Il contient
# « [Content_Types].xml », nom réservé dans un paquet : MakeAppx s'arrête sur lui.
ECARTES = ("__pycache__", ".gitkeep", "default-docx-template")


def version_store(version: str) -> str:
    """0.4.0 devient 1.4.0.0 : le Store refuse un premier nombre nul et se réserve le quatrième.

    Le décalage vaut pour toutes les versions, sinon 1.0.0 passerait pour plus ancienne que 0.4.0.
    """
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"version inattendue : {version!r}")
    majeur, mineur, correctif = map(int, version.split("."))
    if max(majeur + 1, mineur, correctif) > 65535:
        raise ValueError(f"version trop grande pour un paquet : {version}")
    return f"{majeur + 1}.{mineur}.{correctif}.0"


def identite() -> dict[str, str]:
    """Identité donnée par Partner Center : le Store refuse tout paquet qui s'en écarte d'une lettre."""
    return json.loads((MODELE / "identite.json").read_text(encoding="utf-8"))


def manifeste(valeurs: dict[str, str]) -> str:
    texte = (MODELE / "AppxManifest.xml").read_text(encoding="utf-8")
    for cle, valeur in valeurs.items():
        texte = texte.replace(f"@{cle}@", escape(valeur, {'"': "&quot;"}))
    if reste := re.findall(r"@[A-Z_]+@", texte):
        raise ValueError(f"valeurs non remplies : {reste}")
    return texte


def assembler(exe: Path, ressources: Path, dossier: Path, valeurs: dict[str, str]) -> None:
    shutil.rmtree(dossier, ignore_errors=True)
    dossier.mkdir(parents=True)
    shutil.copy2(exe, dossier / "ragoria.exe")
    shutil.copytree(ressources, dossier / "backend", ignore=shutil.ignore_patterns(*ECARTES))
    shutil.copytree(MODELE / "images", dossier / "images")
    (dossier / "AppxManifest.xml").write_text(manifeste(valeurs), encoding="utf-8")


def precompiler(dossier: Path) -> None:
    """Le dossier d'installation est en lecture seule : sans cela, Python recompilerait tout à chaque ouverture."""
    python = dossier / "backend/python/python.exe"
    subprocess.run(  # noqa: S603 - Python du paquet, arguments fixes ; un fichier d'exemple illisible n'arrête rien
        [str(python), "-I", "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash",
         str(python.parent / "Lib")],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip


def base_vide(dossier: Path) -> None:
    """initdb ne peut pas tourner dans un paquet installé : sa base vide est faite ici, et livrée."""
    code = "import sys; from pathlib import Path; from urag_desktop.services import EMPTY_BASE, make_empty_base; "
    code += "b = Path(sys.argv[1]); print(make_empty_base(b, b.parent / EMPTY_BASE))"
    commande = [
        str(dossier / "backend/python/python.exe"),
        "-I",
        "-c",
        code,
        str((dossier / "backend/pgsql/bin").resolve()),
    ]
    subprocess.run(commande, check=True)  # noqa: S603 - Python du paquet, arguments fixes


def relais(dossier: Path) -> None:
    cible = dossier / "backend/pgsql/bin/relais.exe"
    commande = ["rustc", "--edition", "2021", "-O", "-C", "target-feature=+crt-static", "-o", str(cible)]
    subprocess.run([*commande, str(MODELE / "relais.rs")], check=True)  # noqa: S603 - compilateur de la construction


def makeappx() -> Path:
    base = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Windows Kits/10/bin"
    trouves = sorted(base.glob("10.*/x64/makeappx.exe"), key=lambda p: [int(n) for n in p.parts[-3].split(".")])
    if not trouves:
        raise FileNotFoundError(f"makeappx.exe introuvable dans {base} (SDK Windows)")
    return trouves[-1]


def main() -> int:
    p = argparse.ArgumentParser(description="Paquet MSIX du Microsoft Store")
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--ressources", type=Path, required=True)
    p.add_argument("--sortie", type=Path, required=True)
    a = p.parse_args()
    valeurs = identite()
    version = json.loads(CONF.read_text(encoding="utf-8"))["version"]
    valeurs["VERSION"] = version_store(version)
    assemble = a.sortie / "contenu"
    assembler(a.exe, a.ressources, assemble, valeurs)
    precompiler(assemble)
    base_vide(assemble)
    relais(assemble)
    paquet = a.sortie / f"Ragoria_{valeurs['VERSION']}_x64.msix"
    commande = [str(makeappx()), "pack", "/o", "/d", str(assemble), "/p", str(paquet)]
    fait = subprocess.run(commande, capture_output=True, text=True, errors="replace")  # noqa: S603 - SDK Windows
    if fait.returncode:
        print((fait.stdout + fait.stderr)[-3000:], file=sys.stderr)
        return 1
    shutil.rmtree(assemble)
    print(f"{paquet} ({paquet.stat().st_size / 1e6:.0f} Mo), Ragoria {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
