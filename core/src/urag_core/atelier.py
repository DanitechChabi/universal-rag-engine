# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Atelier de code (ADR-0100) : ce qui se fait sans modèle ni base, donc se vérifie seul.

Un programme ou un site s'écrit en plusieurs étapes (``rag/workshop.py``) ; ce module porte les gestes sûrs :

- lire les fichiers d'une réponse et les remplacer sans toucher au reste ;
- raccorder un code coupé par la longueur à sa suite ;
- appliquer des modifications ciblées (« AVANT / APRÈS ») au lieu de réécrire un fichier entier ;
- relever les défauts visibles sans exécuter quoi que ce soit (syntaxe, fichier appelé mais absent, partie
  laissée de côté) ;
- vérifier d'où vient chaque information d'un site : le texte d'un élément est comparé aux extraits de
  documents qu'il cite, et ce qui n'y figure pas est marqué « à vérifier » dans la page elle-même.
"""

from __future__ import annotations

import ast
import json
import re
import unicodedata
import warnings
from collections.abc import Iterable
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

from .citations import _holds, _norm, _numbers, _support_tokens, supporting_text
from .retrieval import Passage

CODE_TASKS = ("code", "site")

# --- Fichiers d'une réponse ---------------------------------------------------------------------------------

EXTENSIONS = {
    "python": "py", "py": "py", "javascript": "js", "js": "js", "typescript": "ts", "ts": "ts", "html": "html",
    "css": "css", "sql": "sql", "php": "php", "java": "java", "bash": "sh", "sh": "sh", "shell": "sh",
    "json": "json", "yaml": "yaml", "yml": "yml", "svg": "svg", "csharp": "cs", "cs": "cs", "c": "c",
    "cpp": "cpp", "go": "go", "htm": "html",
    "rust": "rs", "ruby": "rb", "vba": "bas", "vb": "vb", "powershell": "ps1", "r": "r", "kotlin": "kt",
    "dart": "dart", "xml": "xml", "markdown": "md", "md": "md", "jsx": "jsx", "tsx": "tsx",
}  # fmt: skip
FILE_HINT = re.compile(
    r"^\s*(?:#|//|--|/\*|<!--|;|')\s*(?:fichier|file|nom du fichier)\s*:\s*([\w./ -]+?)\s*(?:\*/|-->)?\s*$", re.I
)
_BARE_NAME = re.compile(r"^[#*`\s]*(?:fichier\s*:\s*)?([\w-][\w./-]*\.[a-z0-9]{1,5})[*`\s:]*$", re.I)


def safe_name(name: str, used: set[str]) -> str:
    """Nom de fichier sans dossier ni caractère risqué ; jamais « ../ » ni fichier caché."""
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).lstrip("._")[:80] or "fichier"
    base, dot, ext = name.rpartition(".")
    if not dot:
        base, ext = name, ""
    candidate, n = name, 2
    while candidate.lower() in used or candidate.lower() in {"lisezmoi.md", "sources.md"}:
        candidate = f"{base}_{n}.{ext}" if ext else f"{base}_{n}"
        n += 1
    used.add(candidate.lower())
    return candidate


@dataclass
class CodeFile:
    name: str
    lang: str
    text: str
    start: int = 0  # bornes du bloc ``` dans la réponse, clôtures comprises
    end: int = 0


def code_files(answer: str) -> list[CodeFile]:
    """Fichiers d'une réponse, dans l'ordre. Le nom vient du commentaire « fichier : … » en tête du bloc, sinon
    de la ligne ``` ou de la ligne juste au-dessus, sinon il est fabriqué d'après le langage."""
    files: list[CodeFile] = []
    used: set[str] = set()
    pos, opened, before = 0, None, ""
    body: list[str] = []
    for line in answer.replace("\r\n", "\n").split("\n"):
        end = pos + len(line)
        bare = line.strip()
        if opened is None and bare.startswith("```"):
            info = bare[3:].strip()
            lang = re.split(r"[\s:]", info)[0].lower()
            named = _BARE_NAME.match(re.split(r"[\s:]", info)[-1]) if info else None
            opened = (pos, lang, named or _BARE_NAME.match(before))
            body = []
        elif opened is not None and bare.startswith("```"):
            files.append(_file(opened, body, end, len(files) + 1, used))
            opened, before = None, ""
        elif opened is not None:
            body.append(line)
        elif bare:
            before = bare
        pos = end + 1
    if opened is not None:
        files.append(_file(opened, body, max(pos - 1, 0), len(files) + 1, used))
    return files


def _file(opened, body: list[str], end: int, k: int, used: set[str]) -> CodeFile:
    start, lang, named = opened
    hint = next((m for m in map(FILE_HINT.match, body[:2]) if m), None)
    name = (hint or named).group(1).strip() if hint or named else f"code_{k}.{EXTENSIONS.get(lang, 'txt')}"
    return CodeFile(safe_name(name, used), lang, "\n".join(body).rstrip(), start, end)


_COMMENTS = {"html": ("<!-- ", " -->"), "svg": ("<!-- ", " -->"), "xml": ("<!-- ", " -->"), "css": ("/* ", " */")}
_LANGS = {"py": "python", "js": "javascript", "ts": "typescript", "sh": "bash", "cs": "csharp", "md": "markdown"}


