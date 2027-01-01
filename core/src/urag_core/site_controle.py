# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Contrôle avant ouverture » (ADR-0111) : ce qu'une personne du métier vérifie avant de mettre un site en ligne.

Chaque point est mesuré sur la page, jamais supposé : un numéro qui s'appelle d'un toucher, un contraste chiffré, un
poids en kilo-octets, une mention encore vide. Un point à corriger dit quoi faire et, quand c'est possible, le bouton
qui le corrige.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from html import unescape

from .atelier import PLACEHOLDER, CodeFile, doubtful_in, missing_targets, rgb
from .site_brief import Brief
from .site_finitions import description_of, title_of, variables
from .site_page import LEGAL, PRIVACY, photos_of
from .site_redaction import _flat
from .site_socle import contrast

GOOD, LOOK, TODO = "bon", "a_voir", "a_faire"
GROUPS = ("Contenu", "Contact", "Images", "Moteurs de recherche", "Lecture et accessibilité", "Technique", "Légal")
# Formules qui trahissent un texte écrit par une machine ou recopié d'un modèle.
CLICHES = re.compile(
    r"n['’ ]h[ée]sitez pas|solutions? (?:innovantes?|sur[- ]mesure|cl[ée]s? en main)|plong(?:ez|er) dans|savoir-faire "
    r"unique|exp[ée]rience (?:unique|inoubliable)|(?:véritable|vrai) (?:passion|d[ée]lice)|au c[œoe]+ur de|[ée]quipe "
    r"(?:dynamique|passionn[ée]e)|sublime[rz]?|incontournable|une qualit[ée] irr[ée]prochable|tir(?:er|ez) parti"
    r"|crucial|allie (?:tradition|qualit[ée])|look no further|unlock|elevate your|seamless|tailored solutions",
    re.I,
)


@dataclass
class Check:
    id: str
    group: str
    title: str
    state: str
    detail: str = ""
    action: str = ""  # « completer », « verifier », « photos », « retoucher », « demander »
    items: list[str] = field(default_factory=list)
    ask: str = ""  # demande prête à envoyer

    def data(self) -> dict:
        return {
            "id": self.id, "groupe": self.group, "titre": self.title, "etat": self.state, "detail": self.detail,
            "action": self.action or None, "elements": self.items, "demande": self.ask or None,
        }  # fmt: skip


def _texts(page: str) -> list[str]:
    main = re.search(r"<main\b[\s\S]*</main>", page)
    body = re.sub(r"<(script|style|svg)\b[\s\S]*?</\1>", " ", main.group(0) if main else page)
    found = re.findall(r"<(?:p|li|h[1-4]|summary|small|strong|span)\b[^>]*>([^<]{2,})", body)
    return [re.sub(r"\s+", " ", unescape(x)).strip() for x in found]


