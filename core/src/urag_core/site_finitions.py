# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ce qui sépare une page d'un site en ligne (ADR-0111) : icônes, image de partage, fiche pour les moteurs de
recherche, plan du site, page introuvable, consignes de sécurité.

Tout est fabriqué au moment du téléchargement, à partir de la page telle qu'elle est alors : la réponse enregistrée
reste légère, et une page modifiée garde des finitions justes. Aucune information n'est ajoutée qui n'y figure pas.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable
from html import escape, unescape

from .site_brief import Brief
from .site_page import LEGAL, PRIVACY, digits, initials
from .site_styles import FONT_FOLDER, FONTS

SECURITY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; "
    "connect-src 'none'; object-src 'none'; base-uri 'self'; form-action 'self' mailto:"
)
_DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
Load = Callable[[str], bytes | None]  # identifiant d'une photo → son contenu


def _between(pattern: str, page: str) -> str:
    m = re.search(pattern, page, re.I | re.S)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip() if m else ""


def title_of(page: str) -> str:
    return _between(r"<title>(.*?)</title>", page)


def description_of(page: str) -> str:
    return _between(r"<meta\b[^>]*\bname=\"description\"[^>]*\bcontent=\"([^\"]*)\"", page)


def variables(css: str) -> dict[str, str]:
    first = re.search(r":root\s*\{([^{}]*)\}", css)
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+);", first.group(1))) if first else {}


def _color(css: str, name: str, default: tuple[int, int, int]) -> tuple[int, int, int]:
    found = re.findall(r"\d{1,3}", variables(css).get(name, ""))
    return tuple(int(x) for x in found[:3]) if len(found) >= 3 else default


def _title_font(css: str, size: int, weight: int = 700):
    """Police des titres du site, à la bonne graisse."""
    from PIL import ImageFont

    names = [f for f in FONTS.values() if f"polices/{f.file}" in css]
    wanted = variables(css).get("--titres", "")
    best = next((f for f in names if f.name in wanted), names[0] if names else FONTS["manrope.woff2"])
    font = ImageFont.truetype(str(FONT_FOLDER / best.file), size)
    axis = font.get_variation_axes()[0]
    font.set_variation_by_axes([max(axis["minimum"], min(axis["maximum"], weight))])
    return font


def icon(letters: str, css: str, size: int, rounded: bool) -> bytes:
    """Monogramme de l'en-tête, en icône : l'onglet du navigateur et l'écran d'accueil montrent le même signe."""
    from PIL import Image, ImageDraw

    scale = 4 if size < 100 else 2
    side = size * scale
    back, ink = _color(css, "--accent", (30, 58, 95)), _color(css, "--sur-accent", (255, 255, 255))
    image = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=side * 0.2 if rounded else 0, fill=back)
    font = _title_font(css, round(side * (0.5 if len(letters) > 1 else 0.62)))
    draw.text((side / 2, side / 2), letters, font=font, fill=ink, anchor="mm")
    out = io.BytesIO()
    image.resize((size, size), Image.LANCZOS).save(out, "PNG", optimize=True)
    return out.getvalue()


def icon_file(letters: str, css: str) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    with Image.open(io.BytesIO(icon(letters, css, 48, True))) as image:
        image.save(out, "ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    return out.getvalue()


def share_image(title: str, name: str, css: str, photo: bytes | None) -> bytes:
    """Image de 1200 × 630 montrée quand l'adresse du site est envoyée dans un message : la photo d'accueil, le
    titre et le nom, dans la police du site."""
    from PIL import Image, ImageDraw, ImageOps

    size = (1200, 630)
    accent = _color(css, "--accent", (30, 58, 95))
    if photo:
        with Image.open(io.BytesIO(photo)) as raw:
            image = ImageOps.fit(raw.convert("RGB"), size, Image.LANCZOS)
        image = Image.blend(image, Image.new("RGB", size, (14, 15, 18)), 0.58)
        ink = (255, 255, 255)
    else:
        image, ink = Image.new("RGB", size, accent), _color(css, "--sur-accent", (255, 255, 255))
    draw = ImageDraw.Draw(image)
    for points in (84, 72, 62, 54, 46):
        font = _title_font(css, points)
        lines = _wrapped(title, lambda t, f=font: draw.textlength(t, font=f), 1040)
        if len(lines) <= 3:
            break
    small = _title_font(css, 36, 600)
    step = points * 1.16
    y = 630 - 84 - 58 - step * len(lines[:4])
    for line in lines[:4]:
        draw.text((80, y), line, font=font, fill=ink)
        y += step
    draw.text((80, 630 - 84 - 24), name, font=small, fill=ink)
    draw.rectangle((0, 618, 1200, 630), fill=accent if photo else ink)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82, optimize=True, progressive=True)
    return out.getvalue()