def lang_of(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return _LANGS.get(ext, ext)


def fenced(name: str, text: str, lang: str = "") -> str:
    """Bloc ``` d'un fichier, avec son nom en première ligne (sauf si le langage n'a pas de commentaire)."""
    lang = lang or lang_of(name)
    lines = text.strip("\n").split("\n")
    if not any(FILE_HINT.match(x) for x in lines[:2]) and lang != "json":
        first, last = _COMMENTS.get(lang, ("# " if lang in ("python", "bash", "r", "ruby", "yaml") else "// ", ""))
        if lang == "sql":
            first = "-- "
        lines.insert(0, f"{first}fichier : {name}{last}")
    return f"```{lang}\n" + "\n".join(lines) + "\n```"


def replace_file(answer: str, name: str, text: str) -> str:
    """La réponse avec un seul fichier remplacé ; le reste est rendu au caractère près."""
    answer = answer.replace("\r\n", "\n")
    for f in code_files(answer):
        if f.name == name:
            return answer[: f.start] + fenced(name, text, f.lang) + answer[f.end :]
    return answer.rstrip() + "\n\n" + fenced(name, text)


# --- Raccord d'un code coupé ----------------------------------------------------------------------------------

_LEAD = 240  # caractères de la suite regardés avant de l'afficher : clôture rouverte, lignes répétées


def looping(text: str) -> bool:
    """Le modèle répète la même ligne sans fin : la réponse est perdue, mieux vaut la redemander."""
    lines = [x.strip() for x in text[-4000:].split("\n") if x.strip()][-13:-1]
    return len(lines) == 12 and len(set(lines)) <= 2 and max(map(len, lines)) > 3


def has_code(text: str) -> bool:
    """Un fichier qui ne contient que des commentaires n'est pas du code."""
    return bool(re.sub(r"//[^\n]*|/\*[\s\S]*?(?:\*/|$)|\s+", "", text))


def in_block(text: str) -> bool:
    return sum(1 for line in text.split("\n") if line.strip().startswith("```")) % 2 == 1


def trim_cut(text: str) -> str:
    """Coupe à la dernière ligne complète : la suite reprend au début d'une ligne, jamais au milieu d'un mot."""
    head, sep, tail = text.rpartition("\n")
    return head + sep if sep and tail.strip() and head.strip() else text


class Join:
    """Suite d'un texte coupé : retire ce que le modèle répète (introduction, ``` rouvert, dernières lignes)."""

    def __init__(self, before: str) -> None:
        self.before = before
        self.held = ""
        self.open = False

    def feed(self, piece: str) -> str:
        if self.open:
            return piece
        self.held += piece
        return self.flush() if len(self.held) >= _LEAD else ""

    def flush(self) -> str:
        if self.open:
            return ""
        self.open = True
        after = self.held
        if in_block(self.before):
            lines = after.split("\n")
            fence = next(
                (i for i, x in enumerate(lines[:4]) if x.strip().startswith("```") and len(x.strip()) > 3), None
            )
            if fence is not None:
                lines = lines[fence + 1 :]
                if lines and FILE_HINT.match(lines[0]):
                    lines = lines[1:]
                after = "\n".join(lines)
        return after[_overlap(self.before, after) :]


def _overlap(before: str, after: str) -> int:
    """Longueur du début de ``after`` qui répète la fin de ``before`` (lignes entières, trois au moins de texte)."""
    lead = len(after) - len(after.lstrip("\n"))
    tail = before.rstrip("\n").split("\n")[-12:]
    lines = after[lead:].split("\n")
    for k in range(min(len(tail), len(lines)), 0, -1):
        same = [a.strip() == b.strip() for a, b in zip(tail[-k:], lines[:k], strict=True)]
        if all(same) and len("".join(x.strip() for x in lines[:k])) >= 8:
            return min(lead + sum(len(x) + 1 for x in lines[:k]), len(after))
    return 0


# --- Modifications ciblées ------------------------------------------------------------------------------------

_EDIT = re.compile(
    r"(?:^[^\n]*?fichier\s*:\s*[`*]*(?P<file>[\w./-]+)[^\n]*\n(?:```\w*\n)?)?"
    r"^<{5,9} ?AVANT[^\n]*\n(?P<old>.*?)^={5,9}[^\n]*\n(?P<new>.*?)^>{5,9} ?(?:APR[EÈ]S)?[^\n]*$",
    re.S | re.M | re.I,
)


@dataclass
class Edits:
    said: str  # ce que le modèle dit de sa modification
    changes: list[tuple[str, str, str]] = field(default_factory=list)  # (fichier, avant, après)
    files: list[CodeFile] = field(default_factory=list)  # fichiers donnés en entier (nouveaux ou réécrits)


def parse_edits(reply: str) -> Edits:
    reply = reply.replace("\r\n", "\n")
    changes, current = [], ""
    for m in _EDIT.finditer(reply):
        current = (m["file"] or current).split("/")[-1]
        changes.append((current, m["old"].strip("\n"), m["new"].strip("\n")))
    rest = _EDIT.sub("", reply)
    files = [f for f in code_files(rest) if f.text.strip() and not (changes and f.name.startswith("code_"))]
    said = re.sub(r"```[\s\S]*?(?:```|$)", "", rest)
    said = "\n".join(x for x in said.split("\n") if x.strip() and not _BARE_NAME.match(x.strip()))
    return Edits(said.strip(), changes, files)


def _find(text: str, old: str) -> tuple[int, int] | None:
    """Place de ``old`` dans ``text`` : à l'identique, sinon ligne à ligne sans tenir compte des marges."""
    at = text.find(old)
    if at >= 0:
        return at, at + len(old)
    wanted = [x.strip() for x in old.split("\n") if x.strip()]
    lines = text.split("\n")
    starts, pos = [], 0
    for x in lines:
        starts.append(pos)
        pos += len(x) + 1
    full = [(i, x.strip()) for i, x in enumerate(lines) if x.strip()]
    for k in range(len(full) - len(wanted) + 1):
        if [x for _, x in full[k : k + len(wanted)]] == wanted:
            first, last = full[k][0], full[k + len(wanted) - 1][0]
            return starts[first], starts[last] + len(lines[last])
    return None


def _indented(old: str, new: str, place: str) -> str:
    """Rend au texte ajouté la marge du passage remplacé quand le modèle l'a perdue."""

    def margin(text: str) -> str:
        line = next((x for x in text.split("\n") if x.strip()), "")
        return line[: len(line) - len(line.lstrip())]

    have, want = margin(old), margin(place)
    if have == want or not want.startswith(have):
        return new
    extra = want[len(have) :]
    return "\n".join(extra + x if x.strip() else x for x in new.split("\n"))


def apply_edits(files: dict[str, str], edits: Edits) -> tuple[dict[str, str], list[str], int]:
    """(fichiers modifiés, noms touchés, modifications introuvables). Rien n'est changé en cas de doute."""
    out, touched, missed = dict(files), [], 0
    for f in edits.files:
        before = files.get(f.name, "")
        if len(before) > 400 and len(f.text) < len(before) / 2:
            missed += 1  # un fichier entier remplacé par un bout de code : le modèle a perdu le reste
            continue
        out[f.name] = f.text
        touched.append(f.name)
    for name, old, new in edits.changes:
        targets = [name] if name in out else [n for n in out if old.strip() and _find(out[n], old)]
        if not targets or not old.strip():
            if name in out and new.strip():  # « AVANT » vide : ajout en fin de fichier
                out[name] = out[name].rstrip() + "\n" + new
                touched.append(name)
            else:
                missed += 1
            continue
        target = targets[0]
        found = _find(out[target], old)
        if found is None:
            missed += 1
            continue
        a, b = found
        out[target] = out[target][:a] + _indented(old, new, out[target][a:b]) + out[target][b:]
        touched.append(target)
    changed = [n for n in dict.fromkeys(touched) if out[n].strip() != files.get(n, "").strip()]
    return out, changed, missed


# --- Défauts visibles sans exécuter ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Defect:
    file: str
    message: str
    line: int | None = None

    def said(self) -> str:
        return f"{self.file}{f', ligne {self.line}' if self.line else ''} : {self.message}"

    def data(self) -> dict:
        return {"fichier": self.file, "message": self.message, **({"ligne": self.line} if self.line else {})}


_SKIPPED = re.compile(
    r"^[ \t]*(?:#|//|/\*|<!--|--)?[ \t]*(?:"
    r"(?:\.\.\.|…)[ \t]*(?:\(?(?:le )?(?:reste|suite|autres?|existing|rest|other|same|code|contenu|idem)\b.*)?"
    r"|(?:le )?reste du (?:code|fichier|contenu)\b.*|(?:the )?rest of (?:the |your )?(?:code|file)\b.*"
    r"|(?:your|votre) code (?:here|ici)\b.*|(?:implement(?:ation)?|code) (?:goes )?here\b.*"
    r")[ \t]*(?:\*/|-->)?[ \t]*$",
    re.I | re.M,
)
_LOCAL_REF = re.compile(r"<(?:script|link|img|source|iframe)\b[^>]*?\b(src|href)\s*=\s*[\"']([^\"']+)[\"']", re.I)
_MAX_PARSED = 200_000


def defects(files: Iterable[CodeFile], site: bool = False) -> list[Defect]:
    """Ce qui empêcherait le code de marcher, relevé en le lisant seulement."""
    files = list(files)
    names = {f.name.lower() for f in files}
    out: list[Defect] = []
    for f in files:
        kind = f.name.rsplit(".", 1)[-1].lower()
        if (m := _SKIPPED.search(f.text)) and not (kind == "py" and m.group(0).strip() == "..."):
            out.append(Defect(f.name, "une partie du code a été laissée de côté", f.text.count("\n", 0, m.start()) + 1))
        if len(f.text) > _MAX_PARSED:
            continue
        if kind == "py":
            out += _python(f)
        elif kind == "json":
            try:
                json.loads(f.text)
            except (ValueError, RecursionError) as e:
                out.append(Defect(f.name, "JSON invalide", getattr(e, "lineno", None)))
        elif kind in ("css", "js", "mjs", "ts", "jsx", "tsx", "java", "cs", "c", "cpp", "go", "php"):
            line = _unclosed(f.text, css=kind == "css")
            if line:
                out.append(Defect(f.name, "accolade, parenthèse ou crochet jamais refermé", line))
        elif kind in ("html", "htm"):
            for m in _LOCAL_REF.finditer(f.text):
                target, at = m.group(2).strip(), f.text.count("\n", 0, m.start()) + 1
                if re.match(r"(?:https?:)?//", target, re.I):
                    if site:
                        out.append(Defect(f.name, f"« {target[:80]} » est chargé depuis Internet", at))
                elif not re.match(r"(?:data:|blob:|#|mailto:|tel:|\{)", target, re.I):
                    base = re.split(r"[?#]", target)[0].split("/")[-1]
                    if (
                        re.search(r"\.(?:css|m?js|svg|png|jpe?g|webp|gif)$", base, re.I)
                        and base.lower() not in names
                        and not (site and known_photo(target))
                    ):
                        out.append(Defect(f.name, f"le fichier « {base} » est appelé mais n'existe pas", at))
    return out[:12]


def known_photo(target: str) -> bool:
    """« images/four-a-bois.webp » : photo livrée avec Ragoria, ou envoyée par la personne."""
    m = re.fullmatch(r"images/([\w-]+)\.webp", target)
    if m is None:
        return False
    from .phototheque import catalogue

    return bool(re.fullmatch(r"p-[0-9a-f]{12}", m.group(1))) or m.group(1) in catalogue()


# Mots qui annoncent une règle de l'organisation, en français ou en anglais (« remise », « basePrice »).
_BUSINESS = re.compile(
    r"prix|price|tarif|co[uû]t|cost|montant|amount|remise|discount|r[eé]duc|rabais|taux|(?<![a-z])rate|Rate|tva|(?<![a-z])vat|"
    r"(?<![a-z])tax|seuil|threshold|plafond|frais|(?<![a-z])fees?\b|acompte|deposit|p[eé]nalit|salaire|salary|prime|"
    r"quota|major|indemnit|loyer|bar[eè]me",
    re.I,
)
_NOT_A_RULE = re.compile(
    r"\b(?:parseInt|toFixed|slice|substring|padStart|padEnd|setTimeout|toPrecision)\([^()]*\)|\b\d+(?:px|r?em|ms|s|%)\b"
)
_LITERAL = re.compile(r"(?<![\w.#$-])(\d+(?:_\d{3})*(?:\.\d+)?)(?![\w.]|\s*px)")
_PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|pour ?cent|percent)", re.I)
_MONEY = {"€": r"€|\beuros?\b|\beur\b", "$": r"\$|\bdollars?\b|\busd\b", "FCFA": r"\bf\s?cfa\b|\bxof\b|\bxaf\b"}


