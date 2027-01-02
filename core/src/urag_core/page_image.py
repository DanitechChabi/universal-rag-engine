# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La page d'un document, dessinée pour être montrée (ADR-0133).

Une image de la page et la place de chaque mot : l'interface y surligne la phrase qui prouve la réponse. Une page
scannée n'a pas de mots : le moteur qui l'a lue la relit, seulement quand quelqu'un la regarde.

Le travail se fait dans un programme à part, qui ne reçoit aucun secret et s'arrête au bout d'un délai. Deux raisons :
pdfium n'accepte qu'un fil à la fois, et sous Windows les traitements l'occupent déjà dans le même programme ; un
fichier piégé ou démesuré arrête ce programme-là, jamais Ragoria.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .memoire import free_memory

DRAWABLE = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"})
SIDE = 1754  # pixels : une page A4 à 150 points par pouce, encore nette agrandie sur un téléphone
LARGE_SIDE = 2600  # plan, affiche ou registre : plus grand qu'une feuille A3
A3 = 1200  # points : le grand côté d'une feuille A3, arrondi
MAX_CHARS = 60_000  # une page de journal en compte 30 000 ; au-delà, les mots ne sont pas relevés
MAX_WORDS = 8_000
DRAW_S, READ_S = 20.0, 45.0  # secondes : dessiner une page, relire une page scannée
MEMORY = 1_500 * 2**20  # octets, sous Linux et macOS
GRID = 10_000  # la place d'un mot se dit en dix-millièmes de la page
RAPID_NEEDS = 900 * 2**20  # octets à trouver libres avant de charger RapidOCR (600 Mo mesurés) ; Tesseract en prend 150
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Le programme ne reçoit que ce qu'il faut pour travailler : ni adresse de base, ni clé, ni mot de passe.
KEPT = (
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "LD_LIBRARY_PATH",
    "TESSDATA_PREFIX", "OMP_THREAD_LIMIT", "URAG_OCR_RELECTURE",
)  # fmt: skip


class PageImageError(Exception):
    """``reason`` : « absent » (pas de page à ce numéro), « format », « protected », « unreadable », « slow » ou
    « busy » (pas assez de mémoire libre en ce moment)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def can_draw(extension: str | None) -> bool:
    """« pdf », « .PDF » : les sources donnent l'extension sans son point, un chemin la donne avec."""
    return f".{(extension or '').lower().lstrip('.')}" in DRAWABLE


def has_page(extension: str | None, page: int | None) -> bool:
    """Ce passage a-t-il une page à montrer ? Une diapositive ou un Word, non : rien ne sait les dessiner ici."""
    return page is not None and can_draw(extension)


@dataclass(frozen=True)
class PageImage:
    page: int
    pages: int
    width: int
    height: int
    words: list[list]  # [texte, gauche, haut, droite, bas], en dix-millièmes de la page
    image: bytes  # WebP


def page_image(path: Path, number: int, timeout: float = DRAW_S) -> PageImage:
    """La page ``number`` (à partir de 1) du fichier ; ``PageImageError`` si elle ne peut pas être montrée."""
    said, image = _apart([str(path), str(number)], timeout)
    if not image:
        raise PageImageError("unreadable")
    return PageImage(**said, image=image)


def scanned_words(path: Path, number: int, engine: str, timeout: float = READ_S) -> list[list]:
    """Les mots d'une page scannée et leur place, relus par ``engine`` (``urag_core.ocr.build_engine``).

    Ce confort ne doit jamais mettre la machine en difficulté : sans mémoire libre, RapidOCR n'est pas chargé."""
    free = free_memory()
    tight = free is not None and free < RAPID_NEEDS
    if tight and engine == "rapidocr":
        raise PageImageError("busy")
    more = {"URAG_OCR_RELECTURE": "0"} if tight else {}
    return _apart([str(path), str(number), engine], timeout, more)[0]["words"]


def _apart(arguments: list[str], timeout: float, more: dict[str, str] | None = None) -> tuple[dict, bytes]:
    """Lance le programme à part : une ligne de JSON, puis les octets de l'image s'il y en a une."""
    command = [sys.executable, "-I", "-m", __name__, *arguments]
    env = {k: os.environ[k] for k in KEPT if k in os.environ} | (more or {})
    program = subprocess.Popen(  # noqa: S603 - interpréteur de Ragoria, arguments construits ici
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        creationflags=NO_WINDOW, start_new_session=True,
    )  # fmt: skip
    try:
        out, _ = program.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PageImageError("slow") from None
    finally:
        if program.poll() is None:
            _stop(program)
    head, _, image = out.partition(b"\n")
    try:
        said = json.loads(head)
    except ValueError:  # programme arrêté en route : fichier abîmé, mémoire dépassée
        raise PageImageError("unreadable") from None
    if "error" in said:
        raise PageImageError(said["error"])
    return said, image


