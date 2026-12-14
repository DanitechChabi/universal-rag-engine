"""Faux Slack : canaux, messages, fils, membres, comptes, liens permanents, limitation de débit.

Il ne reproduit que ce que le connecteur utilise, d'après la documentation officielle (ADR-0076), et
vérifie ce que Slack vérifierait : jeton porteur, réponse ``{"ok": false, "error": …}`` avec HTTP 200,
pagination ``cursor`` / ``response_metadata.next_cursor``, ``not_in_channel`` hors des canaux où
l'application est invitée, 429 avec ``Retry-After`` en secondes.
"""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx


class FakeSlack:
    def __init__(self, page_size: int = 2) -> None:
        self.token = "xoxb-faux-jeton-de-test"  # noqa: S105 - faux jeton de test
        self.page_size = page_size
        self.channels: dict[str, dict[str, Any]] = {}
        self.messages: dict[str, list[dict[str, Any]]] = {}  # canal → messages de premier niveau
        self.replies: dict[tuple[str, str], list[dict[str, Any]]] = {}  # (canal, ts parent) → réponses
        self.members: dict[str, list[str]] = {}
        self.members_denied: set[str] = set()
        self.users: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.throttle_once = False
        self._ids = itertools.count(1)
        self._clock = itertools.count(0)
        self.base = datetime(2026, 12, 1, 9, 0, tzinfo=UTC).timestamp()

    # ------------------------------------------------------------------ construction

    def user(self, name: str, email: str | None, *, bot: bool = False, deleted: bool = False) -> str:
        uid = f"U{next(self._ids):08d}"
        profile = {"real_name": name, "display_name": name}
        if email:
            profile["email"] = email
        self.users[uid] = {"id": uid, "name": name.lower(), "deleted": deleted, "is_bot": bot, "profile": profile}
        return uid

    def channel(self, name: str, members: list[str], *, private: bool = False, member: bool = True) -> str:
        cid = f"C{next(self._ids):08d}"
        self.channels[cid] = {"id": cid, "name": name, "is_channel": True, "is_private": private,
                              "is_archived": False, "is_member": member}  # fmt: skip
        self.messages[cid] = []
        self.members[cid] = list(members)
        return cid

    def _ts(self, day: int = 0) -> str:
        return f"{self.base + day * 86400 + next(self._clock) * 60:.6f}"

    def post(self, cid: str, user: str, text: str, *, day: int = 0, subtype: str | None = None) -> str:
        msg: dict[str, Any] = {"type": "message", "user": user, "text": text, "ts": self._ts(day)}
        if subtype:
            msg["subtype"] = subtype
        self.messages[cid].append(msg)
        return msg["ts"]

    def reply(self, cid: str, parent: str, user: str, text: str) -> str:
        ts = f"{float(parent) + 60 * (1 + len(self.replies.get((cid, parent), []))):.6f}"
        msg = {"type": "message", "user": user, "text": text, "ts": ts, "thread_ts": parent}
        self.replies.setdefault((cid, parent), []).append(msg)
        top = next(m for m in self.messages[cid] if m["ts"] == parent)
        top["thread_ts"] = parent
        top["reply_count"] = len(self.replies[(cid, parent)])
        return msg["ts"]

    def edit(self, cid: str, ts: str, text: str) -> None:
        for m in self.messages[cid] + [r for (c, _), rs in self.replies.items() if c == cid for r in rs]:
            if m["ts"] == ts:
                m["text"] = text
                m["edited"] = {"user": m.get("user"), "ts": self._ts()}
                return
        raise KeyError(ts)

    def delete(self, cid: str, ts: str) -> None:
        self.messages[cid] = [m for m in self.messages[cid] if m["ts"] != ts]
        self.replies.pop((cid, ts), None)

    # ------------------------------------------------------------------ transport

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    @staticmethod
    def _err(code: str, **extra: Any) -> httpx.Response:
        return httpx.Response(200, json={"ok": False, "error": code, **extra})

    def _page(self, key: str, items: list[Any], q: dict[str, str]) -> httpx.Response:
        start = int(q.get("cursor") or 0)
        size = min(int(q.get("limit", 100)), self.page_size)
        chunk = items[start : start + size]
        nxt = str(start + size) if start + size < len(items) else ""
        return httpx.Response(200, json={"ok": True, key: chunk, "response_metadata": {"next_cursor": nxt}})

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        method = url.path.removeprefix("/api/")
        self.calls.append(method)
        assert url.scheme == "https" and url.netloc == "slack.com", "requête hors de l'API Slack"
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return self._err("invalid_auth")
        if self.throttle_once:
            self.throttle_once = False
            return httpx.Response(429, json={"ok": False, "error": "ratelimited"}, headers={"Retry-After": "0"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if method == "conversations.list":
            assert q.get("types") == "public_channel,private_channel"
            return self._page("channels", list(self.channels.values()), q)
        cid = q.get("channel", "")
        if method in ("conversations.history", "conversations.replies", "conversations.members", "chat.getPermalink"):
            if cid not in self.channels:
                return self._err("channel_not_found")
            if not self.channels[cid]["is_member"] and method != "chat.getPermalink":
                return self._err("not_in_channel")
        if method == "conversations.history":
            oldest = float(q.get("oldest") or 0)
            msgs = sorted((m for m in self.messages[cid] if float(m["ts"]) > oldest), key=lambda m: -float(m["ts"]))
            return self._page("messages", msgs, q)
        if method == "conversations.replies":
            parent = next((m for m in self.messages[cid] if m["ts"] == q.get("ts")), None)
            if parent is None:
                return self._err("thread_not_found")
            return self._page("messages", [parent, *self.replies.get((cid, parent["ts"]), [])], q)
        if method == "conversations.members":
            if cid in self.members_denied:
                return self._err("missing_scope", needed="channels:read")
            return self._page("members", self.members[cid], q)
        if method == "users.info":
            u = self.users.get(q.get("user", ""))
            return httpx.Response(200, json={"ok": True, "user": u}) if u else self._err("user_not_found")
        if method == "chat.getPermalink":
            link = f"https://demo.slack.com/archives/{cid}/p{q.get('message_ts', '').replace('.', '')}"
            return httpx.Response(200, json={"ok": True, "channel": cid, "permalink": link})
        return self._err("unknown_method")
