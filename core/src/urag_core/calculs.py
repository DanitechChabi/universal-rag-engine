# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le calcul refait par Ragoria (ADR-0103).

Un modèle de langue se trompe facilement dans une opération, et un résultat calculé (« 969 000 FCFA ») n'est écrit
dans aucun document : il était donc impossible de le prouver. Ici, le modèle pose seulement les opérations, une par
ligne, avant sa réponse. Le serveur les refait, retrouve d'où vient chaque chiffre (question, document, ligne
précédente) et corrige un résultat faux partout où la réponse le reprend.

Rien n'est exécuté : une petite grammaire (quatre opérations, parenthèses, pourcentages, dates plus ou moins une
durée) est lue caractère par caractère. Une ligne illisible n'est jamais présentée comme vérifiée.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, DivisionByZero, InvalidOperation, localcontext

MAX_LINES = 12
MAX_LINE = 300

# Placée après la QUESTION : en fin de consigne système, le modèle principal l'oubliait une fois sur deux.
CALCULATION_RULE = """CALCUL. Si la réponse demande une opération (total, remise, reste à payer, moyenne, écart, \
durée, date limite), elle COMMENCE par ce bloc : une seule opération par ligne et son résultat, avec les chiffres \
recopiés des extraits ou de la QUESTION et le numéro de l'extrait.
[CALCUL]
Loyer de l'année : 45 000 × 12 = 540 000 FCFA [2]
Remise de 5 % : 540 000 × 5 % = 27 000 FCFA [2]
À payer : 540 000 − 27 000 = 513 000 FCFA
[/CALCUL]
Une date limite se pose de la même façon : « Dernier jour : 15 mars 2027 − 10 jours = 5 mars 2027 [1] ». Aucun \
chiffre intermédiaire sans sa propre ligne, aucun mot au milieu d'une opération. Après le bloc, donne la réponse \
complète en une ou deux phrases avec ses numéros d'extraits [n], sans refaire le détail. S'il manque un \
chiffre pour une partie de la QUESTION, pose les autres opérations et dis ce qu'il faut préciser. Sans opération à \
faire, n'écris pas ce bloc."""

# Une petite IA d'ordinateur, mesurée (Qwen3 1,7B et 4B) : avec la consigne complète, elle recopie l'exemple ou répète
# la question ; avec celle-ci, elle pose ses opérations dans sa phrase.
CALCULATION_RULE_LOCAL = """CALCUL. Si la réponse demande une opération, écris d'abord chaque opération sur sa \
ligne, avec son résultat, par exemple « Total : 45 000 × 12 = 540 000 FCFA [2] ». Donne ensuite la réponse."""

_ASKS = re.compile(
    r"\b(combien|total|totaux|somme|co[uû]te?r?|co[uû]ts?|calcul\w*|"
    r"rembours\w+|perd\w*|remises?|r[ée]ductions?|rabais|pourcent\w*|moyennes?|diff[ée]rence|[ée]cart|"
    r"reste\w*|solde|acompte|p[ée]nalit\w+|int[ée]r[êe]ts?|avant quand|jusqu\w*|date limite|"
    r"[ée]ch[ée]ances?|expir\w+|anciennet[ée]|how (?:much|many|long)|cost|sum|deadline|discount|average|refund)\b|%",
    re.IGNORECASE,
)
# « Quel est le montant de la facture ? », « quand a lieu la réunion ? » : la réponse est écrite dans le document. Avec
# un nombre dans la question (« le prix pour 12 personnes »), il peut y avoir une opération.
_MAY_ASK = re.compile(
    r"\b(prix|tarifs?|montants?|factur\w*|devis|budget|pay\w+|pai\w+|vers\w+|d[ée]lais?|quel jour|quand|dur[ée]es?|"
    r"[âa]ge|price|amount|pay|due|when)\b",
    re.IGNORECASE,
)


def asks_calculation(question: str) -> bool:
    """La question peut-elle demander une opération ? Large exprès : une opération écrite dans la réponse est alors
    refaite et montrée, même quand aucune consigne n'est donnée."""
    return bool(_ASKS.search(question) or _MAY_ASK.search(question))


def calculation_rule(question: str, local: bool = False) -> str:
    """Consigne donnée au modèle avec cette question ; vide si la réponse se lit telle quelle."""
    counted = bool(re.search(r"\d", question)) and asks_calculation(question)
    if local:
        return CALCULATION_RULE_LOCAL if counted else ""
    return CALCULATION_RULE if counted or _ASKS.search(question) else ""


# --- Nombres et dates -------------------------------------------------------------------------------------------

