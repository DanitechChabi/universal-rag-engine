# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Construction du contexte numéroté et validation des citations (section 8.3, docs/SECURITY.md §6).

Les extraits sont des **données** : ils sont encadrés, et tout délimiteur présent
dans le texte d'un document est neutralisé. Seules les références ``[n]`` qui
correspondent à un extrait réellement fourni sont conservées ; titres, pages et
versions viennent de la base, jamais du texte généré.
"""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from ..retrieval import Passage

OPEN, CLOSE = "<<<EXTRAIT", "EXTRAIT>>>"
_CITE = re.compile(r"\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")
_SPAN = re.compile(r"\[(\d{1,3})\s?[-–—‑]\s?(\d{1,3})\]")  # « [1-4] » : plusieurs renvois d'un coup
_CORNERS = re.compile(
    r"\s*【\s*(\d{1,3})(?:\s*[†:,][^】]*)?】"
)  # « 【1】 », « 【1†L3】 » : notation propre à certaines IA
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\((?:https?|ftp|data|javascript):[^)]*\)", re.IGNORECASE)
_HTML = re.compile(r"<\s*/?\s*(?:img|a|script|iframe|style|svg|object|embed)[^>]*>", re.IGNORECASE)
_RAW_URL = re.compile(r"\b(?:https?|ftp)://\S+", re.IGNORECASE)

INSUFFICIENT = "Les documents disponibles ne permettent pas de répondre avec suffisamment de certitude."


def neutralize(text: str) -> str:
    """Empêche un document de fermer son bloc ou d'imiter un autre extrait."""
    text = text.replace("<<<", "‹‹‹").replace(">>>", "›››")
    return re.sub(r"^\s*\[(\d+)\]", r"(\1)", text, flags=re.MULTILINE)


def pages_label(p: Passage) -> str:
    if p.page_start is None:
        return ""
    return f"page {p.page_start}" if p.page_end in (None, p.page_start) else f"pages {p.page_start}-{p.page_end}"


def build_context(passages: list[Passage]) -> str:
    parts = []
    for n, p in enumerate(passages, start=1):
        head = " — ".join(
            x for x in (p.title, p.context, p.source_name, pages_label(p), " > ".join(p.section_path)) if x
        )
        if p.warning:
            head += f" — AVERTISSEMENT : {p.warning}"
        if p.also_in:
            head += " — même passage aussi dans : " + ", ".join(t for _, t in p.also_in)
        parts.append(f"[{n}] {neutralize(head)}\n{OPEN}\n{neutralize(p.text)}\n{CLOSE}")
    return "\n\n".join(parts)


@dataclass(frozen=True)
class Citation:
    rank: int
    passage: Passage
    inferred: bool = False  # ajoutée par l'attribution automatique, pas par le modèle


@dataclass(frozen=True)
class ValidatedAnswer:
    text: str
    citations: list[Citation]
    removed: int
    insufficient: bool


def sanitize(answer: str, keep_code: bool = False) -> str:
    """Rendu sûr : pas d'image, pas de lien externe, pas de HTML actif dans la réponse générée.

    ``keep_code`` (discussion, ADR-0058) : le contenu des blocs de code ``` est laissé intact ; l'interface
    l'affiche comme du texte brut, jamais interprété (une page HTML/CSS demandée reste lisible)."""
    if keep_code:
        parts = re.split(r"(```[\s\S]*?```)", answer)
        return "".join(p if p.startswith("```") else sanitize(p) for p in parts)
    answer = _IMAGE.sub("", _CORNERS.sub(r" [\1]", answer))
    answer = _LINK.sub(r"\1", answer)
    answer = _HTML.sub("", answer)
    return _RAW_URL.sub("[lien retiré]", answer)


_SENTENCE = re.compile(r"(?<=[.!?])(\s+)(?=[A-ZÀÂÉÈÊÎÔÛÇ0-9«\"])|(\s*\n\s*)")


