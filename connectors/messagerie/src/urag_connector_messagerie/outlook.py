# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Outlook : boîte professionnelle Microsoft 365 ou boîte personnelle Outlook.com, par Microsoft Graph.

Points d'accès (documentation Microsoft Graph v1.0) : ``/me/messages``, ``/me/messages/{id}/attachments``,
``/me/messages/{id}/attachments/{id}/$value``, ``/me/mailFolders/{nom connu}``. Les identifiants demandés sont
« immuables » (``IdType="ImmutableId"``) : ranger un message dans un dossier ne le fait pas relire.
"""

from __future__ import annotations

import contextlib
import mimetypes
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

from urag_connector_imap.mails import IMAGES, KEPT, Mail, Thread, clean_filename, digest, is_bulk
from urag_connector_imap.protocol import Part, tidy
from urag_connectors_base import (
    AuthenticationError,
    ConnectorError,
    DocumentRef,
    FetchedFile,
    NotFoundError,
    SourceDocument,
    TransientError,
)

from .commun import OnlineMailConnector

GRAPH = "https://graph.microsoft.com/v1.0"
FIELDS = (
    "id,conversationId,internetMessageId,subject,from,toRecipients,ccRecipients,receivedDateTime,isDraft,"
    "hasAttachments,parentFolderId"
)
SKIP_FOLDERS = ("junkemail", "deleteditems", "drafts", "outbox")
PAGE = 100
MAX_READ = 60  # messages relus dans une conversation (les plus récents)
DETAILS_PER_PASS = 400  # demandes de pièces jointes par passage : très en dessous de la limite de Microsoft
FILE = "#microsoft.graph.fileAttachment"


def _person(value: Any) -> tuple[str, str]:
    address = (value or {}).get("emailAddress") or {}
    return str(address.get("name") or "").strip(), str(address.get("address") or "").strip().lower()


def _date(value: Any) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.fromtimestamp(0, UTC)


class OutlookConnector(OnlineMailConnector):
    kind: ClassVar[str] = "outlook"
    service: ClassVar[str] = "Outlook"
    origin: ClassVar[str] = "https://graph.microsoft.com"

    def _headers(self) -> dict[str, str]:
        return {"Prefer": 'IdType="ImmutableId"'}

    def _probe(self) -> None:
        self._get(f"{GRAPH}/me/messages", {"$select": "id", "$top": 1})

    # ------------------------------------------------------------------ liste

    def _skipped(self) -> set[str]:
        """Indésirables, éléments supprimés, brouillons, boîte d'envoi : jamais lus."""
        found = set()
        for name in SKIP_FOLDERS:
            with contextlib.suppress(NotFoundError):
                found.add(str(self._get(f"{GRAPH}/me/mailFolders/{name}", {"$select": "id"}).get("id")))
        return found

    def _pages(self) -> Iterator[dict[str, Any]]:
        since = (datetime.now(UTC) - timedelta(days=self.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        params = {
            "$select": f"{FIELDS},internetMessageHeaders",
            "$filter": f"receivedDateTime ge {since}",
            "$orderby": "receivedDateTime desc",
            "$top": PAGE,
        }
        try:
            page = self._get(f"{GRAPH}/me/messages", params)
        except (AuthenticationError, TransientError):
            raise
        except ConnectorError:
            # En-têtes refusés dans une liste : lue sans eux, les lettres d'information sont alors gardées.
            page = self._get(f"{GRAPH}/me/messages", {**params, "$select": FIELDS})
        while True:
            yield page
            following = page.get("@odata.nextLink")
            if not following:
                return
            page = self._get(str(following))

    @staticmethod
    def _mail(m: dict[str, Any]) -> Mail:
        headers = {
            str(h.get("name", "")).lower(): str(h.get("value", "")) for h in m.get("internetMessageHeaders") or []
        }
        return Mail(
            key=str(m.get("internetMessageId") or m["id"]).strip("<>"),
            subject=str(m.get("subject") or "").strip(),
            sender=_person(m.get("from")),
            recipients=[
                p for p in map(_person, [*(m.get("toRecipients") or []), *(m.get("ccRecipients") or [])]) if p[1]
            ],
            date=_date(m.get("receivedDateTime")),
            parents=[],
            bulk=is_bulk(headers),
            id=str(m["id"]),
            attached=bool(m.get("hasAttachments")),
        )

    def _list_threads(self) -> list[Thread]:
        skipped = self._skipped()
        groups: dict[str, dict[str, Mail]] = {}
        count = 0
        for page in self._pages():
            for m in page.get("value") or []:
                if m.get("isDraft") or m.get("parentFolderId") in skipped or count >= self.max_messages:
                    continue
                count += 1
                mail = self._mail(m)
                groups.setdefault(str(m.get("conversationId") or m["id"]), {}).setdefault(mail.key, mail)
            if count >= self.max_messages:
                break
        threads = [
            Thread(digest(key)[:32], sorted(mails.values(), key=lambda x: (x.date, x.id)))
            for key, mails in groups.items()
        ]
        threads.sort(key=lambda t: t.mails[-1].date, reverse=True)
        return [t for t in threads if self.newsletters or not self._is_noise(t)]

    def _attached(self, message_id: str) -> list[Part]:
        url: str | None = f"{GRAPH}/me/messages/{message_id}/attachments"
        params: dict[str, str] | None = {"$select": "id,name,contentType,size,isInline"}
        found = []
        while url:
            page = self._get(url, params)
            for a in page.get("value") or []:
                if a.get("@odata.type", FILE) != FILE:
                    continue  # lien vers un fichier en ligne, message joint : non téléchargeables tels quels
                inline = bool(a.get("isInline"))
                part = Part(
                    number=str(a["id"]), type=str(a.get("contentType") or ""), encoding="",
                    size=int(a.get("size") or 0), charset=None, filename=str(a.get("name") or ""),
                    disposition="inline" if inline else "attachment",
                    content_id="cid" if inline else None,
                )  # fmt: skip
                if self._keep(part):
                    found.append(part)
            url, params = page.get("@odata.nextLink"), None
        return found

    def list_documents(self) -> Iterator[SourceDocument]:
        files, budget = self._index_known(), DETAILS_PER_PASS
        self.remaining = 0
        for thread in self._list_threads():
            keys = "\n".join(m.key for m in thread.mails)
            version = "\n".join([digest(keys)[:16], *(m.id for m in thread.mails[-MAX_READ:])])
            old = self.known.get(f"c:{thread.id}")
            if old is not None and old.version == version and self._healthy(thread.id, files):
                yield from self._unchanged(thread.id, files)
                continue
            detailed = [m for m in thread.mails if m.attached] if self.attachments else []
            if detailed and budget <= 0:
                self.remaining += 1
                yield from self._unchanged(thread.id, files)
                continue
            for mail in detailed:
                budget -= 1
                with contextlib.suppress(NotFoundError):  # message supprimé entre-temps
                    mail.files = self._attached(mail.id)
            yield self._conversation(thread, version, "Courriels", {})
            for mail, part, name in self._files(thread):
                ref = DocumentRef(f"p:{thread.id}:{digest(part.number)[:32]}", f"{part.size}\n{mail.id}\n{part.number}")
                yield self._attachment(thread, mail, part, name, ref)

    # ------------------------------------------------------------------ contenu

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        version = ref.version
        if version is None:  # appel sans version : la liste la redonne
            version = next((d.ref.version for d in self.list_documents() if d.ref.external_id == ref.external_id), None)
        lines = (version or "").split("\n")
        if ref.external_id.startswith("p:") and len(lines) == 3:
            return self._fetch_file(lines[1], lines[2], dest_dir)
        texts: dict[str, str] = {}
        mails = []
        for message_id in lines[1:]:
            try:
                m = self._get(
                    f"{GRAPH}/me/messages/{message_id}",
                    {"$select": f"{FIELDS},uniqueBody"},
                    # Partie propre au message, en texte : la conversation recopiée dessous n'y est pas.
                    {"Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'},
                )
            except NotFoundError:
                continue
            mail = self._mail(m)
            if mail.attached:
                mail.files = self._attached(mail.id)
            texts[mail.id] = tidy(str((m.get("uniqueBody") or {}).get("content") or ""))
            mails.append(mail)
        if not mails:
            raise NotFoundError(ref.external_id)
        mails.sort(key=lambda x: (x.date, x.id))
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "conversation.md"
        dest.write_text(self._render(mails, lambda x: texts[x.id]), encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def _fetch_file(self, message_id: str, attachment_id: str, dest_dir: Path) -> FetchedFile:
        url = f"{GRAPH}/me/messages/{message_id}/attachments/{attachment_id}"
        about = self._get(url, {"$select": "id,name,size"})
        r = self._send(f"{url}/$value", headers={"Accept": "*/*"})
        if r.status_code != 200:
            self._fail(r)
        ext = Path(clean_filename(str(about.get("name") or ""))).suffix.lower()
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"piece{ext if ext in KEPT | IMAGES else '.bin'}"
        size = self._save(r.content, dest)
        return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], size)
