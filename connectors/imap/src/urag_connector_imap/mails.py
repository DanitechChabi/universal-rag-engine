# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Ce que toutes les boîtes mail ont en commun, quel que soit le protocole (ADR-0092, ADR-0096).

Une conversation est un document, une pièce jointe aussi ; les envois en nombre sans pièce jointe sont écartés.
IMAP, Outlook et Gmail ne diffèrent que par la façon de demander les messages : ce qu'une personne retrouve,
et la façon dont c'est écrit, est identique.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from urag_connectors_base import (
    AccessEntry,
    BaseConnector,
    DocumentAccess,
    DocumentRef,
    ExternalPrincipalRef,
    PrincipalInfo,
    PrincipalSnapshot,
    SourceDocument,
    UnsupportedError,
)

from .protocol import Part, without_quote

MAX_THREAD = 150  # messages lus dans une conversation (les plus récents)
MAX_ATTACHMENT = 25 * 1024 * 1024
MIN_IMAGE = 40_000  # en dessous : logo, pictogramme de signature
KEPT = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".txt",
    ".csv",
    ".rtf",
    ".odt",
    ".ods",
    ".odp",
    ".md",
}
IMAGES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip
ADDRESS = re.compile(r"^[^@\s\"<>]{1,64}@[^@\s\"<>]{1,253}$")
MSGID = re.compile(r"<([^<>\s]{1,400})>")
REPLY = re.compile(r"^\s*(?:(?:re|ref|rép|fwd?|tr|aw|wg)\s*(?:\[\d+\])?\s*:\s*)+", re.IGNORECASE)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def date_label(d: datetime) -> str:
    return f"{d.day}{'er' if d.day == 1 else ''} {MONTHS[d.month - 1]} {d.year}"


def clean_filename(value: str) -> str:
    value = unicodedata.normalize("NFC", value).replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f\x7f:*?"<>|]', "", value)).strip(" .")


@dataclass
class Mail:
    key: str  # Message-ID, ou empreinte des en-têtes s'il manque
    subject: str
    sender: tuple[str, str]  # nom, adresse
    recipients: list[tuple[str, str]]
    date: datetime
    parents: list[str]
    bulk: bool = False
    files: list[Part] = field(default_factory=list)
    place: tuple[str, int, int] = ("", 0, 0)  # IMAP : dossier, UIDVALIDITY, UID
    id: str = ""  # Outlook, Gmail : identifiant du message
    attached: bool = False  # a des pièces jointes, pas encore détaillées


@dataclass
class Thread:
    id: str
    mails: list[Mail]


