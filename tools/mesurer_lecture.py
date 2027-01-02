# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Combien de temps pour lire mille pages ? Mesuré sur un vrai ordinateur, avec les vrais modèles.

    python -I tools/mesurer_lecture.py RESSOURCES DONNEES TEXTES [--models-from DOSSIER]

Fabrique des PDF tapés à l'ordinateur et des PDF scannés (des images, sans aucun texte) avec les .md de TEXTES, puis les
fait lire par l'application, comme un dossier de client. Chaque lot est chronométré deux fois, depuis son ajout :
jusqu'à ce que tous ses documents répondent par leurs mots, puis jusqu'à ce que leur sens soit calculé (ADR-0145). Rien
n'est simulé : mêmes modèles, même réglage de charge que chez un client.

Deux derniers lots se lisent pendant qu'un autre logiciel calcule (ADR-0144) : l'un sans personne devant l'ordinateur,
l'autre pendant que quelqu'un s'en sert. Sous Windows, Ragoria doit alors n'en garder que la moitié.
"""

from __future__ import annotations

import os
import re
import statistics
import sys
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # « python -I » n'y met pas le dossier de ce fichier
from desktop_smoke import App  # noqa: E402

MOTS_PAR_PAGE = 420  # une page de texte courant, en corps 10
LOTS = (("tapées à l'ordinateur", 5, 20, False), ("scannées", 2, 10, True))  # (nom, documents, pages chacun, scan)


DERRIERE, EGALITE = 0x4000, 0x20  # classes de priorité de Windows


def place(pid: int) -> tuple[int, int]:
    """Priorité d'un programme en marche, et nombre de processeurs qu'il peut prendre ; (0, 0) hors de Windows."""
    if os.name != "nt":
        return 0, 0
    import ctypes
    from ctypes import wintypes

    kernel, masque = ctypes.WinDLL("kernel32"), ctypes.c_size_t
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetPriorityClass.argtypes = kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.GetProcessAffinityMask.argtypes = (wintypes.HANDLE, ctypes.POINTER(masque), ctypes.POINTER(masque))
    poignee = kernel.OpenProcess(0x1000, False, pid)  # lire quelques informations, rien de plus
    ici, tous = masque(), masque()
    try:
        kernel.GetProcessAffinityMask(poignee, ctypes.byref(ici), ctypes.byref(tous))
        return kernel.GetPriorityClass(poignee), ici.value.bit_count()
    finally:
        kernel.CloseHandle(poignee)


def bouger_la_souris() -> None:
    """Un aller et retour d'un point : pour Windows, quelqu'un se sert de l'ordinateur."""
    if os.name == "nt":
        import ctypes

        for d in (1, -1):
            ctypes.windll.user32.mouse_event(0x0001, ctypes.c_ulong(d & 0xFFFFFFFF), 0, 0, 0)


def autre_logiciel(secondes: float = 2.0) -> float:
    """Un calcul d'un autre logiciel, à priorité normale : combien il en fait par seconde."""
    fin, tours = time.perf_counter() + secondes, 0
    while time.perf_counter() < fin:
        sum(range(2000))
        tours += 1
    return tours / secondes


def pages(texte: str, combien: int, depart: int = 0) -> list[list[str]]:
    """Des pages différentes, coupées en lignes : des pages identiques seraient lues une seule fois."""
    mots = re.sub(r"[`*#|>\[\]()_]+", " ", texte).split()
    assert len(mots) >= MOTS_PAR_PAGE, "texte trop court"
    sorties = []
    for i in range(combien):
        debut = ((depart + i) * MOTS_PAR_PAGE) % max(1, len(mots) - MOTS_PAR_PAGE)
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
    coeurs = os.cpu_count() or 1
    print(f"ordinateur : {coeurs} cœurs logiques")
    seul = autre_logiciel()
    lus = 0

    def ajouter(nom: str) -> Path:
        dossier = Path(donnees).parent / nom
        dossier.mkdir()
        return dossier

    for nom, documents, par_document, scan in LOTS:
        total = documents * par_document
        dossier = ajouter(f"Mesure {'scans' if scan else 'textes'}")
        contenu, fabriquer = pages(source, total), pdf_scan if scan else pdf_texte
        for d in range(documents):
            fabriquer(dossier / f"lot {d + 1}.pdf", contenu[d * par_document : (d + 1) * par_document])
        debut = time.monotonic()
        app.call("POST", "/desktop/folders", json={"paths": [str(dossier)]})
        lus += documents
        etat = app.wait("/admin/entretien", lambda h: h["documents"] + h["failed"]["count"] >= lus, 3600)  # noqa: B023
        mots = time.monotonic() - debut
        # Les mots suffisent : une phrase du dernier document se trouve déjà, sa page avec elle.
        phrase = " ".join(contenu[-1][5].split()[:9])
        trouves = app.call("POST", "/search", json={"query": phrase}).json()["items"]
        en_route = app.call("GET", "/indexing").json()["refining"]
        etat = app.health(documents=lus, seconds=3600)
        duree = time.monotonic() - debut
        if etat["failed"]["count"] or not any(t["title"].startswith("lot") for t in trouves):
            print("ÉCHEC", nom, etat, phrase, [t["title"] for t in trouves])
            return 1
        print(
            f"{total} pages {nom} : elles répondent après {mots:.0f} s ({en_route} document(s) encore à étudier), "
            f"étudiées en {duree:.0f} s, soit {total / duree * 60:.0f} pages par minute ; "
            f"mille pages en {1000 * duree / total / 60:.0f} minutes",
            flush=True,
        )

    fautes = []
    for depart, servi in ((120, False), (150, True)):
        dossier = ajouter("Mesure à côté" if servi else "Mesure sans personne")
        pdf_texte(dossier / "lot.pdf", pages(source, 20, depart=depart))
        if servi:
            bouger_la_souris()
        elif os.name == "nt":
            time.sleep(61)  # le temps que Windows tienne l'ordinateur pour libre
        app.call("POST", "/desktop/folders", json={"paths": [str(dossier)]})
        lus += 1
        vitesses, vues, debut = [], set(), time.monotonic()
        while time.monotonic() - debut < 1800:
            if servi:
                bouger_la_souris()
            avant = place(app.proc.pid)
            vitesse = autre_logiciel(1.0)
            if avant == place(app.proc.pid) and (avant[0] == DERRIERE or os.name != "nt"):
                vitesses.append(vitesse)
                vues.add(avant[1])
            etat = app.call("GET", "/admin/entretien").json()
            if etat["documents"] == lus and not etat["pending"]:
                break
        garde = 100 * statistics.median(vitesses or [0]) / seul
        print(
            f"pendant une lecture, {'quelqu’un se sert de l’ordinateur' if servi else 'sans personne devant'} : "
            f"un autre logiciel garde {garde:.0f} % de sa vitesse ; 20 pages en {time.monotonic() - debut:.0f} s ; "
            f"Ragoria prend {' ou '.join(map(str, sorted(vues)))} cœurs sur {coeurs}",
            flush=True,
        )
        if os.name == "nt" and (not vues or (servi and vues != {max(1, coeurs // 2)})):
            fautes.append("avec quelqu'un" if servi else "sans personne")
    time.sleep(3)
    apres = place(app.proc.pid)
    app.close()
    if os.name == "nt" and apres != (EGALITE, coeurs):
        fautes.append(f"la lecture finie ({apres})")
    if fautes:
        print("ÉCHEC : Ragoria n'a pas pris la place attendue,", " ; ".join(fautes))
    return int(bool(fautes))


if __name__ == "__main__":
    sys.exit(main())
