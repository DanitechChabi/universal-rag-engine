# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Description d'un site écrite par la personne (ADR-0111) : ce qu'elle a dit, et rien d'autre.

Le formulaire « Créer un site » envoie un message lisible, une information par ligne ::

    Crée un site web sur mesure :
    - Nom : Les Épis
    - Activité : boulangerie et pâtisserie
    - Téléphone : +229 01 97 00 00 00
    - Horaires : lundi à samedi 7h-20h ; dimanche fermé

Le même message tapé à la main fonctionne. Une demande libre (« un site pour ma boulangerie à Cotonou ») donne une
description plus courte : ce qui manque reste à compléter sur la page, jamais inventé.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, fields

DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_DAYS_EN = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
IMAGE = re.compile(r"\(\s*image\s+(p-[0-9a-f]{12})\s*\)", re.I)

# Libellé du formulaire (et ses variantes tapées à la main) : champ de la description.
_LABELS = {
    "nom": "name", "name": "name", "nom de l'entreprise": "name", "entreprise": "name",
    "activite": "activity", "metier": "activity", "business": "activity", "activity": "activity",
    "presentation": "about", "description": "about", "about": "about", "a propos": "about",
    "prestations": "offers", "services": "offers", "produits": "offers", "produits et services": "offers",
    "offre": "offers", "offers": "offers", "products and services": "offers",
    "atouts": "strengths", "strengths": "strengths", "points forts": "strengths",
    "ville": "city", "city": "city", "adresse": "address", "address": "address",
    "telephone": "phone", "tel": "phone", "phone": "phone",
    "courriel": "email", "e-mail": "email", "email": "email", "mail": "email",
    "horaires": "hours", "hours": "hours", "opening hours": "hours",
    "reseaux": "links", "reseaux sociaux": "links", "social media": "links",
    "style": "style", "couleur": "color", "color": "color", "colour": "color",
    "langue": "language", "language": "language",
    "mes photos": "photos", "my photos": "photos", "logo": "logo",
    "adresse du site": "domain", "nom de domaine": "domain", "website address": "domain",
    "fuseau horaire": "timezone", "time zone": "timezone",
    "documents": "documents",
    "immatriculation": "registration", "registration number": "registration",
    "responsable": "publisher", "publisher": "publisher", "forme juridique": "legal_form", "legal form": "legal_form",
    "hebergeur": "host", "hosting provider": "host",
    # Champs laissés à compléter sur la page, tels qu'ils y sont écrits.
    "numero d'immatriculation": "registration", "responsable de la publication": "publisher",
    "nom et adresse de l'hebergeur": "host", "name and address of the hosting provider": "host",
}  # fmt: skip
_START = re.compile(
    r"\s*(?:cr[ée]e[rz]?|fai[st]|faites|g[ée]n[èe]re[rz]?|construi[st]|create|build|make)\b[^\n]*\b(?:site|website)\b"
    r"[^\n:]*:[ \t]*$",
    re.I,
)
_LINE = re.compile(r"\s*[-•*]\s*([^:\n]{2,40}?)\s*:\s*(.*)$")
_OWN = re.compile(
    r"\b(?:mon|ma|mes|notre|nos|my|our)\s+(?:propre\s+|petite?\s+|nouve(?:au|lle)\s+|small\s+|new\s+)?"
    r"(?!documents?\b|dossiers?\b|fichiers?\b|donn[ée]es\b|files?\b|r[èe]glement|proc[ée]dures?\b|contrats?\b"
    r"|rapports?\b|archives?\b)[a-zà-ÿ'’-]{3,}",
    re.I,
)
_FROM_DOCUMENTS = re.compile(
    r"\b(?:à partir|d'après|en utilisant|from|based on|using)\b[^.\n]{0,40}"
    r"\b(?:documents?|dossiers?|fichiers?|files?)\b",
    re.I,
)
_PHONE = re.compile(r"(?<![\w.,-])\+?\d(?:[ .\-()]?\d){7,14}(?![\w-])")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")


