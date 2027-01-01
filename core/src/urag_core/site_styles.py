# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Styles des sites sur mesure (ADR-0111) : cinq caractères dessinés à la main, chacun avec ses polices livrées.

Un style fixe ce qui se règle mal au hasard (polices, formes, rythme) ; la couleur reste au choix de la personne et
ses textes gardent un contraste lisible, quelle qu'elle soit (``site_socle.dress``).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .atelier import rgb

FONT_FOLDER = Path(__file__).parent / "site_polices"
_SANS = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
_SERIF = 'Georgia, "Times New Roman", serif'


@dataclass(frozen=True)
class Font:
    file: str
    name: str
    weights: str
    fallback: str

    @property
    def family(self) -> str:
        return f'"{self.name}", {self.fallback}'

    @property
    def face(self) -> str:
        return (
            f'@font-face {{\n  font-family: "{self.name}";\n  src: url("polices/{self.file}") format("woff2");\n'
            f"  font-weight: {self.weights};\n  font-display: swap;\n}}"
        )


FONTS = {
    f.file: f
    for f in (
        Font("source-serif-4.woff2", "Source Serif 4", "200 900", _SERIF),
        Font("source-sans-3.woff2", "Source Sans 3", "200 900", _SANS),
        Font("manrope.woff2", "Manrope", "200 800", _SANS),
        Font("figtree.woff2", "Figtree", "300 900", _SANS),
        Font("lora.woff2", "Lora", "400 700", _SERIF),
        Font("karla.woff2", "Karla", "200 800", _SANS),
        Font("cormorant.woff2", "Cormorant", "300 700", _SERIF),
        Font("jost.woff2", "Jost", "100 900", _SANS),
        Font("archivo.woff2", "Archivo", "100 900", _SANS),
        Font("hanken-grotesk.woff2", "Hanken Grotesk", "100 900", _SANS),
    )
}


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    about: str  # à qui il convient, dit simplement
    titles: str
    text: str
    colors: tuple[tuple[str, str], ...]
    hero: str  # « photo » (pleine largeur), « centre » (pleine largeur, texte centré) ou « partagee »
    css: str
    fits: str  # métiers pour lesquels il est proposé d'office

    @property
    def fonts(self) -> list[Font]:
        return [FONTS[n] for n in dict.fromkeys((self.titles, self.text))]