def _wrapped(text: str, width: Callable[[str], float], limit: float) -> list[str]:
    lines: list[str] = []
    for word in text.replace("\u00a0", " ").split():
        if lines and width(f"{lines[-1]} {word}") <= limit:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def record(brief: Brief, page: str) -> dict:
    """Fiche lue par les moteurs de recherche (schema.org) : seulement ce que la page affiche."""
    out: dict = {
        "@context": "https://schema.org",
        "@type": "LocalBusiness" if brief.address else "Organization",
        "name": brief.name,
        "description": description_of(page) or brief.activity,
    }
    if brief.site_url:
        out |= {"url": f"{brief.site_url}/", "image": f"{brief.site_url}/partage.jpg"}
    if brief.phone:
        out["telephone"] = digits(brief.phone)
    if brief.email:
        out["email"] = brief.email
    if brief.address or brief.city:
        out["address"] = {
            "@type": "PostalAddress",
            **({"streetAddress": brief.address} if brief.address else {}),
            **({"addressLocality": brief.city} if brief.city else {}),
        }
    if (week := brief.week) and brief.address:
        out["openingHoursSpecification"] = [
            {"@type": "OpeningHoursSpecification", "dayOfWeek": f"https://schema.org/{_DAY_NAMES[i]}",
             "opens": a, "closes": "23:59" if b == "24:00" else b}
            for i, day in enumerate(week) for a, b in day
        ]  # fmt: skip
    if brief.social:
        out["sameAs"] = [url for _, url in brief.social]
    return {k: v for k, v in out.items() if v}


