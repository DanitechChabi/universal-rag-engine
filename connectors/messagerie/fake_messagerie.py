# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Microsoft Graph (courriels) et faux Gmail pour les tests, d'après leurs documentations officielles.

Seules les demandes de lecture prévues sont acceptées ; toute autre adresse ou méthode fait échouer le test. Le
jeton doit être celui que le faux relais vient de donner.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx

NOW = datetime.now(UTC).replace(microsecond=0)


@dataclass
class Msg:
    id: str
    thread: str
    subject: str
    sender: tuple[str, str]
    to: list[tuple[str, str]]
    text: str
    days_ago: float = 1
    files: list[tuple[str, bytes, bool]] = field(default_factory=list)  # nom, contenu, dans le texte
    bulk: bool = False
    folder: str = "inbox"  # inbox, sent, junkemail, deleteditems, drafts
    reply_to: str | None = None
    html: str | None = None

    @property
    def date(self) -> datetime:
        return NOW - timedelta(days=self.days_ago)


@dataclass
class FakeRelay:
    """Relais de connexion : donne des jetons ``acces-1``, ``acces-2``… et en vérifie l'usage."""

    count: int = 0
    refused: bool = False
    down: bool = False
    exchanged: list[dict] = field(default_factory=list)
    refreshed: list[dict] = field(default_factory=list)
    offered: list[str] = field(default_factory=lambda: ["outlook", "gmail", "onedrive", "sharepoint", "google_drive",
                                                        "dropbox", "notion", "slack", "google_workspace"])  # fmt: skip
    extra: dict = field(default_factory=dict)

    @property
    def current(self) -> str:
        return f"acces-{self.count}"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("relais éteint")
        if request.method == "GET" and request.url.path == "/api/connexion":
            return httpx.Response(200, json={"version": 1, "services": [{"id": s, "nom": s} for s in self.offered]})
        assert request.method == "POST" and request.url.path == "/api/connexion/jeton", request.url
        body = json.loads(request.content)
        if self.refused:
            return httpx.Response(400, json={"erreur": "refuse"})
        self.count += 1
        tokens = {"access_token": self.current, "refresh_token": f"renouvellement-{self.count}", "expires_in": 3600}
        if "billet" in body:
            self.exchanged.append(body)
            service = str(body["billet"]).partition("|")[0]
            return httpx.Response(200, json={"service": service, **tokens, **self.extra.get(service, {})})
        self.refreshed.append(body)
        return httpx.Response(200, json=tokens)


def _authorized(request: httpx.Request, relay: FakeRelay | None) -> httpx.Response | None:
    if relay is not None and request.headers.get("Authorization") != f"Bearer {relay.current}":
        return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
    return None


# ------------------------------------------------------------------ Outlook


