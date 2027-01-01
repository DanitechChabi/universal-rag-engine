# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Page d'un site sur mesure (ADR-0111), écrite à partir d'un contenu structuré.

L'IA rédige les textes et choisit les photos ; la page, elle, est construite ici : en-tête, menu, coordonnées,
horaires, formulaire, pied de page et mentions sont les mêmes à chaque fois, complets et vérifiés. Un modèle ne peut
donc ni oublier le bouton d'appel, ni changer un numéro de téléphone, ni laisser une balise ouverte.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from html import escape
from urllib.parse import quote_plus

from .atelier import CodeFile
from .phototheque import Photo
from .site_brief import DAYS, Brief, _flat
from .site_socle import enliven
from .site_styles import Style, stylesheet

TEXTS = {
    "fr": {
        "skip": "Aller au contenu", "menu": "Menu", "call": "Appeler", "write": "Écrire", "way": "Itinéraire",
        "contact": "Contact", "hours": "Horaires", "address": "Adresse", "phone": "Téléphone", "email": "Courriel",
        "see_way": "Voir l'itinéraire", "contact_title": "Nous contacter", "name": "Votre nom",
        "reach": "Votre téléphone ou votre courriel", "message": "Votre message", "send": "Préparer le message",
        "sent": "Votre messagerie s'ouvre avec le message prêt à partir. Si rien ne s'ouvre, écrivez à",
        "how": "Le bouton ouvre votre messagerie avec le message rempli. Rien n'est enregistré sur ce site.",
        "object": "Message envoyé depuis le site", "closed": "Fermé", "open_now": "Ouvert jusqu'à %",
        "opens": "Fermé pour l'instant, ouverture à %", "closed_now": "Fermé en ce moment",
        "legal": "Mentions légales", "privacy": "Confidentialité", "follow": "Suivre", "back": "Retour au site",
        "home": "Accueil", "all_day": "24 h sur 24", "gallery": "En images", "enlarge": "Agrandir la photo",
        "days": [d.capitalize() for d in DAYS],
    },
    "en": {
        "skip": "Skip to content", "menu": "Menu", "call": "Call", "write": "Email", "way": "Directions",
        "contact": "Contact", "hours": "Opening hours", "address": "Address", "phone": "Phone", "email": "Email",
        "see_way": "Get directions", "contact_title": "Contact us", "name": "Your name",
        "reach": "Your phone number or email", "message": "Your message", "send": "Prepare the message",
        "sent": "Your mail app opens with the message ready to send. If nothing opens, write to",
        "how": "The button opens your mail app with the message filled in. Nothing is stored on this site.",
        "object": "Message from the website", "closed": "Closed", "open_now": "Open until %",
        "opens": "Closed for now, opens at %", "closed_now": "Closed right now",
        "legal": "Legal notice", "privacy": "Privacy", "follow": "Follow", "back": "Back to the site",
        "home": "Home", "all_day": "24 hours", "gallery": "In pictures", "enlarge": "Enlarge the photo",
        "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    },
}  # fmt: skip
LEGAL, PRIVACY = "mentions-legales.html", "confidentialite.html"
KINDS = ("cartes", "recit", "etapes", "tarifs", "galerie", "questions", "chiffres", "bandeau")

_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" \
stroke-linejoin="round" aria-hidden="true">{}</svg>'
ICONS = {
    "phone": '<path d="M6.5 3.5h3l1.6 4.2-2 1.5a12.5 12.5 0 0 0 5.7 5.7l1.5-2 4.2 1.6v3a2 2 0 0 1-2.2 2A16.8 16.8 0 0 1 '
    '4.5 5.7a2 2 0 0 1 2-2.2z"/>',
    "email": '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="m4.5 7.5 7.5 6 7.5-6"/>',
    "address": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.4"/>',
    "hours": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.2V12l3.2 2"/>',
}


@dataclass
class Picture:
    """Photo utilisable sur la page : de la photothèque, ou envoyée par la personne."""

    id: str
    alt: str
    width: int = 0
    height: int = 0
    tint: str = ""
    focus: str = "50% 50%"
    own: bool = False
    credit: str = ""

    @property
    def file(self) -> str:
        return f"images/{self.id}.webp"

    @property
    def wide(self) -> bool:
        return self.width >= 1200 and self.width >= 1.3 * self.height if self.width else True

    @classmethod
    def of(cls, p: Photo, lang: str) -> Picture:
        alt = p.alt_en if lang == "en" else p.alt
        return cls(p.id, alt, p.width, p.height, p.tint, p.focus, credit=f"{p.author}, {p.licence}")


@dataclass
class Content:
    """Ce que l'IA a rédigé, relu : seulement des champs connus, des photos qui existent, une seule fois chacune."""

    title: str = ""
    description: str = ""
    hero: dict = field(default_factory=dict)
    sections: list[dict] = field(default_factory=list)
    contact: dict = field(default_factory=dict)


def parse(answer: str) -> dict | None:
    """Objet JSON d'une réponse de modèle, même entouré de texte ou coupé avant la fin."""
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", answer.strip())
    start = text.find("{")
    if start < 0:
        return None
    text = text[start:]
    try:
        found, _ = json.JSONDecoder(strict=False).raw_decode(text)
        return found if isinstance(found, dict) else None
    except json.JSONDecodeError:
        return _mended(text)


def _mended(text: str) -> dict | None:
    """Réponse coupée : ce qui est complet est gardé (dernière section entière, guillemets et crochets refermés)."""
    stack: list[str] = []
    inside = escaped = False
    cuts: list[tuple[int, str]] = []  # fins possibles : après une valeur complète
    for i, c in enumerate(text):
        if inside:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                inside = False
            continue
        if c == '"':
            inside = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]":
            if not stack or stack.pop() != c:
                break
            cuts.append((i + 1, "".join(reversed(stack))))
    for end, closing in reversed(cuts[-40:]):
        try:
            found = json.loads(re.sub(r",\s*([}\]])", r"\1", text[:end] + closing), strict=False)
        except json.JSONDecodeError:
            continue
        if isinstance(found, dict) and (found.get("accroche") or found.get("sections")):
            return found
    return None


