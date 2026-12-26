# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Noms employés sans exister (ADR-0100) : « carteVisibles » écrit pour « cartesVisibles » arrête toute la page.

Faute courante d'un modèle, invisible à la relecture de la syntaxe. On la trouve sans exécuter le code ; quand un
seul nom du fichier lui ressemble, c'est lui qui était voulu : la page est réparée sans rappeler l'IA. Dans le
doute, rien n'est signalé : une fausse alerte ferait réécrire un code juste.
"""

from __future__ import annotations

import builtins
import re
import symtable
import warnings
from collections.abc import Iterable, Iterator

_WORD = re.compile(r"(?<![\w$.#@])[A-Za-z_$][\w$]*")


def _words_of(text: str) -> list[str]:
    return text.split()


_KEYWORDS = frozenset(
    _words_of("""
arguments as async await break case catch class const continue debugger default delete do else enum export extends
false finally for from function get if implements import in instanceof interface let new null of package private
protected public return set static super switch this throw true try typeof undefined var void while with yield NaN
Infinity
""")
)
# Relevés dans Chromium (objet window), puis ceux de Node.
_BROWSER = frozenset(
    _words_of("""
addEventListener alert atob blur btoa cancelAnimationFrame cancelIdleCallback captureEvents clearInterval
clearTimeout close closed confirm console createImageBitmap crossOriginIsolated crypto customElements decodeURI
decodeURIComponent devicePixelRatio dispatchEvent document encodeURI encodeURIComponent escape eval event external
fetch find focus frameElement frames getComputedStyle getSelection globalThis hasOwnProperty history indexedDB
innerHeight innerWidth isFinite isNaN isSecureContext launchQueue length localStorage location locationbar
matchMedia menubar moveBy moveTo name navigation navigator open opener origin outerHeight outerWidth pageXOffset
pageYOffset parent parseFloat parseInt performance personalbar postMessage print prompt queueMicrotask
removeEventListener reportError requestAnimationFrame requestIdleCallback resizeBy resizeTo scheduler screen
screenLeft screenTop screenX screenY scroll scrollBy scrollTo scrollX scrollY scrollbars self sessionStorage
setInterval setTimeout speechSynthesis status statusbar stop structuredClone toString toolbar top trustedTypes
unescape valueOf viewport visualViewport when window require module exports process global __dirname __filename
setImmediate clearImmediate importScripts describe it test expect beforeEach afterEach beforeAll afterAll
""")
)
_NOT_A_CALL = frozenset({"if", "for", "while", "switch", "with"})


def plain_js(text: str) -> str:
    """Le même code, chaînes, commentaires et expressions régulières blanchis ; ``${…}`` d'un gabarit reste."""
    out = list(text)
    i, n, last = 0, len(text), ""
    depth: list[int] = []  # accolades ouvertes dans chaque ${…} en cours

    def blank(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if text[k] != "\n":
                out[k] = " "

    def template(at: int) -> int:
        start = at
        while at < n:
            if text[at] == "\\":
                at += 2
            elif text[at] == "`":
                blank(start, at + 1)
                return at + 1
            elif text.startswith("${", at):
                blank(start, at + 2)
                depth.append(0)
                return at + 2
            else:
                at += 1
        blank(start, n)
        return n

    while i < n:
        c = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            blank(i, end)
            i = end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            blank(i, end)
            i = end
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            blank(i, j + 1)
            out[i] = '"'  # « "a" / 2 » reste une division
            i, last = j + 1, c
            continue
        if c == "`":
            i = template(i + 1)
            last = c
            continue
        if c == "/" and (
            not last
            or last in "(,=:[!&|?{};+-*%<>~^"
            or re.search(r"\b(?:return|typeof|case|in|of|delete|void|throw|new|else|do)\s*$", text[max(0, i - 12) : i])
        ):
            j, inside = i + 1, False
            while j < n and text[j] != "\n" and (inside or text[j] != "/"):
                inside = text[j] == "[" or (inside and text[j] != "]")
                j += 2 if text[j] == "\\" else 1
            while j + 1 < n and text[j + 1].isalpha():  # drapeaux : /…/gi
                j += 1
            blank(i, j + 1)
            i, last = j + 1, "/"
            continue
        if depth and c == "{":
            depth[-1] += 1
        elif depth and c == "}":
            if not depth[-1]:
                depth.pop()
                out[i] = " "
                i = template(i + 1)
                last = "`"
                continue
            depth[-1] -= 1
        if not c.isspace():
            last = c
        i += 1
    return "".join(out).replace("...", "   ")


def _closing(code: str, at: int) -> int:
    """Position qui referme l'ouverture placée en ``at``."""
    level = 0
    for k in range(at, len(code)):
        if code[k] in "([{":
            level += 1
        elif code[k] in ")]}":
            level -= 1
            if not level:
                return k
    return len(code)


def _opening(code: str, at: int) -> int:
    level = 0
    for k in range(at, -1, -1):
        if code[k] in ")]}":
            level += 1
        elif code[k] in "([{":
            level -= 1
            if not level:
                return k
    return 0


def _declared(code: str) -> set[str]:
    """Tout ce qui peut donner un nom : déclarations, paramètres, affectations, imports. Large à dessein."""
    names: set[str] = set()
    for m in re.finditer(r"\b(?:const|let|var)\s+", code):
        at = m.end()
        end = _closing(code, at) if code[at : at + 1] in "{[" else at
        stop = re.compile(r"=|;|\bof\b|\bin\b").search(code, end)
        names.update(_WORD.findall(code[at : stop.start() if stop else len(code)][:2000]))
    names.update(re.findall(r"(?<![\w$.])([A-Za-z_$][\w$]*)\s*=(?![=>])", code))
    names.update(re.findall(r"\b(?:function\s*\*?|class)\s+([A-Za-z_$][\w$]*)", code))
    for m in re.finditer(r"\b(?:import|export)\b([^;=()]*?)\bfrom\b|\b(?:break|continue)[ \t]+([\w$]+)", code):
        names.update(_WORD.findall(m.group(1) or m.group(2)))  # une étiquette n'est pas une variable
    names.update(re.findall(r"([A-Za-z_$][\w$]*)\s*=>", code))
    names.update(re.findall(r"(?:^|[{;])\s*(?:static\s+)?([A-Za-z_$][\w$]*)\s*;", code, re.M))  # champ d'une classe
    names.update(re.findall(r"\bas\s+([A-Za-z_$][\w$]*)", code))
    for m in re.finditer(r"\)\s*=>", code):
        names.update(_WORD.findall(code[_opening(code, m.start()) : m.start()]))
    for m in re.finditer(r"([A-Za-z_$][\w$]*)?\s*\(", code):  # f(a, b) { … } : fonction, méthode ou catch
        end = _closing(code, m.end() - 1)
        if m.group(1) not in _NOT_A_CALL and re.match(r"\)\s*\{", code[end : end + 40]):
            names.update(_WORD.findall(code[m.end() : end]))
            names.add(m.group(1) or "")
    return names


def _used(code: str) -> Iterator[re.Match[str]]:
    for m in _WORD.finditer(code):
        name = m.group()
        if name in _KEYWORDS or name in _BROWSER:
            continue
        # Une majuscule initiale est presque toujours un objet du navigateur (« IntersectionObserver »).
        if name[0].isupper() and not re.fullmatch(r"[A-Z][A-Z0-9]*_[A-Z0-9_]+", name):
            continue
        if re.match(r"\s*:(?!:)", code[m.end() : m.end() + 20]):
            continue  # clé d'objet ou étiquette
        if re.search(r"\btypeof\s*\(?\s*$", code[max(0, m.start() - 12) : m.start()]):
            continue
        yield m


def _close(a: str, b: str) -> bool:
    """Une lettre d'écart, deux si le nom est long, ou la casse seule."""
    if a.lower() == b.lower():
        return True
    allowed = 2 if min(len(a), len(b)) >= 10 else 1
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > allowed:
        return False
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, start=1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1] <= allowed