STYLES = {
    s.id: s
    for s in (
        Style(
            "classique", "Classique", "Cabinets, administrations, conseil : sobre et posé",
            "source-serif-4.woff2", "source-sans-3.woff2",
            (("--fond", "rgb(255, 255, 255)"), ("--voile", "rgb(245, 246, 248)"), ("--texte", "rgb(24, 28, 36)"),
             ("--discret", "rgb(84, 90, 102)"), ("--trait", "rgb(221, 224, 230)"), ("--accent", "rgb(30, 58, 95)"),
             ("--rayon", "4px")),
            "partagee",
            """h1, h2 { font-weight: 600; letter-spacing: -0.015em; }
h3 { font-weight: 600; font-size: 1.25rem; }
.bouton, main button, .entete nav a, .etiquette { border-radius: 4px; }
main > section > h2::after {
  content: "";
  display: block;
  width: 3.25rem;
  height: 3px;
  margin-top: 0.9rem;
  background: var(--accent);
}
main > section.bandeau > h2::after { margin-inline: auto; background: currentColor; }
.monogramme { border-radius: 3px; font-family: var(--titres); }""",
            "avocat notaire juridique droit comptable fiscal expert conseil cabinet audit assurance banque finance "
            "administration mairie commune ministere institution association ong syndicat archive formation",
        ),
        Style(
            "moderne", "Moderne", "Services, numérique, santé, éducation : clair et direct",
            "manrope.woff2", "figtree.woff2",
            (("--fond", "rgb(255, 255, 255)"), ("--voile", "rgb(244, 246, 247)"), ("--texte", "rgb(17, 22, 28)"),
             ("--discret", "rgb(82, 92, 104)"), ("--trait", "rgb(222, 227, 232)"), ("--accent", "rgb(13, 99, 109)"),
             ("--rayon", "16px")),
            "partagee",
            """h1, h2 { font-weight: 700; letter-spacing: -0.035em; }
h3 { font-weight: 700; }
.carte { border-color: transparent; background: var(--voile); }
main > section:nth-of-type(odd) .carte { background: var(--fond); }""",
            "informatique logiciel numerique web digital startup telecom clinique medecin dentaire sante pharmacie "
            "laboratoire ecole universite education langue bureau etude ingenierie transport logistique agence",
        ),
        Style(
            "chaleureux", "Chaleureux", "Restauration, commerces, artisanat : accueillant",
            "lora.woff2", "karla.woff2",
            (("--fond", "rgb(255, 253, 249)"), ("--voile", "rgb(250, 244, 235)"), ("--texte", "rgb(43, 32, 25)"),
             ("--discret", "rgb(107, 88, 75)"), ("--trait", "rgb(234, 223, 208)"), ("--accent", "rgb(158, 66, 32)"),
             ("--rayon", "18px")),
            "photo",
            """h1, h2 { font-weight: 600; letter-spacing: -0.02em; }
h3 { font-weight: 600; font-size: 1.25rem; }
body { font-size: 1.1rem; }""",
            "boulangerie patisserie restaurant traiteur cafe bar maquis epicerie marche ferme agriculture elevage "
            "peche artisan poterie cuir vannerie menuisier bois savon fleuriste jardin creche enfant boutique commerce",
        ),
        Style(
            "elegant", "Élégant", "Beauté, mode, hôtellerie, mariage : raffiné",
            "cormorant.woff2", "jost.woff2",
            (("--fond", "rgb(253, 252, 250)"), ("--voile", "rgb(245, 242, 237)"), ("--texte", "rgb(34, 31, 30)"),
             ("--discret", "rgb(98, 91, 86)"), ("--trait", "rgb(226, 220, 211)"), ("--accent", "rgb(74, 62, 49)"),
             ("--rayon", "0px")),
            "centre",
            """h1, h2, h3 { font-weight: 600; letter-spacing: -0.01em; }
h1 { font-size: clamp(2.7rem, 1.7rem + 4.6vw, 5.2rem); line-height: 1.02; }
h2 { font-size: clamp(2.1rem, 1.6rem + 2.2vw, 3.3rem); }
h3 { font-size: 1.6rem; }
.marque { font-family: var(--titres); font-size: 1.5rem; }
.surtitre { font-weight: 500; letter-spacing: 0.06em; }
.bouton, main button, .entete nav a, .etiquette, input, select, textarea { border-radius: 0; }
.bouton, main button { font-weight: 500; }
.carte { padding: 0; border: 0; background: none; }
.carte > img:first-child { width: 100%; margin: 0 0 0.9rem; aspect-ratio: 4 / 5; }
.carte:not(:has(> img)) { padding: 1.4rem 0; border-top: 1px solid var(--accent); }
.carte:hover { transform: none; }
.monogramme { background: none; border: 1px solid var(--accent); color: var(--accent); font-size: 1.2rem; }""",
            "coiffure coiffeur salon beaute esthetique spa bien-etre massage manucure mode couture couturiere styliste "
            "bijoux bijouterie parfum hotel mariage evenement decoration photographe galerie art architecte",
        ),
        Style(
            "affirme", "Affirmé", "Bâtiment, industrie, sport, automobile : franc et solide",
            "archivo.woff2", "hanken-grotesk.woff2",
            (("--fond", "rgb(255, 255, 255)"), ("--voile", "rgb(243, 243, 241)"), ("--texte", "rgb(20, 20, 20)"),
             ("--discret", "rgb(84, 84, 82)"), ("--trait", "rgb(214, 214, 210)"), ("--accent", "rgb(180, 64, 8)"),
             ("--rayon", "2px")),
            "photo",
            """h1, h2 { font-weight: 800; letter-spacing: -0.035em; line-height: 1.04; }
h1 { font-size: clamp(2.4rem, 1.3rem + 5vw, 4.9rem); }
h3 { font-weight: 750; }
.bouton, main button, .entete nav a, .etiquette { border-radius: 2px; }
.bouton, main button { font-weight: 700; }
.chiffres > * { border-top-width: 5px; }
.etapes > li::before { border-radius: 2px; }
.monogramme { border-radius: 2px; font-weight: 800; }""",
            "batiment btp construction chantier macon plombier plomberie electricite electricien solaire climatisation "
            "industrie usine metallerie soudure garage mecanique automobile auto moto sport gym salle football "
            "securite gardiennage nettoyage demenagement peinture carrelage toiture forage",
        ),
    )
}  # fmt: skip

