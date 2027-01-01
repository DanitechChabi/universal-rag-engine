# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Nextcloud pour les tests (httpx.MockTransport) : fichiers, API utilisateur et Login Flow v2."""

from __future__ import annotations

import base64
import json
from html import escape
from urllib.parse import parse_qs, quote, unquote

import httpx


class FakeNextcloud:
    def __init__(self, host: str = "cloud.exemple.test", login: str = "ama@exemple.test", user_id: str = "ama") -> None:
        self.host, self.login, self.user_id, self.password = host, login, user_id, "app-pass-1"
        self.files: dict[str, dict] = {}
        self.folders: set[str] = set()
        self.forbidden: set[str] = set()
        self.nextcloud = True
        self.approved = False
        self.revoked = False
        self.requests: list[tuple[str, str]] = []
        self._id = 100

    def put(self, path: str, content: bytes, mime: str = "text/plain") -> None:
        old = self.files.get(path)
        self._id += 1
        self.files[path] = {"id": old["id"] if old else self._id, "etag": f"e{self._id}", "data": content, "mime": mime}
        parts = path.split("/")[:-1]
        for i in range(len(parts)):
            self.folders.add("/".join(parts[: i + 1]))

    def move(self, a: str, b: str) -> None:
        f = self.files.pop(a)
        self.put(b, f["data"], f["mime"])
        self.files[b].update(id=f["id"], etag=f["etag"])

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _entry(self, path: str) -> str:
        href = f"/remote.php/dav/files/{self.user_id}/{quote(path)}"
        if path in self.files:
            f = self.files[path]
            extra = f"<oc:fileid>{f['id']}</oc:fileid>" if self.nextcloud else ""
            props = (
                f"<d:getlastmodified>Wed, 20 Jul 2025 05:12:23 GMT</d:getlastmodified><d:resourcetype/>"
                f"<d:getcontentlength>{len(f['data'])}</d:getcontentlength><d:getcontenttype>{f['mime']}</d:getcontenttype>"
                f'<d:getetag>"{f["etag"]}"</d:getetag>{extra}'
            )
        else:
            href += "/" if path else ""
            props = "<d:resourcetype><d:collection/></d:resourcetype>"
        return (
            f"<d:response><d:href>{escape(href)}</d:href><d:propstat><d:prop>{props}</d:prop>"
            "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.raw_path.decode().partition("?")[0])
        self.requests.append((request.method, path))
        if request.url.host != self.host:
            raise httpx.ConnectError("hôte inconnu", request=request)
        if self.nextcloud and path == "/status.php":
            return httpx.Response(200, json={"installed": True, "maintenance": False, "needsDbUpgrade": False,
                                             "version": "31.0.2.1", "versionstring": "31.0.2", "edition": "",
                                             "productname": "Nextcloud", "extendedSupport": False})  # fmt: skip
        if self.nextcloud and path == "/index.php/login/v2":
            base = f"https://{self.host}"
            return httpx.Response(200, json={
                "poll": {"token": "jeton-attente", "endpoint": f"{base}/login/v2/poll"},
                "login": f"{base}/login/v2/flow/abc"})  # fmt: skip
        if self.nextcloud and path == "/login/v2/poll":
            token = parse_qs(request.content.decode()).get("token")
            if not self.approved or token != ["jeton-attente"]:
                return httpx.Response(404, json=[])
            self.approved = False  # réponse donnée une seule fois
            return httpx.Response(200, json={"server": f"https://{self.host}", "loginName": self.login,
                                             "appPassword": self.password})  # fmt: skip
        given = base64.b64decode(request.headers.get("Authorization", "Basic ")[6:]).decode()
        if self.revoked or given != f"{self.login}:{self.password}":
            return httpx.Response(401)
        if path == "/ocs/v1.php/cloud/user":
            if not self.nextcloud:
                return httpx.Response(404)
            assert request.headers["OCS-APIRequest"] == "true"
            return httpx.Response(200, content=json.dumps({"ocs": {"data": {"id": self.user_id}}}))
        if path == "/ocs/v2.php/core/apppassword" and request.method == "DELETE":
            self.revoked = True
            return httpx.Response(200, content=b"<ocs/>")
        root = f"/remote.php/dav/files/{self.user_id}/"
        if not path.startswith(root):
            return httpx.Response(404)
        rel = path[len(root) :].strip("/")
        if rel in self.forbidden:
            return httpx.Response(403)
        if request.method == "GET":
            f = self.files.get(rel)
            return httpx.Response(200, content=f["data"]) if f else httpx.Response(404)
        assert request.method == "PROPFIND", "lecture seule"
        assert request.headers["Depth"] == "1"
        if rel and rel not in self.folders:
            return httpx.Response(404)
        prefix = f"{rel}/" if rel else ""
        direct = [p for p in {**self.files, **dict.fromkeys(self.folders)} if p.startswith(prefix)
                  and p != rel and "/" not in p[len(prefix):]]  # fmt: skip
        body = "".join(self._entry(p) for p in [rel, *sorted(direct)])
        return httpx.Response(207, content=(
            '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">'
            f"{body}</d:multistatus>").encode())  # fmt: skip