def _plain(number: str) -> str:
    text = re.sub(r"[\s_\u00a0\u202f]", "", number).replace(",", ".")
    return text.rstrip("0").rstrip(".") if "." in text else text


def invented(files: Iterable[CodeFile], passages: list[Passage]) -> list[Defect]:
    """Taux, montants et monnaies écrits dans le script d'un site sans figurer dans les documents.

    Le texte de la page est comparé élément par élément (``prove``) ; un calcul, lui, se cache dans le script. Une
    page fidèle avec une remise inventée serait pire qu'une page sans calculateur."""
    files = list(files)
    page = " ".join(
        re.sub(r"<[^>]+>", " ", f.text) + " " + " ".join(re.findall(r"(?:value|data-[\w-]+)=\"([^\"]*)\"", f.text))
        for f in files
        if f.name.lower().endswith((".html", ".htm"))
    )
    known = " ".join(supporting_text(p) for p in passages)
    percents = {_plain(n) for n in _PERCENT.findall(known)}
    numbers = {_plain(n) for n in re.findall(r"\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?", f"{known} {page}")}
    used = {name for name, form in _MONEY.items() if re.search(form, known, re.I)}
    out: list[Defect] = []
    for f in files:
        if not f.name.lower().endswith((".js", ".mjs")):
            continue
        for at, line in enumerate(f.text.split("\n"), start=1):
            code = re.sub(r"(?<!:)//.*$", "", line)
            for name, form in _MONEY.items():
                if (
                    used
                    and name not in used
                    and re.search(form.replace(r"\$", r"\$(?!\{)"), code, re.I)
                    and (name != "$" or re.search(r"[\"'`][^\"'`]*\$(?![{\w])", code))
                ):
                    out.append(Defect(f.name, f"la monnaie « {name} » n'est pas celle des documents", at))
            if not _BUSINESS.search(code) or re.search(r"setTimeout|setInterval|debounce", code):
                continue
            for raw in _LITERAL.findall(_NOT_A_RULE.sub(" ", code)):
                value = _plain(raw)
                if "." in value and float(value) < 1:
                    share = _plain(f"{float(value) * 100:.4f}")
                    if share not in percents and value not in numbers:
                        out.append(Defect(f.name, f"le taux de {share} % ne figure pas dans les documents", at))
                elif value not in numbers and value not in ("0", "1", "2", "10", "100", "1000"):
                    out.append(Defect(f.name, f"la valeur {raw} ne figure pas dans les documents", at))
    return list({(d.message): d for d in reversed(out)}.values())[::-1][:6]


_IN_WORDS = {
    "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8", "neuf": "9",
    "dix": "10", "onze": "11", "douze": "12", "quinze": "15", "vingt": "20", "trente": "30", "quarante": "40",
    "cinquante": "50", "soixante": "60", "cent": "100", "mille": "1000",
}  # fmt: skip


def _values(passage: Passage) -> set[str]:
    """Nombres d'un extrait, taux compris (« 15 % » vaut aussi 0,15), écrits en chiffres ou en lettres."""
    text = supporting_text(passage)
    found = {_plain(n) for n in re.findall(r"\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?", text)}
    found |= {_plain(f"{float(_plain(n)) / 100:.6f}") for n in _PERCENT.findall(text)}
    return found | {_IN_WORDS[w] for w in re.findall(r"[a-zà-ÿ]+", text.lower()) if w in _IN_WORDS}


