"""Discussions WhatsApp exportées par leur propriétaire (ADR-0093).

WhatsApp ne donne aucun accès aux discussions personnelles à une autre application : le seul chemin
officiel est « Exporter la discussion » (faq.whatsapp.com/1180414079177245), un fichier texte sur Android,
une archive ZIP sur iPhone, avec ou sans les fichiers échangés. Ragoria reconnaît cet export et en fait :

- un document **lisible** : qui parle, le jour, l'heure ; les journées sont regroupées en périodes pour que
  chaque passage cité porte sa date (« 3 au 9 mars 2026 ») ;
- un document pour chaque **fichier** échangé (devis, contrat, facture), avec la personne et la date. Les
  photos et vidéos restent dans WhatsApp : elles noieraient le reste.

Le format des lignes n'est pas documenté par WhatsApp et change avec la langue et les réglages du
téléphone. La reconnaissance suit la grammaire tolérante des analyseurs publics : date en trois nombres,
heure sur 12 ou 24 heures, crochets facultatifs, marques invisibles de sens d'écriture. L'ordre jour/mois
est déduit des dates elles-mêmes, jour d'abord en cas de doute.
"""

from __future__ import annotations

import re
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip
DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MARKS = "\u200e\u200f\u202a\u202b\u202c\u2066\u2067\u2068\u2069\ufeff"
LINE = re.compile(
    r"^\[?(\d{1,4})[-/.]\s?(\d{1,2})[-/.]\s?(\d{1,4})[,.]?\s+\D{0,6}?(\d{1,2})[.:h](\d{2})(?:[.:](\d{2}))?"
    r"(?:\s?([ap])\.?\s?m\.?)?\]?(?:\s?[-–:])?\s+(.*)$",
    re.IGNORECASE | re.DOTALL,
)
AUTHOR = re.compile(r"^([^:\n]{1,60}?):\s(.*)$", re.DOTALL)
ATTACHED = re.compile(r"^(?:<[^<>:]{1,30}:\s?([^<>]+\.\w{2,5})>|(\S.{0,150}?\.\w{2,5})\s\([^()]{3,40}\))\s*$")
ANGLE = re.compile(r"^<[^<>]{3,60}>$")  # « <Médias omis> », dans toutes les langues
FILES = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".csv"}
MAX_TEXT = 40 * 1024 * 1024
MAX_FILE = 50 * 1024 * 1024
MAX_ENTRIES = 20_000
MAX_TOTAL = 200 * 1024 * 1024  # fichiers échangés repris d'une même archive, tous ensemble
SECTION_CHARS = 1500  # une période réunit assez d'échanges pour former un passage


@dataclass
class Message:
    at: datetime
    author: str | None  # None : ligne de service (« Vous avez créé le groupe »)
    text: str


@dataclass
class Attachment:
    name: str
    data: bytes


@dataclass
class Chat:
    title: str
    markdown: str
    messages: int
    people: list[str]
    first: datetime
    last: datetime
    attachments: list[Attachment] = field(default_factory=list)
    left_out: int = 0  # photos, vidéos, messages vocaux et fichiers non repris


def _clean(line: str) -> str:
    return line.translate({ord(c): None for c in MARKS}).replace("\u202f", " ").replace("\u00a0", " ")


def _raw_lines(text: str) -> list[tuple[re.Match[str], list[str]]]:
    out: list[tuple[re.Match[str], list[str]]] = []
    for line in text.splitlines():
        line = _clean(line)
        m = LINE.match(line)
        if m:
            out.append((m, [m.group(8)]))
        elif out:
            out[-1][1].append(line)  # suite du message précédent
    return out


def looks_like_chat(text: str) -> bool:
    """Au moins trois messages, et des débuts de message sur une bonne part des premières lignes."""
    head = [x for x in text[:20_000].splitlines() if x.strip()][:60]
    hits = [m for m in (LINE.match(_clean(x)) for x in head) if m]
    authors = sum(bool(AUTHOR.match(m.group(8))) for m in hits)
    return len(hits) >= 3 and authors >= 2 and bool(LINE.match(_clean(head[0]))) and len(hits) / len(head) >= 0.25