def _head(page: str, name: str, brief: Brief, css: str) -> str:
    """Balises ajoutées à l'en-tête d'une page publiée."""
    title, about = title_of(page), description_of(page)
    base = f"{brief.site_url}/" if brief.site_url else ""
    here = base if name == "index.html" else f"{base}{name}"
    accent = "rgb({}, {}, {})".format(*_color(css, "--accent", (30, 58, 95)))
    tags = [
        f'<meta http-equiv="Content-Security-Policy" content="{SECURITY}">',
        f'<meta name="theme-color" content="{accent}">',
        '<link rel="icon" href="favicon.ico" sizes="48x48">',
        '<link rel="apple-touch-icon" href="icone-180.png">',
        '<link rel="manifest" href="site.webmanifest">',
    ]
    if name == "index.html":
        tags += [f'<link rel="canonical" href="{escape(here)}">'] if base else []
        tags += [
            '<meta property="og:type" content="website">',
            f'<meta property="og:title" content="{escape(title)}">',
            f'<meta property="og:description" content="{escape(about)}">',
            f'<meta property="og:locale" content="{"en_US" if brief.lang == "en" else "fr_FR"}">',
        ]
        tags += [f'<meta property="og:site_name" content="{escape(brief.name)}">'] if brief.name else []
        tags += [f'<meta property="og:url" content="{escape(here)}">'] if base else []
        # Une image de partage se donne par son adresse complète ; sans nom de domaine, elle attend celui-ci.
        tags += [
            f'<meta property="og:image" content="{escape(base)}partage.jpg">',
            '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]
        if brief.name:
            data = json.dumps(record(brief, page), ensure_ascii=False).replace("<", "\\u003c")
            tags.append(f'<script type="application/ld+json">{data}</script>')
    block = "".join(f"\n  {t}" for t in tags)
    return re.sub(r"\s*</head>", lambda _: f"{block}\n</head>", page, count=1, flags=re.I)


def finish(files: dict[str, str], brief: Brief, load: Load) -> dict[str, bytes]:
    """Fichiers à ajouter ou à remplacer pour mettre le site en ligne."""
    page = files.get("index.html", "")
    css = "\n".join(t for n, t in files.items() if n.endswith(".css"))
    name = brief.name or title_of(page).split("|")[-1].split("·")[0].strip()
    letters = initials(brief.name or name)
    fr = brief.lang == "fr"
    out: dict[str, bytes] = {
        n: _head(t, n, brief, css).encode("utf-8") for n, t in files.items() if n.endswith((".html", ".htm"))
    }
    photos = re.findall(r"images/([\w-]+)\.webp", page)
    hero = re.search(r"class=\"accroche[\s\S]*?images/([\w-]+)\.webp", page)
    first = hero.group(1) if hero else photos[0] if photos else ""
    heading = _between(r"<h1[^>]*>(.*?)</h1>", page) or title_of(page)
    out["partage.jpg"] = share_image(heading, name, css, load(first) if first else None)
    out["favicon.ico"] = icon_file(letters, css)
    for size, rounded in ((180, False), (192, True), (512, True)):
        out[f"icone-{size}.png"] = icon(letters, css, size, rounded)
    accent = "rgb({}, {}, {})".format(*_color(css, "--accent", (30, 58, 95)))
    out["site.webmanifest"] = json.dumps(
        {"name": name, "short_name": name[:12].strip(), "start_url": "./", "display": "browser",
         "background_color": variables(css).get("--fond", "rgb(255, 255, 255)"), "theme_color": accent,
         "icons": [{"src": f"icone-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]},
        ensure_ascii=False, indent=2,
    ).encode("utf-8")  # fmt: skip
    base = brief.site_url
    lost = _lost(page, fr)
    if base:  # adresse inconnue en profondeur (« /a/b/c ») : le style et les liens partent de la racine
        lost = lost.replace("<head>", f'<head>\n  <base href="{escape(base)}/">', 1)
    out["404.html"] = _head(lost, "404.html", brief, css).encode("utf-8")
    out["robots.txt"] = ("User-agent: *\nAllow: /\n" + (f"\nSitemap: {base}/sitemap.xml\n" if base else "")).encode()
    if base:
        urls = "".join(f"  <url><loc>{escape(base)}/{'' if n == 'index.html' else n}</loc></url>\n"
                       for n in files if n.endswith(".html") and n not in (LEGAL, PRIVACY))  # fmt: skip
        out["sitemap.xml"] = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}</urlset>\n"
        ).encode()
    return out


def _lost(page: str, fr: bool) -> str:
    """Page « introuvable » : l'en-tête et le pied de page du site, un mot clair et le chemin du retour."""
    text = (
        ("Page introuvable", "Cette adresse ne mène à aucune page. Elle a peut-être changé.", "Aller à l'accueil")
        if fr
        else ("Page not found", "This address does not lead to any page. It may have changed.", "Go to the home page")
    )
    main = (
        f'<main id="contenu">\n    <section class="texte">\n      <h1>{text[0]}</h1>\n      <p>{text[1]}</p>\n'
        f'      <p class="actions"><a class="bouton" href="index.html">{text[2]}</a></p>\n    </section>\n  </main>'
    )
    page = re.sub(r"<main\b[\s\S]*</main>", lambda _: main, page, count=1, flags=re.I)
    page = re.sub(r"<title>.*?</title>", f"<title>{text[0]}</title>", page, count=1, flags=re.I | re.S)
    page = re.sub(r"(<meta\b[^>]*name=\"description\"[^>]*content=\")[^\"]*", rf"\g<1>{text[1]}", page, count=1)
    page = re.sub(r'href="#(?!contenu)([\w-]+)"', r'href="index.html#\1"', page)
    return re.sub(r"(<meta charset[^>]*>)", r'\1\n  <meta name="robots" content="noindex">', page, count=1)