def _sourced_lines(text: str) -> Iterable[tuple[int, re.Match[str], set[str]]]:
    """Lignes de code qui portent une valeur et « source n » : (numéro, renvoi, valeurs)."""
    for at, line in enumerate(text.split("\n")):
        m = re.search(r"(?:#|//|--|/\*)\s*[^\n]*?(\bsources?\s+)(\d+(?:\s*(?:,|et)\s*\d+)*)", line, re.I)
        if not m or re.search(r"\bdate(?:time)?\s*\(", line, re.I):
            continue
        code = re.sub(r"([\"'])(\d[\d_.]*)\1", r" \2 ", line[: m.start()])  # Decimal("0.30")
        code = re.sub(r"\"[^\"]*\"|'[^']*'", " ", code)
        values = {_plain(v) for v in _LITERAL.findall(code)} - {"0", "1"}
        if values:
            yield at, m, values


def recite(text: str, passages: list[Passage]) -> str:
    """« source 2 » devient « source 3 » quand la valeur de la ligne se trouve dans l'extrait 3 et non dans le 2."""
    held = [_values(p) for p in passages]
    lines = text.split("\n")
    for at, m, values in _sourced_lines(text):
        cited = [int(n) for n in _RANKS.findall(m.group(2)) if 1 <= int(n) <= len(held)]
        if values <= set().union(*(held[n - 1] for n in cited)):
            continue
        holder = next((i for i, h in enumerate(held, start=1) if values <= h), None)
        if holder:
            lines[at] = f"{lines[at][: m.start(2)]}{holder}{lines[at][m.end(2) :]}"
    return "\n".join(lines)


def misquoted(files: Iterable[CodeFile], passages: list[Passage]) -> list[Defect]:
    """Valeurs du code attribuées à un document alors qu'aucun extrait ne les contient."""
    known = set().union(*(_values(p) for p in passages))
    return [
        Defect(f.name, f"la valeur {min(values - known)} ne figure pas dans les documents cités", at + 1)
        for f in files
        for at, _, values in _sourced_lines(f.text)
        if values - known
    ][:6]


def mend_links(html: str) -> str:
    """Un lien interne sans destination : le pied de page reçoit « contact », les autres liens sont retirés."""
    ids = set(re.findall(r"\bid\s*=\s*\"([^\"]+)\"", html))
    lost = {x for x in re.findall(r"<a\b[^>]*\bhref=\"#([\w-]+)\"", html) if x not in ids}
    if "contact" in lost and (m := re.search(r"<footer\b(?![^>]*\bid=)", html)):
        html = f'{html[: m.end()]} id="contact"{html[m.end() :]}'
        lost.discard("contact")
    for name in lost:
        link = rf"<a\b[^>]*\bhref=\"#{re.escape(name)}\"[^>]*>(?:(?!</a>)[\s\S])*</a>"
        html = re.sub(rf"[ \t]*<li\b[^>]*>\s*{link}\s*</li>\n?|{link}", "", html)
    return html


def controls(html: str) -> list[str]:
    """Champs et boutons de la page qui attendent une interaction (hors menu du socle)."""
    out: list[str] = []
    for e in _Page(html).elements:
        if e.tag not in ("select", "input", "textarea", "button") or "menu-bouton" in e.raw:
            continue
        attrs = dict(_STRUCTURE.findall(e.raw))
        out.append(e.tag + (f"#{attrs['id']}" if attrs.get("id") else ""))
    return out


def missing_targets(files: Iterable[CodeFile]) -> list[Defect]:
    """Liens de la page qui ne mènent nulle part, et éléments que le script cherche sans qu'ils y soient."""
    files = list(files)
    pages = " ".join(f.text for f in files if f.name.lower().endswith((".html", ".htm")))
    if not pages:
        return []
    held = set(
        re.findall(r"[\w-]+", " ".join(re.findall(r"\b(?:id|class|name|data-[\w-]+)\s*=\s*\"([^\"]*)\"", pages)))
    )
    ids = set(re.findall(r"\bid\s*=\s*\"([^\"]+)\"", pages))
    from .site_socle import SOCLE_JS

    # Le menu du socle se passe de l'en-tête quand la page n'en a pas : rien à corriger.
    base = {line.strip() for line in SOCLE_JS.splitlines()}
    out: list[Defect] = []
    for f in files:
        if f.name.lower().endswith((".html", ".htm")):
            for m in re.finditer(r"<a\b[^>]*\bhref=\"#([\w-]+)\"", f.text):
                if m.group(1) not in ids:
                    at = f.text.count("\n", 0, m.start()) + 1
                    out.append(Defect(f.name, f"le lien « #{m.group(1)} » ne mène à aucune section", at))
        if not f.name.lower().endswith((".js", ".mjs")):
            continue
        made = set(
            re.findall(
                r"(?:classList\.\w+\(|className\s*\+?=|\.id\s*=|setAttribute\(\s*[\"'](?:id|class)[\"']\s*,)\s*[\"'`]([\w-]+)",
                f.text,
            )
        )
        for m in re.finditer(
            r"getElementById\(\s*[\"']([\w-]+)[\"']|querySelector(?:All)?\(\s*[\"']([^\"']+)[\"']", f.text
        ):
            names = [m.group(1)] if m.group(1) else re.findall(r"[#.]([A-Za-z_][\w-]*)", m.group(2))
            lost = [n for n in names if n not in held and n not in made]
            line = f.text[f.text.rfind("\n", 0, m.start()) + 1 :].split("\n", 1)[0].strip()
            if lost and line not in base:
                out.append(
                    Defect(
                        f.name,
                        f"le script cherche « {lost[0]} », absent de la page",
                        f.text.count("\n", 0, m.start()) + 1,
                    )
                )
    return list({d.message: d for d in reversed(out)}.values())[::-1][:4]


def _python(f: CodeFile) -> list[Defect]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(f.text)
    except SyntaxError as e:
        return [Defect(f.name, f"erreur de syntaxe Python ({e.msg})", e.lineno)]
    except (ValueError, RecursionError, MemoryError):
        return [Defect(f.name, "code Python illisible")]
    return []


_PAIRS = {")": "(", "]": "[", "}": "{"}


def _unclosed(text: str, css: bool = False) -> int:
    """Ligne d'une ouverture jamais refermée (0 : tout est refermé), chaînes et commentaires ignorés."""
    stack: list[tuple[str, int]] = []
    i, n, line, last = 0, len(text), 1, ""
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            line += text.count("\n", i, end)
            i = end
            continue
        elif not css and text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            i, last = j + (1 if j < n and text[j] == c else 0), c
            continue
        elif c == "`" and not css:
            if stack and stack[-1][0] == "`":
                stack.pop()
                last = c
                i += 1
                continue
            stack.append((c, line))
            i, line, closed = _template(text, i + 1, line)
            if closed:
                stack.pop()
                last = "`"
            continue
        elif c == "/" and not css and (not last or last in "(,=:[!&|?{};+-*%<>~^" or _after_word(text, i)):
            j, inside = i + 1, False  # expression régulière
            while j < n and text[j] != "\n" and (inside or text[j] != "/"):
                inside = text[j] == "[" or (inside and text[j] != "]")
                j += 2 if text[j] == "\\" else 1
            i, last = j + 1, "/"
            continue
        elif c in "([{":
            stack.append((c, line))
        elif c in ")]}":
            if not stack or stack[-1][0] != _PAIRS[c]:
                return line
            stack.pop()
            if c == "}" and stack and stack[-1][0] == "`":  # fin de ${…} : retour dans le gabarit
                i, line, closed = _template(text, i + 1, line)
                if closed:
                    stack.pop()
                    last = "`"
                continue
        if not c.isspace():
            last = c
        i += 1
    return stack[0][1] if stack else 0