_TAGS = re.compile(r"</?[a-z][^>]*>", re.I)


def _said(value: object, limit: int = 600) -> str:
    """Texte simple : ni balise, ni mise en forme Markdown, ni tiret long (signe d'écriture automatique)."""
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        return ""
    text = _TAGS.sub("", str(value))
    text = re.sub(r"\*\*?|__|`|^#+\s*", "", text)
    text = re.sub(r"\s+—\s+|—", ", ", text) if "—" in text else text
    text = re.sub(r"[\u2010\u2011]", "-", text)  # trait d'union insécable : absent de plusieurs polices
    text = re.sub(r"\s+", " ", text).strip()
    # Espaces insécables : « 9 000 FCFA » et « Quand ? » ne se coupent pas en fin de ligne.
    text = re.sub(r"(?<=\d) (?=\d{3}\b)|(?<=\d) (?=(?:F ?CFA|FCFA|CFA|XOF|€|%|h\b|kg\b|km\b))", "\u00a0", text)
    text = re.sub(r" (?=[:;?!»])|(?<=«) ", "\u00a0", text)
    if len(text) > limit:
        cut = text[:limit].rsplit(". ", 1)[0]
        text = cut + ("." if not cut.endswith(".") else "") if len(cut) > limit / 2 else text[:limit].rsplit(" ", 1)[0]
    return text


def tidy(raw: dict | None, brief: Brief, pictures: dict[str, Picture]) -> Content:
    raw = raw if isinstance(raw, dict) else {}
    used: set[str] = set()

    def picture(value: object) -> str:
        name = re.sub(r"^images/|\.\w+$", "", str(value or "").strip())
        if name in pictures and name not in used:
            used.add(name)
            return name
        return ""

    hero = raw.get("accroche") if isinstance(raw.get("accroche"), dict) else {}
    out = Content(
        _said(raw.get("titre"), 70),
        _said(raw.get("description"), 170),
        {
            "surtitre": _said(hero.get("surtitre"), 60),
            "titre": _said(hero.get("titre"), 90),
            "chapeau": _said(hero.get("chapeau"), 260),
            "bouton": _said(hero.get("bouton"), 34),
            "photo": picture(hero.get("photo")),
        },
    )
    if not out.hero["photo"] and pictures:
        # Une photo de la personne d'abord, sinon la plus parlante des grandes.
        best = sorted(pictures.values(), key=lambda p: (not p.own, not p.wide))
        out.hero["photo"] = picture(best[0].id)
    for s in raw.get("sections") if isinstance(raw.get("sections"), list) else []:
        if not isinstance(s, dict) or s.get("type") not in KINDS or len(out.sections) >= 9:
            continue
        kind = s["type"]
        section = {
            "type": kind,
            "menu": _said(s.get("menu"), 22),
            "titre": _said(s.get("titre"), 90),
            "intro": _said(s.get("intro") or (s.get("texte") if kind == "bandeau" else ""), 320),
        }
        items = (
            [x for x in s.get("elements") or [] if isinstance(x, dict)] if isinstance(s.get("elements"), list) else []
        )
        if kind == "recit":
            texts = s.get("paragraphes") if isinstance(s.get("paragraphes"), list) else [s.get("texte")]
            section["paragraphes"] = [t for x in texts[:4] if (t := _said(x, 700))]
            points = s.get("points") if isinstance(s.get("points"), list) else []
            section["points"] = [t for x in points[:6] if (t := _said(x, 140))]
            section["photo"] = picture(s.get("photo"))
            keep = bool(section["paragraphes"] or section["points"])
        elif kind == "galerie":
            names = s.get("photos") if isinstance(s.get("photos"), list) else []
            section["photos"] = [n for x in names[:9] if (n := picture(x))]
            keep = len(section["photos"]) >= 3
            if not keep:
                used -= set(section["photos"])
        elif kind == "bandeau":
            section["bouton"] = _said(s.get("bouton"), 34)
            section["photo"] = picture(s.get("photo"))
            keep = bool(section["titre"])
        elif kind == "chiffres":
            section["elements"] = [
                {"valeur": v, "libelle": t}
                for x in items[:4]
                if (v := _said(x.get("valeur"), 18)) and (t := _said(x.get("libelle"), 90))
            ]
            keep = len(section["elements"]) >= 2
        else:
            section["elements"] = [
                {"titre": t, "texte": _said(x.get("texte"), 420), "prix": _said(x.get("prix"), 40),
                 "etiquette": _said(x.get("etiquette"), 30), "photo": picture(x.get("photo")) if kind == "cartes" else ""}
                for x in items[:24 if kind == "tarifs" else 9]
                if (t := _said(x.get("titre"), 120))
            ]  # fmt: skip
            if kind == "questions":
                section["elements"] = [e for e in section["elements"] if e["texte"]]
            keep = len(section["elements"]) >= (1 if kind == "tarifs" else 2)
            # Trois cartes avec photo et une sans : la rangée paraît cassée. Toutes, ou aucune.
            if kind == "cartes" and not all(e["photo"] for e in section["elements"]):
                used -= {e["photo"] for e in section["elements"]}
                for e in section["elements"]:
                    e["photo"] = ""
        if keep:
            out.sections.append(section)
    contact = raw.get("contact") if isinstance(raw.get("contact"), dict) else {}
    out.contact = {"titre": _said(contact.get("titre"), 90), "texte": _said(contact.get("texte"), 320)}
    return out