def _flat(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().lower()


@dataclass
class Brief:
    name: str = ""
    activity: str = ""
    about: str = ""
    offers: str = ""
    strengths: str = ""
    city: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    hours: str = ""
    links: str = ""
    style: str = ""
    color: str = ""
    language: str = ""
    photos: str = ""
    logo: str = ""
    domain: str = ""
    timezone: str = ""
    documents: str = ""
    registration: str = ""
    publisher: str = ""
    legal_form: str = ""
    host: str = ""
    free: str = field(default="", repr=False)  # demande libre, sans formulaire

    @property
    def lang(self) -> str:
        said = _flat(self.language)
        return "en" if said.startswith(("en", "ang")) else "fr"

    @property
    def subject(self) -> str:
        """Ce que les photos doivent illustrer, le métier d'abord."""
        # La présentation parle aussi des clients (« nous aidons les commerçants ») : elle ne sert que faute de mieux.
        return ". ".join(x for x in (self.activity or self.free, self.offers or self.about[:400]) if x)

    @property
    def own_words(self) -> str:
        """Tout ce que la personne a écrit : la seule source des faits du site, avec ses documents."""
        return "\n".join(
            str(getattr(self, f.name)) for f in fields(self) if f.name not in _SETTINGS and getattr(self, f.name)
        )

    @property
    def facts(self) -> str:
        """Ce qui parle de l'activité. « 12 rue des Manguiers » ne prouve pas « une équipe de 12 personnes » : les
        coordonnées n'y sont pas."""
        said = "\n".join(x for x in (self.name, self.activity, self.about, self.offers, self.strengths, self.free) if x)
        for private in (self.phone, self.email):
            said = said.replace(private, " ") if private else said
        return said

    @property
    def with_documents(self) -> bool:
        return _flat(self.documents).startswith(("oui", "yes", "s'appuyer", "mes"))

    @property
    def own_photos(self) -> list[tuple[str, str]]:
        """Photos envoyées par la personne : (identifiant, ce qu'elle en dit)."""
        return _images(self.photos)

    @property
    def own_logo(self) -> str:
        found = _images(self.logo)
        return found[0][0] if found else ""

    @property
    def site_url(self) -> str:
        host = re.sub(r"^https?://", "", self.domain.strip(), flags=re.I).strip("/").lower()
        return f"https://{host}" if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[\w./-]*)?", host) else ""

    @property
    def week(self) -> list[list[tuple[str, str]]] | None:
        return opening(self.hours)

    @property
    def social(self) -> list[tuple[str, str]]:
        """Comptes de l'organisation : (nom affiché, adresse). Seule une adresse complète devient un lien."""
        out = []
        for raw in re.findall(r"(?:https?://|www\.)[^\s;,]+", self.links):
            url = raw if raw.startswith("http") else f"https://{raw}"
            url = url.rstrip(".)")
            host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", url).split("/")[0])
            out.append((_NETWORKS.get(host.removeprefix("fr.").removeprefix("fr-fr."), host), url))
        return out[:6]

    def data(self) -> dict[str, str]:
        return {f.name: v for f in fields(self) if (v := getattr(self, f.name)) and f.name != "free"}


_SETTINGS = {"style", "color", "language", "photos", "logo", "timezone", "documents"}
_NETWORKS = {
    "facebook.com": "Facebook", "instagram.com": "Instagram", "linkedin.com": "LinkedIn", "youtube.com": "YouTube",
    "x.com": "X", "twitter.com": "X", "tiktok.com": "TikTok",
}  # fmt: skip


def _images(text: str) -> list[tuple[str, str]]:
    out = []
    for piece in text.split(";"):
        if m := IMAGE.search(piece):
            out.append((m.group(1).lower(), re.sub(r"\s+", " ", IMAGE.sub("", piece)).strip(" -,.")[:160]))
    return out


def read(question: str) -> Brief | None:
    """Description structurée, ou ``None`` : la demande n'en est pas une."""
    lines = question.replace("\r", "").split("\n")
    start = next((i for i, x in enumerate(lines) if x.strip()), 0)
    if not lines or not _START.match(lines[start]):
        return None
    values: dict[str, list[str]] = {}
    current = None
    for line in lines[start + 1 :]:
        m = _LINE.match(line)
        name = _LABELS.get(_flat(m.group(1))) if m else None
        if name:
            current = name
            values.setdefault(name, []).append(m.group(2).strip())
        elif current and line.strip():  # suite d'une présentation sur plusieurs lignes
            values[current].append(line.strip())
    clean = {k: _tidy("\n".join(x for x in v if x)) for k, v in values.items()}
    if not (clean.get("activity") or clean.get("about") or clean.get("name")):
        return None
    return Brief(**{k: v[:4000] for k, v in clean.items()})


_COMPLETES = re.compile(r"\s*(?:compl[eè]te|fill in|complete)\w*\b[^\n]*\bsite\b[^\n]*:\s*$", re.I)


