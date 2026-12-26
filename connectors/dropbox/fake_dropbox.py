# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Dropbox (API v2) pour les tests : liste, journal, métadonnées, téléchargement, d'après la documentation."""

from __future__ import annotations

import hashlib
import itertools
import json
from typing import Any

import httpx

ME = "claire@cabinet.fr"


class FakeDropbox:
    def __init__(self, page_size: int = 2) -> None:
        self.page_size = page_size
        self.files: dict[str, dict[str, Any]] = {}
        self.content: dict[str, bytes] = {}
        self.log: list[dict[str, Any]] = []  # journal des changements
        self.seq = itertools.count(1)
        self.renewed: list[dict[str, Any]] = []
        self.token = "acces-0"  # noqa: S105 - faux jeton de test
        self.calls: list[str] = []
        self.reset = False
        self.busy = 0

    def add(self, path: str, data: str | bytes, **extra) -> str:
        raw = data.encode() if isinstance(data, str) else data
        ident = f"id:{next(self.seq):022d}"
        entry = {
            ".tag": "file", "name": path.rsplit("/", 1)[1], "id": ident, "path_display": path,
            "path_lower": path.lower(),
            "client_modified": "2026-12-01T10:00:00Z", "server_modified": "2026-12-01T10:00:05Z", "rev": "a1",
            "size": len(raw), "is_downloadable": True, "content_hash": hashlib.sha256(raw).hexdigest(), **extra,
        }  # fmt: skip
        self.files[ident], self.content[ident] = entry, raw
        self.log.append(entry)
        return ident

    def write(self, ident: str, data: str) -> None:
        raw = data.encode()
        self.content[ident] = raw
        self.files[ident] = {**self.files[ident], "size": len(raw), "content_hash": hashlib.sha256(raw).hexdigest()}
        self.log.append(self.files[ident])

    def remove(self, ident: str) -> None:
        gone = self.files.pop(ident)
        self.log.append(
            {".tag": "deleted", "name": gone["name"], "path_display": gone["path_display"]}
        )  # sans identifiant

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _conflict(self, summary: str) -> httpx.Response:
        return httpx.Response(409, json={"error_summary": f"{summary}/..", "error": {".tag": "path"}})

    def _page(self, rows: list[dict], start: int, kind: str, end: int) -> httpx.Response:
        more = start + self.page_size < len(rows)
        cursor = f"{kind}:{start + self.page_size}:{end}" if more else f"journal:{end}"
        return httpx.Response(
            200, json={"entries": rows[start : start + self.page_size], "cursor": cursor, "has_more": more}
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "relais.exemple.fr":
            self.renewed.append(json.loads(request.content))
            self.token = f"acces-{len(self.renewed)}"
            return httpx.Response(
                200, json={"access_token": self.token, "expires_in": 14400}
            )  # pas de nouveau renouvellement
        assert request.method == "POST", request.url
        path = f"{request.url.host}{request.url.path}"
        self.calls.append(path)
        if request.headers.get("authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"error_summary": "expired_access_token/.."})
        if self.busy:
            self.busy -= 1
            return httpx.Response(429, headers={"Retry-After": "7"}, json={"error_summary": "too_many_requests/.."})
        if path == "content.dropboxapi.com/2/files/download":
            raw_arg = request.headers["Dropbox-API-Arg"]
            assert raw_arg.isascii()
            ident = json.loads(raw_arg)["path"]
            return (
                httpx.Response(200, content=self.content[ident])
                if ident in self.files
                else self._conflict("path/not_found")
            )
        body = json.loads(request.content or b"null")  # sans argument : corps vide, comme la documentation
        if path == "api.dropboxapi.com/2/users/get_current_account":
            return httpx.Response(200, json={"account_id": "dbid:1", "email": ME, "email_verified": True})
        if path == "api.dropboxapi.com/2/files/get_metadata":
            entry = self.files.get(body["path"])
            return httpx.Response(200, json=entry) if entry else self._conflict("path/not_found")
        if path == "api.dropboxapi.com/2/files/list_folder":
            assert body["path"] == ""
            return self._page(list(self.files.values()), 0, "liste", len(self.log))
        if path == "api.dropboxapi.com/2/files/list_folder/continue":
            kind, _, rest = body["cursor"].partition(":")
            if kind == "journal":
                if self.reset:
                    return self._conflict("reset")
                return self._page(self.log[int(rest) :], 0, "liste", len(self.log))
            start, end = rest.split(":")
            return self._page(list(self.files.values()), int(start), "liste", int(end))
        raise AssertionError(f"demande imprévue : {request.url}")
