# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Site rendu en une seule page (ADR-0111) : aperçu, lien de partage, fichier unique.

Les photos et les polices entrent dans la page ; les mentions légales et la confidentialité deviennent des volets
qui s'ouvrent depuis leurs liens, sans script. Le dossier à mettre en ligne, lui, garde ses fichiers séparés.
"""

from __future__ import annotations

import base64
import io
import re
from collections.abc import Callable
from functools import lru_cache

from PIL import Image

from .site_styles import FONT_FOLDER

Load = Callable[[str], bytes | None]
_PHOTO = re.compile(r"\bimages/([\w-]+)\.webp\b")
_IMG = re.compile(r"<img\b[^>]*?\bsrc=\"images/([\w-]+)\.webp\"[^>]*>", re.I)
_FONT = re.compile(r"url\(\s*[\"']?polices/([\w-]+\.woff2)[\"']?\s*\)")
_BLANK = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=="
_ANNEX_CSS = (
    "<style>.volet-page{display:none}.volet-page:target{display:block}"
    "body:has(.volet-page:target) main,body:has(.volet-page:target) .appel{display:none}</style>"
)


def _data(kind: str, content: bytes) -> str:
    return f"data:{kind};base64,{base64.b64encode(content).decode('ascii')}"


@lru_cache(maxsize=256)
def reduced(content: bytes, side: int, quality: int = 58) -> bytes:
    """Image réduite à ``side`` points ; l'originale si elle est déjà plus légère."""
    with Image.open(io.BytesIO(content)) as im:
        small = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        small.thumbnail((side, side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        small.save(out, "WEBP", quality=quality, method=4)
    return min(content, out.getvalue(), key=len)


def joined(files: dict[str, str]) -> dict[str, str]:
    """Les autres pages du site, rangées en volets dans la page d'accueil ; les liens suivent."""
    main = files.get("index.html")
    others = {n: t for n, t in files.items() if n != "index.html" and n.lower().endswith((".html", ".htm"))}
    if not main or not others:
        return files
    names = {n: "volet-" + re.sub(r"[^a-z0-9-]+", "-", n.rsplit(".", 1)[0].lower()) for n in others}

    def local(page: str) -> str:
        for n, anchor in names.items():
            page = re.sub(rf"href=\"{re.escape(n)}(?:#[\w-]*)?\"", f'href="#{anchor}"', page)
        page = re.sub(r"href=\"index\.html(#[\w-]+)\"", r'href="\1"', page)
        return page.replace('href="index.html"', 'href="#haut"')

    leaves = []
    for n, t in others.items():
        inner = re.search(r"<main\b[^>]*>([\s\S]*)</main>", t, re.I)
        leaves.append(f'<div class="volet-page" id="{names[n]}">{local(inner.group(1)) if inner else ""}</div>')
    page = local(main)
    page = re.sub(r"</main>", lambda m: m.group(0) + _ANNEX_CSS + "".join(leaves), page, count=1, flags=re.I)
    return {n: t for n, t in files.items() if n not in others and n != "index.html"} | {"index.html": page}


def embedded(page: str, load: Load, room: int | None = None, named: bool = False) -> str:
    """Page dont les photos et les polices sont à l'intérieur. ``room`` : octets à ne pas dépasser, quitte à
    réduire les photos ; ``named`` : chaque image garde son identifiant, pour l'échanger dans l'aperçu."""
    if named:
        page = _IMG.sub(lambda m: m.group(0)[:4] + f' data-photo="{m.group(1)}"' + m.group(0)[4:], page)

    def font(m: re.Match[str]) -> str:
        path = FONT_FOLDER / m.group(1)
        return f"url({_data('font/woff2', path.read_bytes())})" if path.is_file() else "url()"

    page = _FONT.sub(font, page)
    photos = {n: load(n) for n in dict.fromkeys(_PHOTO.findall(page))}
    sizes = [None, (1200, 62), (960, 55), (720, 50), (520, 42)] if room else [None]
    out = page
    for size in sizes:

        def photo(m: re.Match[str], size=size) -> str:
            content = photos.get(m.group(1))
            if content is None:
                return _BLANK  # supprimée depuis : la place reste, sans image cassée
            return _data("image/webp", reduced(content, *size) if size else content)

        out = _PHOTO.sub(photo, page)
        if room is None or len(out) <= room:
            break
    return out