def place_own(raw: dict, brief: Brief, pictures: dict[str, Picture]) -> dict:
    """À la création, toutes les photos de la personne servent, même celles que l'IA a laissées de côté : en haut de
    la page, dans un récit, puis dans « En images »."""
    raw = {**raw, "accroche": {**(raw.get("accroche") if isinstance(raw.get("accroche"), dict) else {})}}
    raw["sections"] = [dict(s) for s in raw.get("sections") or [] if isinstance(s, dict)]
    # « Notre environnement » illustré par la photothèque montrerait un lieu qui n'est pas le sien.
    raw["sections"] = [
        s for s in raw["sections"] if s.get("type") != "galerie"
        or any((p := pictures.get(str(n))) and p.own for n in s.get("photos") or [])
    ]  # fmt: skip
    said = repr(raw)
    left = [n for n, p in pictures.items() if p.own and not re.search(rf"\b{re.escape(n)}\b", said)]

    def mine(name: object) -> bool:
        return bool((p := pictures.get(str(name or ""))) and p.own)

    if left and not mine(raw["accroche"].get("photo")):
        raw["accroche"]["photo"] = left.pop(next((i for i, n in enumerate(left) if pictures[n].wide), 0))
    for s in raw["sections"]:
        if left and s.get("type") == "recit" and not mine(s.get("photo")):
            s["photo"] = left.pop(0)
    if not left:
        return raw
    gallery = next((s for s in raw["sections"] if s.get("type") == "galerie"), None)
    if gallery is None:
        title = TITLES[brief.lang]["gallery"]
        gallery = {"type": "galerie", "menu": title, "titre": title, "photos": []}
        ends = [i for i, s in enumerate(raw["sections"]) if s.get("type") in ("questions", "bandeau")]
        raw["sections"].insert(ends[0] if ends else len(raw["sections"]), gallery)
        spare = [n for n, p in pictures.items() if not p.own and not re.search(rf"\b{re.escape(n)}\b", repr(raw))]
    else:
        spare = []
    shown = gallery.get("photos") if isinstance(gallery.get("photos"), list) else []
    # Une galerie tient à partir de trois images : la photothèque complète celles de la personne.
    gallery["photos"] = (left + shown + spare[: max(0, 3 - len(left) - len(shown))])[:9]
    return raw


def name_menu(raw: dict) -> dict:
    """À la création, un menu qui se lit : l'IA y met parfois un nom technique (« qui », « process »), alors que le
    titre de la section, s'il est court, dit la même chose à un visiteur."""
    sections = []
    for s in raw.get("sections") or []:
        if isinstance(s, dict) and (word := _said(s.get("menu"), 22)):
            title = _said(s.get("titre"), 90)
            if word[0].islower() or (len(word) <= 3 and not word.isupper()) or word.lower() in ("process", "processus"):
                word = title if title and len(title) <= 22 else word[:1].upper() + word[1:]
            s = {**s, "menu": word}
        sections.append(s)
    return {**raw, "sections": sections}


def place_offers(raw: dict, brief: Brief) -> dict:
    """À la création, chaque prestation donnée est nommée sur la page : l'IA en choisit volontiers quatre sur six, et
    la personne découvre plus tard que son site oublie une partie de son métier."""

    def stems(text: str) -> set[str]:
        return {w[:6] for w in re.findall(r"[^\W_]{4,}", _flat(text))}

    sections = [s for s in raw.get("sections") or [] if isinstance(s, dict)]
    told: list[str] = []
    for s in sections:
        if s.get("type") not in ("cartes", "tarifs", "recit"):
            continue  # citée au passage dans une étape, une prestation n'est pas présentée
        told += [str(s.get("titre") or ""), str(s.get("intro") or "")]
        told += [str(x) for k in ("paragraphes", "points") for x in s.get(k) or []]
        told += [f"{e.get('titre')} {e.get('texte')}" for e in s.get("elements") or [] if isinstance(e, dict)]
    known = [stems(t) for t in told]
    left = [
        o for o in pieces(brief.offers) if (w := stems(o["titre"])) and not any(len(w & k) * 2 > len(w) for k in known)
    ]
    if not left:
        return raw
    prices = next((s for s in sections if s.get("type") == "tarifs" and isinstance(s.get("elements"), list)), None)
    cards = next((s for s in sections if s.get("type") == "cartes"), None)
    names = ", ".join(o["titre"] + (f" ({o['prix']})" if o["prix"] else "") for o in left)
    also = f"{TITLES[brief.lang]['also']}{names}."
    intro = f"{cards.get('intro') or ''} {also}".strip() if cards else ""
    if prices is not None:
        prices["elements"] = [*prices["elements"], *left]
    elif intro and len(intro) <= 320:
        cards["intro"] = intro
    else:
        title = TITLES[brief.lang]["others" if cards else "offers"]
        sections.insert(sections.index(cards) + 1 if cards else 0, {"type": "tarifs", "titre": title, "elements": left})
    return {**raw, "sections": sections}