def broken(name: str, text: str) -> bool:
    """Script ou style arrêté au milieu d'un bloc : le navigateur ignorerait tout le fichier, menu compris."""
    kind = name.rsplit(".", 1)[-1].lower()
    return kind in ("js", "mjs", "css") and _unclosed(text, css=kind == "css") > 0


def closed_rules(css: str) -> str:
    """Feuille de style coupée : ses règles entières."""
    at = len(css)
    for _ in range(100):
        at = css.rfind("}", 0, at)
        if at < 0:
            break
        if not _unclosed(css[: at + 1], css=True):
            return css[: at + 1] + "\n"
    return ""


def _after_word(text: str, i: int) -> bool:
    return bool(
        re.search(r"\b(?:return|typeof|case|in|of|delete|void|throw|new|else|do)\s*$", text[max(0, i - 12) : i])
    )


def _template(text: str, i: int, line: int) -> tuple[int, int, bool]:
    """Suite d'un gabarit `…` : (position, ligne, refermé). S'arrête sur « ${ » (l'accolade est relue après)."""
    n = len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "\n":
            line += 1
        if text[i] == "`":
            return i + 1, line, True
        if text.startswith("${", i):
            return i + 1, line, False
        i += 1
    return n, line, False


# --- Origine des informations d'un site -------------------------------------------------------------------------