def completed(question: str) -> dict[str, str]:
    """« Complète le site :\\n- téléphone : +229 … » : champs de la description à remplir, ou rien si une ligne n'en
    est pas un."""
    lines = [x for x in question.replace("\r", "").split("\n") if x.strip()]
    if len(lines) < 2 or not _COMPLETES.match(lines[0]):
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        m = _LINE.match(line)
        name = _LABELS.get(_flat(m.group(1))) if m else None
        if not name or name in _SETTINGS - {"timezone", "logo"} or not m.group(2).strip():
            return {}
        out[name] = _tidy(m.group(2))[:600]
    return out


def describes(question: str) -> bool:
    """« Un site pour ma boulangerie » : la personne décrit son activité, pas un document à mettre en page."""
    return bool(_OWN.search(question)) and not _FROM_DOCUMENTS.search(question)


def from_words(question: str) -> Brief:
    """Demande libre : le téléphone et le courriel se reconnaissent, le reste est lu par le modèle."""
    phone, email = _PHONE.search(question), _EMAIL.search(question)
    english = bool(re.search(r"\b(?:website|my|our|for|with|and)\b", question, re.I)) and not re.search(
        r"\b(?:un|une|le|la|pour|avec|mon|ma)\b", question, re.I
    )
    return Brief(
        phone=phone.group(0).strip() if phone else "",
        email=email.group(0) if email else "",
        language="English" if english else "",
        free=_tidy(question)[:4000],
    )


def _tidy(text: str) -> str:
    return "\n".join(re.sub(r"[ \t\u00a0\u202f]+", " ", x).strip() for x in text.split("\n")).strip()


_CLOSED = re.compile(r"\b(?:ferme|closed)\b")
_NONSTOP = re.compile(r"\b(?:24 ?h ?/? ?24|24/7|jour et nuit|non[- ]stop)\b")
_SPAN = re.compile(
    r"(\d{1,2})\s*(?:h|:|heures?)?\s*(\d{2})?\s*(am|pm)?\s*(?:-|–|a|to|au)\s*(\d{1,2})\s*(?:h|:|heures?)?\s*(\d{2})?\s*(am|pm)?"
)


def _clock(hour: str, minute: str | None, half: str | None) -> str | None:
    h, m = int(hour), int(minute or 0)
    if half == "pm" and h < 12:
        h += 12
    if half == "am" and h == 12:
        h = 0
    return f"{h:02d}:{m:02d}" if h <= 24 and m < 60 else None


def opening(text: str) -> list[list[tuple[str, str]]] | None:
    """« lundi à vendredi 8h-12h et 14h-18h ; samedi 9h-13h » : plages de chaque jour, du lundi au dimanche.

    ``None`` si une partie ne se comprend pas : la page montre alors le texte tel qu'il a été écrit."""
    week: list[list[tuple[str, str]] | None] = [None] * 7
    pieces = [p for p in re.split(r"[;\n]", _flat_lines(text)) if p.strip()]
    if not pieces:
        return None
    for piece in pieces:
        found = [(m.start(), m.end(), _day(m.group(1))) for m in re.finditer(r"\b(" + _NAMES + r")\b", piece)]
        days: set[int] = set()
        if re.search(r"\b(?:tous les jours|7 ?j ?/? ?7|every day|daily)\b", piece):
            days = set(range(7))
        for k, (_, end, day) in enumerate(found):
            days.add(day)
            if k + 1 < len(found) and re.fullmatch(r"\s*(?:-|–|a|au|to)\s*", piece[end : found[k + 1][0]]):
                last = found[k + 1][2]
                days |= {(day + i) % 7 for i in range((last - day) % 7 + 1)}
        if not days:
            return None
        rest = piece[max((e for _, e, _ in found), default=0) :]
        if _CLOSED.search(piece):
            spans = []
        elif _NONSTOP.search(piece):
            spans = [("00:00", "24:00")]
        else:
            spans = [(_clock(*m.groups()[:3]), _clock(*m.groups()[3:])) for m in _SPAN.finditer(rest)]
            if not spans or any(a is None or b is None or (a >= b and b != "00:00") for a, b in spans):
                return None
        for d in days:
            week[d] = [(a, "24:00" if b == "00:00" else b) for a, b in spans]
    return [w or [] for w in week]


_SHORT = {
    "lun": 0, "mar": 1, "mer": 2, "jeu": 3, "ven": 4, "sam": 5, "dim": 6,
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}  # fmt: skip
_NAMES = "|".join(sorted((*DAYS, *_DAYS_EN, *_SHORT), key=len, reverse=True))


def _day(name: str) -> int:
    return _SHORT[name[:3]]


def _flat_lines(text: str) -> str:
    return "\n".join(_flat(x) for x in text.split("\n"))