def _pieces(answer: str) -> list[str]:
    """Phrases et séparateurs en alternance (phrase, blanc, phrase…) : les sauts de ligne, listes et
    paragraphes de la réponse sont rendus tels quels après la vérification des citations.

    Chaque ligne est aussi une unité (ADR-0086) : une ligne de tableau ou une puce sans point final est
    vérifiée avec ses propres renvois, pas avec ceux des lignes suivantes."""
    parts = _SENTENCE.split(answer)
    # split avec deux groupes : (texte, sép. phrase, sép. ligne, texte…) → (texte, séparateur, texte…)
    out = [parts[0]]
    for k in range(1, len(parts), 3):
        out.append(parts[k] if parts[k] is not None else parts[k + 1])
        out.append(parts[k + 2])
    return out


_NUMERIC = re.compile(r"\b[\w/.-]*\d[\w/.-]*\b")
_WORD = re.compile(r"[a-zàâäéèêëîïôöùûüç]{6,}")


_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("janvier", "january", "jan"),
            ("février", "fevrier", "february", "feb"),
            ("mars", "march", "mar"),
            ("avril", "april", "apr"),
            ("mai", "may"),
            ("juin", "june", "jun"),
            ("juillet", "july", "jul"),
            ("août", "aout", "august", "aug"),
            ("septembre", "september", "sept", "sep"),
            ("octobre", "october", "oct"),
            ("novembre", "november", "nov"),
            ("décembre", "decembre", "december", "dec"),
        ],
        start=1,
    )
    for m in names
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_DMY = re.compile(rf"\b(\d{{1,2}})(?:er)? ({_MONTH})\.? (\d{{4}})\b")
_DATE_MDY = re.compile(rf"\b({_MONTH})\.? (\d{{1,2}}),? (\d{{4}})\b")
_DATE_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def _date(day: str, month: int, year: str, original: str) -> str:
    d = int(day)
    return f"{d:02d}/{month:02d}/{year}" if 1 <= d <= 31 and 1 <= month <= 12 else original


def _norm_dates(text: str) -> str:
    """« 7 septembre 2026 », « September 7, 2026 » et « 7/9/2026 » deviennent « 07/09/2026 »."""
    text = _DATE_DMY.sub(lambda m: _date(m[1], _MONTHS[m[2]], m[3], m[0]), text)
    text = _DATE_MDY.sub(lambda m: _date(m[2], _MONTHS[m[1]], m[3], m[0]), text)
    return _DATE_NUM.sub(lambda m: _date(m[1], int(m[2]), m[3], m[0]), text)


def _norm(text: str) -> str:
    text = re.sub(r"\s+", " ", text.lower().replace("\u202f", " ").replace("\u00a0", " "))
    return re.sub(r"(\d) ?[-–—] ?(\d)", r"\1-\2", text)  # « loi n° 2025 — 19 » (OCR) = « 2025-19 »


def supporting_text(p: Passage) -> str:
    """Ce que le modèle a lu pour un extrait : le contexte du document (titre, date) et le passage."""
    return f"{p.context}\n{p.text}" if p.context else p.text


def attribute(answer: str, passages: list[Passage], known: frozenset[str] = frozenset()) -> tuple[str, list[int]]:
    """Attribution vérifiable quand le modèle n'a rien cité.

    Une phrase est rattachée à un extrait seulement si **tous** ses chiffres et références
    (montants, dates, numéros) figurent à l'identique dans l'extrait, et si au moins la
    moitié de ses mots significatifs s'y trouvent. Sinon, la phrase reste sans citation.
    """
    texts = [_norm(supporting_text(p)) for p in passages]
    tokens = [_support_tokens(t) for t in texts]
    texts = [_fold(t) for t in texts]
    out, used = [], []
    for k, sentence in enumerate(_pieces(answer)):
        if k % 2:
            out.append(sentence)  # séparateur d'origine (espace, saut de ligne)
            continue
        numbers = _numbers(sentence, known)
        words = {_fold(w) for w in _WORD.findall(_norm(sentence))}
        best, best_score = None, 0.0
        holders = [i for i in range(len(texts)) if numbers and _holds(tokens[i], numbers)]
        for i in holders:
            score = len([w for w in words if w in texts[i]]) / max(1, len(words))
            if score >= 0.5 and score > best_score:
                best, best_score = i + 1, score
        if best is None and not words and len(holders) == 1:
            # Ligne faite de chiffres et de mots courts (ligne de tableau, ADR-0086) : rattachée seulement si
            # un seul extrait contient tous ses chiffres.
            best = holders[0] + 1
        if best is not None:
            if re.search(r"\|\s*$", sentence):  # ligne de tableau : le renvoi va dans la dernière cellule
                sentence = re.sub(r"\s*\|\s*$", lambda m, b=best: f" [{b}] |", sentence, count=1)
            else:
                sentence = re.sub(r"([.!?]?)\s*$", lambda m, b=best: f" [{b}]{m.group(1)}", sentence, count=1)
            if best not in used:
                used.append(best)
        out.append(sentence)
    return "".join(out), used


