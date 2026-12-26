# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lexique du masquage des données personnelles (ADR-0117) : prénoms, mots courants, lieux et sigles.

    .venv/bin/python tools/construire_lexique_masquage.py <nat2022_csv.zip> <en français> <en anglais>

- prénoms : Insee, « Fichier des prénoms » (naissances 1900-2022, licence ouverte 2.0), ceux donnés au moins cent
  fois, et un complément de prénoms d'Afrique de l'Ouest trop rares en France pour y figurer ;
- mots courants : mots écrits en minuscules dans la bibliothèque publique livrée (ADR-0106) et, pour l'anglais, dans
  des publications de l'administration américaine, du domaine public (IRS : p15a, p17, p334 ; NIST : SP 800-53r5,
  CSWP 29). Un mot courant n'est pas un nom de famille, sauf après « M. », « Mme »… ;
- compléments, lieux, sigles et titres : `lexique_masquage.txt`, écrit à la main.
"""

from __future__ import annotations

import collections
import csv
import io
import re
import sys
import zipfile
from pathlib import Path

from urag_core.ai.masking import LEXICON, fold
from urag_core.extraction import extract

HAND = Path(__file__).with_name("lexique_masquage.txt")
WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿŒœ]+(?:-[A-Za-zÀ-ÿ]+)*")


def hand_written() -> dict[str, set[str]]:
    lists: dict[str, set[str]] = {}
    name = ""
    for line in HAND.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            name = line.strip("[]")
        elif line and not line.startswith("#"):
            lists.setdefault(name, set()).update(line.split())
    return lists


def main() -> int:
    archive, folders = zipfile.ZipFile(sys.argv[1]), [Path(p) for p in sys.argv[2:4]]
    births: collections.Counter[str] = collections.Counter()
    with archive.open(archive.namelist()[0]) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, "utf-8"), delimiter=";"):
            if r["preusuel"] != "_PRENOMS_RARES":
                births[fold(r["preusuel"])] += int(r["nombre"])
    hand = hand_written()
    places, acronyms = hand["lieux"], hand["sigles"]
    first = {n for n, count in births.items() if count >= 100 and len(n) > 1} | hand["prenoms"]
    first -= hand["pas des prenoms"] | (places - {"maurice"}) | acronyms
    seen: collections.Counter[str] = collections.Counter()
    for path in sorted(p for folder in folders for p in folder.iterdir()):
        for word in WORD.findall(extract(path).text):
            if word.islower():
                seen.update(fold(part) for part in {word, *word.split("-")} if len(part) > 1)
    words = ({w for w, count in seen.items() if count > 1} | hand["mots"]) - places - acronyms
    LEXICON.mkdir(exist_ok=True)
    shipped = {"prenoms": first, "mots": words, "lieux": places, "sigles": acronyms, "titres": hand["titres"]}
    for name, found in shipped.items():
        (LEXICON / f"{name}.txt").write_text("\n".join(sorted(found)) + "\n", encoding="utf-8")
        print(f"{name} : {len(found)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