class MailConnector(BaseConnector):
    """Réglages, conversations, mise en page et droits communs à toutes les boîtes."""

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.address = str(config.get("address") or "").strip().lower()
        if not ADDRESS.match(self.address):
            raise UnsupportedError("adresse électronique invalide")
        self.mode = str(config.get("mode") or "shared")
        if self.mode not in ("shared", "personal"):
            raise UnsupportedError("mode inconnu (shared ou personal)")
        self.own = {self.address}  # adresses de la personne : ses messages à elle
        self.days = max(1, min(int(config.get("days") or 365), 3650))
        self.max_messages = max(1, min(int(config.get("max_messages") or 10_000), 50_000))
        self.attachments = bool(config.get("attachments", True))
        self.newsletters = bool(config.get("newsletters", False))

    # ------------------------------------------------------------------ conversations

    @staticmethod
    def _keep(p: Part) -> bool:
        if not p.filename or p.size > MAX_ATTACHMENT * 4 // 3:
            return False
        ext = Path(clean_filename(p.filename)).suffix.lower()
        if ext in KEPT:
            return True
        # Image : gardée si c'est une vraie pièce jointe, pas le logo d'une signature.
        return ext in IMAGES and p.size >= MIN_IMAGE and not (p.disposition == "inline" and p.content_id)

    @staticmethod
    def _threads(mails: dict[str, Mail]) -> list[Thread]:
        root: dict[str, str] = {}

        def find(k: str) -> str:
            while root.setdefault(k, k) != k:
                root[k] = root[root[k]]
                k = root[k]
            return k

        for mail in mails.values():
            for parent in mail.parents:
                a, b = find(mail.key), find(parent)
                if a != b:
                    root[a] = b
        groups: dict[str, list[Mail]] = {}
        for mail in mails.values():
            groups.setdefault(find(mail.key), []).append(mail)
        threads = []
        for group in groups.values():
            group.sort(key=lambda m: (m.date, m.place[2]))
            # Identifiant stable : le premier message cité par la conversation, même s'il n'est plus dans la
            # période lue ; le document garde donc son identité quand l'échange vieillit.
            first = next((m.parents[0] for m in group if m.parents), None) or group[0].key
            threads.append(Thread(digest(first)[:32], group))
        threads.sort(key=lambda t: t.mails[-1].date, reverse=True)
        return threads

    def _mine(self, mail: Mail) -> bool:
        return mail.sender[1] in self.own

    def _is_noise(self, thread: Thread) -> bool:
        return all(m.bulk and not m.files and not m.attached for m in thread.mails) and not any(
            self._mine(m) for m in thread.mails
        )

    def _title(self, thread: Thread) -> str:
        subject = next((REPLY.sub("", m.subject).strip() for m in thread.mails if m.subject), "")
        return subject or f"Message de {self._name(thread.mails[0])}"

    def _name(self, mail: Mail) -> str:
        if self._mine(mail):
            return "Vous" if self.mode == "personal" else self.address
        return mail.sender[0] or mail.sender[1] or "Expéditeur inconnu"

    def _conversation(self, thread: Thread, version: str, location: str, meta: dict[str, Any]) -> SourceDocument:
        title, last = self._title(thread), thread.mails[-1]
        return SourceDocument(
            ref=DocumentRef(f"c:{thread.id}", version),
            title=title,
            filename=f"{clean_filename(title)[:120] or 'conversation'}.md",
            extension="md",
            mime_type="text/markdown",
            created_at=thread.mails[0].date,
            modified_at=last.date,
            author=thread.mails[0].sender[0] or thread.mails[0].sender[1] or None,
            doc_class="Courriel",
            location=location,
            source_metadata={
                "correspondants": sorted({m.sender[1] for m in thread.mails if m.sender[1]})[:20],
                **meta,
            },
        )

    def _attachment(self, thread: Thread, mail: Mail, part: Part, name: str, ref: DocumentRef) -> SourceDocument:
        title = self._title(thread)
        return SourceDocument(
            ref=ref,
            title=f"{Path(name).stem} — de {self._name(mail)}, {date_label(mail.date)}",
            filename=name,
            extension=Path(name).suffix.lower().lstrip("."),
            mime_type=mimetypes.guess_type(name)[0],
            size_bytes=part.size * 3 // 4 if part.encoding == "base64" else part.size,
            created_at=mail.date,
            modified_at=mail.date,
            author=mail.sender[0] or mail.sender[1] or None,
            doc_class="Pièce jointe",
            location=f"Courriels › {title}",
            source_metadata={"courriel": title, "expediteur": mail.sender[1]},
        )

    @staticmethod
    def _files(thread: Thread) -> list[tuple[Mail, Part, str]]:
        """Pièces jointes d'une conversation ; le même fichier renvoyé dans une réponse ne compte qu'une fois."""
        seen: set[tuple[str, int]] = set()
        found = []
        for mail in thread.mails:
            for part in mail.files:
                name = clean_filename(part.filename or "") or "piece-jointe"
                if (name, part.size) not in seen:
                    seen.add((name, part.size))
                    found.append((mail, part, name))
        return found

    def _render(self, mails: list[Mail], text_of: Callable[[Mail], str]) -> str:
        """Document d'une conversation : qui a écrit en dernier, puis chaque message, du plus ancien au plus récent."""
        thread = Thread("", mails)
        present = {m.key for m in mails}
        out = [f"# {self._title(thread)}"]
        last = mails[-1]
        when = date_label(last.date)
        if self._mine(last):
            out.append(f"Dernier message : envoyé par {self._name(last)} le {when}.")
        elif not last.bulk:
            who = "vous n'avez pas encore répondu" if self.mode == "personal" else "pas encore de réponse"
            out.append(f"Dernier message : reçu de {self._name(last)} le {when} ; {who}.")
        for mail in mails:
            text = text_of(mail)
            if any(p in present for p in mail.parents):
                text = without_quote(text)
            to = ", ".join(n or a for n, a in mail.recipients[:6])
            out.append(f"## {self._name(mail)}, le {date_label(mail.date)} à {mail.date:%H:%M}")
            if to:
                out.append(f"À : {to}")
            # Un message ne doit pas créer de titres dans le document.
            out.append(re.sub(r"^#", r"\\#", text, flags=re.MULTILINE) or "(message sans texte)")
            names = [clean_filename(p.filename or "") for p in mail.files]
            if names:
                out.append("Pièces jointes : " + ", ".join(names))
        return "\n\n".join(out) + "\n"

    # ------------------------------------------------------------------ droits

    def _account(self) -> ExternalPrincipalRef:
        return ExternalPrincipalRef("user", self.address)

    def list_principals(self) -> PrincipalSnapshot:
        if self.mode != "personal":
            return PrincipalSnapshot()
        me = self._account()
        return PrincipalSnapshot((me,), (), {me: PrincipalInfo(self.address, self.address, self.address)})

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self.mode == "personal":
            entry, raw = AccessEntry(self._account()), {"compte": self.address}
        else:
            entry, raw = AccessEntry("space"), {"regle": "boîte partagée : membres de l'espace"}
        return [DocumentAccess(r, (entry,), True, None, raw) for r in refs]


def is_bulk(headers: dict[str, str]) -> bool:
    """Envoi en nombre : lettre d'information, publicité, liste (en-têtes en minuscules)."""
    return bool(headers.get("list-unsubscribe") or headers.get("list-id")) or (
        headers.get("precedence", "").lower() in ("bulk", "list", "junk")
    )


def aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        d = aware(parsedate_to_datetime(value))
    except (TypeError, ValueError):
        return None
    # Date d'en-tête farfelue (horloge fausse) : celle du serveur est préférée.
    return d if datetime(1990, 1, 1, tzinfo=UTC) < d < datetime.now(UTC) + timedelta(days=2) else None