def _python_unknown(text: str) -> set[str]:
    if re.search(r"^\s*from\s+\S+\s+import\s+\*|\bglobals\(\)|\bexec\(", text, re.M):
        return set()  # des noms peuvent venir d'ailleurs
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            top = symtable.symtable(text, "code", "exec")
    except (SyntaxError, ValueError, RecursionError):
        return set()  # déjà signalé par la lecture de la syntaxe
    tables = [top]
    for t in tables:
        tables += t.get_children()
    held = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__annotations__", "__builtins__", "WindowsError"}
    held |= {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    held |= {s.get_name() for t in tables for s in t.get_symbols() if s.is_declared_global() and s.is_assigned()}
    return {
        s.get_name()
        for t in tables
        for s in t.get_symbols()
        if s.is_referenced() and (t is top or s.is_global()) and not s.is_local() and s.get_name() not in held
    } | {s.get_name() for s in top.get_symbols() if s.is_referenced() and s.get_name() not in held}


def check_names(
    sources: Iterable[tuple[str, str]], page: str = ""
) -> tuple[dict[str, str], list[tuple[str, str, int]]]:
    """``sources`` : (nom du fichier, texte) des scripts qui tournent ensemble ; ``page`` : leur HTML.

    Renvoie les fichiers réparés {nom: texte} et ce qui reste inconnu [(fichier, nom, ligne)]."""
    sources = [(n, t) for n, t in sources if n.rsplit(".", 1)[-1].lower() in ("js", "mjs", "py") and len(t) < 200_000]
    codes = {n: plain_js(t) for n, t in sources if not n.lower().endswith(".py")}
    inline = " ".join(plain_js(x) for x in re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", page, re.I))
    held = set().union(*(_declared(c) for c in [*codes.values(), inline]))
    # Un élément qui porte un id est aussi une variable du navigateur.
    held |= set(re.findall(r"\bid\s*=\s*[\"']([A-Za-z_$][\w$]*)[\"']", page))
    fixed: dict[str, str] = {}
    unknown: list[tuple[str, str, int]] = []
    for name, text in sources:
        if name in codes:
            found = [(m.group(), m.start()) for m in _used(codes[name]) if m.group() not in held]
            pool = _declared(codes[name])
        else:
            missing = _python_unknown(text)
            found = [(m.group(), m.start()) for m in _WORD.finditer(text) if m.group() in missing]
            pool = set(_WORD.findall(text)) - missing if missing else set()
        out = text
        for word in dict.fromkeys(w for w, _ in found):
            near = [x for x in pool if x and x != word and _close(word, x)]
            at = [p for w, p in found if w == word]
            if len(near) == 1 and name in codes:
                fixed[name] = out = _renamed(out, word, near[0])
            else:
                unknown.append((name, word, text.count("\n", 0, at[0]) + 1))
    return fixed, unknown


def _renamed(text: str, word: str, right: str) -> str:
    code = plain_js(text)
    spots = [m.start() for m in _used(code) if m.group() == word]
    for at in reversed(spots):
        text = text[:at] + right + text[at + len(word) :]
    return text