def _short(text: str, limit: int) -> str:
    """Texte ramené à une longueur : à la fin d'une phrase si possible, sinon à la fin d'un mot, jamais au milieu."""
    if len(text) <= limit:
        return text
    cut = text[: limit + 1]
    if (end := max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))) > limit // 3:
        return cut[: end + 1]
    return cut[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def fallback(brief: Brief, pictures: dict[str, Picture] | None = None) -> dict:
    """Contenu tiré de la seule description, quand l'IA n'a rien rendu d'utilisable : un site simple, exact, illustré
    par les photos les plus proches du métier."""
    about = [p for p in brief.about.split("\n") if p.strip()]
    trade = brief.activity[:1].upper() + brief.activity[1:]
    left = list((pictures or {}).values())
    hero = min(left, key=lambda p: (not p.own, not p.wide), default=None)
    others = iter([p.id for p in left if p is not hero])
    sections = []
    if offers := pieces(brief.offers):
        sections.append({"type": "tarifs", "titre": TITLES[brief.lang]["offers"], "elements": offers})
    if about:
        sections.append({"type": "recit", "titre": TITLES[brief.lang]["about"], "paragraphes": about[:4],
                         "photo": next(others, "")})  # fmt: skip
    if points := [x["titre"] for x in pieces(brief.strengths)]:
        sections.append({"type": "recit", "titre": TITLES[brief.lang]["strengths"], "points": points,
                         "photo": next(others, "")})  # fmt: skip
    return {
        "titre": " · ".join(x for x in (brief.name, trade) if x),
        "description": _short(about[0] if about else trade, 160),
        "accroche": {"surtitre": brief.city, "titre": trade or brief.name, "chapeau": about[0] if about else "",
                     "photo": hero.id if hero else ""},
        "sections": sections,
    }  # fmt: skip


TITLES = {
    "fr": {
        "offers": "Nos prestations",
        "about": "Qui nous sommes",
        "strengths": "Pourquoi nous choisir",
        "gallery": "En images",
        "also": "Également\u00a0: ",
        "others": "Nos autres prestations",
    },
    "en": {
        "offers": "What we offer",
        "about": "About us",
        "strengths": "Why choose us",
        "gallery": "Pictures",
        "also": "Also: ",
        "others": "Other services",
    },
}
_PRICE = re.compile(
    r"[\s:,(-]*((?:à partir de |dès |from )?(?:[€$£]\s?)?\d[\d \u00a0\u202f.,]*\s?(?:F\s?CFA|FCFA|CFA|XOF|XAF|€|euros?|EUR|\$|£|GHS|NGN|₦)"
    r"(?:\s?(?:/|par|per|le|la|l')\s?[^\s;,)]+)?|[€$£₦]\s?\d[\d,.]*)\)?\s*$",
    re.I,
)


def pieces(text: str) -> list[dict]:
    """« Pain au levain 500 FCFA ; Gâteaux sur commande » : un élément par prestation, son prix à part."""
    out = []
    for x in re.split(r"[;\n]", text):
        x = re.sub(r"^\s*[-•*]\s*", "", x).strip(" .")
        if not x:
            continue
        price = ""
        if (m := _PRICE.search(x)) and m.start() > 2:
            x, price = x[: m.start()].strip(" :,-("), m.group(1).strip()
        name, _, more = x.partition(" : ")
        out.append({"titre": name[:1].upper() + name[1:], "texte": more, "prix": price})
    return out[:24]


# --- Écriture ----------------------------------------------------------------------------------------------


def slug(text: str) -> str:
    flat = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", flat).strip("-")[:32]


def initials(name: str) -> str:
    small = {"le", "la", "les", "de", "du", "des", "et", "l", "d", "the", "and", "of", "au", "aux", "chez", "à"}
    words = [w for w in re.findall(r"[^\W_]+", name) if w.lower() not in small]
    return "".join(w[0] for w in words[:2]).upper() or "•"


def digits(phone: str) -> str:
    return re.sub(r"[^\d+]", "", phone)


def _field(value: str, missing: str) -> str:
    return escape(value) if value else f"[[{missing}]]"


def _img(p: Picture, extra: str = "", eager: bool = False) -> str:
    size = f' width="{p.width}" height="{p.height}"' if p.width else ""
    focus = f' style="object-position: {p.focus}"' if p.focus != "50% 50%" else ""
    load = ' fetchpriority="high"' if eager else ' loading="lazy" decoding="async"'
    return f'<img{extra} src="{p.file}" alt="{escape(p.alt)}"{size}{focus}{load}>'


@dataclass
class Sheet:
    """Tout ce qu'il faut pour écrire la page."""

    brief: Brief
    content: Content
    style: Style
    pictures: dict[str, Picture]
    year: int

    @property
    def say(self) -> dict:
        return TEXTS[self.brief.lang]

    @property
    def name(self) -> str:
        return self.brief.name or "[[nom de l'entreprise]]"


def _hero(s: Sheet) -> str:
    h, say = s.content.hero, s.say
    p = s.pictures.get(h["photo"])
    title = escape(h["titre"] or s.brief.activity) or s.name
    texts = [f'<p class="surtitre">{escape(h["surtitre"])}</p>' if h["surtitre"] else "", f"<h1>{title}</h1>"]
    if h["chapeau"]:
        texts.append(f'<p class="chapeau">{escape(h["chapeau"])}</p>')
    first = next((x for x in s.content.sections if x["type"] in ("cartes", "tarifs", "recit")), None)
    actions = [f'<a class="bouton" href="#contact">{escape(h["bouton"] or say["contact_title"])}</a>']
    if first and first.get("ancre"):
        label = first["menu"] or first["titre"]
        actions.append(f'<a class="bouton clair" href="#{first["ancre"]}">{escape(label)}</a>')
    texts.append(f'<div class="actions">{"".join(actions)}</div>')
    texts = [t for t in texts if t]
    form = s.style.hero if p and p.wide else "partagee" if p else ""
    if not form:
        return '<section class="accroche pleine">\n  ' + "\n  ".join(texts) + "\n</section>"
    if form == "partagee":
        body = "\n    ".join(texts)
        return (
            f'<section class="accroche partagee">\n  <div>\n    {body}\n  </div>\n'
            f"  <figure>{_img(p, eager=True)}</figure>\n</section>"
        )
    kind = "photo centre" if form == "centre" else "photo"
    img = _img(p, ' class="fond"', True)
    return f'<section class="accroche {kind}">\n  {img}\n  ' + "\n  ".join(texts) + "\n</section>"


def _heading(x: dict) -> str:
    title = f"  <h2>{escape(x['titre'])}</h2>\n" if x["titre"] else ""
    return title + (f'  <p class="intro">{escape(x["intro"])}</p>\n' if x.get("intro") else "")


def _section(s: Sheet, x: dict, turn: int) -> str:
    kind, say = x["type"], s.say
    open_ = f'<section id="{x["ancre"]}"' + (' class="bandeau"' if kind == "bandeau" else "") + ">\n"
    if kind == "recit":
        p = s.pictures.get(x["photo"])
        words = "".join(f"    <p>{escape(t)}</p>\n" for t in x["paragraphes"])
        if x["points"]:
            items = "".join(f"      <li>{escape(t)}</li>\n" for t in x["points"])
            words += f'    <ul class="points">\n{items}    </ul>\n'
        title = f"    <h2>{escape(x['titre'])}</h2>\n" if x["titre"] else ""
        if not p:
            return f"{open_}{title}{words}</section>"
        side = "duo inverse" if turn % 2 else "duo"
        return (
            f'{open_}  <div class="{side}">\n    <div>\n{title}{words}    </div>\n'
            f"    <figure>{_img(p)}</figure>\n  </div>\n</section>"
        )
    if kind == "bandeau":
        p = s.pictures.get(x["photo"])
        back = f"  {_img(p, ' class="fond"')}\n" if p else ""
        button = escape(x["bouton"] or say["contact_title"])
        return (
            f"{open_}{back}{_heading(x).replace(' class="intro"', '')}"
            f'  <div class="actions"><a class="bouton" href="#contact">{button}</a></div>\n</section>'
        )
    head = _heading(x)
    if kind == "galerie":
        items = "".join(
            f'    <li><button type="button" aria-label="{escape(say["enlarge"])} : {escape(p.alt)}">{_img(p)}</button></li>\n'
            for n in x["photos"]
            if (p := s.pictures.get(n))
        )
        return f'{open_}{head}  <ul class="galerie">\n{items}  </ul>\n</section>'
    if kind == "cartes":
        cards = ""
        for e in x["elements"]:
            p = s.pictures.get(e["photo"])
            cards += '    <article class="carte">\n' + (f"      {_img(p)}\n" if p else "")
            cards += f'      <span class="etiquette">{escape(e["etiquette"])}</span>\n' if e["etiquette"] else ""
            cards += f"      <h3>{escape(e['titre'])}</h3>\n"
            cards += f"      <p>{escape(e['texte'])}</p>\n" if e["texte"] else ""
            cards += f'      <p class="prix">{escape(e["prix"])}</p>\n' if e["prix"] else ""
            cards += "    </article>\n"
        # Quatre cartes : deux rangées de deux, plutôt qu'une carte seule sur la seconde.
        rows = "cartes par-deux" if len(x["elements"]) == 4 else "cartes"
        return f'{open_}{head}  <div class="{rows}">\n{cards}  </div>\n</section>'
    if kind == "tarifs":
        items = "".join(
            f"    <li><span>{escape(e['titre'])}"
            + (f"<small>{escape(e['texte'])}</small>" if e["texte"] else "")
            + "</span>"
            + (f"<strong>{escape(e['prix'])}</strong>" if e["prix"] else "")
            + "</li>\n"
            for e in x["elements"]
        )
        return f'{open_}{head}  <ul class="tarifs">\n{items}  </ul>\n</section>'
    if kind == "etapes":
        items = "".join(
            f"    <li><h3>{escape(e['titre'])}</h3>"
            + (f"<p>{escape(e['texte'])}</p>" if e["texte"] else "")
            + "</li>\n"
            for e in x["elements"]
        )
        return f'{open_}{head}  <ol class="etapes">\n{items}  </ol>\n</section>'
    if kind == "questions":
        items = "".join(
            f"  <details>\n    <summary>{escape(e['titre'])}</summary>\n    <p>{escape(e['texte'])}</p>\n  </details>\n"
            for e in x["elements"]
        )
        return f"{open_}{head}{items}</section>"
    items = "".join(
        f"    <li><strong>{escape(e['valeur'])}</strong> {escape(e['libelle'])}</li>\n" for e in x["elements"]
    )
    return f'{open_}{head}  <ul class="chiffres">\n{items}  </ul>\n</section>'


def _place(b: Brief) -> str:
    return ", ".join(x for x in (b.address, b.city if b.city.lower() not in b.address.lower() else "") if x)


def way(b: Brief) -> str:
    """Itinéraire vers l'adresse : une carte libre, ouverte seulement si le visiteur le demande."""
    return f"https://www.openstreetmap.org/search?query={quote_plus(_place(b))}" if b.address else ""


def _hours_table(week: list[list[tuple[str, str]]], say: dict) -> str:
    rows = "".join(
        f'      <tr><th scope="row">{say["days"][i]}</th><td>{_day(day, say)}</td></tr>\n' for i, day in enumerate(week)
    )
    return f'    <table class="horaires">\n{rows}    </table>\n'


def _day(day: list[tuple[str, str]], say: dict) -> str:
    if not day:
        return say["closed"]
    if day == [("00:00", "24:00")]:
        return say["all_day"]
    clock = (
        (lambda t: t.replace(":", " h ").removesuffix(" 00").lstrip("0") or "0 h") if say["home"] == "Accueil" else str
    )
    return ", ".join(f"{clock(a)} – {clock(b)}" for a, b in day)


def _contact(s: Sheet) -> str:
    b, say = s.brief, s.say
    week = b.week
    lines = []
    if b.phone or not b.email:
        number = b.phone or "[[téléphone]]"
        href = digits(b.phone) if b.phone else "[[téléphone]]"
        lines.append(("phone", say["phone"], f'<a href="tel:{href}">{escape(number)}</a>'))
    if b.email:
        lines.append(("email", say["email"], f'<a href="mailto:{escape(b.email)}">{escape(b.email)}</a>'))
    if place := _place(b):
        link = f'<a href="{escape(way(b))}" target="_blank" rel="noopener">{say["see_way"]}</a>' if b.address else ""
        lines.append(("address", say["address"], f"<address>{escape(place)}</address>{link}"))
    else:
        lines.append(("address", say["address"], "<address>[[adresse]]</address>"))
    if b.hours and not week:
        lines.append(("hours", say["hours"], escape(b.hours).replace("\n", "<br>")))
    items = "".join(
        f"      <li>{_ICON.format(ICONS[k])}<div><b>{label}</b>{value}</div></li>\n" for k, label, value in lines
    )
    title = escape(s.content.contact.get("titre") or say["contact_title"])
    text = s.content.contact.get("texte")
    left = f"    <h2>{title}</h2>\n" + (f"    <p>{escape(text)}</p>\n" if text else "")
    left += f'    <ul class="coordonnees">\n{items}    </ul>\n'
    hours = ""
    if week:
        zone = (
            f' data-fuseau="{escape(b.timezone)}"' if re.fullmatch(r"[A-Za-z_]+(?:/[\w+-]+){1,2}", b.timezone) else ""
        )
        state = (
            f'    <p class="etat" data-semaine="{"|".join(",".join(f"{a}-{b}" for a, b in day) for day in week)}"{zone} '
            f'data-ouvert-texte="{say["open_now"]}" data-bientot-texte="{escape(say["opens"])}" '
            f'data-ferme-texte="{say["closed_now"]}" hidden></p>\n'
        )
        hours = f"    <h3>{say['hours']}</h3>\n{state}{_hours_table(week, say)}"
    if b.email:
        form = f"""    <form class="formulaire" action="mailto:{escape(b.email)}" method="post" enctype="text/plain" \
data-courriel="{escape(b.email)}" data-objet="{escape(say["object"])}" data-suite="{escape(say["sent"])} {escape(b.email)}.">
      <div><label for="message-nom">{say["name"]}</label>
        <input id="message-nom" name="nom" autocomplete="name" required></div>
      <div><label for="message-retour">{say["reach"]}</label>
        <input id="message-retour" name="retour" autocomplete="email" required></div>
      <div><label for="message-texte">{say["message"]}</label>
        <textarea id="message-texte" name="message" rows="5" required></textarea></div>
      <button type="submit">{say["send"]}</button>
      <p class="compte">{say["how"]}</p>
      <output class="resultat" for="message-nom message-retour message-texte"></output>
    </form>
"""
        right, left = form, left + hours
    else:
        right = hours
    if not right:
        return f'<section id="contact">\n{left}</section>'
    return f'<section id="contact">\n  <div class="deux">\n    <div>\n{left}    </div>\n    <div>\n{right}    </div>\n  </div>\n</section>'


def _header(s: Sheet, links: list[tuple[str, str]], home: str = "") -> str:
    b, say = s.brief, s.say
    mark = (
        f'<img src="images/{b.own_logo}.webp" alt="{escape(s.name)}">'
        if b.own_logo
        else f'<span class="monogramme" aria-hidden="true">{escape(initials(b.name))}</span><span>{escape(b.name) or s.name}</span>'
    )
    items = "".join(f'        <li><a href="{home}#{a}">{escape(t)}</a></li>\n' for a, t in links)
    call = f'\n    <a class="bouton" href="tel:{digits(b.phone)}">{say["call"]}</a>' if b.phone else ""
    return f"""  <header class="entete">
    <a class="marque" href="{home or "#haut"}">{mark}</a>
    <nav id="menu" aria-label="{say["menu"]}">
      <ul>
{items}      </ul>
    </nav>{call}
    <button class="menu-bouton" type="button" aria-expanded="false" aria-controls="menu" aria-label="{say["menu"]}"></button>
  </header>"""


def _footer(s: Sheet, links: list[tuple[str, str]], home: str = "") -> str:
    b, say = s.brief, s.say
    about = escape(s.content.description or b.activity)
    menu = "".join(f'        <li><a href="{home}#{a}">{escape(t)}</a></li>\n' for a, t in links)
    reach = [f'<a href="tel:{digits(b.phone)}">{escape(b.phone)}</a>'] if b.phone else []
    reach += [f'<a href="mailto:{escape(b.email)}">{escape(b.email)}</a>'] if b.email else []
    reach += [escape(p)] if (p := _place(b)) else []
    contact = "".join(f"        <li>{x}</li>\n" for x in reach)
    social = "".join(
        f'        <li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(n)}</a></li>\n'
        for n, url in b.social
    )
    columns = f"      <div><h2>{s.name if not b.name else escape(b.name)}</h2><p>{about}</p></div>\n"
    columns += f"      <div><h2>{say['menu']}</h2><ul>\n{menu}      </ul></div>\n"
    columns += f"      <div><h2>{say['contact']}</h2><ul>\n{contact}      </ul></div>\n" if contact else ""
    columns += f"      <div><h2>{say['follow']}</h2><ul>\n{social}      </ul></div>\n" if social else ""
    return f"""  <footer class="pied">
    <div class="colonnes">
{columns}    </div>
    <div class="mentions">
      <p>© {s.year} {escape(b.name) or s.name}</p>
      <a href="{LEGAL}">{say["legal"]}</a>
      <a href="{PRIVACY}">{say["privacy"]}</a>
    </div>
  </footer>"""


def _thumb_bar(s: Sheet) -> str:
    b, say = s.brief, s.say
    links = [("phone", f"tel:{digits(b.phone)}", say["call"])] if b.phone else []
    links += [("email", f"mailto:{escape(b.email)}", say["write"])] if b.email else []
    links += [("address", escape(way(b)), say["way"])] if b.address else []
    if not links:
        return ""
    items = "".join(f'    <a href="{href}">{_ICON.format(ICONS[k])}{t}</a>\n' for k, href, t in links)
    return f'  <nav class="appel" aria-label="{say["contact"]}">\n{items}  </nav>\n'


def _document(s: Sheet, title: str, description: str, body: str, index: bool = True) -> str:
    robots = "" if index else '\n  <meta name="robots" content="noindex, follow">'
    return f"""<!-- fichier : {{name}} -->
<!DOCTYPE html>
<html lang="{s.brief.lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <meta name="description" content="{escape(description)}">{robots}
  <link rel="stylesheet" href="style.css">
  <script src="script.js" defer></script>
</head>
<body id="haut">
  <a class="evitement" href="#contenu">{s.say["skip"]}</a>
{body}
</body>
</html>"""


def write(s: Sheet) -> list[CodeFile]:
    """Fichiers du site : page d'accueil, feuille de style, script, mentions légales, confidentialité."""
    taken = {"contact", "contenu", "haut", "menu"}
    for i, x in enumerate(s.content.sections):
        name = slug(x["menu"] or x["titre"]) or f"section-{i + 1}"
        while name in taken:
            name += "-2"
        taken.add(name)
        x["ancre"] = name
    say = s.say
    links = [
        (x["ancre"], x["menu"] or _short_label(x["titre"]))
        for x in s.content.sections
        if x["type"] != "bandeau" and (x["menu"] or x["titre"])
    ][:5]
    links.append(("contact", say["contact"]))
    turn, sections = 0, []
    for x in s.content.sections:
        sections.append(_section(s, x, turn))
        turn += x["type"] == "recit" and bool(x["photo"])
    main = "\n\n".join([_hero(s), *sections, _contact(s)])
    main = "\n".join(f"    {line}" if line else line for line in main.split("\n"))
    body = f'{_header(s, links)}\n\n  <main id="contenu">\n{main}\n  </main>\n\n{_footer(s, links)}\n{_thumb_bar(s)}'
    title = s.content.title or " · ".join(x for x in (s.brief.name, s.brief.activity) if x) or s.name
    if s.brief.name and s.brief.name.lower() not in title.lower():
        title = f"{title} | {s.brief.name}"
    page = _document(s, title, s.content.description or s.brief.activity or title, body.rstrip())
    files = {
        "index.html": page,
        "style.css": stylesheet(s.style, s.brief.color),
        "script.js": enliven("", page),
        LEGAL: _document(s, f"{say['legal']} | {s.name}", f"{say['legal']} : {s.name}", _legal(s, links), False),
        PRIVACY: _document(
            s, f"{say['privacy']} | {s.name}", f"{say['privacy']} : {s.name}", _privacy(s, links), False
        ),
    }
    kind = {"html": "html", "css": "css", "js": "javascript"}
    return [CodeFile(n, kind[n.rsplit(".", 1)[-1]], t.replace("{name}", n, 1).strip()) for n, t in files.items()]


def _short_label(title: str) -> str:
    return title if len(title) <= 22 else title[:22].rsplit(" ", 1)[0]


def _legal(s: Sheet, links: list[tuple[str, str]]) -> str:
    b, fr = s.brief, s.brief.lang == "fr"
    rows = [
        (("Nom ou raison sociale", "Name"), escape(b.name) or s.name),
        (("Forme juridique", "Legal form"), _field(b.legal_form, "forme juridique")),
        (("Adresse", "Address"), _field(_place(b), "adresse")),
        (("Téléphone", "Phone"), _field(b.phone, "téléphone")),
        (("Courriel", "Email"), _field(b.email, "courriel")),
        (("Numéro d'immatriculation", "Registration number"), _field(b.registration, "numéro d'immatriculation")),
        (("Responsable de la publication", "Publisher"), _field(b.publisher, "responsable de la publication")),
    ]
    items = "".join(f'      <tr><th scope="row">{k[0] if fr else k[1]}</th><td>{v}</td></tr>\n' for k, v in rows)
    credits = [p for p in s.pictures.values() if p.credit and p.file in _used(s)]
    photos = "".join(f"<li>{escape(p.alt)} ({escape(p.credit)})</li>" for p in credits)
    own = any(p.own and p.file in _used(s) for p in s.pictures.values())
    title = s.say["legal"]
    editor, hosting, content = (
        ("Éditeur du site", "Hébergement", "Textes et photos") if fr else ("Publisher", "Hosting", "Text and photos")
    )
    host = (
        f"Ce site est hébergé par {_field(b.host, 'nom et adresse de l’hébergeur')}."
        if fr
        else f"This site is hosted by {_field(b.host, 'name and address of the hosting provider')}."
    )
    rights = (
        f"Les textes{' et les photos de l’établissement' if own else ''} appartiennent à {escape(b.name) or s.name}. "
        "Ils ne peuvent pas être repris sans son accord."
        if fr
        else f"The text{' and the photos of the premises' if own else ''} belong to {escape(b.name) or s.name}. "
        "They may not be reused without permission."
    )
    free = (
        ("Photos d'illustration libres de droits (Creative Commons CC0) :" if fr else "Free stock photos (CC0):")
        if photos
        else ""
    )
    return _aside(
        s, links, title,
        f"""      <h2>{editor}</h2>
      <div class="tableau"><table>
{items}      </table></div>
      <h2>{hosting}</h2>
      <p>{host}</p>
      <h2>{content}</h2>
      <p>{rights}</p>
"""
        + (f"      <p>{free}</p>\n      <ul>{photos}</ul>\n" if photos else ""),
    )  # fmt: skip


def _privacy(s: Sheet, links: list[tuple[str, str]]) -> str:
    b, fr = s.brief, s.brief.lang == "fr"
    who = escape(b.name) or s.name
    mail = (
        f'<a href="mailto:{escape(b.email)}">{escape(b.email)}</a>' if b.email else (escape(b.phone) or "[[courriel]]")
    )
    if fr:
        parts = [
            ("En bref", "Ce site ne dépose aucun cookie, ne mesure pas votre visite et ne charge rien auprès d'un "
             "autre site. Il n'y a donc rien à accepter ni à refuser."),
            ("Quand vous nous écrivez", "Le formulaire prépare un message dans votre propre messagerie : rien n'est "
             "enregistré ici. Votre nom, vos coordonnées et votre message nous parviennent par courriel et servent "
             f"seulement à vous répondre. {who} ne les vend ni ne les cède à personne."
             if b.email else
             f"Les informations que vous donnez par téléphone servent seulement à vous répondre. {who} ne les vend ni "
             "ne les cède à personne."),
            ("Les liens vers d'autres sites", "La carte et les réseaux sociaux s'ouvrent seulement si vous touchez leur "
             "lien ; leurs propres règles s'appliquent alors."),
            ("Vos droits", f"Vous pouvez demander à voir, corriger ou effacer ce que vous nous avez transmis : {mail}."),
        ]  # fmt: skip
    else:
        parts = [
            ("In short", "This site sets no cookies, does not track your visit and loads nothing from other sites, so "
             "there is nothing to accept or refuse."),
            ("When you write to us", "The form prepares a message in your own mail app: nothing is stored here. Your "
             f"name, contact details and message reach us by email and are used only to answer you. {who} does not "
             "sell or pass them on."
             if b.email else
             f"What you tell us by phone is used only to answer you. {who} does not sell or pass it on."),
            ("Links to other sites", "The map and social networks open only if you tap their link; their own rules then "
             "apply."),
            ("Your rights", f"You can ask to see, correct or delete what you sent us: {mail}."),
        ]  # fmt: skip
    return _aside(s, links, s.say["privacy"], "".join(f"      <h2>{t}</h2>\n      <p>{p}</p>\n" for t, p in parts))


def _aside(s: Sheet, links: list[tuple[str, str]], title: str, inner: str) -> str:
    return (
        f'{_header(s, links, "index.html")}\n\n  <main id="contenu">\n    <section class="texte">\n      <h1>{title}</h1>\n'
        f'{inner}      <p><a href="index.html">{s.say["back"]}</a></p>\n    </section>\n  </main>\n\n'
        f"{_footer(s, links, 'index.html')}"
    )


def _used(s: Sheet) -> set[str]:
    names = {s.content.hero.get("photo")}
    for x in s.content.sections:
        names |= {x.get("photo"), *x.get("photos", ()), *(e.get("photo") for e in x.get("elements", ()))}
    return {f"images/{n}.webp" for n in names if n}


def photos_of(files: Iterable[CodeFile]) -> list[str]:
    """Photos appelées par les pages d'un site, dans l'ordre où elles apparaissent."""
    out: dict[str, None] = {}
    for f in files:
        if f.name.lower().endswith((".html", ".htm")):
            out |= dict.fromkeys(re.findall(r"\bsrc=\"images/([\w-]+)\.webp\"", f.text))
    return list(out)
