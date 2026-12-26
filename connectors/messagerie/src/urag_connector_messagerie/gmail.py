# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Gmail, par l'API Gmail v1 et l'autorisation de lecture seule ``gmail.readonly``.

Points d'accès (documentation Google) : ``users.threads.list`` et ``get``, ``users.messages.get``,
``users.messages.attachments.get``, ``users.getProfile``. Google compte des « unités » par personne et par
minute (6 000) : la liste en coûte 10 pour 500 conversations, le détail d'une seule 40 ou 120. D'où le budget de
chaque passage, et le carnet des lettres d'information écartées, qui ne sont examinées qu'une fois.
"""

from __future__ import annotations

import base64
import binascii
import mimetypes
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from email.utils import getaddresses
from pathlib import Path
from typing import Any, ClassVar

import httpx
from urag_connector_imap.mails import IMAGES, KEPT, MSGID, Mail, Thread, clean_filename, digest, is_bulk
from urag_connector_imap.protocol import Part, decode_words, html_text, tidy
from urag_connectors_base import DocumentRef, FetchedFile, NotFoundError, SourceDocument

from .commun import OnlineMailConnector

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
HEADERS = (
    "Message-ID", "In-Reply-To", "References", "Subject", "From", "To", "Cc", "List-Unsubscribe", "List-Id",
    "Precedence",
)  # fmt: skip
SKIP_LABELS = {"DRAFT", "SPAM", "TRASH"}
UNITS_PER_PASS = 5_000  # sous la limite par minute : les documents trouvés se lisent ensuite, sans se gêner
COST = {"metadata": 40, "full": 120}


def _bytes(data: Any) -> bytes:
    text = str(data or "")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return b""


def _headers_of(part: dict[str, Any]) -> dict[str, str]:
    found: dict[str, str] = {}
    for h in part.get("headers") or []:
        found.setdefault(str(h.get("name", "")).lower(), str(h.get("value", "")))
    return found


def _walk(part: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield part
    for child in part.get("parts") or []:
        yield from _walk(child)


def _part(p: dict[str, Any]) -> Part:
    headers = _headers_of(p)
    inline = headers.get("content-disposition", "").strip().lower().startswith("inline")
    return Part(
        number=str(p.get("partId") or ""), type=str(p.get("mimeType") or ""), encoding="",
        size=int((p.get("body") or {}).get("size") or 0), charset=None,
        filename=decode_words(str(p.get("filename") or "")),
        disposition="inline" if inline else "attachment", content_id=headers.get("content-id"),
    )  # fmt: skip


class GmailConnector(OnlineMailConnector):
    kind: ClassVar[str] = "gmail"
    service: ClassVar[str] = "Gmail"
    origin: ClassVar[str] = "https://gmail.googleapis.com"

    def _busy(self, r: httpx.Response) -> bool:
        # Google répond 403 (et non 429) quand la personne dépasse sa limite par minute.
        return r.status_code == 429 or (r.status_code == 403 and "rate" in r.text.lower() and "limit" in r.text.lower())

    def _probe(self) -> None:
        self._get(f"{GMAIL}/profile")

    # ------------------------------------------------------------------ liste

    def _ids(self, extra: str = "") -> dict[str, str]:
        """Conversations de la période → marque de leur dernier changement, les plus récentes d'abord."""
        since = int((datetime.now(UTC) - timedelta(days=self.days)).timestamp())
        params = {"q": f"after:{since}{extra}", "maxResults": 500}
        found: dict[str, str] = {}
        while len(found) < self.max_messages:
            page = self._get(f"{GMAIL}/threads", params)
            for t in page.get("threads") or []:
                found[str(t["id"])] = str(t.get("historyId") or "")
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]
        return found

    def _thread(self, thread_id: str, form: str) -> tuple[Thread, dict[str, dict[str, Any]]]:
        params: list[tuple[str, str]] = [("format", form)]
        if form == "metadata":
            params += [("metadataHeaders", h) for h in HEADERS]
        raw = self._get(f"{GMAIL}/threads/{thread_id}", params)
        mails, payloads = [], {}
        for m in raw.get("messages") or []:
            if SKIP_LABELS & set(m.get("labelIds") or []):
                continue
            payload = m.get("payload") or {}
            headers = _headers_of(payload)
            people = [(decode_words(n), a.lower()) for n, a in getaddresses([headers.get("from", "")]) if a]
            own = MSGID.findall(headers.get("message-id", ""))
            mail = Mail(
                key=own[0] if own else str(m["id"]),
                subject=decode_words(headers.get("subject", "")),
                sender=people[0] if people else ("", ""),
                recipients=[
                    (decode_words(n), a.lower())
                    for n, a in getaddresses([headers.get("to", ""), headers.get("cc", "")])
                    if a
                ],
                date=datetime.fromtimestamp(int(m.get("internalDate") or 0) / 1000, UTC),
                parents=MSGID.findall(headers.get("references", "")) + MSGID.findall(headers.get("in-reply-to", "")),
                bulk=is_bulk(headers),
                id=str(m["id"]),
            )
            if form == "full" and self.attachments:
                mail.files = [p for p in map(_part, _walk(payload)) if self._keep(p)]
            mails.append(mail)
            payloads[mail.id] = payload
        mails.sort(key=lambda x: (x.date, x.id))
        return Thread(thread_id, mails), payloads

    def list_documents(self) -> Iterator[SourceDocument]:
        current = self._ids()
        with_files = set(self._ids(" has:attachment")) if self.attachments else set()
        files, units = self._index_known(), UNITS_PER_PASS
        noise = {k: v for k, v in (self.memory.get("ecartes") or {}).items() if k in current}
        self.memory = {"ecartes": noise}
        self.remaining = 0
        for thread_id, mark in current.items():
            old = self.known.get(f"c:{thread_id}")
            same = old is not None and old.source_metadata.get("marque") == mark
            if same and self._healthy(thread_id, files):
                yield from self._unchanged(thread_id, files)
                continue
            if noise.get(thread_id) == mark and not self.newsletters:
                continue
            form = "full" if thread_id in with_files else "metadata"
            if units < COST[form]:
                self.remaining += 1
                yield from self._unchanged(thread_id, files)
                continue
            units -= COST[form]
            try:
                thread, _ = self._thread(thread_id, form)
            except NotFoundError:
                continue  # supprimée entre-temps
            if not thread.mails:
                noise[thread_id] = mark  # brouillon seul
                continue
            if not self.newsletters and self._is_noise(thread):
                noise[thread_id] = mark
                continue
            noise.pop(thread_id, None)
            version = digest("\n".join(m.key for m in thread.mails))[:16]
            yield self._conversation(thread, version, "Courriels", {"marque": mark})
            for mail, part, name in self._files(thread):
                ref = DocumentRef(f"p:{thread_id}:{mail.id}:{part.number}", str(part.size))
                yield self._attachment(thread, mail, part, name, ref)

    # ------------------------------------------------------------------ contenu

    def _data(self, message_id: str, body: dict[str, Any]) -> bytes:
        if body.get("data"):
            return _bytes(body["data"])
        if body.get("attachmentId"):
            return _bytes(self._get(f"{GMAIL}/messages/{message_id}/attachments/{body['attachmentId']}").get("data"))
        return b""

    def _text_part(self, message_id: str, part: dict[str, Any]) -> str:
        raw = self._data(message_id, part.get("body") or {})
        found = re.search(r'charset="?([\w.:-]+)', _headers_of(part).get("content-type", ""), re.IGNORECASE)
        for charset in ("utf-8", found.group(1) if found else "", "cp1252"):
            try:
                return raw.decode(charset) if charset else raw.decode("ascii")
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", "replace")

    def _body(self, message_id: str, part: dict[str, Any]) -> str:
        """Texte d'un message : la version simple si elle dit quelque chose, sinon la version mise en forme."""
        kind, children = str(part.get("mimeType") or ""), part.get("parts") or []
        if part.get("filename"):
            return ""
        if kind == "text/plain":
            return tidy(self._text_part(message_id, part))
        if kind == "text/html":
            return html_text(self._text_part(message_id, part))
        texts = [self._body(message_id, c) for c in children]
        if kind == "multipart/alternative":
            plain = texts[0] if texts else ""
            return plain if len(plain) >= 200 else max(texts, key=len, default="")
        return "\n\n".join(t for t in texts if t)

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        kind, _, rest = ref.external_id.partition(":")
        dest_dir.mkdir(parents=True, exist_ok=True)
        if kind == "p":
            return self._fetch_file(rest, dest_dir)
        thread, payloads = self._thread(rest, "full")
        if not thread.mails:
            raise NotFoundError(ref.external_id)
        dest = dest_dir / "conversation.md"
        dest.write_text(self._render(thread.mails, lambda m: self._body(m.id, payloads[m.id])), encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def _fetch_file(self, rest: str, dest_dir: Path) -> FetchedFile:
        _, message_id, number = (rest.split(":", 2) + ["", ""])[:3]
        # L'identifiant de pièce jointe de Google change d'une demande à l'autre : le numéro de partie, non.
        message = self._get(f"{GMAIL}/messages/{message_id}", {"format": "full"})
        part = next((p for p in _walk(message.get("payload") or {}) if str(p.get("partId") or "") == number), None)
        if part is None or not part.get("filename"):
            raise NotFoundError(rest)
        ext = Path(clean_filename(decode_words(str(part["filename"])))).suffix.lower()
        dest = dest_dir / f"piece{ext if ext in KEPT | IMAGES else '.bin'}"
        size = self._save(self._data(message_id, part.get("body") or {}), dest)
        return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], size)