def _support_tokens(text: str) -> set[str]:
    """Chiffres d'un extrait, y compris ses dates sous leurs autres formes.

    « 07/09/2026 » justifie « 7 septembre 2026 » (jour, mois et année) et inversement ; la phrase
    de la réponse, elle, n'est pas transformée : la vérification ne devient jamais plus stricte.
    """
    dated = _norm_dates(text)
    tokens = _number_tokens(text) | _number_tokens(dated) | _written_values(text)
    for d, m, y in _DATE_NUM.findall(dated):
        tokens |= {d, m, y, str(int(d)), str(int(m))}
    return tokens


def _number_tokens(text: str) -> set[str]:
    """Chiffres et références comparés en entier : « 45 » ne correspond pas à « 450 »."""
    return {n.strip(".-/") for n in _NUMERIC.findall(text)}


# Un même nombre s'écrit de plusieurs façons : « 22.000 », « 22 000 », « 4,5 », « 4.50 ». Il est comparé par sa valeur.
_BEFORE = r"(?<![\w/.,])(?<!\w-)"
_AFTER = r"(?!\d|[/-]\d|[.,]\d)"
_GROUPED = re.compile(
    rf"{_BEFORE}\d{{1,3}}(?:(?: \d{{3}})+|(?:\.\d{{3}})+|(?:,\d{{3}}){{2,}}|(?:['’]\d{{3}})+)(?:[.,]\d{{1,2}})?{_AFTER}"
)
_DECIMAL = re.compile(rf"{_BEFORE}(\d+)[.,](\d+){_AFTER}")
_RANGE = re.compile(r"(?<=\d)-(?=\d{1,3}(?:[ .]\d{3})+(?!\d))")  # « 10 000-20 000 » : deux nombres