_SAID = re.compile(r"[a-zàâäéèêëîïôöùûüç]{4,}")  # mots comparés aux extraits
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SILENT = {"script", "style", "template", "noscript", "svg", "head"}
TO_CHECK = "a-verifier"
PLACEHOLDER = re.compile(r"\[\[([^\[\]\n]{1,120})\]\]")
_RANKS = re.compile(r"\d{1,3}")
_ATTR = re.compile(r"\s+data-(?:source|origine)\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)


@dataclass
class _Element:
    tag: str
    start: int = 0
    raw: str = ""
    ranks: list[int] | None = None  # None : l'élément n'annonce pas de source
    parent: _Element | None = None
    text: list[str] = field(default_factory=list)
    silent: bool = False


class _Page(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self._lines = [0]
        for m in re.finditer("\n", html):
            self._lines.append(m.end())
        self.elements: list[_Element] = []
        self._open: list[_Element] = [_Element("")]
        self.feed(html)
        self.close()

    def _at(self) -> int:
        line, col = self.getpos()
        return self._lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        top = self._open[-1]
        ranks = next((v for k, v in attrs if k == "data-source"), None)
        e = _Element(
            tag,
            self._at(),
            self.get_starttag_text() or "",
            None if ranks is None else [int(n) for n in _RANKS.findall(ranks or "")],
            top,
            silent=top.silent or tag in _SILENT,
        )
        self.elements.append(e)
        if tag not in _VOID:
            self._open.append(e)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self._open.pop()

    def handle_endtag(self, tag):
        for i in range(len(self._open) - 1, 0, -1):
            if self._open[i].tag == tag:
                del self._open[i:]
                return

    def handle_data(self, data):
        if not data.strip() or self._open[-1].silent:
            return
        e: _Element | None = self._open[-1]
        holder = e
        while e is not None and e.tag:
            if e.ranks is not None:
                holder = e
                break
            e = e.parent
        # Texte sans source annoncée : rattaché au plus petit bloc (un mot en gras reste avec sa phrase).
        while holder.ranks is None and holder.tag in _PHRASE and holder.parent and holder.parent.tag:
            holder = holder.parent
        holder.text.append(data)


# Mots qui engagent l'organisation : ils ne s'écrivent sur son site que si ses documents les disent.
_PLEDGES = re.compile(
    r"\b(?:certifi|agree|accredit|homologu|labellis|garanti|leader|reconnu|meilleur|expert|diplom|officiel|gratuit"
    r"|illimit|recompens|sur mesure|personnalis|incontournable|numero un|n[o°] ?1\b|partenaire|innovant|unique)"
)
_TELLS = {"p", "li", "dd", "td", "blockquote", "figcaption"}  # éléments qui affirment (pas un bouton ni un libellé)
_TITLES = {"h1", "h2", "h3", "h4"}
_PHRASE = {"strong", "b", "em", "i", "span", "a", "small", "time", "abbr", "mark", "u", "sup", "sub", "code", "br"}


@dataclass
class Origin:
    """Relevé d'un site : informations tirées des documents, à vérifier, champs laissés à compléter."""

    sourced: int = 0
    unsure: int = 0
    free: int = 0  # texte de liaison sans chiffre ni source (accroche, libellé)
    blanks: int = 0
    typed: int = 0  # informations écrites par la personne elle-même (coordonnées…)
    ranks: list[int] = field(default_factory=list)

    def data(self) -> dict:
        return {
            "sourcees": self.sourced,
            "a_verifier": self.unsure,
            "libres": self.free,
            "a_completer": self.blanks,
            **({"saisies": self.typed} if self.typed else {}),
        }


def fill_request(request: str, files: Iterable[CodeFile]) -> dict[str, str]:
    """« Complète le site :\n- téléphone : +229 … » : valeurs tapées pour les champs [[…]] de la page.

    Vide dès qu'une ligne n'est pas un champ connu : la demande est alors une modification ordinaire."""
    lines = [x for x in request.replace("\r", "").strip().split("\n") if x.strip()]
    if len(lines) < 2 or not re.match(r"\s*compl[eè]te\b[^\n]*:\s*$", lines[0], re.I):
        return {}
    names = {_flat(n).strip().lower(): n for f in files for n in PLACEHOLDER.findall(f.text)}
    out: dict[str, str] = {}
    for line in lines[1:]:
        said = re.sub(r"^\s*[-•*]\s*", "", line)
        # Le nom d'un champ peut lui-même contenir « : » : la coupe la plus longue qui désigne un champ l'emporte.
        cuts = [m.start() for m in re.finditer(":", said) if _flat(said[: m.start()]).strip().lower() in names]
        value = said[cuts[-1] + 1 :].strip()[:300] if cuts else ""
        if not value:
            return {}
        out[names[_flat(said[: cuts[-1]]).strip().lower()]] = value
    return out


def fill(files: Iterable[CodeFile], values: dict[str, str]) -> dict[str, str]:
    """Champs remplacés tels quels, échappés selon le fichier ; un lien « tel: » ne garde que les chiffres."""
    out: dict[str, str] = {}
    for f in files:
        kind = f.name.rsplit(".", 1)[-1].lower()
        text = f.text
        for name, value in values.items():
            slot = f"[[{name}]]"
            safe = escape(value) if kind in ("html", "htm") else json.dumps(value, ensure_ascii=False)[1:-1]
            if kind in ("js", "mjs"):
                safe = re.sub(r"(['`$])", r"\\\1", safe)
            text = text.replace(f"tel:{slot}", "tel:" + re.sub(r"[^\d+]", "", value)).replace(slot, safe)
        if text != f.text:
            out[f.name] = text
    return out


def prove(html: str, passages: list[Passage], typed: Iterable[str] = (), own: str | None = None) -> tuple[str, Origin]:
    """Compare chaque information du site aux extraits qu'elle cite.

    Un chiffre, une date ou une référence doit figurer dans un des extraits cités ; sinon l'extrait qui le
    contient est cité à la place, et à défaut l'élément porte ``data-origine="a-verifier"``. Une phrase citée
    qui ne partage presque aucun mot avec son extrait est marquée de même. ``typed`` : valeurs écrites par la
    personne (coordonnées), qui n'ont pas à figurer dans les documents. ``own`` : description du site par la
    personne (ADR-0111) ; ses chiffres et ses promesses valent source, et une phrase sans fait n'est pas suspecte."""
    typed = sorted({re.sub(r"\s+", " ", v).strip() for v in typed} - {""}, key=len, reverse=True)
    texts = [_norm(supporting_text(p)) for p in passages]
    plain = [_flat(t) for t in texts]
    tokens = [_support_tokens(t) for t in texts]
    marks: list[tuple[_Element, list[int], bool]] = []
    origin = Origin(blanks=len(PLACEHOLDER.findall(html)))
    told, told_flat = _figures(own or ""), _flat(own or "")

    def share(words: set[str], i: int) -> float:
        return sum(w in texts[i] for w in words) / len(words) if words else 0.0

    for e in _Page(html).elements:
        content = re.sub(r"\s+", " ", " ".join(e.text)).strip()
        if not content:
            if e.ranks is not None:
                marks.append((e, [], False))
            continue
        said = PLACEHOLDER.sub(" ", content)
        given = [v for v in typed if v in said]
        for v in given:
            said = said.replace(v, " ")
        origin.typed += bool(given)
        words, numbers = set(_SAID.findall(_norm(said))), _numbers(said)
        if re.search(r"©|copyright", said, re.I):
            numbers = [n for n in numbers if not all(re.fullmatch(r"(?:19|20)\d\d", t) for r in n for t in r)]
        if own is not None and numbers and _figures(said) <= told:
            numbers = []  # la personne l'a dit elle-même
            origin.typed += 1
        cited = [n for n in dict.fromkeys(e.ranks or []) if 1 <= n <= len(passages)]
        held = set().union(*(tokens[n - 1] for n in cited)) if cited else set()
        holders = sorted(
            (i for i in range(len(passages)) if numbers and _holds(tokens[i], numbers)), key=lambda i: -share(words, i)
        )
        unsure = False
        if numbers and not _holds(held, numbers):
            if holders and (cited or not words or share(words, holders[0]) >= 0.4):
                cited = [holders[0] + 1]
            else:
                unsure = True
        elif cited and not numbers and len(words) >= 4 and max(share(words, n - 1) for n in cited) < 0.2:
            best = max(range(len(passages)), key=lambda i: share(words, i))
            if share(words, best) >= 0.5:
                cited = [best + 1]
            else:
                unsure = True
        elif not cited and len(words) >= 5:
            best = max(range(len(passages)), key=lambda i: share(words, i), default=None)
            if best is not None and share(words, best) >= 0.7:
                cited = [best + 1]
            elif (
                own is None
                and e.tag in _TELLS
                and not re.search(r"©|copyright", said, re.I)
                and (best is None or share(words, best) < 0.5)
            ):
                unsure = True  # « des formateurs experts et un suivi sur mesure » : belle phrase, aucun document
        pledges = {m.group(0) for m in _PLEDGES.finditer(_flat(_norm(said)))} - (
            {"unique"} if own is not None else set()
        )
        pledges = {p for p in pledges if p not in told_flat}
        if pledges and e.tag in _TELLS | _TITLES and any(not any(p in t for t in plain) for p in pledges):
            unsure = True  # « formations certifiées » alors qu'aucun document ne parle de certification
        if unsure:
            origin.unsure += 1
        elif cited:
            origin.sourced += 1
        elif len(said.split()) >= 4:
            origin.free += 1
        origin.ranks += [n for n in cited if n not in origin.ranks]
        if e.ranks is not None or cited or unsure:
            marks.append((e, cited, unsure))
    out, pos = [], 0
    for e, cited, unsure in marks:
        bare = _ATTR.sub("", e.raw)
        add = (f' data-source="{",".join(map(str, cited))}"' if cited else "") + (
            f' data-origine="{TO_CHECK}"' if unsure else ""
        )
        close = re.search(r"\s*/?>$", bare)
        raw = bare[: close.start()] + add + bare[close.start() :] if close else bare
        out += [html[pos : e.start], raw]
        pos = e.start + len(e.raw)
    out.append(html[pos:])
    return "".join(out), origin


def _figures(text: str) -> set[str]:
    """Nombres d'un texte sous une forme comparable : « 9 000 » et « 9000 », « 07 » et « 7 » se valent."""
    text = re.sub(r"(?<=\d)[ \u00a0\u202f.,](?=\d{3}(?!\d))", "", text)
    return {(n.lstrip("0") or "0").replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


def this_year(html: str, year: int) -> str:
    """« © 2024 » écrit de mémoire par le modèle, ou « [[année actuelle]] » laissé à compléter : l'année est celle
    d'aujourd'hui."""
    html = re.sub(
        r"\[\[\s*(?:l')?année(?:\s+(?:actuelle|en cours|courante|du copyright))?\s*\]\]", str(year), html, flags=re.I
    )
    return re.sub(r"((?:©|&copy;|copyright)\s*(?:©\s*)?)(?:19|20)\d\d\b(?!\s*[-–])", rf"\g<1>{year}", html, flags=re.I)


def doubtful(answer: str) -> list[str]:
    """Textes marqués « à vérifier » dans un site, dans l'ordre de la page."""
    return [x for f in code_files(answer) if f.name.lower().endswith((".html", ".htm")) for x in doubtful_in(f.text)]


def doubtful_in(html: str) -> list[str]:
    mark = f'data-origine="{TO_CHECK}"'
    if mark not in html:
        return []
    found = (re.sub(r"\s+", " ", " ".join(e.text)).strip()[:300] for e in _Page(html).elements if mark in e.raw)
    return [x for x in found if x]


_ORIGIN_COMMENT = re.compile(
    r"<!--(?:(?!-->)[\s\S])*?\b(?:sources?\s+\d|extraits?|exemples?\s+(?:E\d|web))\b(?:(?!-->)[\s\S])*?-->[ \t]*"
    r"|/\*(?:(?!\*/)[\s\S])*?\b(?:sources?\s+\d|extraits?|d'après https?:|exemples?\s+(?:E\d|web))\b"
    r"(?:(?!\*/)[\s\S])*?\*/[ \t]*",
    re.I,
)
_ORIGIN_LINE = re.compile(r"[ \t]*//[^\n]*\b(?:sources?\s+\d|extraits?|d'après https?:|exemples?\s+E\d)\b[^\n]*", re.I)


def publishable(name: str, text: str) -> str:
    """Fichier d'un site tel qu'il peut être mis en ligne : aucune trace des documents internes."""
    first, _, rest = text.lstrip().partition("\n")
    text = _ORIGIN_COMMENT.sub("", rest if FILE_HINT.match(first) else text)
    if name.lower().endswith((".html", ".htm")):
        return re.sub(r"<[a-zA-Z][^>]*>", lambda m: _ATTR.sub("", m.group(0)), text)
    return _ORIGIN_LINE.sub("", text) if name.lower().endswith((".js", ".mjs")) else text


_CODE_SOURCE = re.compile(r"\bsources?\s+(\d{1,3}(?:\s*(?:,|;|et|&)\s*\d{1,3})*)", re.I)


def code_ranks(answer: str, count: int) -> list[int]:
    """Extraits cités dans le code lui-même (« source 3 », ``data-source="3"``), qui comptent comme sources."""
    out: list[int] = []
    for f in code_files(answer):
        for group in _CODE_SOURCE.findall(f.text) + re.findall(r"data-source=\"([^\"]*)\"", f.text):
            out += [int(n) for n in _RANKS.findall(group)]
    return [n for n in dict.fromkeys(out) if 1 <= n <= count]


def renumber(answer: str, ranks: dict[int, int]) -> str:
    """Les renvois d'un code repris suivent la nouvelle numérotation des extraits (« source n » et ``data-source``
    dans les fichiers, [n] dans le texte) ; un extrait disparu n'est plus cité."""

    def moved(group: str) -> list[str]:
        return [str(ranks[int(n)]) for n in _RANKS.findall(group) if int(n) in ranks]

    def in_code(text: str) -> str:
        text = re.sub(r"data-source=\"([^\"]*)\"", lambda m: f'data-source="{",".join(moved(m.group(1)))}"', text)
        return _CODE_SOURCE.sub(
            lambda m: f"source {', '.join(kept)}" if (kept := moved(m.group(1))) else "source à vérifier", text
        )

    def in_text(text: str) -> str:
        return re.sub(
            r"[ \t]?\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]",
            lambda m: " " + "".join(f"[{n}]" for n in kept) if (kept := moved(m.group(1))) else "",
            text,
        )

    out, pos = [], 0
    for f in code_files(answer):
        out += [in_text(answer[pos : f.start]), in_code(answer[f.start : f.end])]
        pos = f.end
    out.append(in_text(answer[pos:]))
    return "".join(out)


_STRUCTURE = re.compile(r"\b(id|class|type|aria-controls|data-[\w-]+|for|name|value|hidden)\s*=\s*\"([^\"]*)\"")


def skeleton(html: str, limit: int = 3600) -> str:
    """Structure d'une page (balises, classes, identifiants), sans son texte : ce qu'il faut pour écrire son
    style et ses interactions sans renvoyer toute la page au modèle."""
    page = _Page(html)
    depth = {id(None): -1}
    lines: list[str] = []
    for e in page.elements:
        d = depth.get(id(e.parent), -1) + 1
        depth[id(e)] = d
        if e.silent or e.tag in ("html", "head", "meta", "link", "title", "script", "br"):
            continue
        attrs = dict(_STRUCTURE.findall(e.raw))
        attrs.pop("data-source", None)
        label = e.tag + (f"#{attrs.pop('id')}" if attrs.get("id") else "")
        label += "".join(f".{c}" for c in (attrs.pop("class", "") or "").split())
        label += "".join(f"[{k}={v[:30]}]" for k, v in attrs.items())
        lines.append("  " * max(0, d - 1) + label)
    out: list[str] = []
    for line in lines:  # éléments répétés (cartes, lignes de tableau) : un seul exemple suffit
        if line in out[-8:]:
            continue
        out.append(line)
    text = "\n".join(out)
    return text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0] + "\n…"


def page_facts(html: str, limit: int = 2000) -> str:
    """Textes chiffrés de la page, avec l'élément qui les porte : la matière d'un calcul ou d'un filtre. Les
    valeurs, les prix et les taux passent d'abord."""
    found: list[tuple[bool, str]] = []
    for e in _Page(html).elements:
        said = re.sub(r"\s+", " ", " ".join(e.text)).strip()
        attrs = dict(_STRUCTURE.findall(e.raw))
        if e.silent or not said or not re.search(r"\d", said + attrs.get("value", "")):
            continue
        where = (
            e.tag
            + (f"#{attrs['id']}" if attrs.get("id") else "")
            + (f"[value={attrs['value']}]" if attrs.get("value") else "")
        )
        line = f"- {where} : {said[:170]}"
        first = bool(attrs.get("value")) or bool(
            _PERCENT.search(said) or re.search("|".join(_MONEY.values()), said, re.I)
        )
        found.append((first, line))
    out, size = [], 0
    for _, line in sorted(found, key=lambda x: not x[0]):
        size += len(line) + 1
        if size > limit:
            break
        out.append(line)
    return "\n".join(out)


# --- Recherche d'exemples sur Internet --------------------------------------------------------------------------

EXAMPLE_QUERIES = 2
_TECH = {
    "python", "javascript", "typescript", "html", "css", "sql", "php", "java", "excel", "word", "powerpoint", "pdf",
    "csv", "json", "xml", "yaml", "svg", "api", "rest", "http", "https", "url", "react", "vue", "angular", "node",
    "nodejs", "django", "flask", "fastapi", "laravel", "symfony", "wordpress", "bootstrap", "tailwind", "postgresql",
    "mysql", "sqlite", "mongodb", "redis", "docker", "linux", "windows", "android", "ios", "kotlin", "swift", "vba",
    "macro", "xlsx", "docx", "pptx", "openpyxl", "pandas", "numpy", "chartjs", "chart", "canvas", "git", "github",
    "regex", "web", "internet", "ui", "ux", "pwa", "qr",
}  # fmt: skip
_NO_QUERY = re.compile(r"^(?:aucune?|none|n/?a|voici|here|sorry|desole|je |i )\b|:$", re.I)


def _flat(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("’", "'"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def example_queries(reply: str, request: str) -> list[str]:
    """Requêtes proposées par le modèle, débarrassées de ce qui ne doit pas partir : nom propre de la demande,
    adresse, numéro, montant. Liste vide si la demande n'a pas besoin d'exemples."""
    names = {
        _flat(m.group(1)).lower()
        for m in re.finditer(r"(?<=[\w,;:'’»] )(?:[ldnsmLDNSM]['’])?([A-ZÀ-Ý][\w-]{2,})", request)
    } - _TECH
    out: list[str] = []
    for line in reply.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+\s*[.)-])\s*", "", line).strip(" \"'`«»")
        if not line or _NO_QUERY.search(_flat(line)):
            continue
        words = [
            w
            for w in line.split()
            if _flat(w).strip(".,;:()\"'").lower() not in names and "@" not in w and not re.search(r"\d{5,}|https?:", w)
        ]
        query = " ".join(words)[:120].strip()
        if len(words) >= 2 and query.lower() not in (q.lower() for q in out):
            out.append(query)
    return out[:EXAMPLE_QUERIES]


def cite_examples(answer: str, examples: list[dict]) -> tuple[str, set[int]]:
    """« exemple E2 » écrit dans un commentaire devient l'adresse de la page dont la technique est reprise."""
    used: set[int] = set()

    def link(m: re.Match[str]) -> str:
        n = int(m.group(1))
        if not 1 <= n <= len(examples):
            return ""
        used.add(n)
        return f"d'après {examples[n - 1]['url']}"

    out, pos = [], 0
    for f in code_files(answer):
        out.append(re.sub(r"\s*\(?\bexemples?\s+E\d+\b\)?", "", answer[pos : f.start], flags=re.I))
        block = answer[f.start : f.end]
        block = re.sub(r"(?:d'après l')?\[?exemples?\s+E(\d+)\]?", link, block, flags=re.I)
        out.append(block)
        pos = f.end
    out.append(re.sub(r"\s*\(?\bexemples?\s+E\d+\b\)?", "", answer[pos:], flags=re.I))
    return "".join(out), used


# --- Demande de changement --------------------------------------------------------------------------------------

_POLITE = (
    r"(?:(?:maintenant|ensuite|puis|et|ok|bien|merci|d'accord|non|oui|super|parfait|stp|svp|s'il te plait|"
    r"s'il vous plait|please|now|then)[\s,.!]+)*"
    r"(?:(?:peux|pourrais|pouvez|pourriez|can|could)[ -](?:tu|vous|you)\s+(?:me\s+|please\s+)?|il faut\s+|"
    r"je (?:veux|voudrais|souhaite)\s+(?:que tu\s+)?|tu peux\s+)?"
)
_CHANGE = re.compile(
    rf"^\s*{_POLITE}(?:ajoute|rajoute|change|modifie|corrige|repare|enleve|retire|supprime|remplace|ameliore|"
    r"optimise|simplifie|renomme|deplace|agrandi|reduis|reduire|mets|mettre|rends|rendre|complete|continue|adapte|aligne|"
    r"centre|masque|cache|insere|integre|refais|refaire|raccourci|allonge|colorie|add|fix|remove|make|update|improve|"
    r"rename|move|delete|replace|continue)\w{0,4}\b"
)
_BROKEN = re.compile(
    r"\b(?:ne|n'|plus|pas)\b.{0,24}\b(?:marche|fonctionne|affiche|repond|charge|ouvre|lance)\b|"
    r"\b\w*(?:error|exception)\b|\btraceback\b|\bbugs?\b|^\s*erreur\b|\bplante\b"
)


def change_request(message: str) -> bool:
    """« Ajoute un formulaire », « change la couleur en bleu », « ça ne marche pas » : la demande porte sur le
    code qui vient d'être écrit."""
    low = _flat(message).lower()
    return bool(_CHANGE.search(low) or _BROKEN.search(low))


_LOOKS = re.compile(
    r"couleur|fond|police|taille|marge|espace|bordure|ombre|design|style|color|font|theme|sombre|arrondi|align"
)
_ACTS = re.compile(r"bouton|clic|menu|filtr|recherch|calcul|script|anim|error|erreur|marche|fonctionne")
_DEFINED = re.compile(
    r"\s*(?:export\s+)?(?:async\s+)?"
    r"(?:def|class|function|const [\w$]+ = (?:async )?\(|interface|type|CREATE)\b"
)


def pick_files(files: list[CodeFile], request: str, room: int) -> list[CodeFile]:
    """Fichiers montrés au modèle pour une modification, dans la place disponible : ceux que la demande nomme ou
    concerne d'abord. Un fichier trop long est montré autour des mots de la demande."""
    low = _flat(request).lower()
    words = {w[:6] for w in re.findall(r"[a-z]{4,}", low)}
    looks = bool(
        re.search(r"couleur|fond|police|taille|marge|espace|bordure|ombre|design|style|color|font|theme|sombre", low)
    )
    acts = bool(re.search(r"bouton|clic|menu|filtr|recherch|calcul|script|anim|error|erreur|marche|fonctionne", low))

    def score(f: CodeFile) -> float:
        kind = f.name.rsplit(".", 1)[-1].lower()
        body = _flat(f.text).lower()
        s = sum(w in body for w in words) / (len(words) or 1)
        s += 5 if f.name.lower() in low else 0
        s += 2 if looks and kind == "css" else 0
        return s + (1.5 if acts and kind in ("js", "ts") else 0)

    out: list[CodeFile] = []
    left = room
    for f in sorted(files, key=score, reverse=True):
        if len(f.text) <= left:
            out.append(f)
            left -= len(f.text) + 40
        elif not out:
            out.append(CodeFile(f.name, f.lang, _around(f.text, words, room)))
            break
    return out


def _around(text: str, words: set[str], room: int) -> str:
    lines = text.split("\n")
    hits = [i for i, x in enumerate(lines) if any(w in _flat(x).lower() for w in words)] or [0]
    keep: set[int] = set()
    size = 0
    for reach in range(0, 200):
        for h in hits:
            for i in {h - reach, h + reach}:
                if 0 <= i < len(lines) and i not in keep and size + len(lines[i]) + 1 <= room:
                    keep.add(i)
                    size += len(lines[i]) + 1
    return "\n".join(lines[i] for i in sorted(keep))


def outline(files: list[CodeFile], limit: int = 1500) -> str:
    """Fichiers déjà écrits, réduits à leurs définitions : rappel pour écrire la suite sans tout renvoyer."""
    out = []
    for f in files:
        names = [x.strip()[:110] for x in f.text.split("\n") if _DEFINED.match(x)]
        size = f"{f.text.count(chr(10)) + 1} lignes"
        out.append(f"{f.name} : {' ; '.join(names) if names else size}")
    return "\n".join(out)[:limit]


# --- Couleurs ---------------------------------------------------------------------------------------------------

_COLOR = re.compile(
    r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b(?![\w-])|rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})"
    r"(\s*[,/]\s*[\d.]+%?)?\s*\)",
    re.I,
)


