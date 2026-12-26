# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Données personnelles masquées avant l'IA en ligne, remises dans la réponse (ADR-0117).

Juste avant l'envoi à un modèle externe, chaque donnée reconnue est remplacée par un repère (« PERSONNE_1 »,
« COURRIEL_1 »…), le même partout dans la demande. L'IA raisonne sur les repères ; les vraies valeurs sont remises dans
sa réponse, sur l'installation, avant tout contrôle et tout affichage. Un modèle local reçoit le texte tel quel.

Reconnaissance par règles, sans modèle : adresses électroniques, téléphones, comptes et cartes, numéros d'identité,
jour et mois de naissance, adresses précises, personnes (après « M. », « Mme »…, avec un prénom connu, dans une colonne
« Nom » d'un tableau, ou présentes dans l'annuaire de l'organisation), et les mots ajoutés par l'administrateur.
Un nom cité sans aucun de ces indices n'est pas reconnu : l'écran d'administration le dit et permet d'essayer.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

LEXICON = Path(__file__).with_name("lexique")

# Nature de la donnée -> repère écrit à sa place. Sans accent : les modèles les recopient plus sûrement.
MARKS = {
    "personne": "PERSONNE",
    "courriel": "COURRIEL",
    "telephone": "TELEPHONE",
    "compte": "COMPTE",
    "identite": "IDENTITE",
    "naissance": "NAISSANCE",
    "adresse": "ADRESSE",
    "terme": "CONFIDENTIEL",
}
NOTE = (
    "\n\nDONNÉES MASQUÉES : certaines données personnelles sont remplacées par des repères ({examples}). Traite chaque "
    "repère comme la vraie valeur : garde-le exactement tel qu'il est écrit, sans l'expliquer, le traduire ni le "
    "commenter. Ne dis jamais qu'une donnée est masquée."
)
VARIANT_NOTE = " {b} désigne la même personne que {a}, écrite autrement."
ORDER_NOTE = " Les numéros de PERSONNE suivent l'ordre alphabétique des noms de famille."
LOST = "(donnée masquée)"  # repère inventé par le modèle : il ne correspond à rien


def fold(text: str) -> str:
    """Sans accent, sans apostrophe, en minuscules : « N'GUESSAN » et « N’Guessan » se valent."""
    text = text.replace("œ", "oe").replace("Œ", "OE")
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return re.sub("['’`]", "", text).lower()


@dataclass(frozen=True)
class Lexicon:
    first_names: frozenset[str]
    words: frozenset[str]
    places: frozenset[str]
    acronyms: frozenset[str]
    titles: frozenset[str]  # titres et petits mots qui suivent « Monsieur » sans être un nom


@lru_cache(maxsize=1)
def lexicon() -> Lexicon:
    def read(name: str) -> frozenset[str]:
        return frozenset((LEXICON / f"{name}.txt").read_text(encoding="utf-8").split())

    return Lexicon(read("prenoms"), read("mots"), read("lieux"), read("sigles"), read("titres"))


# --- Données reconnues à leur forme ---------------------------------------------------------------

_S = r"[ \u00a0\u202f]"
_AMOUNT = re.compile(rf"\d{{1,3}}(?:(?:{_S}|\.)\d{{3}})+$")
_MONEY = re.compile(rf"{_S}{{0,2}}(?:F\b|FCFA|CFA|XOF|EUR|€|\$|%|francs?\b|euros?\b|dollars?\b)", re.I)
_EMAIL = re.compile(r"[\w.%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_IBAN = re.compile(rf"\b[A-Z]{{2}}\d{{2}}(?:{_S}?[A-Z0-9]{{4}}){{3,7}}(?:{_S}?[A-Z0-9]{{1,3}})?(?![A-Z0-9])")
_CARD = re.compile(rf"(?<![\d.,-])[3-6]\d{{3}}(?:(?:{_S}|-)?\d{{4}}){{2}}(?:{_S}|-)?\d{{1,7}}(?![\d,-])")
_NIR = re.compile(rf"(?<!\d)[12]{_S}?\d\d{_S}?[0-9]\d{_S}?\d[\dAB]{_S}?\d{{3}}{_S}?\d{{3}}{_S}?\d\d(?!\d)")
_NUMBER = r"(?:[A-Z]{1,3}[ -]?)?\d(?:[ \u00a0.\-/]?\d)*[A-Z]?(?![\w])"
_IDENTITY = re.compile(
    r"(?i:\b(?:NPI|CIP|CNIB?|IFU|NIF|NIU|CNSS|NIR|matricule|passeport|permis de conduire|num[ée]ro fiscal|"
    r"s[ée]curit[ée] sociale|carte(?: nationale)? d['’]identit[ée](?: nationale)?|"
    r"carte (?:de s[ée]jour|biom[ée]trique)|"
    rf"pi[èe]ce d['’]identit[ée])\b)[^\n\d|]{{0,40}}?({_NUMBER})"
)
_ACCOUNT = re.compile(rf"(?i:\b(?:comptes?|RIB|IBAN)\b)[^\n\d|]{{0,40}}?({_NUMBER})")
_INTERNATIONAL = re.compile(r"(?<![\w+])(?:\+|00)[1-9](?:[ .()\u00a0-]{0,2}\d){7,13}(?!\d)")
_NATIONAL = re.compile(r"(?<![\d.,/-])(?<!\d[ \u00a0])0[1-9](?:([ .\u00a0-]?)\d\d)(?:\1\d\d){3}(?![\d])(?![ ]\d\d?\b)")
_PHONE = re.compile(
    r"(?i:\b(?:t[ée]l(?:[ée]phones?|s)?|cel(?:lulaire)?|gsm|mobile|portable|fax|whatsapp|contacts?|joindre|appeler)\b)"
    r"[^\n\d|]{0,25}((?=(?:\d[ .\u00a0-]?){8,14}(?!\d))\d{2,}(?:[ .\u00a0-]?\d{2,}){1,6})(?!\d)"
)
# Huit chiffres par paires, sans indicatif ni libellé : un téléphone seulement à côté d'une personne ou d'un courriel.
_BARE_PHONE = re.compile(r"(?<![\d.,/-])(?<!\d[ \u00a0])\d\d(?:[ .\u00a0-]\d\d){3}(?![\d])(?![ .,-]\d)")
_NEXT_PHONE = re.compile(r"\s{0,2}(?:/|,|;|et|ou|-)\s{0,2}(\d\d(?:[ .\u00a0-]?\d\d){3,4})(?!\d)")
_DATE = re.compile(r"\d{1,2}[ ./-]\d{1,2}[ ./-](?:19|20)?\d\d$")
_MONTH = (
    "janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|septembre|octobre|novembre|d[ée]cembre|"
    "january|february|march|april|may|june|july|august|september|october|november|december"
)
_DAY = rf"(\d{{1,2}}(?:er)?(?:[ ./-]\d{{1,2}}|{_S}(?:{_MONTH})))(?=[ ./-](?:19|20)\d\d\b)"
_BIRTH = re.compile(
    rf"(?i:\bn[ée](?:e|\(e\))?\s(?:vers\s)?le\s|\bdate de naissance\s*:?\s*(?:le\s)?|\bborn on\s){_DAY}", re.I
)
_ANY_DAY = re.compile(_DAY, re.I)
_ADDRESS = re.compile(
    r"\b(?i:domicili[ée](?:e|s|es|\(e\))?|demeurant|r[ée]sidant|sis(?:e)?|habitant)\s+(?i:[àa]u?|aux|en|dans|:)\s*"
    r"((?:[^\n;.]|\.(?=\S)|\n(?!\n)){5,140}?)"
    r"(?=,?\s+(?i:n[ée]e?\b|de nationalit|titulaire|ci-apr|ci apr|repr[ée]sent|agissant|et\s|t[ée]l|"
    r"d['’]une? part|d['’]autre part|"
    r"exer[çc]ant|profession|joignable)|\s*;|(?<!,)[ ]*\n|\.(?:\s|$)|\s*$)"
)
_PLACE_WORD = re.compile(
    r"(?i:\b(?:rue|avenue|av|boulevard|bd|quartier|lot|carr[ée]|c/|parcelle|villa|immeuble|appartement|maison|r[ée]sidence|"
    r"[îi]lot|b\.?p\.?|rez|porte|ruelle|impasse|route|place|chemin)\b)"
)


def _iban_ok(value: str) -> bool:
    v = re.sub(r"\s", "", value)
    if not 14 <= len(v) <= 34:
        return False
    digits = "".join(str(int(c, 36)) for c in v[4:] + v[:4])
    return int(digits) % 97 == 1


def _luhn_ok(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()][::-1]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    return sum(d if i % 2 == 0 else sum(divmod(2 * d, 10)) for i, d in enumerate(digits)) % 10 == 0


def _nir_ok(value: str) -> bool:
    v = re.sub(r"\s", "", value).replace("A", "0").replace("B", "0")
    return v.isdigit() and 97 - int(v[:13]) % 97 == int(v[13:])


def _digits(value: str) -> int:
    return sum(c.isdigit() for c in value)


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    kind: str


class _Text:
    """Un texte et les passages déjà réservés : la première règle qui reconnaît une donnée la garde."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.spans: list[_Span] = []
        self.taken = bytearray(len(text))

    def add(self, start: int, end: int, kind: str) -> None:
        while end > start and self.text[end - 1] in " \n\u00a0\u202f,;:.-/":
            end -= 1
        if end > start and not any(self.taken[start:end]):
            self.taken[start:end] = b"\1" * (end - start)
            self.spans.append(_Span(start, end, kind))

    def free(self, start: int, end: int) -> bool:
        return not any(self.taken[start:end])


def _by_shape(t: _Text) -> None:
    text = t.text
    for m in _EMAIL.finditer(text):
        t.add(*m.span(), "courriel")
    for m in _IBAN.finditer(text):
        if _iban_ok(m.group()):
            t.add(*m.span(), "compte")
    for m in _CARD.finditer(text):
        if _luhn_ok(m.group()):
            t.add(*m.span(), "compte")
    for m in _NIR.finditer(text):
        if _nir_ok(m.group()):
            t.add(*m.span(), "identite")
    for m in _INTERNATIONAL.finditer(text):
        if not (_AMOUNT.match(m.group().lstrip("+")) and _digits(m.group()) < 11):
            t.add(*m.span(), "telephone")
    for m in _NATIONAL.finditer(text):
        t.add(*m.span(), "telephone")
    for m in _PHONE.finditer(text):
        end = m.end()
        if _plain_number(text, m.start(1), end):
            t.add(m.start(1), end, "telephone")
            while more := _NEXT_PHONE.match(text, end):
                t.add(more.start(1), more.end(1), "telephone")
                end = more.end()
    for m in _IDENTITY.finditer(text):
        least = 3 if fold(m.group()).startswith("matricule") else 5
        if _digits(m.group(1)) >= least and _plain_number(text, *m.span(1)):
            t.add(*m.span(1), "identite")
    for m in _ACCOUNT.finditer(text):
        if _digits(m.group(1)) >= 8 and _plain_number(text, *m.span(1)):
            t.add(*m.span(1), "compte")
    for m in _BIRTH.finditer(text):
        t.add(*m.span(1), "naissance")
    for m in _ADDRESS.finditer(text):
        if _PLACE_WORD.search(m.group(1)) or re.search(r"\d", m.group(1)):
            t.add(*m.span(1), "adresse")


def _bare_phones(t: _Text) -> None:
    around = [s for s in t.spans if s.kind in ("personne", "courriel", "adresse")]
    for m in _BARE_PHONE.finditer(t.text):
        near = (t.text[min(s.end, m.end()) : max(s.start, m.start())] for s in around)
        if any(len(gap) <= 40 and "\n" not in gap for gap in near) and _plain_number(t.text, *m.span()):
            t.add(*m.span(), "telephone")


def _plain_number(text: str, start: int, end: int) -> bool:
    """Ni un montant, ni une date, ni une fourchette d'années : un calcul doit garder ses nombres."""
    value = text[start:end]
    return not (
        _AMOUNT.match(value) or _DATE.match(value) or _MONEY.match(text, end) or re.match(r"(?:19|20)\d\d\b", value)
    )


# --- Personnes ------------------------------------------------------------------------------------

_LATIN = [chr(c) for c in (*range(0xC0, 0x250), *range(0x1E00, 0x1F00)) if chr(c).isalpha()]
_U = "A-Z" + "".join(c for c in _LATIN if c.isupper())  # capitales, accents de toutes les langues à alphabet latin
_L = "a-z" + "".join(c for c in _LATIN if c.islower())
_UP = rf"[{_U}]{{2,}}(?:['’-][{_U}]+)*|[{_U}]['’][{_U}]{{2,}}(?:-[{_U}]+)*"
_CAP = rf"[{_U}](?:['’][{_U}]?)?[{_L}]+(?:[{_U}][{_L}]+)?(?:['’-][{_U}{_L}]+)*"  # « McCain », « N'Guessan »
_TOKEN = re.compile(rf"(?:{_CAP}|{_UP})(?![\w@])|[{_U}]\.(?=[ ]?[{_U}])")
_GAP = re.compile(r"[ \u00a0\u202f]{1,3}|[ ]?\n(?!\n)")
_PARTICLE = re.compile(
    rf"(?:d['’](?=[{_U}])|(?:de la|de los|de|da|dos|do|du|di|el|al|ben|bin|ibn|ould|van der|van den|van|von|ten|"
    rf"De La|De|Du|Di|Del|Des|Le|La|DE|DA|DOS|DO|DU|LE|LA|EL|AL)(?=[ ][{_U}]))"
)
_CIVILITY = re.compile(
    r"(?<![\w'’-])(?:(?P<many>MM\.|Mmes|Messieurs|Mesdames|MESSIEURS|MESDAMES)|M\.|Mr\.?|Mme\.?|Mlle\.?|Mrs\.?|Ms\.?|"
    r"Miss|"
    r"[Mm]onsieur|[Mm]adame|[Mm]ademoiselle|MONSIEUR|MADAME|MADEMOISELLE|Me|[Mm]a[îi]tre|MA[ÎI]TRE|Dr\.?|"
    r"[Dd]octeur|DOCTEUR|"
    r"Pr\.?|Prof\.?|[Pp]rofesseur|PROFESSEUR|"
    r"[Ss]ieur|(?<!Notre[ ])[Dd]ame|[ÉEée]poux|[ÉEée]pouse|[ÉE]POU(?:X|SE)|[ÉEée]pse|EPSE|"
    r"[Vv]euve|VEUVE|N[ÉE]E|"
    r"n[ée]e|n[ée]\(e\)|"
    r"nomm[ée]e?|d[ée]nomm[ée]e?|soussign[ée]e?s?|repr[ée]sent[ée]e?s?(?:\(e\))?(?: l[ée]galement)? par)"
    r"(?![\w-])[,:]?[ \u00a0\u202f\n]{1,3}"
)
_GREETING = re.compile(r"\b(?:Bonjour|Bonsoir|Salut|Ch(?:er|ère)|Dear|Hello|Hi)[ ,]{1,2}(?=[^\W\d_])")
_LABEL = re.compile(
    r"(?i:\b(?:nom(?:s)?(?: complet| de famille| de naissance| d['’]usage)?(?: et pr[ée]noms?(?:\s?\(s\))?)?|"
    r"pr[ée]noms?(?:\s?\(s\))?(?: et noms?)?|full name|last name|first name))\s?:[ \u00a0]*"
)
_BEFORE_PLACE = re.compile(
    r"(?i:\b(?:rue|avenue|av\.|boulevard|bd|place|pont|quai|lyc[ée]e|coll[èe]ge|[ée]cole|universit[ée]|h[ôo]pital|"
    r"stade|a[ée]roport|carrefour|saint|sainte|st|ste|notre|prix|fondation|loi)[ -](?:de |du |des )?)$"
)
_ACRONYM = re.compile(r"(?:\b(?:la|le|les|du|des|au|aux|une?|cette|ce) |\b[ldLD]['’])([A-Z]{2,}(?:-[A-Z]+)*)\b")
# « L'huissier », « S'il », « D'EXÉCUTION » : une élision. « D'Almeida » et « N'Guessan » sont des noms.
_ELISION = re.compile(r"(?:([DNdn])|[LSCJMTQlscjmtq]u?)['’](.+)")


@dataclass
class _Mention:
    text: _Text
    start: int
    end: int
    words: tuple[str, ...]  # mots du nom, sans accent ni majuscule


class _People:
    def __init__(
        self, texts: list[_Text], directory: dict[str, list[frozenset[str]]], kept: frozenset[str] = frozenset()
    ) -> None:
        self.texts, self.directory, self.kept = texts, directory, kept
        self.lex = lexicon()
        self.names = directory.keys()
        self.known: set[str] = set()  # mots des noms déjà reconnus dans cette demande
        # « la SONAPRA », « de l'ABSU » : précédé d'un article, un mot en capitales est un sigle, pas un nom.
        self.articled = {
            fold(m.group(1)) for t in texts for m in _ACRONYM.finditer(t.text) if fold(m.group(1)) not in self.names
        }

    # -- un mot peut-il faire partie d'un nom ?

    def _first(self, word: str) -> bool:
        return word in self.lex.first_names or all(p in self.lex.first_names for p in word.split("-"))

    def _sure(self, word: str) -> bool:
        """Prénom qui n'est pas aussi un mot courant : « Jean », mais pas « Juste » ni « Marine »."""
        return self._first(word) and word not in self.lex.words

    def _follows(self, m: re.Match, before: list[re.Match]) -> bool:
        """Après un prénom, même un mot courant est un nom : « Jean PETIT », « Raymond Barre »."""
        word = fold(m.group())
        return (
            len(before) > 0
            and self._sure(fold(before[-1].group()))
            and len(word) > 2
            and not (word in self.lex.titles or word in self.lex.acronyms or word in self.lex.places)
        )

    def _odd(self, word: str) -> bool:
        """Mot qui n'est ni courant, ni un lieu, ni un sigle : un nom de famille, sans doute."""
        known = (self.lex.words, self.lex.places, self.lex.acronyms, self.lex.titles, self.articled)
        return len(word) > 1 and not any(part in group for part in {word, *word.split("-")} for group in known)

    def _elided(self, raw: str) -> bool:
        m = _ELISION.fullmatch(raw)
        return m is not None and (m.group(1) is None or not self._odd(fold(m.group(2))))

    def _sequence(self, text: str, at: int, first_ok) -> list[re.Match]:
        """Mots à la suite qui forment un nom, à partir de ``at``."""
        out: list[re.Match] = []
        while len(out) < 6:
            start = at
            if (p := _PARTICLE.match(text, at)) and (
                not out or self._first(fold(out[-1].group())) or p.group()[0] == "d"
            ):
                start = p.end() + (0 if p.group()[-1] in "'’" else 1)
            m = _TOKEN.match(text, start)
            if m is None or self._elided(m.group()) or not first_ok(m, out):
                break
            if out and m.group()[-1] == "." and "\n" in text[out[-1].end() : m.start()]:
                break  # « M. Codjia », puis « M. Bio » à la ligne : une autre civilité, pas une initiale
            out.append(m)
            gap = _GAP.match(text, m.end())
            if gap is None or ("\n" in gap.group() and len(out) > 1):
                break  # un nom peut être coupé en fin de ligne, mais la ligne suivante d'une liste est un autre nom
            at = gap.end()
        while out and len(out[-1].group()) == 2 and out[-1].group()[1] == ".":
            out.pop()
        return out

    def _after_title(self, m: re.Match, before: list[re.Match]) -> bool:
        word, raw = fold(m.group()), m.group()
        if raw[-1] == ".":
            return True
        if word in self.lex.titles or word in self.lex.acronyms:
            return False
        if not before or self._first(word):
            return True
        if raw.isupper() and not before[-1].group().isupper():
            return word not in self.lex.places
        return self._odd(word) or self._follows(m, before)

    def strong(self) -> list[_Mention]:
        found: list[_Mention] = []
        for t in self.texts:
            text = t.text
            for m in _CIVILITY.finditer(text):
                at = m.end()
                while names := self._sequence(text, at, self._after_title):
                    self._keep(found, t, at, names)
                    more = re.compile(r"\s?(?:,|et|&)\s").match(text, names[-1].end()) if m.group("many") else None
                    if more is None:
                        break
                    at = more.end()
            for m in _LABEL.finditer(text):
                if names := self._sequence(text, m.end(), self._after_title):
                    self._keep(found, t, m.end(), names)
            for m in _GREETING.finditer(text):  # « Bonjour Sènami, »
                names = self._sequence(text, m.end(), self._after_title)
                word = fold(names[0].group()) if names else ""
                if self._first(word) or self._odd(word):
                    self._keep(found, t, m.end(), names)
            self._loose(found, t)
        return found

    def _loose(self, found: list[_Mention], t: _Text) -> None:
        """Noms sans titre : un prénom connu à côté d'un mot rare, l'usage « Prénom NOM », ou l'annuaire."""
        text, at = t.text, 0

        def capital(m: re.Match, before: list[re.Match]) -> bool:
            word = fold(m.group())
            known = word in self.names or self._first(word) or self._odd(word)
            return m.group()[-1] == "." or known or self._follows(m, before)

        while m := _TOKEN.search(text, at):
            if m.start() and (text[m.start() - 1].isalnum() or text[m.start() - 1] in "_@/."):
                at = m.end()
                continue
            names = self._sequence(text, m.start(), capital)
            at = names[-1].end() if names else m.end()
            words = [fold(n.group()) for n in names if n.group()[-1] != "."]
            if len(words) < 2 or not t.free(m.start(), at):
                continue
            if self._listed(words) or (self._looks(names, words) and not _BEFORE_PLACE.search(text[: m.start()][-24:])):
                self._keep(found, t, m.start(), names)

    def _listed(self, words: list[str]) -> bool:
        here = set(words)
        return any(len(full & here) >= 2 for w in here for full in self.directory.get(w, ()))

    def _looks(self, names: list[re.Match], words: list[str]) -> bool:
        raws = [n.group() for n in names if n.group()[-1] != "."]
        if any(self._first(w) for w in words):
            # Un prénom et un mot rare, ou un prénom sûr suivi d'un autre mot.
            return any(self._odd(w) for w in words) or any(self._sure(w) for w in words[:-1])
        upper = [raw.isupper() for raw in raws]
        if not any(upper):  # « Gbèdonou Hounkpatin » : deux mots rares à la suite, tous deux avec une capitale
            return all(self._odd(w) and len(w) > 2 for w in words)
        # « Mahougnon DOSSOU » : la façon d'écrire suffit.
        return not all(upper) and all(len(w) > 3 for w, up in zip(words, upper, strict=True) if up)

    def _keep(self, found: list[_Mention], t: _Text, start: int, names: list[re.Match]) -> None:
        end = names[-1].end()
        if not t.free(start, end):
            return
        words = tuple(fold(n.group()) for n in names if n.group()[-1] != ".")
        if not words or (len(words) == 1 and len(words[0]) < 2) or self.kept.issuperset(words):
            return
        t.add(start, end, "personne")
        found.append(_Mention(t, start, end, words))
        self.known.update(w for w in words if len(w) > 2)

    def again(self, found: list[_Mention]) -> None:
        """Un nom reconnu une fois l'est partout, même écrit seul : « M. Koffi DOSSOU », puis « Dossou »."""
        lower = {fold(w) for t in self.texts for w in re.findall(r"(?<![\w-])[a-zà-öø-ÿœ]{3,}(?![\w-])", t.text)}
        spread = {
            w for w in self.known if w not in lower and (self._odd(w) or self._first(w)) and w not in self.lex.words
        }
        if not spread:
            return
        for t in self.texts:
            at = 0
            while m := _TOKEN.search(t.text, at):
                names = self._sequence(
                    t.text, m.start(), lambda n, _: fold(n.group()) in spread or n.group()[-1] == "."
                )
                at = names[-1].end() if names else m.end()
                if names and _BEFORE_PLACE.search(t.text[: m.start()][-24:]):
                    continue
                if names and not (m.start() and (t.text[m.start() - 1].isalnum() or t.text[m.start() - 1] in "_@/")):
                    self._keep(found, t, m.start(), names)


# --- Tableaux : la colonne dit ce que contient la case --------------------------------------------

_NO = r"(?:n° ?|numero |no )?"
_COLUMNS = (
    (
        "personne",
        re.compile(
            r"(?:noms?|prenoms?)( (?:et|&) (?:pre)?noms?)?( complet| de famille)?|agents?|salaries?|employes?|"
            r"titulaires?|beneficiaires?|collaborateurs?|signataires?|interlocuteurs?"
        ),
    ),
    (
        "telephone",
        re.compile(r"(?:numero de )?(?:tel(?:ephones?)?|cel(?:lulaire)?|gsm|mobile|portable|whatsapp|contacts?)"),
    ),
    ("identite", re.compile(_NO + r"(?:npi|cip|cnib?|ifu|nif|cnss|matricule|passeport|securite sociale)")),
    ("compte", re.compile(_NO + r"(?:de )?(?:compte(?: bancaire)?|rib|iban)")),
    ("naissance", re.compile(r"(?:date de naissance|nee? le|naissance)")),
)
_PEOPLE_TABLE = re.compile(
    r"prenom|fonction|poste|grade|salaire|matricule|telephone|\btel\b|naissance|sexe|courriel|email|e-mail|signature|npi|cnss"
)
_LINE = re.compile(r"[^\n]+")


def _tables(t: _Text) -> None:
    head: list[str] = []
    kinds: list[str | None] = []
    for line in _LINE.finditer(t.text):
        raw = line.group()
        if raw.count("|") == 0:
            head = []
            continue
        cells = [(m.start(1) + line.start(), m.group(1)) for m in re.finditer(r"([^|]*)(?:\||$)", raw)]
        if not head:
            head = [re.sub(r"\(s\)|\(e\)", "", fold(c)).strip() for _, c in cells]
            personal = bool(_PEOPLE_TABLE.search(" ".join(head)))
            kinds = [
                next(
                    (
                        k
                        for k, r in _COLUMNS
                        if r.fullmatch(h.split(" – ")[-1].strip()) and (k != "personne" or personal)
                    ),
                    None,
                )
                for h in head
            ]
            continue
        for kind, (start, cell) in zip(kinds, cells, strict=False):
            value = cell.strip()
            if kind is None or not value:
                continue
            at = start + cell.index(value)
            if kind == "naissance":
                if day := _ANY_DAY.match(t.text, at):
                    t.add(*day.span(1), kind)
            elif kind == "personne":
                if re.match(rf"[{_U}][\w'’-]", value) and len(value) <= 60:
                    t.add(at, at + len(value), kind)
            elif _digits(value) >= 3:
                t.add(at, at + len(value), kind)


# --- Question de culture générale : le nom d'un personnage public est la question même ------------

_KNOWLEDGE = re.compile(
    r"\b(?:qui (?:est|sont|[ée]tai(?:t|ent)|fut|a|ont)|c['’]est qui|connai[st]|parle[sz]?[- ]moi|raconte|biographie|"
    r"vie de|"
    r"histoire|historique|[œo]e?uvres?|roman|livre|film|chanson|album|po[èe]me|th[ée]orie|th[ée]or[èe]me|philosoph\w+|"
    r"politiques?|pr[ée]sidents?|rois?|reines?|[ée]crivain\w*|auteure?s?|act(?:eur|rice)s?|artistes?|r[ée]volution|guerre|"
    r"invent\w+|d[ée]couv\w+|fondat\w+|c[ée]l[èe]bre|citation|mort|n[ée]e?|who (?:is|was|were)|"
    r"biography|history|famous|tell me about)\b",
    re.I,
)
_INTERNAL = re.compile(
    r"\b(?:salaires?|paie|prime|cong[ée]s?|absences?|dossiers?|contrats?|matricule|lettres?|courriers?|courriels?|e?-?mails?|"
    r"messages?|attestations?|certificats?|convocations?|avertissements?|sanctions?|licenci\w+|procuration|d[ée]cision|"
    r"factures?|dettes?|cr[ée]ances?|loyers?|baux|bail|dipl[ôo]mes?|cv|embauch\w+|salary|contract|letter|leave)\b",
    re.I,
)


# --- Repères --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mark:
    name: str
    kind: str
    value: str


_LABELS = r"PERSONNE|COURRIEL|T[EÉ]L[EÉ]PHONE|COMPTE|IDENTIT[EÉ]|NAISSANCE|ADRESSE|CONFIDENTIEL"
_IN_TEXT = re.compile(rf"\b({_LABELS})_(\d{{1,4}})")
_IN_REPLY = re.compile(rf"(?<!\w)(?:(?i:({_LABELS})\\?_\s?)|({_LABELS})[ \u00a0])(\d{{1,4}})([B-Z])?(?!\w)")
_PARTIAL = re.compile(r"(?<![^\W_])([A-Za-zÉé]{1,12})(\\?_?[ \u00a0]?\d{0,4}[B-Z]?)$")
_COMPACT = ("tel:", "wa.me/", "sms:")


def counts(marks: Iterable[Mark]) -> dict[str, int]:
    """Nombre de données masquées par nature. Une personne écrite de plusieurs façons compte une fois."""
    found = Counter(m.kind for m in marks if m.kind != "personne")
    people: list[set[str]] = []
    for words in sorted((_words(m.value) for m in marks if m.kind == "personne"), key=len, reverse=True):
        if not any(words <= other for other in people):
            people.append(words)
    return {k: n for k in MARKS if (n := len(people) if k == "personne" else found[k])}


def _words(name: str) -> set[str]:
    return {w for w in re.split(r"[\s.]+", fold(name)) if len(w) > 1}


def _surname(name: str) -> str:
    """Clé de l'ordre alphabétique : le nom écrit en capitales, sinon le dernier mot."""
    parts = name.split()
    capitals = [p for p in parts if p.isupper() and len(p) > 2] if not name.isupper() else parts[:1]
    return fold(" ".join([*(capitals or parts[-1:]), *parts]))


@dataclass
class Cover:
    """Textes masqués d'une demande et table des repères, gardée sur l'installation."""

    texts: list[str]
    marks: list[Mark] = field(default_factory=list)
    before: frozenset[str] = frozenset()  # repères déjà écrits dans les documents : laissés tels quels

    @property
    def note(self) -> str:
        """Consigne ajoutée pour le modèle, avec les repères réellement employés."""
        if not self.marks:
            return ""
        examples = list({m.kind: m.name for m in reversed(self.marks)}.values())[::-1][:4]
        text = NOTE.format(examples=", ".join(examples))
        twin = next((m.name for m in self.marks if not m.name[-1].isdigit()), None)
        text += VARIANT_NOTE.format(a=twin[:-1], b=twin) if twin else ""
        return text + (ORDER_NOTE if counts(self.marks).get("personne", 0) > 1 else "")

    def _values(self) -> dict[str, str]:
        return {m.name: m.value for m in self.marks}

    def _back(self, text: str, said: str, values: dict[str, str]) -> str:
        def one(m: re.Match) -> str:
            label = fold(m.group(1) or m.group(2)).upper()
            base = f"{label}_{int(m.group(3))}"
            value = values.get(base + (m.group(4) or "")) or values.get(base)
            if value is None:
                return m.group() if base in self.before else LOST
            if (said + text[: m.start()]).endswith(_COMPACT):
                return re.sub(r"[^\d+]", "", value)  # lien d'appel : le numéro s'y écrit sans espace
            return value

        return _IN_REPLY.sub(one, text)

    def restored(self, text: str) -> str:
        return self._back(text, "", self._values())

    def restore(self, pieces: Iterable[str]) -> Iterator[str]:
        """Remet les vraies valeurs au fil de la réponse. Un repère coupé entre deux morceaux est attendu."""
        values, held, said = self._values(), "", ""
        labels = list(MARKS.values())
        for piece in pieces:
            held += piece
            cut = len(held)
            if tail := _PARTIAL.search(held):
                word, rest = fold(tail.group(1)).upper(), tail.group(2)
                if (rest and word in labels) or (not rest and any(v.startswith(word) for v in labels)):
                    cut = tail.start()
            ready, held = held[:cut], held[cut:]
            if ready:
                out = self._back(ready, said, values)
                said = (said + ready)[-12:]
                yield out
        if held and not re.fullmatch(r"(?:" + "|".join(labels) + r")\\?_", fold(held).upper()):
            yield self._back(held, said, values)  # un repère resté inachevé (réponse coupée) n'est pas montré


class Masker:
    """Masquage d'une organisation : son annuaire et ses mots confidentiels, rien d'autre à régler."""

    def __init__(self, directory: Iterable[str] = (), terms: Iterable[str] = ()) -> None:
        full = (tuple(w for w in re.split(r"[\s,]+", fold(name)) if len(w) > 1) for name in directory)
        lex = lexicon()
        # « Service Achats » n'est pas une personne : un nom d'annuaire a deux mots, dont un qui n'est pas courant.
        self.directory: dict[str, list[frozenset[str]]] = {}
        for name in {
            f for f in full if 2 <= len(f) <= 6 and any(w not in lex.words and w not in lex.acronyms for w in f)
        }:
            for w in name:
                self.directory.setdefault(w, []).append(frozenset(name))
        chosen = sorted({t.strip() for t in terms if len(t.strip()) >= 2}, key=len, reverse=True)
        self.terms = re.compile(rf"(?<!\w)(?:{'|'.join(re.escape(t) for t in chosen)})(?!\w)", re.I) if chosen else None

    def _public(self, question: str | None) -> frozenset[str]:
        """Mots des noms à laisser dans une question de culture générale (« Qui est Victor Hugo ? ») : sans eux, l'IA
        ne peut rien répondre. Un nom de l'annuaire, un « M. », une autre donnée personnelle ou un sujet interne
        (salaire, contrat, lettre…) : tout est masqué comme d'habitude."""
        if not question or _INTERNAL.search(question) or _CIVILITY.search(question) or not _KNOWLEDGE.search(question):
            return frozenset()
        marks = self.cover([question]).marks
        words = {w for m in marks for w in _words(m.value)}
        if any(m.kind != "personne" for m in marks) or any(
            len(f & words) >= 2 for w in words for f in self.directory.get(w, ())
        ):
            return frozenset()
        return frozenset(words)

    def without_details(self, query: str) -> str:
        """Requête pour un moteur de recherche : ni coordonnées, ni numéros, ni mots confidentiels. Un repère n'y
        aurait aucun sens : la donnée est retirée. Le nom tapé par la personne reste, c'est ce qu'elle cherche."""
        cover = self.cover([query])
        text = cover.texts[0]
        for m in cover.marks:
            text = text.replace(m.name, m.value if m.kind == "personne" else "", 1)
        text = _BARE_PHONE.sub("", text)
        return re.sub(r"\s+", " ", text).strip()

    def cover(self, texts: Sequence[str], open_question: str | None = None) -> Cover:
        """Textes d'une même demande, masqués ensemble. ``open_question`` : question posée à l'IA hors des documents."""
        parts = [_Text(t) for t in texts]
        for t in parts:
            if self.terms:
                for m in self.terms.finditer(t.text):
                    t.add(*m.span(), "terme")
            _by_shape(t)
            _tables(t)
        people = _People(parts, self.directory, self._public(open_question))
        for t in parts:  # noms lus dans les colonnes : reconnus ensuite dans le texte
            for s in t.spans:
                if s.kind == "personne":
                    people.known.update(w for w in fold(t.text[s.start : s.end]).split() if len(w) > 2)
        found = people.strong()
        people.again(found)
        for t in parts:
            _bare_phones(t)
        return self._replace(parts)

    def _replace(self, parts: list[_Text]) -> Cover:
        before = frozenset(f"{m.group(1)}_{int(m.group(2))}" for t in parts for m in _IN_TEXT.finditer(t.text))
        taken: Counter[str] = Counter()
        for name in before:
            label, number = name.rsplit("_", 1)
            taken[label] = max(taken[label], int(number))
        names: dict[tuple[str, str], str] = {}
        marks: list[Mark] = []

        def mark(kind: str, value: str, name: str | None = None) -> str:
            value = re.sub(r"\s+", " ", value)
            if (hit := names.get((kind, value))) is not None:
                return hit
            if name is None:
                taken[MARKS[kind]] += 1
                name = f"{MARKS[kind]}_{taken[MARKS[kind]]}"
            names[kind, value] = name
            marks.append(Mark(name, kind, value))
            return name

        # Les écritures d'une même personne (« Koffi DOSSOU », « Dossou ») se suivent : la plus complète reçoit le
        # repère simple, les autres une lettre en plus. Les numéros suivent l'ordre alphabétique des noms de famille :
        # l'IA peut ainsi classer une liste sans connaître un seul nom.
        written = dict.fromkeys(
            re.sub(r"\s+", " ", t.text[s.start : s.end]) for t in parts for s in t.spans if s.kind == "personne"
        )
        people: list[tuple[list[str], set[str]]] = []
        for value in sorted(written, key=lambda v: -len(_words(v))):
            same = [p for p in people if _words(value) <= p[1]]
            if len(same) == 1 and len(same[0][0]) < 26:
                same[0][0].append(value)
            else:
                people.append(([value], _words(value)))
        # Même nombre de chiffres pour tous : triés comme du texte, « 1, 11, 4 » donneraient un faux classement.
        width = next(n for n in range(1, 9) if 10**n - max(10 ** (n - 1) - 1, taken["PERSONNE"]) > len(people))
        taken["PERSONNE"] = max(taken["PERSONNE"], 10 ** (width - 1) - 1)
        for forms, _ in sorted(people, key=lambda p: _surname(p[0][0])):
            base = mark("personne", forms[0])
            for i, value in enumerate(forms[1:]):
                mark("personne", value, f"{base}{chr(ord('B') + i)}")
        out = []
        for t in parts:
            pieces, at = [], 0
            for s in sorted(t.spans, key=lambda s: s.start):
                pieces += [t.text[at : s.start], mark(s.kind, t.text[s.start : s.end])]
                at = s.end
            out.append("".join(pieces) + t.text[at:])
        return Cover(out, marks, before)