def _day_first(parts: list[tuple[int, int, int]]) -> bool:
    if any(a > 12 for a, _, _ in parts):
        return True
    if any(b > 12 for _, b, _ in parts):
        return False
    # Ni l'un ni l'autre ne tranche : une discussion avance dans le temps ; l'ordre qui recule le moins gagne.
    back = [0, 0]
    for i, key in enumerate((lambda p: (p[2], p[1], p[0]), lambda p: (p[2], p[0], p[1]))):
        back[i] = sum(key(x) > key(y) for x, y in zip(parts, parts[1:], strict=False))
    return back[0] <= back[1]


def parse(text: str) -> list[Message]:
    raw = _raw_lines(text)
    dates = []
    for m, _ in raw:
        a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        dates.append((c, b, a) if a > 31 else (a, b, c))  # année d'abord → année à la fin, jour devant
    year_first = any(int(m.group(1)) > 31 for m, _ in raw)
    day_first = year_first or _day_first(dates)
    out = []
    for (m, lines), (a, b, year) in zip(raw, dates, strict=True):
        day, month = (a, b) if day_first else (b, a)
        hour = int(m.group(4))
        if m.group(7):
            hour = hour % 12 + (12 if m.group(7).lower() == "p" else 0)
        try:
            at = datetime(year + 2000 if year < 100 else year, month, day, hour, int(m.group(5)), int(m.group(6) or 0))
        except ValueError:
            continue
        body = "\n".join(lines).strip()
        author = AUTHOR.match(body)
        out.append(Message(at, author.group(1).strip(), author.group(2).strip()) if author else Message(at, None, body))
    return out


def _day(d: datetime) -> str:
    return f"{d.day}{'er' if d.day == 1 else ''} {MONTHS[d.month - 1]} {d.year}"


def _range(a: datetime, b: datetime) -> str:
    if a.date() == b.date():
        return _day(a)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}{'er' if a.day == 1 else ''} au {_day(b)}"
    return f"{_day(a).removesuffix(f' {a.year}') if a.year == b.year else _day(a)} au {_day(b)}"


def attached_name(text: str) -> str | None:
    m = ATTACHED.match(text.split("\n", 1)[0])
    return (m.group(1) or m.group(2)).strip() if m else None


def _line(m: Message) -> str:
    name = attached_name(m.text)
    if name:
        rest = m.text.split("\n", 1)[1] if "\n" in m.text else ""
        body = f"[fichier : {name}]" + (f"\n{rest}" if rest.strip() else "")
    elif ANGLE.match(m.text):
        body = "[photo, vidéo ou message vocal non exporté]"
    else:
        body = m.text
    body = re.sub(r"^#", r"\\#", re.sub(r"\n\s*\n+", "\n", body), flags=re.MULTILINE)
    return f"**{m.author}** ({m.at:%H:%M}) : {body}"


def render(title: str, messages: list[Message]) -> str:
    said = [m for m in messages if m.author]
    people = [p for p, _ in Counter(m.author for m in said).most_common()]
    out = [
        f"# {title}",
        f"{len(said)} messages, du {_day(messages[0].at)} au {_day(messages[-1].at)}. "
        f"Participants : {', '.join(people[:30])}{'…' if len(people) > 30 else ''}.",
    ]
    days: list[tuple[datetime, str]] = []
    for m in messages:
        if not m.author:
            continue
        if not days or days[-1][0].date() != m.at.date():
            days.append((m.at, f"{DAYS[m.at.weekday()].capitalize()} {_day(m.at)}"))
        days[-1] = (days[-1][0], days[-1][1] + "\n" + _line(m))
    group: list[tuple[datetime, str]] = []

    def flush() -> None:
        if group:
            out.append(f"## {_range(group[0][0], group[-1][0])}")
            out.extend(t for _, t in group)
            group.clear()

    for at, body in days:
        if group and (sum(len(t) for _, t in group) + len(body) > SECTION_CHARS or (at - group[0][0]).days > 31):
            flush()
        group.append((at, body))
    flush()
    return "\n\n".join(out) + "\n"


