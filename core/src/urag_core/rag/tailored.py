# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Site sur mesure dans l'atelier (ADR-0111) : la personne décrit, l'IA rédige, Ragoria construit.

Un seul appel à l'IA pour tout le site, qui rend des données (textes, photos choisies). La page, les coordonnées, les
horaires, les mentions légales et le style sont écrits par Ragoria : ils sont justes à chaque fois. Changer une photo,
une couleur, un style, un texte ou une coordonnée se fait sans IA.
"""

from __future__ import annotations

import json
import re
from collections.abc import Generator
from dataclasses import fields
from datetime import date
from html import escape
from typing import TYPE_CHECKING

from .. import site_images, site_redaction
from ..ai import ChatResult, PolicyError, ProviderError
from ..atelier import PLACEHOLDER, CodeFile, code_files, fenced, fill
from ..site_brief import Brief, completed, from_words, read
from ..site_page import Picture, Sheet, fallback, name_menu, parse, photos_of, place_offers, place_own, tidy, write
from ..site_styles import STYLES, choose, named

if TYPE_CHECKING:
    from . import Event

SITE_PHOTOS = 26  # photos proposées à l'IA : assez pour choisir, sans remplir la place d'un petit modèle
_KNOWN = {f.name for f in fields(Brief)}
_LOOK = re.compile(
    r"\b(?:couleurs?|polices?|taille|marges?|espacements?|arrondis?|ombres?|animations?|effets?|largeur|hauteur|colou?rs?"
    r"|fonts?|size|margins?|padding|rounded|shadows?)\b", re.I,
)  # fmt: skip
_CONTENT = re.compile(
    r"\b(?:ajout\w*|rajout\w*|retir\w*|supprim\w*|enl[eè]v\w*|textes?|titres?|sections?|parties?|prix|tarifs?|phrases?"
    r"|r[ée][ée]cri\w*|photos?|images?|add|remove|rewrite|sections?|prices?)\b", re.I,
)  # fmt: skip
_TRANSLATE = re.compile(
    r"\b(?:tradui\w*|translate|mets?|passe\w*)\b[^.\n]*\b(anglais|english|fran[çc]ais|french)\b", re.I
)


ABOUT_PHOTOS = re.compile(r"\b(?:photos?|images?|illustr\w*|galerie|pictures?|gallery)\b", re.I)


def tailored(question: str) -> Brief | None:
    """Description de site contenue dans ce message, ou ``None`` : le site se fait alors à partir des documents."""
    return read(question) or (from_words(question) if site_redaction.described(question) else None)


class TailoredSite:
    """Partie de l'atelier qui écrit et retouche un site décrit par la personne."""

    sheet: Brief | None
    studio: dict
    own: dict[str, site_images.OwnImage]
    rendered = False  # page écrite par Ragoria à partir des données : aucune correction à demander à l'IA

    def _start_studio(self, base_analysis: dict | None) -> None:
        self.studio, self.own, self.fields = {}, {}, {}
        # Site tiré des documents : adresse et coordonnées données ensuite, pour les finitions du téléchargement.
        self.card = dict((base_analysis or {}).get("fiche") or {})
        site = (base_analysis or {}).get("site")
        if isinstance(site, dict) and isinstance(site.get("description"), dict):
            self.sheet = Brief(**{k: str(v) for k, v in site["description"].items() if k in _KNOWN})
            self.studio = json.loads(json.dumps(site))
            self.fields = completed(self.question)
        elif base_analysis is None and self.site and not self.previous:
            self.sheet = tailored(self.question)
        else:
            self.sheet = None
            self.fields = completed(self.question) if self.site and base_analysis is not None else {}
            self.card |= self.fields

    # --- Matière ---------------------------------------------------------------------------------------------

    def _known_words(self) -> str:
        """Tout ce qui peut servir de source à un fait du site : la description, ce qui a été demandé ensuite, les
        documents joints."""
        return self._words(self.sheet.own_words)

    def _words(self, mine: str) -> str:
        said = [mine, *self.studio.get("demandes", []), *(p.text for p in self.passages)]
        return "\n".join([*said, self.question] if self.base is not None else said)

    def _pictures(self, used: list[str] = ()) -> dict[str, Picture]:
        encoder = getattr(self.rag.retriever, "encoder", None)
        return site_images.pictures(self.sheet, self.own, encoder, SITE_PHOTOS, used)

    def _photo_list(self, count: int) -> str:
        """Photos proposées pour un site tiré des documents."""
        subject = Brief(activity=self.question[:400], about=" ".join(p.title or "" for p in self.passages[:6]))
        encoder = getattr(self.rag.retriever, "encoder", None)
        return site_redaction.photo_list(list(site_images.pictures(subject, self.own, encoder, count).values()))

    def _style(self):
        return STYLES.get(self.studio.get("style", "")) or choose(
            self.sheet.style, f"{self.sheet.activity} {self.sheet.free} {self.sheet.offers}"
        )

    def _render(self, raw: dict, pictures: dict[str, Picture]) -> list[CodeFile]:
        """Fichiers du site d'après ses données ; ce qui a été retouché dans le code est gardé."""
        content = tidy(raw, self.sheet, pictures)
        content, removed = site_redaction.faithful(content, self._words(self.sheet.facts), self.sheet.hours)
        if not content.sections:
            content = tidy(
                {**fallback(self.sheet, pictures), "accroche": raw.get("accroche") or {}}, self.sheet, pictures
            )
            content, more = site_redaction.faithful(content, self._words(self.sheet.facts), self.sheet.hours)
            removed += more
        style = self._style()
        files = write(Sheet(self.sheet, content, style, pictures, date.today().year))
        kept = set(self.studio.get("retouches", []))
        if self.base is not None and kept:
            before = {f.name: f for f in code_files(self.base.content)}
            files = [before[f.name] if f.name in kept and f.name in before else f for f in files]
        self.studio |= {
            "description": self.sheet.data() | ({"free": self.sheet.free} if self.sheet.free else {}),
            "style": style.id,
            "contenu": site_redaction.as_dict(content),
        }
        if removed:
            self.studio["retires"] = (self.studio.get("retires", []) + removed)[-12:]
        self.rendered = True
        return files

    def _said_files(self, said: str, files: list[CodeFile]) -> Generator[Event, None, str]:
        from . import Event

        before = {f.name: f.text for f in code_files(self.base.content)} if self.base else {}
        if self.base is not None:
            self.changed = [f.name for f in files if f.text.strip() != before.get(f.name, "").strip()]
        answer = f"{said}\n\n" + "\n\n".join(fenced(f.name, f.text, f.lang) for f in files)
        yield Event("token", {"text": answer})
        return answer

    # --- Création --------------------------------------------------------------------------------------------

    def _tailored_site(self) -> Generator[Event, None, str]:
        from . import progress

        yield progress("photos")
        pictures = self._pictures()
        system = site_redaction.CONTENT_SYSTEM + (site_redaction.FREE_RULE if self.sheet.free else "")
        room = self.room.chars(system, site_redaction.request(self.sheet, list(pictures.values())))
        context = self._context(min(room, 24_000)) if self.passages else ""
        asked = site_redaction.request(self.sheet, list(pictures.values()), context)
        yield progress("redaction")
        raw, alone = None, False
        for again in ("", site_redaction.SHORTER_JSON):
            try:
                raw = parse((yield from self._write(system, asked + again, shown=False, once=True)))
            except (ProviderError, PolicyError, StopIteration):
                # L'IA ne répond pas : le formulaire suffit à un site exact, avec les mots de la personne.
                if self.sheet.free or not (self.sheet.offers or self.sheet.about):
                    raise
                alone = True
                break
            if raw and raw.get("sections"):
                break
        if alone and not self.announced:
            yield from self._announce(ChatResult())
        self.sheet = site_redaction.complete(self.sheet, raw)
        yield progress("page")
        content = place_offers(name_menu(raw or fallback(self.sheet, pictures)), self.sheet)
        files = self._render(place_own(content, self.sheet, pictures), pictures)
        return (yield from self._said_files(self._presentation(files, alone or not raw), files))

    def _presentation(self, files: list[CodeFile], alone: bool) -> str:
        en = self.sheet.lang == "en"
        name = self.sheet.name
        sections = len(self.studio["contenu"].get("sections", ()))
        photos = len(photos_of(files))
        blanks = len({b for f in files for b in PLACEHOLDER.findall(f.text)})
        shown = f"{sections} section{'s' if sections > 1 else ''}, {photos} photo{'s' if photos > 1 else ''}, "
        if en:
            said = f"{f'The site for {name}' if name else 'Your site'} is ready: {shown}"
            said += "contact details, a legal notice and a privacy page."
            if blanks:
                said += f" {f'{blanks} details are' if blanks > 1 else 'One detail is'} left for you to fill in."
            return said + (" The AI did not answer, so the text is your own words." if alone else "")
        said = f"{f'Le site de {name}' if name else 'Votre site'} est prêt : {shown}"
        said += "vos coordonnées, les mentions légales et la page de confidentialité."
        if blanks:
            said += f" Il reste {f'{blanks} informations' if blanks > 1 else 'une information'} à compléter."
        return said + (
            " L'IA n'a pas répondu : les textes sont les vôtres. Demandez « réécris les textes » un peu plus tard."
            if alone
            else ""
        )

    # --- Retouches -------------------------------------------------------------------------------------------

    def _retouched_site(self) -> Generator[Event, None, str]:
        """Suite d'un site sur mesure : sans IA quand la demande le permet, sinon l'IA reprend les textes."""
        before = code_files(self.base.content)
        raw = self.studio.get("contenu") or {}
        asked = site_redaction.adjustments(self.question) or site_redaction.looks(self.question)
        if self.fields or self.values:
            return (yield from self._completed(before, raw))
        if asked:
            return (yield from self._adjusted(before, raw, asked))
        free = "index.html" in self.studio.get("retouches", [])
        if free or (_LOOK.search(self.question) and not _CONTENT.search(self.question)):
            return (yield from self._recoded())
        return (yield from self._rewritten(before, raw))

    def _completed(self, before: list[CodeFile], raw: dict) -> Generator[Event, None, str]:
        yield from self._announce(ChatResult())
        for name, value in self.fields.items():
            setattr(self.sheet, name, value)
        given = [*self.fields.values(), *self.values.values()]
        self.typed += [v for v in given if v not in self.typed]
        files = self._render(raw, self._pictures(photos_of(before)))
        texts = fill(files, self.values)  # ce qui a été retouché à la main garde ses propres champs
        files = [CodeFile(f.name, f.lang, texts.get(f.name, f.text)) for f in files]
        count = len(given)
        said = f"C'est complété : {count} information{'s' if count > 1 else ''} sur toutes les pages."
        return (yield from self._said_files(said, files))

    def _adjusted(self, before: list[CodeFile], raw: dict, asked: dict) -> Generator[Event, None, str]:
        """Photo, couleur, style ou phrase changés tels que demandés, sans appel à l'IA."""
        yield from self._announce(ChatResult())
        done: list[str] = []
        swaps = asked["photos"]
        pictures = self._pictures([*photos_of(before), *swaps.values()])
        swaps = {a: b for a, b in swaps.items() if b in pictures}
        if swaps:
            raw = site_redaction.swap_photos(raw, swaps)
            done.append("la photo est remplacée" if len(swaps) == 1 else f"{len(swaps)} photos sont remplacées")
        if color := named(asked.get("color", "")):
            self.sheet.color = color
            done.append("la couleur est changée")
        if style := next((s for s in STYLES.values() if asked.get("style", "").lower() == s.name.lower()), None):
            self.sheet.style, self.studio["style"] = style.name, style.id
            done.append(f"le style est « {style.name} »")
        written = []
        for old, new in asked["texts"]:
            raw, hit = site_redaction.swap_text(raw, old, new)
            written += [(old, new)] if hit else []
        if written:
            self.typed += [new for _, new in written if new and new not in self.typed]
            self.studio["demandes"] = (self.studio.get("demandes", []) + [n for _, n in written])[-30:]
            done.append("le texte est changé" if len(written) == 1 else f"{len(written)} textes sont changés")
        if not done:
            from .workshop import NOT_PLACED

            return NOT_PLACED
        if color or style:  # la feuille de style est refaite : ses retouches n'ont plus de sens
            self.studio["retouches"] = [n for n in self.studio.get("retouches", []) if n != "style.css"]
        files = self._render(raw, pictures)
        if "index.html" in self.studio.get("retouches", []):
            files = [
                CodeFile(f.name, f.lang, _patched(f.text, swaps, written, pictures)) if f.name == "index.html" else f
                for f in files
            ]
        said = ", ".join(done)
        return (yield from self._said_files(f"{said[:1].upper()}{said[1:]}.", files))

    def _adjusted_page(self, asked: dict) -> Generator[Event, None, str]:
        """Photo ou phrase changées sur place dans un site tiré des documents, sans appel à l'IA."""
        from .workshop import NOT_PLACED

        yield from self._announce(ChatResult())
        before = code_files(self.base.content)
        pictures = site_images.pictures(Brief(), self.own, None, 1, asked["photos"].values())
        files = [
            CodeFile(f.name, f.lang, _patched(f.text, asked["photos"], asked["texts"], pictures))
            if f.name.lower().endswith((".html", ".htm")) else f
            for f in before
        ]  # fmt: skip
        if all(a.text == b.text for a, b in zip(files, before, strict=True)):
            return NOT_PLACED
        self.typed += [new for _, new in asked["texts"] if new and new not in self.typed]
        return (yield from self._said_files("C'est changé.", files))

    def _rewritten(self, before: list[CodeFile], raw: dict) -> Generator[Event, None, str]:
        """L'IA reprend les textes et la composition ; la page est ensuite reconstruite."""
        from . import progress

        yield progress("modification")
        if m := _TRANSLATE.search(self.question):  # les mots de Ragoria (menu, horaires, mentions) suivent
            self.sheet.language = "anglais" if m.group(1).lower().startswith(("a", "e")) else "français"
        pictures = self._pictures(photos_of(before))
        system = site_redaction.CHANGE_SYSTEM
        content = json.dumps(raw, ensure_ascii=False, separators=(",", ":"))
        photos = site_redaction.photo_list(list(pictures.values()))
        room = self.room.chars(system, content, photos, self.question)
        context = f"EXTRAITS :\n\n{self._context(min(room, 12_000))}\n\n" if self.passages else ""
        language = "anglais" if self.sheet.lang == "en" else "français"
        user = f"{context}CONTENU :\n{content}\n\nPHOTOS :\n{photos}\n\nDEMANDE : {self.question}"
        user += f"\n\nLANGUE DES TEXTES : {language}"
        made = parse((yield from self._write(system, user, shown=False, once=True)))
        if made is None or made.get("code") is True or not isinstance(made.get("sections"), list):
            return (yield from self._recoded())
        self.studio["demandes"] = (self.studio.get("demandes", []) + [self.question[:600]])[-30:]
        files = self._render(made, pictures)
        answer = yield from self._said_files("Le site est modifié.", files)
        if not self.changed:
            return (yield from self._recoded())
        return answer

    def _recoded(self) -> Generator[Event, None, str]:
        """Demande que les données du site ne savent pas dire (taille d'un titre, animation…) : le code change, et les
        fichiers touchés ne seront plus refaits."""
        answer = yield from self._change()
        self.studio["demandes"] = (self.studio.get("demandes", []) + [self.question[:600]])[-30:]
        self.studio["retouches"] = list(dict.fromkeys([*self.studio.get("retouches", []), *(self.changed or [])]))
        return answer


def _patched(page: str, swaps: dict[str, str], texts: list[tuple[str, str]], pictures: dict[str, Picture]) -> str:
    """Page retouchée dans le code : photos et textes y sont changés sur place."""

    def image(m: re.Match) -> str:
        old = re.search(r"src=\"images/([\w-]+)\.webp\"", m.group(0))
        new = pictures.get(swaps.get(old.group(1), "")) if old else None
        if new is None:
            return m.group(0)
        tag = re.sub(r"\s(?:src|alt|width|height|style)=\"[^\"]*\"", "", m.group(0)).removesuffix(">").rstrip(" /")
        return f'{tag} src="{new.file}" alt="{escape(new.alt)}" width="{new.width}" height="{new.height}">'

    page = re.sub(r"<img\b[^>]*>", image, page)
    for old, new in texts:
        loose = r"[\s\u00a0\u202f]+".join(re.escape(escape(w)) for w in old.split())
        page = re.sub(rf"(>\s*){loose}(\s*<)", lambda m, n=new: m.group(1) + escape(n) + m.group(2), page)
    return page
