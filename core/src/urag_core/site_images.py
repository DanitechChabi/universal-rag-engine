# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Images d'un site sur mesure (ADR-0111) : photothèque livrée, photos et logo envoyés par la personne.

Une photo prise au téléphone pèse plusieurs mégaoctets et dit où elle a été prise : elle est redressée, réduite et
débarrassée de ses métadonnées avant d'être gardée.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html import escape

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import text

from . import phototheque
from .site_brief import Brief
from .site_page import Picture

MAX_UPLOAD = 15_000_000  # octets reçus
MAX_PIXELS = 60_000_000  # au-delà, l'image dépliée occuperait trop de mémoire
MAX_KEPT = 120  # images gardées par personne
SIDE, LOGO_SIDE = 1600, 640
OWN = re.compile(r"p-[0-9a-f]{12}")
_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF")

Load = Callable[[str], bytes | None]


class ImageRefused(ValueError):
    """Image illisible ou trop lourde ; ``str(e)`` se montre tel quel."""


@dataclass(frozen=True)
class OwnImage:
    ref: str
    kind: str
    width: int
    height: int
    tint: str

    def data(self) -> dict:
        return {"id": self.ref, "genre": self.kind, "largeur": self.width, "hauteur": self.height, "teinte": self.tint}


def prepare(raw: bytes, logo: bool = False) -> tuple[bytes, int, int, str]:
    """(WebP, largeur, hauteur, teinte) d'une image envoyée : droite, réduite, sans métadonnées."""
    if len(raw) > MAX_UPLOAD:
        raise ImageRefused("Cette image dépasse 15 Mo.")
    if raw[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftyphevc"):
        raise ImageRefused(
            "Cette photo est au format HEIC de l'iPhone. Dans Réglages > Appareil photo > Formats, choisissez "
            "« Le plus compatible », ou envoyez une capture de la photo."
        )
    try:
        with Image.open(io.BytesIO(raw), formats=_FORMATS) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ImageRefused("Cette image est trop grande : 60 millions de points au plus.")
            if im.width < 32 or im.height < 32:
                raise ImageRefused("Cette image est trop petite pour un site.")
            im.draft("RGB", (SIDE, SIDE))  # un JPEG énorme se lit directement en plus petit
            straight = ImageOps.exif_transpose(im)
            clear = logo and ("A" in straight.getbands() or "transparency" in straight.info)
            out = straight.convert("RGBA" if clear else "RGB")
            if not clear and "A" in straight.getbands():
                full = straight.convert("RGBA")
                out = Image.new("RGB", full.size, (255, 255, 255))
                out.paste(full, mask=full.getchannel("A"))
    except ImageRefused:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise ImageRefused("Ce fichier n'est pas une image lisible (JPEG, PNG ou WebP).") from e
    side = LOGO_SIDE if logo else SIDE
    out.thumbnail((side, side), Image.Resampling.LANCZOS)
    r, g, b = out.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    buffer = io.BytesIO()
    for quality in (88, 76) if logo else (76, 66, 54):
        buffer = io.BytesIO()
        out.save(buffer, "WEBP", quality=quality, method=5)
        if buffer.tell() < (120_000 if logo else 320_000):
            break
    return buffer.getvalue(), out.width, out.height, f"rgb({r}, {g}, {b})"


def keep(conn, org_id: uuid.UUID, user_id: uuid.UUID, raw: bytes, logo: bool = False) -> OwnImage:
    """Garde une image ; la même envoyée deux fois ne prend qu'une place."""
    content, width, height, tint = prepare(raw, logo)
    ref = "p-" + hashlib.sha256(content).hexdigest()[:12]
    kind = "logo" if logo else "photo"
    count = conn.execute(text("SELECT count(*) FROM site_images WHERE user_id = :u"), {"u": user_id}).scalar_one()
    if count >= MAX_KEPT:
        raise ImageRefused(f"Vous avez déjà {MAX_KEPT} images : supprimez celles qui ne servent plus.")
    conn.execute(
        text("""INSERT INTO site_images (org_id, user_id, ref, kind, content, width, height, tint)
                VALUES (:o, :u, :r, :k, :c, :w, :h, :t) ON CONFLICT (org_id, user_id, ref) DO NOTHING"""),
        {"o": org_id, "u": user_id, "r": ref, "k": kind, "c": content, "w": width, "h": height, "t": tint},
    )
    return OwnImage(ref, kind, width, height, tint)


def mine(conn, user_id: uuid.UUID, refs: Iterable[str] | None = None) -> dict[str, OwnImage]:
    """Images de cette personne, les plus récentes d'abord ; ``refs`` pour s'en tenir à celles-là."""
    rows = conn.execute(
        text("""SELECT ref, kind, width, height, tint FROM site_images
                WHERE user_id = :u AND (:every OR ref = ANY(CAST(:refs AS text[]))) ORDER BY created_at DESC, ref"""),
        {"u": user_id, "every": refs is None, "refs": list(refs or ())},
    ).all()
    return {r.ref: OwnImage(r.ref, r.kind, r.width, r.height, r.tint) for r in rows}


def content(conn, user_id: uuid.UUID, refs: Iterable[str]) -> dict[str, bytes]:
    refs = [r for r in refs if OWN.fullmatch(r)]
    if not refs:
        return {}
    rows = conn.execute(
        text("SELECT ref, content FROM site_images WHERE user_id = :u AND ref = ANY(CAST(:refs AS text[]))"),
        {"u": user_id, "refs": refs},
    ).all()
    return {r.ref: bytes(r.content) for r in rows}


def remove(conn, user_id: uuid.UUID, ref: str) -> bool:
    done = conn.execute(text("DELETE FROM site_images WHERE user_id = :u AND ref = :r"), {"u": user_id, "r": ref})
    return done.rowcount > 0


def bundled(name: str) -> bytes | None:
    """Photo de la photothèque, par son identifiant."""
    p = phototheque.catalogue().get(name)
    return p.path.read_bytes() if p else None


def source(own: dict[str, bytes]) -> Load:
    """Lecture d'une image par son identifiant, celles de la personne d'abord."""
    return lambda name: own.get(name) or bundled(name)


# --- Photos proposées pour un site -----------------------------------------------------------------------------


def own_picture(image: OwnImage, alt: str, lang: str) -> Picture:
    said = alt[:1].upper() + alt[1:] if alt else ("Photo de l'établissement" if lang == "fr" else "Photo of our place")
    return Picture(image.ref, said, image.width, image.height, own=True)


def pictures(
    brief: Brief, own: dict[str, OwnImage], encoder=None, limit: int = 24, used: Iterable[str] = ()
) -> dict[str, Picture]:
    """Photos parmi lesquelles l'IA choisit : celles de la personne, celles déjà sur la page, puis la photothèque."""
    out = {ref: own_picture(own[ref], alt, brief.lang) for ref, alt in brief.own_photos if ref in own}
    known = phototheque.catalogue()
    for name in used:
        if name in known:
            out[name] = Picture.of(known[name], brief.lang)
        elif name in own and name not in out:
            out[name] = own_picture(own[name], "", brief.lang)
    found = phototheque.search(brief.subject, limit, encoder)
    if not any(p.wide for p in [*out.values(), *found]):  # il en faut une pour le haut de la page
        found += phototheque.search(brief.subject, 2, encoder, wide=True)
    for p in found:
        out.setdefault(p.id, Picture.of(p, brief.lang))
    return out


_IMG = re.compile(r"<img\b[^>]*>", re.I)


def mend(page: str, own: dict[str, OwnImage] | None = None, lang: str = "fr") -> str:
    """Images d'une page écrite par un modèle : une photo connue reçoit ses dimensions, son cadrage et une description ;
    une photo qui n'existe pas disparaît, avec le cadre qui l'attendait."""
    seen = False

    def fixed(m: re.Match[str]) -> str:
        nonlocal seen
        tag = m.group(0)
        src = re.search(r"\bsrc=[\"']([^\"']*)[\"']", tag)
        name = re.fullmatch(r"(?:\./)?images/([\w-]+)(?:\.\w+)?", src.group(1).strip()) if src else None
        if src and src.group(1).startswith("data:"):
            return tag
        photo = phototheque.catalogue().get(name.group(1)) if name else None
        if photo is not None:
            p = Picture.of(photo, lang)
        elif name and own and name.group(1) in own:
            p = own_picture(own[name.group(1)], "", lang)
        else:
            return ""
        said = re.search(r"\balt=\"([^\"]{3,})\"", tag)
        kept = re.search(r"\sclass=\"[^\"]*\"", tag)
        focus = f' style="object-position: {p.focus}"' if p.focus != "50% 50%" else ""
        load = ' loading="lazy" decoding="async"' if seen else ' fetchpriority="high"'
        seen = True
        return (
            f'<img{kept.group(0) if kept else ""} src="{p.file}" alt="{said.group(1) if said else escape(p.alt)}" '
            f'width="{p.width}" height="{p.height}"{focus}{load}>'
        )

    if "<img" not in page.lower():
        return page
    page = _IMG.sub(fixed, page)
    page = re.sub(r"[ \t]*<figure\b[^>]*>\s*(?:<figcaption>[^<]*</figcaption>\s*)?</figure>\n?", "", page, flags=re.I)
    page = re.sub(r"[ \t]*<li>\s*<button\b[^>]*>\s*</button>\s*</li>\n?", "", page, flags=re.I)
    # Une accroche « photo » ou « partagée » restée sans image redevient une accroche simple.
    return re.sub(
        r"(<section\b[^>]*class=\")accroche (?:photo|partagee)([^\"]*\"[^>]*>(?:(?!</section>|<img)[\s\S])*</section>)",
        r"\1accroche\2", page, flags=re.I,
    )  # fmt: skip