# Couleurs proposées : assez différentes pour se distinguer d'un coup d'œil, toutes lisibles sous un texte blanc.
COLORS = (
    ("Bleu nuit", "rgb(30, 58, 95)"), ("Bleu", "rgb(29, 87, 168)"), ("Pétrole", "rgb(13, 99, 109)"),
    ("Vert", "rgb(38, 96, 62)"), ("Terre cuite", "rgb(158, 66, 32)"), ("Bordeaux", "rgb(122, 32, 52)"),
    ("Prune", "rgb(92, 48, 104)"), ("Brun", "rgb(74, 62, 49)"), ("Noir", "rgb(28, 28, 30)"),
)  # fmt: skip


def _flat(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9-]+", " ", text)


def choose(asked: str, activity: str) -> Style:
    """Style demandé, ou celui qui convient au métier ; « Moderne » quand rien ne tranche."""
    said = _flat(asked).strip()
    for s in STYLES.values():
        if said and _flat(s.name).strip() == said:
            return s
    words = [w for w in _flat(activity).split() if len(w) > 2]
    scores = {s.id: 0.0 for s in STYLES.values()}
    for s in STYLES.values():
        known = s.fits.split()
        for i, w in enumerate(words[:60]):  # les premiers mots disent le métier
            if any(w == k or (min(len(w), len(k)) >= 5 and w[:6] == k[:6]) for k in known):
                scores[s.id] += 1 / (1 + i / 6)
    best = max(scores, key=scores.get)
    return STYLES[best] if scores[best] else STYLES["moderne"]


def named(color: str) -> str:
    """Couleur dite en toutes lettres (« bordeaux », « bleu nuit ») ou en chiffres, sous la forme rgb(…)."""
    said = _flat(color).strip()
    if exact := next((c for n, c in COLORS if _flat(n).strip() == said), ""):
        return exact
    return f"rgb({', '.join(map(str, found))})" if (found := rgb(color.strip())) else ""


def custom(style: Style, color: str = "") -> str:
    """Ce que le style ajoute au socle ; ``site_socle.dress`` règle ensuite les contrastes."""
    values = dict(style.colors)
    if chosen := named(color):
        values["--accent"] = chosen
    titles, text = FONTS[style.titles], FONTS[style.text]
    values["--titres"] = titles.family
    root = ":root {\n" + "\n".join(f"  {k}: {v};" for k, v in values.items()) + "\n}"
    return f"{root}\n\nbody {{ font-family: {text.family}; }}\n{style.css}"


def stylesheet(style: Style, color: str = "") -> str:
    """Feuille complète : polices, socle réglé, caractère du style."""
    from .site_socle import _ROOT, _VAR, contrast, dress

    base = dress(custom(style, color).split("\n\n", 1)[0])
    # Le caractère vient d'ici, pas d'un modèle : ses règles sur les classes du socle sont voulues.
    character = custom(style, color).split("\n\n", 1)[1]
    # Sur une photo assombrie, un bouton de couleur sombre disparaît : il devient clair.
    accent = rgb(dict(_VAR.findall(_ROOT.search(base).group(1)))["--accent"])
    if style.hero != "partagee" and contrast(accent, (14, 15, 18)) < 3:
        character += "\n.accroche.photo .bouton:not(.clair) { background: rgb(255, 255, 255); color: rgb(22, 23, 28); }"
    head, _, rest = base.partition("\n")
    faces = "\n".join(f.face for f in style.fonts)
    return f"{head}\n{faces}\n\n{rest.lstrip()}\n\n/* Style « {style.name} » */\n{character}\n"