def _stop(program: subprocess.Popen) -> None:
    """Arrête le programme et ceux qu'il a lancés (Tesseract) : sinon ils finiraient leur page pour personne."""
    if hasattr(os, "killpg"):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(program.pid, signal.SIGKILL)
    program.kill()
    program.communicate()


# --- Le programme à part ---------------------------------------------------------------------------


def on_grid(words: Iterable[tuple[str, float, float, float, float]]) -> list[list]:
    """La place des mots en dix-millièmes de la page : ce que l'interface attend, et ce que la base garde."""
    return [[text, *(round(min(max(s, 0.0), 1.0) * GRID) for s in sides)] for text, *sides in words][:MAX_WORDS]


def _pdf_page(path: Path, number: int):
    """Le document et sa page ; les deux restent ouverts le temps du programme."""
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as e:
        raise PageImageError("protected" if "password" in str(e).lower() else "unreadable") from e
    if not 1 <= number <= len(pdf):
        raise PageImageError("absent")
    with contextlib.suppress(pdfium.PdfiumError):
        pdf.init_forms()  # un formulaire rempli montre ses réponses
    return pdf, pdf[number - 1]


def _photo(path: Path, number: int):
    """Le nombre d'images du fichier, et celle demandée, remise à l'endroit."""
    from PIL import Image, ImageOps

    from .extraction import PICTURES

    with Image.open(path, formats=PICTURES) as im:
        count = getattr(im, "n_frames", 1) if path.suffix.lower() in (".tif", ".tiff") else 1
        if not 1 <= number <= count:
            raise PageImageError("absent")
        if number > 1:
            im.seek(number - 1)
        return count, ImageOps.exif_transpose(im).convert("RGB")


def draw(path: Path, number: int) -> tuple[dict, bytes]:
    """La page en image, et la place de ses mots quand le fichier les contient."""
    words: list[list] = []
    if path.suffix.lower() == ".pdf":
        from .extraction.tableaux import page_words

        pdf, page = _pdf_page(path, number)
        count, (width, height) = len(pdf), page.get_size()
        side = max(width, height, 1.0)
        picture = page.render(scale=(SIDE if side <= A3 else LARGE_SIDE) / side).to_pil().convert("RGB")
        textpage = page.get_textpage()
        if textpage.count_chars() <= MAX_CHARS:
            found = ((w.text, w.box) for w in page_words(page, textpage))
            words = on_grid((t, b.x0 / width, b.y0 / height, b.x1 / width, b.y1 / height) for t, b in found)
    else:
        count, picture = _photo(path, number)
        picture.thumbnail((LARGE_SIDE, LARGE_SIDE) if min(picture.size) > SIDE else (SIDE, SIDE))
    out = io.BytesIO()
    picture.save(out, "WEBP", quality=78, method=3)
    said = {"page": number, "pages": count, "width": picture.width, "height": picture.height, "words": words}
    return said, out.getvalue()


def read(path: Path, number: int, engine: str) -> dict:
    """La place des mots d'une page scannée, relue avec la même finesse qu'à la première lecture : même texte."""
    from .extraction import PAGE_MAX_SIDE, PHOTO_MAX_SIDE
    from .ocr import RENDER_DPI, build_engine

    reader = build_engine(engine)
    if reader is None:
        raise PageImageError("format")
    if path.suffix.lower() == ".pdf":
        _, page = _pdf_page(path, number)
        picture = page.render(scale=min(RENDER_DPI / 72, PAGE_MAX_SIDE / max(*page.get_size(), 1))).to_pil()
    else:
        _, picture = _photo(path, number)
        picture.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
    return {"words": on_grid(reader.recognize(picture).places)}


def _limit(reading: bool) -> None:
    try:
        import resource
    except ImportError:  # Windows : le délai suffit
        return
    limits = [(resource.RLIMIT_AS, MEMORY), (resource.RLIMIT_CORE, 0)]
    if not reading:  # dessiner n'écrit aucun fichier ; Tesseract, lui, passe par un fichier temporaire
        limits += [(resource.RLIMIT_CPU, int(DRAW_S)), (resource.RLIMIT_FSIZE, 0)]
    for what, most in limits:
        with contextlib.suppress(OSError, ValueError):  # limite déjà plus basse, ou refusée par le système
            resource.setrlimit(what, (most, most))


def main() -> int:
    path, number, *engine = sys.argv[1:]
    _limit(bool(engine))
    image = b""
    try:
        if not can_draw(Path(path).suffix):
            raise PageImageError("format")
        if engine:
            said = read(Path(path), int(number), engine[0])
        else:
            said, image = draw(Path(path), int(number))
    except PageImageError as e:
        said = {"error": e.reason}
    except Exception:  # noqa: BLE001 - fichier abîmé, mémoire refusée : la page n'est pas montrée
        said = {"error": "unreadable"}
    sys.stdout.buffer.write(json.dumps(said, ensure_ascii=False).encode() + b"\n" + image)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
