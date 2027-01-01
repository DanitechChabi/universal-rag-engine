# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lecture des réponses IMAP (RFC 3501, §7 et §9) et du contenu des messages, sans bibliothèque tierce."""

from __future__ import annotations

import base64
import binascii
import quopri
import re
from collections.abc import Iterable
from dataclasses import dataclass
from email.header import decode_header, make_header
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote_to_bytes

_TOKEN = re.compile(rb'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"\[]+(?:\[[^\]]*\](?:<\d+>)?)?))')
MAX_NESTING = 50  # un courriel piégé (milliers de parties emboîtées) ne doit pas bloquer la boîte entière
_LITERAL = re.compile(rb"\{\d+\}$")


def parse_fetch(data: Iterable[Any]) -> list[dict[str, Any]]:
    """Réponse d'un ``FETCH`` (telle que ``imaplib`` la rend : morceaux et littéraux) → un dictionnaire
    par message : ``{"UID": b"12", "BODYSTRUCTURE": [...], "BODY[...]": b"..."}``."""
    root: list[Any] = []
    stack = [root]

    def feed(chunk: bytes) -> None:
        pos = 0
        while m := _TOKEN.match(chunk, pos):
            pos = m.end()
            if m.group(1):
                inner: list[Any] = []
                stack[-1].append(inner)
                stack.append(inner)
            elif m.group(2):
                if len(stack) > 1:
                    stack.pop()
            elif m.group(3) is not None:
                stack[-1].append(re.sub(rb"\\(.)", rb"\1", m.group(3)))
            else:
                atom = m.group(4)
                stack[-1].append(None if atom.upper() == b"NIL" else atom)

    for item in data:
        if isinstance(item, tuple):
            feed(_LITERAL.sub(b"", item[0]))
            stack[-1].append(item[1])
        elif isinstance(item, bytes):
            feed(item)
    out = []
    for entry in root:
        if not isinstance(entry, list):
            continue  # numéro de séquence
        pairs = {}
        for i in range(0, len(entry) - 1, 2):
            if isinstance(entry[i], bytes):
                key = entry[i].decode("ascii", "replace").upper()
                pairs["BODY[HEADER]" if key.startswith("BODY[HEADER.FIELDS") else key] = entry[i + 1]
        out.append(pairs)
    return out


# ------------------------------------------------------------------ structure d'un message


@dataclass(frozen=True)
class Part:
    number: str
    type: str  # « text/plain »
    encoding: str
    size: int
    charset: str | None
    filename: str | None
    disposition: str | None  # attachment, inline ou None
    content_id: str | None


def _s(value: Any) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else ""


def _params(raw: Any) -> dict[str, str]:
    if not isinstance(raw, list):
        return {}
    return {_s(raw[i]).lower(): _s(raw[i + 1]) for i in range(0, len(raw) - 1, 2)}


def decode_words(value: str) -> str:
    """« =?utf-8?B?…?= » → texte lisible ; laissé tel quel si l'encodage est faux."""
    try:
        return " ".join(str(make_header(decode_header(value))).split())
    except (LookupError, UnicodeError, ValueError, binascii.Error):
        return value.strip()