def _ratio(css: str, ink: str, ground: str) -> float | None:
    values = variables(css)
    a, b = rgb(values.get(ink, "")), rgb(values.get(ground, ""))
    return contrast(a, b) if a and b else None


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def review(files: Iterable[CodeFile], brief: Brief, weigh: Callable[[str], int], own: set[str]) -> list[Check]:
    """Points contrôlés, dans l'ordre de lecture. ``weigh`` donne le poids d'une photo ou d'une police (octets) ;
    ``own`` : photos envoyées par la personne."""
    files = list(files)
    texts = {f.name: f.text for f in files}
    page = texts.get("index.html") or next((t for n, t in texts.items() if n.endswith((".html", ".htm"))), "")
    css = "\n".join(t for n, t in texts.items() if n.endswith(".css"))
    legal = texts.get(LEGAL, "")
    out: list[Check] = []

    def add(name: str, group: int, state: str, title: str, detail: str = "", **more) -> None:
        out.append(Check(name, GROUPS[group], title, state, detail, **more))

    # Contenu
    blanks = list(dict.fromkeys(PLACEHOLDER.findall(page)))
    if blanks:
        add(
            "a_completer",
            0,
            TODO,
            _plural(len(blanks), "information manque sur la page", "informations manquent sur la page"),
            "Ragoria ne les a pas trouvées et ne les a pas inventées.",
            action="completer",
            items=blanks,
        )
    else:
        add("a_completer", 0, GOOD, "Aucune information manquante sur la page")
    doubts = doubtful_in(page)
    if doubts:
        add(
            "a_verifier",
            0,
            LOOK,
            _plural(len(doubts), "phrase à vérifier", "phrases à vérifier"),
            "Un chiffre ou une promesse que ni votre description ni vos documents ne donnent.",
            action="verifier",
            items=doubts,
        )
    else:
        add("a_verifier", 0, GOOD, "Chaque chiffre et chaque promesse vient de vous ou de vos documents")
    own = _flat(brief.own_words)
    cards = re.findall(r"<article class=\"carte\">.*?</article>", page, re.S)
    if brief.offers and any(_flat(t) not in own for c in cards for t in re.findall(r"<p>(.*?)</p>", c, re.S)):
        add(
            "prestations",
            0,
            LOOK,
            "Relisez la description de vos prestations",
            "Vous avez donné leur nom, l'IA les a expliquées. Touchez un texte pour le corriger.",
            action="retoucher",
        )
    said = _texts(page)
    dull = [t for t in said if CLICHES.search(t)]
    if dull:
        add(
            "formules",
            0,
            LOOK,
            _plural(len(dull), "formule toute faite", "formules toutes faites"),
            "Elles se lisent sur tous les sites : une phrase concrète convainc davantage.",
            action="demander",
            items=dull[:6],
            ask="Réécris ces phrases du site sans formule toute faite, avec les faits déjà présents sur la page :\n"
            + "\n".join(f"- {t}" for t in dull[:6]),
        )
    else:
        add("formules", 0, GOOD, "Aucune formule toute faite dans les textes")

    # Contact
    phone, mail = re.search(r'href="tel:(\+?\d{6,})"', page), re.search(r'href="mailto:([^"?\[]+@[^"?]+)"', page)
    if phone:
        add("telephone", 1, GOOD, "Le numéro s'appelle d'un toucher", phone.group(1))
    else:
        add(
            "telephone",
            1,
            LOOK,
            "Aucun numéro à appeler",
            "Sur téléphone, c'est le premier geste des visiteurs.",
            action="demander",
            ask="Ajoute mon numéro de téléphone au site : ",
        )
    if mail:
        form = "data-courriel=" in page
        add(
            "courriel",
            1,
            GOOD,
            "Le formulaire prépare le courriel" if form else "Le courriel s'ouvre d'un toucher",
            mail.group(1),
        )
    else:
        add(
            "courriel",
            1,
            LOOK,
            "Aucune adresse de courriel",
            "Avec elle, le site reçoit aussi un formulaire de message.",
            action="demander",
            ask="Ajoute mon adresse de courriel au site : ",
        )
    if "openstreetmap.org/search" in page or re.search(r"<address>(?!\[\[)[^<]{8,}", page):
        add("adresse", 1, GOOD, "L'adresse est affichée, avec son itinéraire")
    if brief.hours:
        clear = "data-semaine=" in page
        add(
            "horaires",
            1,
            GOOD if clear else LOOK,
            "« Ouvert » ou « fermé » s'affiche en direct" if clear else "Horaires affichés tels quels",
            ""
            if clear
            else "Écrits comme « lundi à vendredi 8h-18h ; samedi 9h-13h », ils disent si vous êtes ouvert.",
        )

    # Images
    photos = photos_of([CodeFile("index.html", "html", page)])
    mine = [p for p in photos if p in own]
    if photos:
        detail = (
            f"{len(mine)} de vous, {len(photos) - len(mine)} de la photothèque."
            if mine
            else ("Aucune n'est de vous. Celles de votre lieu et de votre travail inspirent plus confiance.")
        )
        add("photos", 2, GOOD if mine else LOOK, _plural(len(photos), "photo", "photos"), detail, action="photos")
    else:
        add("photos", 2, LOOK, "Aucune photo", "Une page avec des images se lit plus volontiers.", action="photos")
    images = re.findall(r"<img\b[^>]*>", page)
    silent = [i for i in images if not re.search(r'\balt="[^"]{3,}"', i)]
    if images:
        add(
            "descriptions",
            2,
            TODO if silent else GOOD,
            _plural(len(silent), "image sans description", "images sans description")
            if silent
            else "Chaque image est décrite",
            "Une personne aveugle l'entend, un moteur de recherche la lit.",
        )

    # Moteurs de recherche
    title, about = title_of(page), description_of(page)
    fine = 15 <= len(title) <= 70
    add(
        "titre",
        3,
        GOOD if fine else LOOK,
        "Titre de la page" + ("" if fine else " à ajuster"),
        f"« {title} » ({len(title)} caractères)" + ("" if fine else " : entre 15 et 70, il s'affiche en entier."),
    )
    fine = 50 <= len(about) <= 170
    add(
        "description",
        3,
        GOOD if fine else LOOK,
        "Résumé pour les résultats de recherche" + ("" if fine else " à ajuster"),
        f"« {about} »" if about else "Il manque : le moteur choisira une phrase au hasard.",
    )
    heads = [int(x) for x in re.findall(r"<h([1-6])\b", page)]
    fine = heads.count(1) == 1 and all(b - a <= 1 for a, b in zip(heads, heads[1:], strict=False))
    add(
        "plan",
        3,
        GOOD if fine else LOOK,
        "Un seul grand titre, des sections dans l'ordre" if fine else "Titres mal ordonnés",
        ""
        if fine
        else "La page n'a pas de grand titre : il en faut un."
        if not heads.count(1)
        else f"{_plural(heads.count(1), 'grand titre', 'grands titres')} sur la page : il en faut un seul.",
    )
    if brief.site_url:
        add("adresse_site", 3, GOOD, "Plan du site et image de partage prêts", brief.site_url)
    else:
        add(
            "adresse_site",
            3,
            TODO,
            "Adresse du site à indiquer",
            "Elle complète le plan du site et l'image qui s'affiche quand le lien est envoyé.",
            action="completer",
            items=["adresse du site"],
        )

    # Lecture et accessibilité
    ratios = [r for pair in (("--texte", "--voile"), ("--discret", "--voile"), ("--sur-accent", "--accent"))
              if (r := _ratio(css, *pair))]  # fmt: skip
    if ratios:
        low = min(ratios)
        said_ratio = f"{low:.1f}".replace(".", ",")
        add(
            "contraste",
            4,
            GOOD if low >= 4.5 else TODO,
            "Textes assez contrastés" if low >= 4.5 else "Texte trop pâle",
            f"Le plus faible contraste est de {said_ratio} pour 1 ; la règle internationale (WCAG) demande 4,5.",
        )
    lang = re.search(r"<html\b[^>]*\blang=\"([a-z]{2})", page)
    add(
        "langue",
        4,
        GOOD if lang else TODO,
        "Langue annoncée" if lang else "Langue de la page non annoncée",
        {"fr": "français", "en": "anglais"}.get(lang.group(1), lang.group(1)) if lang else "",
    )
    fields = re.findall(r"<(?:input|select|textarea)\b[^>]*\bid=\"([^\"]+)\"", page)
    nameless = [x for x in fields if f'for="{x}"' not in page]
    if fields:
        add(
            "formulaire",
            4,
            TODO if nameless else GOOD,
            "Champ de formulaire sans nom" if nameless else "Chaque champ porte son nom",
        )

    # Technique
    lost = [d.message for d in missing_targets(files)]
    names = set(texts) | {"index.html"}
    lost += [
        f"la page « {x} » n'existe pas"
        for x in dict.fromkeys(re.findall(r'href="([\w-]+\.html?)[#"]', page))
        if x not in names
    ]
    add(
        "liens",
        5,
        TODO if lost else GOOD,
        "Lien cassé" if lost else "Tous les liens mènent quelque part",
        " ; ".join(lost[:3]),
        **(
            {
                "action": "demander",
                "ask": "Corrige ce qui ne marche pas dans le site :\n" + "\n".join(f"- {x}" for x in lost[:5]),
            }
            if lost
            else {}
        ),
    )
    outside = sorted(
        {
            re.sub(r"^(?:https?:)?//([^/]+).*", r"\1", u)
            for u in re.findall(
                r"<(?:script|img|iframe|link|source)\b[^>]*?(?:src|href)=\"((?:https?:)?//[^\"]+)\"", page
            )
            + re.findall(r"url\([\"']?((?:https?:)?//[^\"')]+)", css)
        }
    )
    add(
        "autonome",
        5,
        LOOK if outside else GOOD,
        "Des éléments viennent d'autres sites" if outside else "Rien n'est chargé depuis un autre site",
        ", ".join(outside[:4]) if outside else "Pas de cookie, donc pas de bandeau à accepter.",
    )
    first = sum(len(t.encode()) for n, t in texts.items() if n in ("index.html", "style.css", "script.js"))
    first += sum(weigh(f"polices/{x}") for x in set(re.findall(r"polices/([\w-]+\.woff2)", css)))
    hero = photos[:1]
    first += sum(weigh(f"images/{p}.webp") for p in hero)
    whole = first + sum(weigh(f"images/{p}.webp") for p in photos[1:])
    light = whole <= 1_800_000
    add(
        "poids",
        5,
        GOOD if light else LOOK,
        "Page légère" if light else "Page lourde pour un téléphone",
        f"{first // 1000} ko pour le premier écran, {whole // 1000} ko en tout.",
    )

    # Légal
    if legal:
        empty = list(dict.fromkeys(PLACEHOLDER.findall(legal + texts.get(PRIVACY, ""))))
        empty = [x for x in empty if x not in blanks]
        if empty:
            add(
                "mentions",
                6,
                TODO,
                f"Mentions légales : {_plural(len(empty), 'ligne à remplir', 'lignes à remplir')}",
                "Qui publie le site et qui l'héberge : la plupart des pays le demandent.",
                action="completer",
                items=empty,
            )
        else:
            add(
                "mentions",
                6,
                GOOD,
                "Mentions légales remplies",
                "Faites-les relire si votre métier a des règles propres.",
            )
        add(
            "confidentialite",
            6,
            GOOD,
            "Page de confidentialité exacte",
            "Elle décrit ce que ce site fait vraiment : aucun suivi, aucun enregistrement.",
        )
        if len(photos) > len(mine):
            add("credits", 6, GOOD, "Photos libres de droits", "Leurs auteurs sont cités dans les mentions légales.")
    return out


def summary(checks: list[Check]) -> dict:
    count = {s: sum(c.state == s for c in checks) for s in (GOOD, LOOK, TODO)}
    return {"points": [c.data() for c in checks], "bons": count[GOOD], "a_voir": count[LOOK], "a_faire": count[TODO]}