def _title(filename: str, messages: list[Message]) -> str:
    """Nom de la discussion : celui du fichier (« Discussion WhatsApp avec Marie.txt »), sinon les participants."""
    stem = _clean(PurePosixPath(filename.replace("\\", "/")).stem).strip()
    stem = re.sub(r"\s*\(\d+\)$", "", stem)
    m = re.search(r"whatsapp\s*(?:chat|discussion)?\s*(?:with|avec|con|mit|com|-|–)?\s+(.+)$", stem, re.IGNORECASE)
    name = m.group(1).strip(" -–") if m else ""
    if not name and stem.lower() not in ("_chat", "chat", ""):
        name = stem
    if not name:
        people = [p for p, _ in Counter(x.author for x in messages if x.author).most_common(3)]
        name = " et ".join(people) if len(people) < 3 else ", ".join(people) + "…"
    return f"WhatsApp — {name}"


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("cp1252", "replace")


def _build(filename: str, text: str) -> tuple[Chat, list[Message]] | None:
    if not looks_like_chat(text):
        return None
    messages = parse(text)
    if sum(bool(m.author) for m in messages) < 2:
        return None
    title = _title(filename, messages)
    people = [p for p, _ in Counter(m.author for m in messages if m.author).most_common()]
    chat = Chat(title, render(title, messages), sum(bool(m.author) for m in messages), people,
                messages[0].at, messages[-1].at)  # fmt: skip
    return chat, messages


def read_export(path: Path, filename: str, max_files: int = 100, max_file: int = MAX_FILE) -> Chat | None:
    """Export WhatsApp (texte ou ZIP) → discussion lisible ; ``None`` si ce n'en est pas un.
    Au plus ``max_files`` fichiers échangés sont repris, chacun de ``max_file`` octets au plus."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        if path.stat().st_size > MAX_TEXT:
            return None
        built = _build(filename, _decode(path.read_bytes()))
        return built[0] if built else None
    if suffix != ".zip" or not zipfile.is_zipfile(path):
        return None
    with zipfile.ZipFile(path) as z:
        entries = [i for i in z.infolist()[:MAX_ENTRIES] if not i.is_dir() and not i.flag_bits & 1]
        for info in entries:
            if not info.filename.lower().endswith(".txt") or info.file_size > MAX_TEXT:
                continue
            name = filename if PurePosixPath(info.filename).name.lower() == "_chat.txt" else info.filename
            try:
                built = _build(name, _decode(_read(z, info, MAX_TEXT)))
            except (ValueError, zipfile.BadZipFile, NotImplementedError):
                continue
            if built is None:
                continue
            chat, messages = built
            _attach(z, entries, info, chat, messages, max_files, max_file)
            return chat
    return None


def _read(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """Lecture bornée : la taille annoncée par une archive piégée n'est pas crue."""
    with z.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("fichier trop volumineux dans l'archive")
    return data


def _attach(z, entries, text_entry, chat: Chat, messages: list[Message], max_files: int, max_file: int) -> None:
    total = 0
    sent = {}
    for m in messages:
        name = attached_name(m.text) if m.author else None
        if name:
            sent.setdefault(unicodedata.normalize("NFC", name), m)
    for info in entries:
        base = unicodedata.normalize("NFC", PurePosixPath(info.filename.replace("\\", "/")).name)
        if info is text_entry:
            continue
        ext = PurePosixPath(base).suffix.lower()
        full = len(chat.attachments) >= max_files or total + info.file_size > MAX_TOTAL
        if ext not in FILES or full or not 0 < info.file_size <= max_file:
            chat.left_out += 1
            continue
        # « 00000042-Devis.pdf » (iPhone) : le numéro d'ordre n'apprend rien.
        stem = re.sub(r"^\d{8}-", "", PurePosixPath(base).stem).strip() or "fichier"
        m = sent.get(base)
        origin = f" — {m.author}, {_day(m.at)}" if m else f" — {chat.title}"
        try:
            data = _read(z, info, max_file)
        except (ValueError, zipfile.BadZipFile, NotImplementedError):
            chat.left_out += 1  # abîmé, ou plus gros qu'annoncé
            continue
        total += len(data)
        chat.attachments.append(Attachment(f"{stem[:70]}{origin[:45]}{ext}", data))


__all__ = ["Attachment", "Chat", "Message", "looks_like_chat", "parse", "read_export", "render"]