@dataclass
class FakeOutlook:
    messages: list[Msg]
    relay: FakeRelay | None = None
    account: dict = field(
        default_factory=lambda: {"mail": "claire@cabinet.fr", "userPrincipalName": "claire@cabinet.fr"}
    )
    calls: list[str] = field(default_factory=list)
    headers_in_list: bool = True
    busy: int = 0  # prochaines demandes refusées (429)

    def paths(self, pattern: str) -> int:
        return sum(1 for c in self.calls if re.search(pattern, c))

    def _json(self, m: Msg, select: str) -> dict:
        def person(p):
            return {"emailAddress": {"name": p[0], "address": p[1]}}

        everything = {
            "id": m.id,
            "conversationId": f"conv/{m.thread}==",
            "internetMessageId": f"<{m.id}@exemple.fr>",
            "subject": m.subject,
            "from": person(m.sender),
            "toRecipients": [person(p) for p in m.to],
            "ccRecipients": [],
            "receivedDateTime": m.date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "isDraft": m.folder == "drafts",
            "hasAttachments": any(not inline for _, _, inline in m.files),
            "parentFolderId": f"dossier-{m.folder}",
            "internetMessageHeaders": [{"name": "List-Unsubscribe", "value": "<mailto:x>"}] if m.bulk else [],
            "uniqueBody": {"contentType": "text", "content": m.text},
        }
        return {k: v for k, v in everything.items() if k in select.split(",")}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        assert request.method == "GET" and url.netloc == "graph.microsoft.com", request.url
        self.calls.append(url.path)
        if (refused := _authorized(request, self.relay)) is not None:
            return refused
        if self.busy:
            self.busy -= 1
            return httpx.Response(429, headers={"Retry-After": "3"}, json={"error": {"code": "TooManyRequests"}})
        path = url.path.removeprefix("/v1.0")
        if path == "/me":
            return httpx.Response(200, json=self.account)
        prefer = request.headers.get("Prefer", "")
        assert 'IdType="ImmutableId"' in prefer
        if m := re.fullmatch(r"/me/mailFolders/(\w+)", path):
            return httpx.Response(200, json={"id": f"dossier-{m[1]}"})
        if path == "/me/messages":
            select = q["$select"]
            if "internetMessageHeaders" in select and not self.headers_in_list:
                return httpx.Response(400, json={"error": {"code": "ErrorInvalidProperty"}})
            if "$filter" in q:
                since = datetime.fromisoformat(q["$filter"].removeprefix("receivedDateTime ge ").replace("Z", "+00:00"))
                assert q["$orderby"] == "receivedDateTime desc"
            else:
                since = datetime(1990, 1, 1, tzinfo=UTC)
            found = sorted((x for x in self.messages if x.date >= since), key=lambda x: x.date, reverse=True)
            start, size = int(q.get("$skip", 0)), min(int(q["$top"]), 3)  # petites pages : la suite est toujours suivie
            body = {"value": [self._json(x, select) for x in found[start : start + size]]}
            if start + size < len(found):
                rest = httpx.QueryParams({**q, "$skip": start + size})
                body["@odata.nextLink"] = f"https://graph.microsoft.com/v1.0/me/messages?{rest}"
            return httpx.Response(200, json=body)
        if m := re.fullmatch(r"/me/messages/([^/]+)(/attachments)?(?:/([^/]+))?(/\$value)?", path):
            message = next((x for x in self.messages if x.id == m[1]), None)
            if message is None:
                return httpx.Response(404, json={"error": {"code": "ErrorItemNotFound"}})
            if not m[2]:
                assert 'outlook.body-content-type="text"' in prefer
                return httpx.Response(200, json=self._json(message, q["$select"]))
            files = [
                {"@odata.type": "#microsoft.graph.fileAttachment", "id": f"{message.id}-piece-{i}", "name": n,
                 "contentType": "application/octet-stream", "size": len(c), "isInline": inline}
                for i, (n, c, inline) in enumerate(message.files)
            ]  # fmt: skip
            if not m[3]:
                return httpx.Response(200, json={"value": files})
            i = next((i for i, f in enumerate(files) if f["id"] == m[3]), None)
            if i is None:
                return httpx.Response(404, json={"error": {"code": "ErrorItemNotFound"}})
            return httpx.Response(200, content=message.files[i][1]) if m[4] else httpx.Response(200, json=files[i])
        raise AssertionError(f"demande imprévue : {request.url}")


