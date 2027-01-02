# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Combien de temps pour lire mille pages ? Mesuré sur un vrai ordinateur, avec les vrais modèles.

    python -I tools/mesurer_lecture.py RESSOURCES DONNEES TEXTES [--models-from DOSSIER]

Fabrique des PDF tapés à l'ordinateur et des PDF scannés (des images, sans aucun texte) avec les .md de TEXTES, puis les
fait lire par l'application, comme un dossier de client. Chaque lot est chronométré depuis l'ajout du dossier jusqu'au
moment où tous ses documents répondent. Rien n'est simulé : mêmes modèles, même réglage de charge que chez un client.
"""

from __future__ import annotations

import os
import re
import sys
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # « python -I » n'y met pas le dossier de ce fichier
from desktop_smoke import App  # noqa: E402

MOTS_PAR_PAGE = 420  # une page de texte courant, en corps 10
LOTS = (("tapées à l'ordinateur", 5, 20, False), ("scannées", 2, 10, True))  # (nom, documents, pages chacun, scan)


def pages(texte: str, combien: int) -> list[list[str]]:
    """Des pages différentes, coupées en lignes : des pages identiques seraient lues une seule fois."""
    mots = re.sub(r"[`*#|>\[\]()_]+", " ", texte).split()
    assert len(mots) >= MOTS_PAR_PAGE, "texte trop court"
    sorties = []
    for i in range(combien):
        debut = (i * MOTS_PAR_PAGE) % max(1, len(mots) - MOTS_PAR_PAGE)
        sorties.append([f"Page {i + 1}", "", *textwrap.wrap(" ".join(mots[debut : debut + MOTS_PAR_PAGE]), 88)])
    return sorties


def pdf_texte(path: Path, contenu: list[list[str]]) -> None:
    """Un PDF comme en produit un traitement de texte : Helvetica, rien d'autre."""
    police = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objets = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", police]  # 2 : la liste des pages, écrite à la fin
    feuilles = []
    for lignes in contenu:
        corps = b"BT /F1 10 Tf 13 TL 56 790 Td\n"
        for ligne in lignes:
            sur = ligne.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            corps += b"(" + sur + b") Tj T*\n"
        corps += b"ET"
        objets.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(corps), corps))
        feuilles.append(len(objets) + 1)
        objets.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
            b"/Contents %d 0 R >>" % len(objets)
        )
    objets[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(feuilles), b" ".join(b"%d 0 R" % f for f in feuilles))
    sortie, places = bytearray(b"%PDF-1.4\n"), []
    for n, o in enumerate(objets, 1):
        places.append(len(sortie))
        sortie += b"%d 0 obj\n%s\nendobj\n" % (n, o)
    table = len(sortie)
    sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
    sortie += b"".join(b"%010d 00000 n \n" % p for p in places)
    sortie += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objets) + 1, table)
    path.write_bytes(sortie)


def pdf_scan(path: Path, contenu: list[list[str]]) -> None:
    """Le même texte, imprimé puis numérisé en 200 points par pouce : un peu de travers, un peu gris."""
    from PIL import Image, ImageDraw, ImageFont

    police = ImageFont.truetype("arial.ttf" if os.name == "nt" else "LiberationSans-Regular.ttf", 28)
    images = []
    for i, lignes in enumerate(contenu):
        feuille = Image.new("L", (1654, 2339), 244)
        dessin = ImageDraw.Draw(feuille)
        for n, ligne in enumerate(lignes):
            dessin.text((150, 150 + n * 38), ligne, fill=38, font=police)
        images.append(feuille.rotate(0.4 if i % 2 else -0.3, fillcolor=244, resample=Image.Resampling.BICUBIC))
    images[0].save(path, save_all=True, append_images=images[1:], resolution=200, quality=80)


def main() -> int:
    ressources, donnees, textes, *reste = sys.argv[1:]
    source = "\n".join(f.read_text("utf-8") for f in sorted(Path(textes).glob("*.md")))
    app = App(Path(ressources), Path(donnees), reste)
    assert app.login() == 303, "session refusée"
    print(f"ordinateur : {os.cpu_count()} cœurs logiques")
    lus = 0
    for nom, documents, par_document, scan in LOTS:
        total = documents * par_document
        dossier = Path(donnees).parent / f"Mesure {'scans' if scan else 'textes'}"
        dossier.mkdir()
        contenu, fabriquer = pages(source, total), pdf_scan if scan else pdf_texte
        for d in range(documents):
            fabriquer(dossier / f"lot {d + 1}.pdf", contenu[d * par_document : (d + 1) * par_document])
        debut = time.monotonic()
        app.call("POST", "/desktop/folders", json={"paths": [str(dossier)]})
        etat = app.health(documents=lus + documents, seconds=3600)
        duree = time.monotonic() - debut
        lus += documents
        if etat["documents"] != lus or etat["failed"]["count"]:
            print("ÉCHEC", nom, etat)
            return 1
        print(
            f"{total} pages {nom} : {duree:.0f} s, soit {total / duree * 60:.0f} pages par minute ; "
            f"mille pages en {1000 * duree / total / 60:.0f} minutes",
            flush=True,
        )
    app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
