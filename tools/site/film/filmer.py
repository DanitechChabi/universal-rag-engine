# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Enregistre le film de présentation (ADR-0125) : chaque instant de film.html est dessiné, puis encodé scène par scène.

pip install playwright && playwright install chromium       # ffmpeg est aussi nécessaire
python tools/site/film/filmer.py fr sortie.mp4
"""

import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

ICI = Path(__file__).resolve().parent
CADENCE = 30
SCENES = [(0, 5.4), (5.4, 9.4), (9.4, 13.2), (13.2, 17), (17, 20.5), (20.5, 24), (24, 27.6), (27.6, 32)]
ENCODAGE = [
    "-vf",
    "scale=in_color_matrix=bt601:out_color_matrix=bt709:in_range=full:out_range=tv,format=yuv420p",
    "-c:v",
    "libx264",
    "-preset",
    "slow",
    "-crf",
    "19",
    "-tune",
    "animation",
    "-colorspace",
    "bt709",
    "-color_primaries",
    "bt709",
    "-color_trc",
    "bt709",
    "-color_range",
    "tv",
]


def scene(langue: str, debut: float, fin: float, sortie: Path) -> Path:
    images = range(round(debut * CADENCE), round(fin * CADENCE))
    provisoire = sortie.with_name(f"en-cours-{sortie.name}")
    encodeur = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "image2pipe",
            "-c:v",
            "mjpeg",
            "-framerate",
            str(CADENCE),
            "-i",
            "-",
            *ENCODAGE,
            str(provisoire),
        ],
        stdin=subprocess.PIPE,
    )
    with sync_playwright() as p:
        options = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
        navigateur = p.chromium.launch(args=["--no-sandbox", "--allow-file-access-from-files"], **options)
        page = navigateur.new_page(viewport={"width": 1080, "height": 1350})
        page.goto(f"file://{ICI}/film.html?langue={langue}&fixe")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(200)
        for n in images:
            page.evaluate(f"rendre({n / CADENCE})")
            encodeur.stdin.write(page.screenshot(type="jpeg", quality=92))
        navigateur.close()
    encodeur.stdin.close()
    if encodeur.wait() != 0:
        raise SystemExit(f"encodage arrêté : {sortie.name}")
    return provisoire.rename(sortie)


def main() -> None:
    langue, sortie = sys.argv[1], Path(sys.argv[2])
    with tempfile.TemporaryDirectory() as dossier:
        with ProcessPoolExecutor(max_workers=4) as equipe:
            taches = [equipe.submit(scene, langue, a, b, Path(dossier) / f"{k}.mp4") for k, (a, b) in enumerate(SCENES)]
            fichiers = [t.result() for t in taches]
        liste = Path(dossier) / "liste.txt"
        liste.write_text("".join(f"file '{f}'\n" for f in fichiers))
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(liste),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(sortie),
            ],
            check=True,
        )
    print(sortie, sortie.stat().st_size // 1024, "Ko")


if __name__ == "__main__":
    main()