# ------------------------------------------------------------------ Gmail


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@dataclass
class FakeGmail:
    messages: list[Msg]
    relay: FakeRelay | None = None
    address: str = "claire@cabinet.fr"
    calls: list[str] = field(default_factory=list)
    marks: dict[str, int] = field(default_factory=dict)  # dernier changement de chaque conversation
    units: int = 0
    busy: int = 0

    def paths(self, pattern: str) -> int:
        return sum(1 for c in self.calls if re.search(pattern, c))

    def _message(self, m: Msg, form: str, wanted: set[str]) -> dict:
        def people(ps):
            return ", ".join(f'"{n}" <{a}>' for n, a in ps)

        headers = {
            "Message-ID": f"<{m.id}@exemple.fr>",
            "Subject": m.subject,
            "From": people([m.sender]),
            "To": people(m.to),
        }
        if m.bulk:
            headers["List-Unsubscribe"] = "<mailto:x>"
        if m.reply_to:
            headers["In-Reply-To"] = f"<{m.reply_to}@exemple.fr>"
        if form == "metadata":
            headers = {k: v for k, v in headers.items() if k.lower() in wanted}
        labels = {"inbox": ["INBOX"], "sent": ["SENT"], "drafts": ["DRAFT"]}.get(m.folder, ["SPAM"])
        payload: dict = {"headers": [{"name": k, "value": v} for k, v in headers.items()]}
        if form == "full":
            plain = {"partId": "0.0", "mimeType": "text/plain", "filename": "",
                     "body": {"size": 1, "data": _b64(m.text.encode())},
                     "headers": [{"name": "Content-Type", "value": 'text/plain; charset="UTF-8"'}]}  # fmt: skip
            texts = [plain]
            if m.html:
                texts.append({"partId": "0.1", "mimeType": "text/html", "filename": "",
                              "body": {"size": 1, "data": _b64(m.html.encode())}})  # fmt: skip
            parts = [
                {
                    "partId": "0",
                    "mimeType": "multipart/alternative",
                    "filename": "",
                    "body": {"size": 0},
                    "parts": texts,
                }
            ]
            for i, (name, content, inline) in enumerate(m.files, 1):
                extra = [{"name": "Content-Disposition", "value": "inline" if inline else "attachment"}]
                if inline:
                    extra.append({"name": "Content-ID", "value": "<logo>"})
                # L'identifiant change à chaque demande, comme chez Google.
                attachment = f"{i}-{len(self.calls)}"
                parts.append({"partId": str(i), "mimeType": "application/octet-stream", "filename": name,
                              "headers": extra,
                              "body": {"size": len(content), "attachmentId": attachment}})  # fmt: skip
            payload |= {"mimeType": "multipart/mixed", "filename": "", "parts": parts, "body": {"size": 0}}
        return {"id": m.id, "threadId": m.thread, "labelIds": labels,
                "internalDate": str(int(m.date.timestamp() * 1000)), "payload": payload}  # fmt: skip

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        q = parse_qs(url.query)
        assert request.method == "GET", request.url
        if url.netloc == "openidconnect.googleapis.com":
            return httpx.Response(200, json={"email": self.address, "email_verified": True})
        assert url.netloc == "gmail.googleapis.com", request.url
        self.calls.append(url.path)
        if (refused := _authorized(request, self.relay)) is not None:
            return refused
        if self.busy:
            self.busy -= 1
            return httpx.Response(403, json={"error": {"code": 403, "message": "User-rate limit exceeded."}})
        path = url.path.removeprefix("/gmail/v1/users/me")
        if path == "/profile":
            self.units += 1
            return httpx.Response(200, json={"emailAddress": self.address, "historyId": "1"})
        if path == "/threads":
            self.units += 10
            query = q["q"][0]
            since = datetime.fromtimestamp(int(re.search(r"after:(\d+)", query)[1]), UTC)
            latest: dict[str, datetime] = {}
            for m in self.messages:
                if m.date < since or m.folder in ("junkemail", "deleteditems"):
                    continue
                if "has:attachment" in query and not any(not i for _, _, i in m.files):
                    continue
                latest[m.thread] = max(latest.get(m.thread, m.date), m.date)
            ids = sorted(latest, key=lambda t: latest[t], reverse=True)
            start = int(q.get("pageToken", ["0"])[0])
            body = {"threads": [{"id": t, "historyId": str(self.marks.get(t, 1))} for t in ids[start : start + 4]]}
            if start + 4 < len(ids):
                body["nextPageToken"] = str(start + 4)
            return httpx.Response(200, json=body)
        if m := re.fullmatch(r"/threads/(\w+)", path):
            form = q["format"][0]
            self.units += {"full": 120, "metadata": 40}[form]
            wanted = {h.lower() for h in q.get("metadataHeaders", [])}
            found = [x for x in self.messages if x.thread == m[1]]
            if not found:
                return httpx.Response(404, json={"error": {"code": 404}})
            return httpx.Response(200, json={"id": m[1], "messages": [self._message(x, form, wanted) for x in found]})
        if m := re.fullmatch(r"/messages/(\w+)", path):
            self.units += 60
            found = next((x for x in self.messages if x.id == m[1]), None)
            return (
                httpx.Response(200, json=self._message(found, "full", set())) if found else httpx.Response(404, json={})
            )
        if m := re.fullmatch(r"/messages/(\w+)/attachments/(\d+)-(\d+)", path):
            assert int(m[3]) == len(self.calls) - 1, "identifiant de pièce jointe périmé"
            found = next(x for x in self.messages if x.id == m[1])
            content = found.files[int(m[2]) - 1][1]
            return httpx.Response(200, json={"size": len(content), "data": _b64(content)})
        raise AssertionError(f"demande imprévue : {request.url}")


MOI = ("Claire Dupont", "claire@cabinet.fr")
MARC = ("Marc Petit", "marc@fournisseur.fr")


def mailbox() -> list[Msg]:
    """Petite boîte : un échange en deux messages avec un devis, une lettre d'information, un spam, un brouillon."""
    return [
        Msg("m1", "t1", "Devis toiture", MARC, [MOI], "Bonjour, voici le devis : 4 850 euros.\n\nMarc", 5,
            [("devis-toiture.pdf", b"%PDF-1.4 devis 4850", False), ("logo.png", b"x" * 900, True)]),
        Msg("m2", "t1", "RE: Devis toiture", MOI, [MARC], "Bonjour Marc, accord pour 4 850 euros.", 4,
            folder="sent", reply_to="m1"),
        Msg("m3", "t2", "Réunion de chantier", MARC, [MOI], "Réunion jeudi à 9 h sur le chantier de Cotonou.", 2),
        Msg("m4", "t3", "Nos promotions", ("Boutique", "news@boutique.fr"), [MOI], "Tout à -20 %", 3, bulk=True),
        Msg("m5", "t4", "Vous avez gagné", ("Loterie", "x@spam.example"), [MOI], "Cliquez", 1, folder="junkemail"),
        Msg("m6", "t5", "Brouillon", MOI, [MARC], "à finir", 1, folder="drafts"),
        Msg("m7", "t6", "Très ancien", MARC, [MOI], "Vieux message", 900),
    ]  # fmt: skip