_SP = " \u00a0\u202f\u2009"
_NUMBER = re.compile(
    rf"\d{{1,3}}(?:[{_SP}]\d{{3}})+(?!\d)(?:[.,]\d+)?|\d{{1,3}}(?:[.,]\d{{3}})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
)
_MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
_MONTH_NAMES = {m: i for i, m in enumerate(_MONTHS, 1)} | {"fevrier": 2, "aout": 8, "decembre": 12}
_MONTH_NAMES |= {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTH = "|".join(sorted(_MONTH_NAMES, key=len, reverse=True))
_DATE = re.compile(
    rf"(?P<d>\d{{1,2}})(?:er)?[{_SP}]+(?P<m>{_MONTH})[{_SP}]+(?P<y>\d{{4}})|"
    rf"(?P<d2>\d{{1,2}})/(?P<m2>\d{{1,2}})/(?P<y2>\d{{4}})|"
    rf"(?P<m3>{_MONTH})[{_SP}]+(?P<d3>\d{{1,2}}),?[{_SP}]+(?P<y3>\d{{4}})",
    re.IGNORECASE,
)
_WEEKDAY = re.compile(r"(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|\w+day)\s+(?=\d)", re.IGNORECASE)
_WORKING = re.compile(r"ouvr[ée]|ouvrable|working|business", re.IGNORECASE)
_UNITS = {
    "jour": "j", "jours": "j", "day": "j", "days": "j",
    "semaine": "s", "semaines": "s", "week": "s", "weeks": "s",
    "mois": "m", "month": "m", "months": "m",
    "an": "a", "ans": "a", "année": "a", "années": "a", "annee": "a", "annees": "a", "year": "a", "years": "a",
}  # fmt: skip
# Nombres écrits en lettres dans une question ou un document. « un », « une » : presque toujours l'article.
_WORDS = {
    "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8",
    "neuf": "9",
    "dix": "10", "onze": "11", "douze": "12", "treize": "13", "quatorze": "14", "quinze": "15", "seize": "16",
    "vingt": "20",
    "trente": "30", "quarante": "40", "cinquante": "50", "soixante": "60", "cent": "100", "mille": "1000",
    "two": "2", "three": "3", "four": "4", "five": "5", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30",
}  # fmt: skip
_SHARES = {  # « la moitié de l'acompte » : 50 %, 0,5 ou une division par 2
    "moitié": ("50", "0.5", "2"), "moitie": ("50", "0.5", "2"), "half": ("50", "0.5", "2"),
    "tiers": ("3",), "quart": ("25", "0.25", "4"), "double": ("2",), "triple": ("3",),
}  # fmt: skip
_DURATION = re.compile(rf"(\d+|[^\W\d_]+)(?=[{_SP}]+(?:\([^)]{{1,20}}\)[{_SP}]+)?([^\W\d_]+))")  # « 10 (dix) jours »
# Valeurs d'usage, sans document à montrer : douze mois, cent pour cent, trois cent soixante-cinq jours…
_USUAL = {Decimal(n) for n in ("1", "7", "12", "24", "30", "52", "60", "100", "360", "365")}


def number(text: str, english: bool = False) -> Decimal | None:
    """« 1 140 000 », « 95.000 », « 12,5 » → valeur. Une virgule suivie de trois chiffres sépare les milliers en
    anglais ou quand elle se répète ; en français, c'est une décimale."""
    s = re.sub(rf"[{_SP}]", "", text)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", s) and (english or s.count(",") > 1 or "." in s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def show_number(value: Decimal, english: bool = False) -> str:
    """Écriture d'usage : « 1 140 000 » et « 12,50 » en français, « 1,140,000 » et « 12.50 » en anglais."""
    whole, _, cents = f"{abs(value):f}".partition(".")
    whole = re.sub(r"(?<=\d)(?=(?:\d{3})+$)", "," if english else "\u202f", whole)
    return ("−" if value < 0 else "") + whole + (("." if english else ",") + cents if cents.strip("0") else "")


def read_date(m: re.Match[str]) -> date | None:
    d, mth, y = (
        (m["d"], m["m"], m["y"]) if m["d"] else (m["d2"], m["m2"], m["y2"]) if m["d2"] else (m["d3"], m["m3"], m["y3"])
    )
    month = int(mth) if mth.isdigit() else _MONTH_NAMES[mth.lower()]
    try:
        return date(int(y), month, int(d))
    except ValueError:
        return None


def show_date(d: date, english: bool = False) -> str:
    if english:
        return f"{d.day} {calendar.month_name[d.month]} {d.year}"
    return f"{'1er' if d.day == 1 else d.day} {_MONTHS[d.month - 1]} {d.year}"


def add_months(d: date, months: int) -> date:
    """De quantième à quantième ; le 31 janvier plus un mois tombe le dernier jour de février."""
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


# --- Une ligne de calcul ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    """Morceau d'une opération. ``origin`` : ``document`` (avec ``rank``), ``question``, ``resultat``, ``usuel``,
    ``inconnu`` ; ``None`` pour un signe."""

    text: str
    value: Decimal | date | None = None
    percent: bool = False
    unit: str | None = None  # j, s, m, a : durée ajoutée à une date
    origin: str | None = None
    rank: int | None = None

    @property
    def is_sign(self) -> bool:
        return self.value is None


@dataclass(frozen=True)
class Line:
    label: str
    terms: tuple[Term, ...]
    result: str  # écriture du résultat, refait par le serveur
    unit: str
    state: str  # juste | corrige | non_verifie
    value: Decimal | date | None = None
    stated: str | None = None  # résultat écrit par le modèle, s'il était faux
    refs: tuple[int, ...] = ()

    def to_json(self) -> dict:
        return {
            "libelle": self.label,
            "termes": [
                {"t": x.text, **({"o": x.origin} if x.origin else {}), **({"r": x.rank} if x.rank else {})}
                for x in self.terms
            ],
            "resultat": self.result,
            **({"unite": self.unit} if self.unit else {}),
            "etat": self.state,
            **({"avant": self.stated} if self.stated else {}),
        }


class _Unreadable(ValueError):
    pass


_SIGNS = {
    "+": "+",
    "-": "−",
    "−": "−",
    "–": "−",
    "—": "−",
    "×": "×",
    "*": "×",
    "·": "×",
    "÷": "÷",
    "/": "÷",
    "(": "(",
    ")": ")",
}
_REF = re.compile(r"\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")


def _tokens(text: str, english: bool) -> list[Term]:
    out: list[Term] = []
    i = 0
    text = _WEEKDAY.sub("", text)
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if m := _DATE.match(text, i):
            if (d := read_date(m)) is None:
                raise _Unreadable(m[0])
            out.append(Term(m[0].strip(), d))
            i = m.end()
            continue
        if m := _NUMBER.match(text, i):
            value = number(m[0], english)
            if value is None:
                raise _Unreadable(m[0])
            i = m.end()
            if p := re.match(rf"[{_SP}]*(?:%|pour[{_SP}]cent\b|percent\b)", text[i:]):
                out.append(Term(f"{m[0]}\u202f%", value, percent=True))
                i += p.end()
                continue
            word = re.match(rf"[{_SP}]*([^\W\d_]+)", text[i:])
            if word and word[1].lower() != "x":
                unit = _UNITS.get(word[1].lower())
                follow = text[i:]
                # L'unité reste lisible (« 12 personnes ») ; « FCFA/personne » n'est pas une division.
                rest = re.match(rf"(?:[{_SP}]*[^\W\d_][\w'’.]*(?:/[^\W\d_]+)*)+", follow)
                said = rest[0].rstrip() if rest else word[0]
                said = re.split(rf"[{_SP}]+x(?=[{_SP}]|$)", said, maxsplit=1)[0]
                if _WORKING.search(said):  # jours fériés inconnus : une date en jours ouvrés n'est pas refaite
                    unit = None
                out.append(Term((m[0] + said).strip(), value, unit=unit))
                i += len(said)
                continue
            out.append(Term(m[0], value))
            continue
        if c in _SIGNS:
            out.append(Term(_SIGNS[c]))
        elif c in "xX" and (i + 1 == len(text) or not text[i + 1].isalpha()):
            out.append(Term("×"))
        elif c in "€$£" or c.isalpha() or c in "'’.,:;°":
            m = re.match(r"[^\W\d_]+|.", text[i:])  # mot isolé (« F », « francs ») : sans effet sur l'opération
            i += len(m[0])
            continue
        else:
            raise _Unreadable(c)
        i += 1
    return out


def _evaluate(terms: list[Term]) -> Decimal | date:
    """Grammaire usuelle : × et ÷ avant + et −, parenthèses, « 1 140 000 − 15 % » retire 15 % du montant."""
    at = 0

    def peek() -> str | None:
        return terms[at].text if at < len(terms) and terms[at].is_sign else None

    def atom() -> tuple[Decimal | date, Term | None]:
        nonlocal at
        if at >= len(terms):
            raise _Unreadable("fin")
        t = terms[at]
        at += 1
        if t.value is not None:
            return (t.value / 100 if t.percent else t.value), t
        if t.text == "(":
            v = add()
            if peek() != ")":
                raise _Unreadable("parenthèse")
            at += 1
            return v, None
        if t.text == "−":
            v, _ = atom()
            if isinstance(v, date):
                raise _Unreadable("date")
            return -v, None
        raise _Unreadable(t.text)

    def multiply() -> tuple[Decimal | date, Term | None]:
        nonlocal at
        v, only = atom()
        while peek() in ("×", "÷"):
            sign = peek()
            at += 1
            w, _ = atom()
            if isinstance(v, date) or isinstance(w, date):
                raise _Unreadable("date")
            v, only = (v * w if sign == "×" else v / w), None
        return v, only

    def add() -> Decimal | date:
        nonlocal at
        v, _ = multiply()
        while peek() in ("+", "−"):
            sign = 1 if peek() == "+" else -1
            at += 1
            w, term = multiply()
            if isinstance(v, date):
                v = _shift(v, w, term, sign)
            elif isinstance(w, date):
                raise _Unreadable("date")
            elif term is not None and term.percent:
                v = v * (1 + sign * w)
            else:
                v = v + sign * w
        return v

    value = add()
    if at != len(terms):
        raise _Unreadable("reste")
    return value


def _shift(d: date, by: Decimal | date, term: Term | None, sign: int) -> date | Decimal:
    if isinstance(by, date):
        if sign > 0:
            raise _Unreadable("deux dates")
        return Decimal((d - by).days)
    if term is None or term.unit is None or by != by.to_integral_value() or abs(by) > 40000:
        raise _Unreadable("durée")
    n = sign * int(by)
    try:
        if term.unit in "js":
            return d + timedelta(days=n * (7 if term.unit == "s" else 1))
        return add_months(d, n * (12 if term.unit == "a" else 1))
    except (ValueError, OverflowError) as e:
        raise _Unreadable("date") from e


@dataclass
class _Source:
    """Chiffres et dates lus dans un texte, pour retrouver d'où vient un terme."""

    numbers: set[Decimal] = field(default_factory=set)
    percents: set[Decimal] = field(default_factory=set)
    dates: set[date] = field(default_factory=set)
    durations: set[tuple[Decimal, str]] = field(default_factory=set)

    @classmethod
    def of(cls, text: str) -> _Source:
        out = cls()
        for m in _DATE.finditer(text):
            if d := read_date(m):
                out.dates.add(d)
        for m in _NUMBER.finditer(text):
            for english in (False, True):
                if (v := number(m[0], english)) is not None:
                    out.numbers.add(v)
                    if re.match(rf"[{_SP}]*(?:%|pour[{_SP}]cent|percent)", text[m.end() : m.end() + 12]):
                        out.percents.add(v)
        for m in _DURATION.finditer(text.lower()):
            value = number(m[1]) if m[1][0].isdigit() else Decimal(_WORDS.get(m[1], "0"))
            if value and m[2] in _UNITS:
                out.durations.add((value, _UNITS[m[2]]))
        for word in re.findall(r"[^\W\d_]+", text.lower()):
            if word in _WORDS:
                out.numbers.add(Decimal(_WORDS[word]))
            for v in _SHARES.get(word, ()):
                out.numbers.add(Decimal(v))
                out.percents.add(Decimal(v))
        return out

    def has(self, t: Term) -> bool:
        if isinstance(t.value, date):
            return t.value in self.dates
        if t.unit:  # « 10 jours » se prouve par « 10 jours », pas par « 10 inscrits »
            return (t.value, t.unit) in self.durations
        return t.value in (self.percents if t.percent else self.numbers)


@dataclass
class Calculation:
    """Lignes refaites, dans l'ordre ; ``corrections`` : résultat faux → résultat juste."""

    question: str
    texts: list[str]
    english: bool = False
    lines: list[Line] = field(default_factory=list)
    corrections: list[tuple[Decimal | date, str]] = field(default_factory=list)
    agrees: bool = True  # la réponse reprend bien le dernier résultat

    def __post_init__(self) -> None:
        self._asked = _Source.of(self.question)
        self._read = [_Source.of(t) for t in self.texts]
        self._wrong: dict[Decimal | date, Decimal | date] = {}

    # -- lecture des lignes

    def add(self, raw: str) -> bool:
        """Refait une ligne « libellé : opération = résultat unité [n] ». Faux : ce n'est pas une opération."""
        raw = re.sub(r"[≈≃≅]", "=", raw)
        if len(self.lines) >= MAX_LINES or len(raw) > MAX_LINE or "=" not in raw:
            return False
        refs = tuple(
            dict.fromkeys(
                n
                for g in _REF.findall(raw)
                for n in (int(x) for x in re.split(r"\s*[,;]\s*", g))
                if 1 <= n <= len(self.texts)
            )
        )
        text = _REF.sub(" ", re.sub(r"[*`_]{2}|^[\s>*•·-]+(?=\D)|`", "", raw)).strip().rstrip(".;")
        *before, right = text.split("=")
        operation = before[-1]
        # « Annulation : moitié de l'acompte → 180 000 ÷ 2 » : l'opération est après la flèche.
        lead, arrow, rest = re.sub(r"->|=>|⇒", "→", operation).rpartition("→")
        if arrow and re.search(r"\d", rest):
            operation = re.sub(r"\s*:", ",", lead).strip() + f" : {rest}"
        label, colon, rest = operation.rpartition(":")
        if colon:
            operation = rest
        elif len(before) > 1:  # « Total = 95 000 × 12 = 1 140 000 »
            label = before[0].strip(" :")
        stated = self._stated(right)
        if stated is None or not re.search(r"\d", operation):
            return False
        value, unit, shown = stated
        label = re.sub(r"\s+", " ", label).strip(" -–—*")[:120]
        try:
            with localcontext() as ctx:
                ctx.prec = 40
                terms = [self._corrected(t) for t in _tokens(operation, self.english)]
                if len(terms) < 2:  # « Prix : 95 000 = 95 000 » : rien à calculer
                    return False
                found = _evaluate(terms)
        except (_Unreadable, DivisionByZero, InvalidOperation):
            plain = Term(re.sub(r"\s+", " ", operation).strip()[:160], None)
            self.lines.append(Line(label, (plain,), shown, unit, "non_verifie", None, refs=refs))
            return True
        terms = [t if t.is_sign else self._traced(t, refs) for t in terms]
        if unit and unit != "%":  # « 95 000 FCFA × 12 = 1 140 000 FCFA » : l'unité du résultat suffit
            terms = [replace(t, text=t.text.removesuffix(unit).rstrip()) if t.unit is None else t for t in terms]
        right_value, right_shown = self._settle(found, value, shown)
        if right_shown == shown or right_value == value:
            line = Line(label, tuple(terms), shown, unit, "juste", value, refs=refs)
        else:
            self._wrong[value] = right_value
            self.corrections.append((value, right_shown))
            line = Line(label, tuple(terms), right_shown, unit, "corrige", right_value, shown, refs)
        self.lines.append(line)
        return True

    def read_answer(self, answer: str, start: int = 0) -> None:
        """Opérations écrites dans une phrase : « 95 000 × 12 = 1 140 000 » ou « 5 mars 2027 (15 mars 2027 −
        10 jours) ». Un résultat faux n'est corrigé qu'après un signe « = » et si chaque chiffre a une origine :
        une parenthèse peut dire autre chose qu'un calcul."""
        for m in _INLINE.finditer(answer, start):
            operation, result = (m["op"], m["res"]) if m["op"] else (m["op2"], m["res2"])
            before = re.split(r"[.!?;\n]", _REF.sub(" ", answer[: m.start()]))[-1]
            label = re.sub(r"[*_`#>]", "", before).strip(" :,-–—•")
            refs = "".join(_REF.findall(answer[m.end() :].split("\n")[0])[:1])
            count, fixed, wrong = len(self.lines), len(self.corrections), dict(self._wrong)
            line = f"{label if len(label) <= 60 else ''} : {operation} = {result}" + (f" [{refs}]" if refs else "")
            if not self.add(line):
                continue
            last = self.lines[-1]
            sure = m["op2"] and all(t.is_sign or t.origin != "inconnu" for t in last.terms)
            if not last.value or not (last.state == "juste" or (last.state == "corrige" and sure)):
                del self.lines[count:], self.corrections[fixed:]
                self._wrong = wrong

    def _stated(self, right: str) -> tuple[Decimal | date, str, str] | None:
        right = _WEEKDAY.sub("", right).strip()
        if m := _DATE.search(right):
            d = read_date(m)
            return (d, "", show_date(d, self.english)) if d else None
        m = re.search(rf"(?P<minus>[-−–]\s*)?(?P<n>{_NUMBER.pattern})", right)
        if m is None or (value := number(m["n"], self.english)) is None:
            return None
        value = -value if m["minus"] else value
        after = right[m.end() :].strip()
        unit = "%" if after.startswith("%") else re.split(r"[(,;.]", after, maxsplit=1)[0].strip()[:24]
        cents = re.search(r"[.,](\d{1,2})$", m["n"])
        return value, unit, show_number(value.quantize(Decimal(10) ** -len(cents[1])) if cents else value, self.english)

    def _settle(self, found: Decimal | date, stated: Decimal | date, shown: str) -> tuple[Decimal | date, str]:
        """Résultat juste. Un arrondi du modèle (33 333 pour 33 333,33) est gardé tel quel."""
        if isinstance(found, date) or isinstance(stated, date):
            if type(found) is not type(stated):
                # « 10 jours » écrit pour une date, ou l'inverse : l'opération fait foi.
                return found, show_date(found, self.english) if isinstance(found, date) else show_number(
                    found, self.english
                )
            return found, show_date(found, self.english) if isinstance(found, date) else shown
        places = max(0, -stated.as_tuple().exponent)
        if abs(found - stated) <= Decimal(5).scaleb(-places - 1):
            return stated, shown
        keep = 0 if found == found.to_integral_value() else max(2, min(places, 4))
        right = found.quantize(Decimal(1).scaleb(-keep), rounding=ROUND_HALF_UP)
        return right, show_number(right, self.english)

    def _corrected(self, t: Term) -> Term:
        """Un résultat corrigé plus haut est repris juste dans les lignes suivantes."""
        if t.is_sign or t.percent or t.value not in self._wrong or self._known(t):
            return t
        right = self._wrong[t.value]
        text = show_date(right, self.english) if isinstance(right, date) else show_number(right, self.english)
        return replace(t, value=right, text=text)

    def _known(self, t: Term) -> bool:
        return self._asked.has(t) or any(s.has(t) for s in self._read)

    def _traced(self, t: Term, refs: tuple[int, ...]) -> Term:
        if any(t.value == x.value and not t.percent for x in self.lines if x.value is not None):
            return replace(t, origin="resultat")
        if self._asked.has(t):
            return replace(t, origin="question")
        # L'extrait cité par la ligne d'abord : le même chiffre peut se trouver dans plusieurs documents.
        for n in [*refs, *(i for i in range(1, len(self.texts) + 1) if i not in refs)]:
            if self._read[n - 1].has(t):
                # « ÷ 2 » : un petit chiffre se trouve dans tout document, il ne prouve rien à lui seul.
                small = not t.percent and not t.unit and isinstance(t.value, Decimal) and t.value < 10
                return replace(t, origin="usuel") if small else replace(t, origin="document", rank=n)
        return replace(t, origin="usuel" if t.value in _USUAL else "inconnu")

    # -- ce que la réponse en fait

    def sentence(self) -> str:
        """Réponse minimale quand le modèle s'est arrêté après ses opérations."""
        x = self.lines[-1]
        return f"{x.label or 'Résultat'} : {x.result}{' ' + x.unit if x.unit else ''}."

    @property
    def verified(self) -> bool:
        """Toutes les opérations refaites, et chaque chiffre retrouvé dans la question ou un document."""
        return bool(self.lines) and all(
            x.state != "non_verifie" and all(t.origin != "inconnu" for t in x.terms) for x in self.lines
        )

    @property
    def ranks(self) -> dict[int, bool]:
        """Extraits d'où viennent les chiffres, dans l'ordre où ils servent ; vrai si le modèle les a cités."""
        cited = {n for x in self.lines for n in x.refs}
        return {n: n in cited for n in dict.fromkeys(t.rank for x in self.lines for t in x.terms if t.rank)}

    def known_numbers(self) -> list[str]:
        """Chiffres que la réponse peut écrire sans qu'un extrait les contienne : résultats refaits, et chiffres de
        la question entrés dans une opération."""
        out = [x.result for x in self.lines if x.state != "non_verifie"]
        return out + [t.text for x in self.lines for t in x.terms if t.origin == "question"]

    def correct(self, answer: str) -> str:
        """Remplace dans la réponse chaque résultat faux par le résultat refait."""
        for wrong, right in self.corrections:
            if isinstance(wrong, date):
                answer = _DATE.sub(lambda m, w=wrong, r=right: r if read_date(m) == w else m[0], answer)
            elif not self._known(Term("", wrong)):
                answer = _NUMBER.sub(
                    lambda m, w=abs(wrong), r=right: r if number(m[0], self.english) == w else m[0], answer
                )
        return answer

    def compare(self, answer: str) -> None:
        """Une réponse qui ne reprend pas le dernier résultat et avance un chiffre venu de nulle part contredit le
        calcul : l'écran le dit. Un résultat arrondi (« environ 13 » pour 13,16) n'est pas une contradiction."""
        last = self.lines[-1] if self.lines else None
        if last is None or last.value is None:
            return
        results = [x.value for x in self.lines if x.value is not None]
        said = _Source.of(_REF.sub(" ", answer))
        if isinstance(last.value, date):
            stray = {d for d in said.dates if d not in results and not self._known(Term("", d))}
            self.agrees = last.value in said.dates or not stray
            return
        numbers = {n for n in said.numbers if n >= 10}
        rounded = {n for n in said.numbers for r in results if not isinstance(r, date) and _rounds_to(abs(r), n)}
        stray = {n for n in numbers - rounded if not self._known(Term("", n)) and n not in _USUAL}
        self.agrees = any(_rounds_to(abs(last.value), n) for n in said.numbers) or not stray

    def to_json(self) -> dict:
        return {
            "type": "calcul",
            "lignes": [x.to_json() for x in self.lines],
            "verifie": self.verified,
            **({} if self.agrees else {"ecart": True}),
        }


def renumbered(sheet: dict | None, new: dict[int, int]) -> dict | None:
    """La fiche de calcul, avec les numéros de source de la réponse une fois remis dans l'ordre (ADR-0147)."""
    if sheet is None:
        return None
    lines = [
        {**line, "termes": [{**x, "r": new.get(x["r"], x["r"])} if "r" in x else x for x in line["termes"]]}
        for line in sheet["lignes"]
    ]
    return {**sheet, "lignes": lines}


_VALUE = rf"(?:{_DATE.pattern}|{_NUMBER.pattern})(?:[{_SP}]?(?:[^\W\d_]{{1,12}}|[€$£%]))?"
_VALUE = re.sub(r"\?P<\w+>", "?:", _VALUE)
_SPACED = rf"[{_SP}][-+−–×÷*/x][{_SP}]"
_INLINE = re.compile(
    rf"(?P<res>{_VALUE})[{_SP}]*\((?P<op>{_VALUE}[^()=\n]*?{_SPACED}[^()=\n]*)\)|"
    rf"(?P<op2>{_VALUE}(?:{_SPACED}{_VALUE})+)[{_SP}]*[=≈][{_SP}]*(?P<res2>{_VALUE})",
    re.IGNORECASE,
)


# Début possible d'une opération : la suite est attendue avant d'être montrée, le temps de la refaire.
_MAY_COUNT = re.compile(
    rf"{_VALUE}[{_SP}*]{{0,4}}(?:[-+−–×÷*/x=≈(]|\Z)|"
    rf"\d[\d{_SP}.,/]{{0,24}}\Z|\d{{1,2}}(?:er)?[{_SP}][^\W\d_]{{1,10}}[{_SP}]\d{{0,4}}\Z",  # chiffre ou date en cours
    re.IGNORECASE,
)
_PHRASE_END = re.compile(r"\n|[.!?;](?=\s)")


def _rounds_to(value: Decimal, said: Decimal) -> bool:
    return abs(value - said) <= Decimal(5).scaleb(said.as_tuple().exponent - 1)


# --- Lecture du flux --------------------------------------------------------------------------------------------

_OPEN = re.compile(r"(?<![*_#\s])[*_#\s]*\[\s*CALCULS?\s*\][*_]*[ \t]*:?[ \t]*\n?", re.IGNORECASE)
_CLOSE = re.compile(r"(?<![*_\s])[*_\s]*\[\s*/\s*CALCULS?\s*\][*_]*\s*", re.IGNORECASE)
_MAY_OPEN = re.compile(
    r"(?<![*_#\s])[*_#\s]*(?:\[\s*(?:C(?:A(?:L(?:C(?:U(?:L(?:S)?)?)?)?)?)?)?\s*\]?[*_]*[ \t]*:?[ \t]*)?\Z",
    re.IGNORECASE,
)


_BARE = re.compile(rf"\s*(?:[*•-]\s+)?[^.!?:=\n]{{2,60}}[{_SP}]*[:=][{_SP}*]*[\d(]")
_FACT = re.compile(rf":[{_SP}*]*[\d(]")
_START = 70  # caractères attendus au plus avant de savoir si la réponse commence par un calcul


class CalculationReader:
    """Retire le bloc [CALCUL] du texte montré, ligne par ligne, et refait chaque opération au passage.

    Si une ligne a été corrigée, la suite est retenue jusqu'au bout : un résultat faux n'est jamais affiché."""

    def __init__(self, question: str, texts: list[str], english: bool = False) -> None:
        self.calculation = Calculation(question, texts, english)
        self._sent = 0

    def fresh(self) -> dict | None:
        """Lignes refaites depuis le dernier appel (fiche affichée au fur et à mesure), sinon ``None``."""
        if len(self.calculation.lines) == self._sent:
            return None
        self._sent = len(self.calculation.lines)
        return self.calculation.to_json()

    def read(self, stream: Iterable[str]) -> Iterator[str]:
        """Texte de la réponse sans le bloc. Un morceau vide signale qu'une ligne vient d'être refaite.

        Sans bloc, une phrase qui pose une opération attend sa fin : un résultat faux y est corrigé avant d'être vu."""
        said = held = ""
        block = False  # le modèle a posé son bloc : ses phrases ne sont plus relues
        for piece in self._without_block(stream):
            if not piece:
                block = True
                yield piece
                continue
            if block and not held:
                yield piece
                continue
            held += piece
            while m := _MAY_COUNT.search(held):
                end = _PHRASE_END.search(held, m.start())
                if end is None:
                    break
                yield from self._phrase(said, held[: end.end()])
                said, held = said + held[: end.end()], held[end.end() :]
            cut = m.start() if m else len(held)
            if cut:
                yield self.calculation.correct(held[:cut])
                said, held = said + held[:cut], held[cut:]
        if held:
            yield from self._phrase(said, held)

    def _phrase(self, said: str, phrase: str) -> Iterator[str]:
        self.calculation.read_answer(said + phrase, len(said))
        yield self.calculation.correct(phrase)
        if len(self.calculation.lines) > self._sent:
            yield ""

    def _without_block(self, stream: Iterable[str]) -> Iterator[str]:
        held, inside, late = "", False, ""
        started, facts = False, []  # bloc sans [CALCUL] au début : lignes lues, rendues si ce n'en était pas un
        for piece in stream:
            held += piece
            while True:
                if inside:
                    if m := _CLOSE.search(held):
                        if m.end() == len(held):
                            break  # la suite dira si la fermeture est finie (« [/CALCUL]** »)
                        self._lines(held[: m.start()])
                        held, inside, started, facts = held[m.end() :], False, True, []
                        yield ""
                        continue
                    cut = held.find("\n")
                    if cut < 0:
                        break
                    line, held = held[:cut], held[cut + 1 :]
                    if line.strip() and not self.calculation.add(line):
                        if self._is_prose(line):
                            # Bloc jamais refermé : le modèle est passé à sa réponse.
                            held, inside, started = "\n".join([*facts, line, held]), False, True
                            facts = []
                        elif not started:
                            facts.append(line)
                    yield ""
                    continue
                if m := _OPEN.search(held):
                    before, held, inside, started = held[: m.start()], held[m.end() :], True, True
                    if before:
                        late += before if self.calculation.corrections else ""
                        yield "" if self.calculation.corrections else before
                    continue
                if not started:
                    # « [CALCUL] » oublié : la réponse commence par « Prix : 60 000… » ou « Total = 95 000 × 12… ».
                    if _BARE.match(held):
                        inside = True
                        continue
                    if len(held) < _START and not re.search(r"[.!?\n]", held.strip()):
                        break
                    started = True
                keep = _MAY_OPEN.search(held)
                out, held = held[: keep.start()], held[keep.start() :]
                if self.calculation.corrections:
                    late += out
                elif out:
                    yield out
                break
        if inside and (started or _CLOSE.search(held)):
            held = self._lines(_CLOSE.sub("\n", held))
        elif inside:  # ce n'était pas un bloc : des faits chiffrés, rendus tels quels
            held = "\n".join([*facts, *(x for x in held.split("\n") if not self.calculation.add(x))])
        if self.calculation.corrections:
            yield self.calculation.correct(late + held)
        elif held:
            yield held

    def _lines(self, block: str) -> str:
        """Dernières lignes d'un bloc ; renvoie ce qui n'est pas un calcul."""
        other = [x for x in block.split("\n") if x.strip() and not self.calculation.add(x) and self._is_prose(x)]
        return "\n".join(other)

    @staticmethod
    def _is_prose(line: str) -> bool:
        """Phrase de la réponse, et non un fait posé en tête du bloc (« Prix de la formation : 60 000 FCFA [2] »)."""
        if "=" in line or len(re.findall(r"[^\W\d_]{2,}", line)) < 4:
            return False
        return line.rstrip(" *").endswith((".", "!", "?")) or not _FACT.search(line)