# Les textes officiels écrivent souvent leurs nombres en lettres : « trente jours », « deux cent mille » (ADR-0110).
_SPELLED_VALUES = {
    w: n
    for n, w in enumerate(
        [
            "un",
            "deux",
            "trois",
            "quatre",
            "cinq",
            "six",
            "sept",
            "huit",
            "neuf",
            "dix",
            "onze",
            "douze",
            "treize",
            "quatorze",
            "quinze",
            "seize",
        ],
        start=1,
    )
} | {"une": 1, "vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
_SPELLED_VALUES |= {"septante": 70, "huitante": 80, "octante": 80, "nonante": 90}


def _spelled_pattern() -> re.Pattern[str]:
    sep = r"(?: ?[-‐‑–] ?| )"
    unit = "(?:une?|deux|trois|quatre|cinq|six|sept|huit|neuf)"
    teen = f"(?:dix(?:{sep}(?:sept|huit|neuf))?|onze|douze|treize|quatorze|quinze|seize)"
    tens = "(?:vingt|trente|quarante|cinquante|septante|huitante|octante|nonante)"
    hundred = (
        f"(?:quatre{sep}vingts?(?:{sep}(?:{teen}|{unit}))?|soixante(?:(?:{sep}et)?{sep}(?:{teen}|{unit}))?"
        f"|{tens}(?:(?:{sep}et)?{sep}{unit})?|{teen}|{unit})"
    )
    thousand = f"(?:(?:{unit}{sep}cents?|cent)(?:{sep}{hundred})?|{hundred})"
    million = f"(?:(?:{thousand}{sep})?mille(?:{sep}{thousand})?|{thousand})"
    whole = (
        f"(?:{thousand}{sep}milliards?(?:{sep}{thousand}{sep}millions?)?(?:{sep}{million})?"
        f"|{thousand}{sep}millions?(?:{sep}{million})?|{million})"
    )
    return re.compile(rf"(?<![\w-])(?<!pour ){whole}(?!\w)")  # « dix pour cent » : dix, pas cent


_SPELLED = _spelled_pattern()


def _spelled(text: str) -> set[str]:
    """Valeurs des nombres écrits en lettres, à partir de dix (un chiffre seul n'est jamais vérifié)."""
    values = set()
    for m in _SPELLED.finditer(text):
        total = current = 0
        for word in re.findall(r"[a-z]+", m.group()):
            if word.startswith("vingt") and current % 100 == 4:
                current += 76  # quatre-vingt
            elif word in _SPELLED_VALUES:
                current += _SPELLED_VALUES[word]
            elif word.startswith("cent"):
                current = max(current, 1) * 100
            elif word != "et":
                scale = 1000 if word == "mille" else 10**9 if word.startswith("milliard") else 10**6
                total, current = total + max(current, 1) * scale, 0
        if total + current >= 10:
            values.add(str(total + current))
    return values


def _groups(written: str) -> tuple[list[str], str]:
    """« 1.234.567,89 » : ses groupes de chiffres, et sa partie décimale sans zéros inutiles (« .89 »)."""
    m = re.fullmatch(r"(.*?)(?:[.,](\d{1,2}))?", written)
    decimals = (m.group(2) or "").rstrip("0")
    return re.split(r"[ .,'’]", m.group(1)), f".{decimals}" if decimals else ""


def _written_values(text: str) -> set[str]:
    """Valeurs des nombres d'un extrait, sous une écriture unique, avec les arrondis qu'une réponse peut en donner."""
    text = _RANGE.sub(" - ", text)
    values = _number_tokens(text) | _spelled(text)
    for m in _GROUPED.finditer(text):
        groups, decimals = _groups(m.group())
        # Deux colonnes se touchent parfois (« 12 100 000 ») : chaque suite de groupes est une lecture possible.
        for a in range(len(groups)):
            for b in range(a + 2, len(groups) + 1):
                values.add("".join(groups[a:b]) + (decimals if b == len(groups) else ""))
        if len(groups) == 2 and not decimals:
            values.add(".".join(groups))
    for whole, part in _DECIMAL.findall(text):
        value = Decimal(f"{whole}.{part}")
        values.add(f"{whole}.{part}")
        if len(part) == 3 and whole.strip("0"):
            values.add(whole + part)  # « 22.000 », « 1,234 » d'un texte anglais : des milliers
            if part == "000":
                continue
        values.add(_plain(value))
        values |= {_plain(value.quantize(step, ROUND_HALF_UP)) for step in (Decimal("0.01"), Decimal("0.1"))}
        if value < 1:
            values.add(_plain(value * 100))  # « 0,045 » d'un tableur, dit « 4,5 % »
    return values


def _plain(value: Decimal) -> str:
    out = f"{value:f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


def _numbers(sentence: str, known: frozenset[str] = frozenset()) -> list[tuple[frozenset[str], ...]]:
    """Nombres et références d'une phrase, chacun avec ses lectures possibles ; ``known`` : chiffres à ne pas vérifier.
    Un chiffre seul (« 3 associés ») n'est pas vérifié : il figure partout."""
    text = _RANGE.sub(" - ", _norm(_CITE.sub("", sentence)))
    said: list[tuple[frozenset[str], ...]] = []

    def grouped(m: re.Match[str]) -> str:
        groups, decimals = _groups(m.group())
        said.append((frozenset({"".join(groups) + decimals}),))
        return " "

    def decimal(m: re.Match[str]) -> str:
        whole, part = m.groups()
        value = f"{whole}.{part}" if len(part) == 3 else _plain(Decimal(f"{whole}.{part}"))
        # « articles 12,13 » : une liste, si l'extrait contient chacun des deux.
        said.append((frozenset({value}), frozenset({whole, part})))
        return " "

    rest = _DECIMAL.sub(decimal, _GROUPED.sub(grouped, text))
    said += [(frozenset({n}),) for n in sorted(_number_tokens(rest)) if len(n) >= 2]
    return [n for n in said if not any(reading <= known for reading in n)]


def _holds(tokens: set[str] | frozenset[str], numbers: Iterable[tuple[frozenset[str], ...]]) -> bool:
    """L'extrait contient chacun de ces nombres, sous une de ses lectures."""
    return all(any(reading <= tokens for reading in readings) for readings in numbers)


def _fold(text: str) -> str:
    """Sans accents : « SOCIETE » d'un titre vaut « société »."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def verify_support(
    answer: str, passages: list[Passage], known: frozenset[str] = frozenset()
) -> tuple[str, int, set[int]]:
    """Vérifie qu'un extrait cité contient bien les chiffres et références de la phrase.

    Sinon la citation est remplacée par l'extrait qui les contient (citation déduite),
    ou retirée si aucun extrait ne les contient. Renvoie (texte, citations corrigées, rangs déduits).
    ``known`` : chiffres d'un calcul refait par le serveur (ADR-0103) ; aucun extrait ne peut les contenir.
    """
    tokens = [_support_tokens(_norm(supporting_text(p))) for p in passages]
    fixed, inferred, out = 0, set(), []
    for k, sentence in enumerate(_pieces(answer)):
        if k % 2:
            out.append(sentence)  # séparateur d'origine (espace, saut de ligne)
            continue
        cited = [int(n) for group in _CITE.findall(sentence) for n in re.split(r"\s*[,;]\s*", group)]
        numbers = _numbers(sentence, known)
        if cited and numbers and not any(_holds(tokens[n - 1], numbers) for n in cited):
            fixed += 1
            bare = re.sub(r"[ \t]+([.,!?])", r"\1", _CITE.sub("", sentence)).rstrip()
            replacement, used = attribute(bare, passages, known)
            out.append(replacement)
            inferred.update(used)
            continue
        out.append(sentence)
    return "".join(out), fixed, inferred


_CODE_BLOCK = re.compile(r"```[\s\S]*?(?:```|$)")


def _code_mark(i: int) -> str:
    """Repère d'un bloc de code mis de côté : lettres seules, pour ne ressembler ni à un chiffre ni à [n]."""
    letters = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        letters = chr(97 + r) + letters
    return f"\u2063BLOCCODE{letters}\u2063"


def validate(
    answer: str, passages: list[Passage], keep_code: bool = False, computed: Iterable[str] = ()
) -> ValidatedAnswer:
    """Garde les citations valides et justifiées, dans l'ordre de première apparition ; retire les autres.

    ``computed`` : résultats et chiffres d'un calcul refait par le serveur (ADR-0103), qui ne font pas tomber le
    renvoi de leur phrase.

    ``keep_code`` (code demandé, ADR-0086) : les blocs ``` sont mis de côté avant la vérification puis remis
    tels quels ; ``liste[1]`` dans du code n'est pas une citation, et le code n'est jamais réécrit."""
    if keep_code:
        blocks: list[str] = []

        def put_aside(m: re.Match[str]) -> str:
            blocks.append(m.group(0) if m.group(0).endswith("```") and len(m.group(0)) > 3 else m.group(0) + "\n```")
            return _code_mark(len(blocks) - 1)

        checked = validate(_CODE_BLOCK.sub(put_aside, answer), passages)
        text_out = checked.text
        for i, block in enumerate(blocks):
            text_out = text_out.replace(_code_mark(i), block)
        return ValidatedAnswer(text_out, checked.citations, checked.removed, checked.insufficient)
    used: list[int] = []
    removed = 0
    known = frozenset(t for c in computed for t in _support_tokens(_norm(c)))

    def replace(match: re.Match[str]) -> str:
        nonlocal removed
        kept = []
        for raw in re.split(r"\s*[,;]\s*", match.group(1)):
            n = int(raw)
            if 1 <= n <= len(passages):
                kept.append(n)
                if n not in used:
                    used.append(n)
            else:
                removed += 1
        return "".join(f"[{n}]" for n in kept)

    def spread(m: re.Match[str]) -> str:
        first, last = int(m.group(1)), int(m.group(2))
        inside = 1 <= first < last <= len(passages)
        return "".join(f"[{n}]" for n in range(first, last + 1)) if inside else m.group(0)

    cleaned = _CITE.sub(replace, _SPAN.sub(spread, sanitize(answer)))
    cleaned = re.sub(r"[ \t]+([.,])", r"\1", cleaned).strip()  # pas « : » ni « ; » (espace en français)
    cleaned, fixed, corrected = verify_support(cleaned, passages, known)
    removed += fixed
    used = [
        n
        for n in dict.fromkeys(int(x) for g in _CITE.findall(cleaned) for x in re.split(r"\s*[,;]\s*", g))
        if n not in corrected
    ]
    inferred: list[int] = sorted(corrected - set(used))
    says_insufficient = "ne permettent pas de répondre" in cleaned.lower()
    # Une réponse citée qui signale seulement un point manquant reste une réponse : elle n'est pas
    # affichée comme « documents insuffisants » ni remplacée par la recherche web.
    insufficient = says_insufficient and not used and not inferred
    if not used and not inferred and not says_insufficient:
        cleaned, inferred = attribute(cleaned, passages, known)
    citations = [Citation(n, passages[n - 1]) for n in used] + [Citation(n, passages[n - 1], True) for n in inferred]
    return ValidatedAnswer(cleaned, citations, removed, insufficient)


def in_reading_order(text: str, citations: list[Citation]) -> tuple[str, list[Citation], dict[int, int]]:
    """Renumérote les sources dans l'ordre où la réponse les appelle : 1, 2, 3 (ADR-0147).

    Le modèle cite les extraits par leur rang de recherche : une réponse tirée d'un seul document pouvait ne montrer
    qu'un « 4 », et l'on cherchait les trois autres. Les sources déduites suivent celles que le texte appelle. Le code
    garde ses ``liste[1]``. Rend aussi l'ancien numéro de chacune et son nouveau, pour la fiche de calcul."""
    given = {c.rank for c in citations}
    prose = _CODE_BLOCK.sub("", text)
    called = [int(n) for group in _CITE.findall(prose) for n in re.split(r"\s*[,;]\s*", group)]
    order = list(dict.fromkeys([n for n in called if n in given] + [c.rank for c in citations]))
    new = {old: i for i, old in enumerate(order, start=1)}

    def renumber(m: re.Match[str]) -> str:
        if m.group(0).startswith("```"):
            return m.group(0)
        return "[" + re.sub(r"\d+", lambda n: str(new.get(int(n.group(0)), n.group(0))), m.group(1)) + "]"

    if all(old == i for old, i in new.items()):
        return text, citations, new
    both = re.compile(f"{_CODE_BLOCK.pattern}|{_CITE.pattern}")
    sources = sorted((dataclasses.replace(c, rank=new[c.rank]) for c in citations), key=lambda c: c.rank)
    return both.sub(renumber, text), sources, new


# Un renvoi, ou une clôture de code, peut-être coupés entre deux morceaux.
_CUT = re.compile(r"(?:\[[\d,;\s]{0,24}|(?<!`)`{1,2})$")


class Numbering:
    """Une réponse qui s'écrit : ses renvois prennent tout de suite le numéro qu'ils auront à la fin
    (``in_reading_order``).

    Un renvoi coupé entre deux morceaux (« [1 », puis « ] ») attend sa fin. Un numéro qui ne désigne aucun extrait
    passe tel quel : la validation le retirera."""

    def __init__(self, passages: int) -> None:
        self._passages = passages
        self._new: dict[int, int] = {}
        self._held = ""
        self._code = False

    def show(self, piece: str) -> str:
        said = self._held + piece
        cut = _CUT.search(said)
        end = cut.start() if cut else len(said)
        self._held = said[end:]
        return self._numbered(said[:end])

    def rest(self) -> str:
        said, self._held = self._held, ""
        return self._numbered(said)

    def _numbered(self, said: str) -> str:
        out = []
        for i, part in enumerate(said.split("```")):
            if i:
                self._code = not self._code
                out.append("```")
            out.append(part if self._code else _CITE.sub(self._renumber, part))
        return "".join(out)

    def _renumber(self, m: re.Match[str]) -> str:
        def one(n: re.Match[str]) -> str:
            rank = int(n.group(0))
            if not 1 <= rank <= self._passages:
                return n.group(0)
            return str(self._new.setdefault(rank, len(self._new) + 1))

        return f"[{re.sub(r'[0-9]+', one, m.group(1))}]"