def _param(params: dict[str, str], name: str) -> str | None:
    """Paramètre simple, encodé (RFC 2047) ou découpé et encodé (RFC 2231 : ``nom*0*=utf-8''…``)."""
    if params.get(name):
        return decode_words(params[name])
    pieces = sorted(
        (k for k in params if k.startswith(f"{name}*")), key=lambda k: [int(n) for n in re.findall(r"\d+", k)]
    )
    if not pieces:
        return None
    raw, charset = b"", "utf-8"
    for i, key in enumerate(pieces):
        value = params[key]
        if key.endswith("*"):
            if i == 0 and value.count("'") >= 2:
                charset, _, value = value.split("'", 2)
            raw += unquote_to_bytes(value)
        else:
            raw += value.encode("utf-8")
    try:
        return raw.decode(charset or "utf-8", "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def walk(body: Any, prefix: str = "") -> list[Part]:
    """Parties feuilles d'un ``BODYSTRUCTURE`` avec leur numéro (celui de ``BODY[1.2]``)."""
    if not isinstance(body, list) or not body or prefix.count(".") > MAX_NESTING:
        return []
    if isinstance(body[0], list):
        parts = []
        for i, child in enumerate(_children(body), 1):
            composite = isinstance(child[0] if child else None, list)
            parts += walk(child, f"{prefix}{i}." if composite else f"{prefix}{i}")
        return parts
    if len(body) < 7:
        return []
    number = prefix.rstrip(".") or "1"
    params = _params(body[2])
    disposition, dparams = None, {}
    for extra in body[7:]:
        if isinstance(extra, list) and extra and isinstance(extra[0], bytes):
            word = _s(extra[0]).lower()
            if word in ("attachment", "inline"):
                disposition, dparams = word, _params(extra[1] if len(extra) > 1 else None)
    size = _s(body[6])
    return [
        Part(
            number=number,
            type=f"{_s(body[0])}/{_s(body[1])}".lower(),
            encoding=_s(body[5]).lower(),
            size=int(size) if size.isdigit() else 0,
            charset=params.get("charset"),
            filename=_param(dparams, "filename") or _param(params, "name"),
            disposition=disposition,
            content_id=_s(body[3]) or None,
        )
    ]


def _children(body: list[Any]) -> list[list[Any]]:
    """Parties d'un message composé : les listes placées avant le sous-type (« mixed »), qu'aucun
    paramètre ne précède."""
    found = []
    for item in body:
        if not isinstance(item, list):
            break
        found.append(item)
    return found


def alternatives(body: Any, prefix: str = "") -> list[tuple[Part | None, Part | None]]:
    """Textes du message dans l'ordre : ``(version texte, version HTML)`` pour chaque morceau."""
    if not isinstance(body, list) or not body or prefix.count(".") > MAX_NESTING:
        return []
    if not isinstance(body[0], list):
        leaf = walk(body, prefix)
        if not leaf or leaf[0].disposition == "attachment" or leaf[0].filename:
            return []
        part = leaf[0]
        if part.type == "text/plain":
            return [(part, None)]
        return [(None, part)] if part.type == "text/html" else []
    children = _children(body)
    subtype = _s(body[len(children)]).lower() if len(body) > len(children) else ""
    found = []
    for i, child in enumerate(children, 1):
        composite = isinstance(child[0] if child else None, list)
        found.append(alternatives(child, f"{prefix}{i}." if composite else f"{prefix}{i}"))
    if subtype == "alternative":
        flat = [pair for group in found for pair in group]
        plain = next((p for p, _ in flat if p), None)
        html = next((h for _, h in flat if h), None)
        return [(plain, html)] if plain or html else []
    return [pair for group in found for pair in group]


def decode_part(raw: bytes, encoding: str) -> bytes:
    if encoding == "base64":
        try:
            return base64.b64decode(re.sub(rb"[^A-Za-z0-9+/=]", b"", raw) + b"==", validate=False)
        except binascii.Error:
            return b""
    if encoding == "quoted-printable":
        return quopri.decodestring(raw)
    return raw


def decode_text(raw: bytes, encoding: str, charset: str | None) -> str:
    data = decode_part(raw, encoding)
    for name in (charset, "utf-8", "cp1252"):
        if not name or name.lower() in ("us-ascii", "ascii", "unknown-8bit"):
            continue
        try:
            return data.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", "replace")


# ------------------------------------------------------------------ dossiers et HTML


def decode_folder(name: str) -> str:
    """Nom de dossier en UTF-7 modifié (RFC 3501, §5.1.3) : « Envoy&AOk-s » → « Envoyés »."""

    def one(m: re.Match[str]) -> str:
        code = m.group(1)
        if not code:
            return "&"
        raw = code.replace(",", "/")
        try:
            return base64.b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-16-be")
        except (binascii.Error, UnicodeDecodeError):
            return m.group(0)

    return re.sub(r"&([A-Za-z0-9+,]*)-", one, name)


_BLOCKS = {"p", "div", "br", "tr", "li", "ul", "ol", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "hr"}
_HIDDEN = {"style", "script", "head", "title"}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in _HIDDEN:
            self.hidden += 1
        elif tag in _BLOCKS:
            self.out.append("\n")
            if tag == "li":
                self.out.append("- ")
        elif tag == "td":
            self.out.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag in _BLOCKS:
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.out.append(re.sub(r"\s+", " ", data))


def html_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    parser.close()
    return tidy("".join(parser.out))


def tidy(text: str) -> str:
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad\u034f]", "", text.replace("\r\n", "\n").replace("\r", "\n"))
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# Début de la partie citée d'une réponse, dans les messageries courantes (français et anglais).
_QUOTE_START = re.compile(
    r"^(?:Le .{6,120}a écrit\s*:|On .{6,120}wrote:|-{2,}\s*(?:Message d.origine|Original Message|Message transféré|"
    r"Forwarded message)\s*-{2,}|_{20,}|De\s*:.{3,120}|From:.{3,120})$",
    re.IGNORECASE,
)

_QUOTE_FIELD = re.compile(r"^(Envoyé|Date|Sent|Objet|Subject|À|To)\s*:", re.IGNORECASE)


def without_quote(text: str) -> str:
    """Retire la conversation recopiée sous une réponse. Rendu inchangé s'il ne resterait rien."""
    lines = text.split("\n")
    kept: list[str] = []
    for i, line in enumerate(lines):
        joined = f"{line} {lines[i + 1]}".strip() if i + 1 < len(lines) else line
        quoted = _QUOTE_START.match(line) or (line.startswith(("Le ", "On ")) and _QUOTE_START.match(joined))
        if quoted and re.match(r"^(De|From)\s*:", line, re.IGNORECASE):
            # « De : » seul peut être du texte : c'est une citation si « Envoyé / Objet » suit de près.
            quoted = any(_QUOTE_FIELD.match(x) for x in lines[i + 1 : i + 4])
        if quoted:
            break
        if not line.startswith(">"):
            kept.append(line)
    return tidy("\n".join(kept)) or text