def rgb(literal: str) -> tuple[int, int, int] | None:
    m = _COLOR.fullmatch(literal.strip())
    if m is None:
        return None
    if m.group(1):
        r, g, b = (int(m.group(k)) for k in (1, 2, 3))
        return (r, g, b) if max(r, g, b) <= 255 else None
    digits = literal.strip()[1:]
    if len(digits) in (3, 4):
        digits = "".join(c * 2 for c in digits)
    return int(digits[:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def recolor(text: str, changes: dict[tuple[int, int, int], tuple[int, int, int]]) -> str:
    """Remplace des couleurs partout où elles sont écrites (#hex ou rgb), transparence gardée."""

    def swap(m: re.Match[str]) -> str:
        new = changes.get(rgb(m.group(0)) or (-1, -1, -1))
        if new is None:
            return m.group(0)
        if m.group(1):
            alpha = m.group(4) or ""
            return f"{m.group(0).split('(')[0]}({new[0]}, {new[1]}, {new[2]}{alpha})"
        digits = m.group(0)[1:]
        alpha = digits[6:] if len(digits) == 8 else digits[3] * 2 if len(digits) == 4 else ""
        return f"#{new[0]:02x}{new[1]:02x}{new[2]:02x}{alpha}"

    return _COLOR.sub(swap, text) if changes else text
