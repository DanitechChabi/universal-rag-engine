# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Google (jeton OAuth, Drive API v3, Admin SDK Directory) pour les tests du connecteur.

Il ne reproduit que ce que le connecteur utilise, d'après la documentation officielle, et vérifie
ce que Google vérifierait : signature RS256 de l'assertion du compte de service, revendications
(aud, scope, sub, durée), jeton porteur sur chaque appel.
"""

from __future__ import annotations

import base64
import itertools
import json
import time
from typing import Any
from urllib.parse import parse_qs

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class FakeGoogle:
    def __init__(self, domain: str = "cabinet.example") -> None:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = key.public_key()
        self.service_account = {
            "type": "service_account",
            "client_email": "ragoria@projet.iam.gserviceaccount.com",
            "private_key": key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ).decode(),
        }
        self.domain = domain
        self.admin = f"admin@{domain}"
        self.users = [
            {"primaryEmail": f"alice@{domain}", "name": {"fullName": "Alice Mensah"}},
            {"primaryEmail": f"bob@{domain}", "name": {"fullName": "Bob Adjovi"}},
            {"primaryEmail": self.admin, "name": {"fullName": "Admin"}},
        ]
        self.groups = [{"id": "g1", "email": f"juridique@{domain}", "name": "Juridique"}]
        self.members = {"g1": [{"email": f"bob@{domain}", "type": "USER"}]}
        self.drives = {"d1": "Juridique"}
        self.files: dict[str, dict[str, Any]] = {}
        self.contents: dict[str, bytes] = {}
        self.permissions: dict[str, list[dict[str, Any]]] = {}
        self.journal: list[dict[str, Any]] = []  # changements (seq, fileId, removed)
        self.ids = itertools.count(1)
        self.issued: dict[str, str] = {}  # jeton → sujet
        self.refresh_tokens = {"rt-ok": "perso@gmail.com"}
        self.codes: dict[str, dict[str, Any]] = {}  # code d'autorisation → {email, scope, verified}
        self.requests: list[httpx.Request] = []
        self.incomplete_search = False
        self.fail_next: list[tuple[int, str]] = []  # (statut, raison) renvoyés aux prochains appels Drive

    # ------------------------------------------------------------ préparation

    def add_file(self, name: str, text: str, *, drive: str | None = "d1", mime: str = "text/plain",
                 perms: list[dict[str, Any]] | None = None) -> str:  # fmt: skip
        fid = f"f{next(self.ids)}"
        self.files[fid] = {"id": fid, "name": name, "mimeType": mime, "driveId": drive, "trashed": False}
        self.permissions[fid] = perms if perms is not None else [
            {"id": "p1", "type": "user", "role": "writer", "emailAddress": f"alice@{self.domain}"},
            {"id": "p2", "type": "group", "role": "reader", "emailAddress": f"juridique@{self.domain}"},
        ]  # fmt: skip
        self.set_content(fid, text)
        return fid

    def set_content(self, fid: str, text: str) -> None:
        import hashlib

        data = text.encode()
        self.contents[fid] = data
        f = self.files[fid]
        f["modifiedTime"] = f"2026-12-01T10:{len(self.journal):02d}:00Z"
        if not f["mimeType"].startswith("application/vnd.google-apps."):
            f["size"] = str(len(data))
            f["md5Checksum"] = hashlib.md5(data).hexdigest()  # noqa: S324 - comme Drive
        self.journal.append({"fileId": fid, "removed": False})

    def trash(self, fid: str) -> None:
        self.files[fid]["trashed"] = True
        self.journal.append({"fileId": fid, "removed": False})

    def remove(self, fid: str) -> None:
        self.files.pop(fid)
        self.journal.append({"fileId": fid, "removed": True})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    # ------------------------------------------------------------ requêtes

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = request.url
        if url.host == "oauth2.googleapis.com" and url.path == "/token":
            return self._token(request)
        if url.host == "openidconnect.googleapis.com":
            subject = self.issued.get(request.headers.get("authorization", "")[7:])
            if subject is None:
                return httpx.Response(401, json={"error": "invalid_token"})
            return httpx.Response(200, json={"email": subject, "email_verified": not subject.startswith("nv-")})
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer ") or auth[7:] not in self.issued:
            return httpx.Response(401, json={"error": {"code": 401, "message": "Invalid Credentials"}})
        if self.fail_next and url.host == "www.googleapis.com":
            status, reason = self.fail_next.pop(0)
            return httpx.Response(status, json={"error": {"errors": [{"reason": reason}], "message": reason}})
        q = dict(url.params)
        path = url.path
        if url.host == "admin.googleapis.com":
            return self._directory(path, q)
        if path == "/drive/v3/files":
            return self._list(q)
        if path == "/drive/v3/drives":
            return httpx.Response(200, json={"drives": [{"id": k, "name": v} for k, v in self.drives.items()]})
        if path.startswith("/drive/v3/drives/"):
            d = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": d, "name": self.drives[d]}) if d in self.drives else self._404()
        if path == "/drive/v3/changes/startPageToken":
            return httpx.Response(200, json={"startPageToken": str(len(self.journal))})
        if path == "/drive/v3/changes":
            return self._changes(q)
        parts = path.split("/")  # /drive/v3/files/{id}[/export|/permissions]
        fid = parts[4]
        f = self.files.get(fid)
        if f is None:
            return self._404()
        if len(parts) == 6 and parts[5] == "permissions":
            return httpx.Response(200, json={"permissions": self.permissions.get(fid, [])})
        if len(parts) == 6 and parts[5] == "export":
            if not f["mimeType"].startswith("application/vnd.google-apps."):
                return httpx.Response(403, json={"error": {"errors": [{"reason": "fileNotExportable"}]}})
            return httpx.Response(200, content=b"PK-export:" + self.contents[fid])
        if q.get("alt") == "media":
            if f["mimeType"].startswith("application/vnd.google-apps."):
                return httpx.Response(403, json={"error": {"errors": [{"reason": "fileNotDownloadable"}]}})
            return httpx.Response(200, content=self.contents[fid])
        return httpx.Response(200, json=f)

    @staticmethod
    def _404() -> httpx.Response:
        return httpx.Response(404, json={"error": {"errors": [{"reason": "notFound"}], "message": "File not found"}})

    def _token(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if form.get("grant_type") == "authorization_code":
            grant = self.codes.pop(form.get("code", ""), None)
            if grant is None or not form.get("code_verifier"):
                return httpx.Response(400, json={"error": "invalid_grant"})
            token, refresh = f"tok-{next(self.ids)}", f"rt-{next(self.ids)}"
            self.issued[token] = grant["email"]
            self.refresh_tokens[refresh] = grant["email"]
            return httpx.Response(200, json={"access_token": token, "refresh_token": refresh, "expires_in": 3600,
                                             "scope": grant["scope"], "token_type": "Bearer"})  # fmt: skip
        if form.get("grant_type") == "refresh_token":
            subject = self.refresh_tokens.get(form.get("refresh_token", ""))
            if subject is None:
                return httpx.Response(400, json={"error": "invalid_grant"})
        elif form.get("grant_type") == "urn:ietf:params:oauth:grant-type:jwt-bearer":
            head, body, sig = form["assertion"].split(".")
            try:
                self.public_key.verify(_unb64(sig), f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
            except Exception:  # noqa: BLE001
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Invalid signature"})
            claims = json.loads(_unb64(body))
            assert json.loads(_unb64(head))["alg"] == "RS256"
            ok = (
                claims["aud"] == "https://oauth2.googleapis.com/token"
                and claims["iss"] == self.service_account["client_email"]
                and 0 < claims["exp"] - claims["iat"] <= 3600
                and claims["iat"] <= time.time() + 5
                and "https://www.googleapis.com/auth/drive.readonly" in claims["scope"].split()
            )
            if not ok:
                return httpx.Response(400, json={"error": "invalid_grant"})
            subject = claims.get("sub", claims["iss"])
        else:
            return httpx.Response(400, json={"error": "unsupported_grant_type"})
        token = f"tok-{next(self.ids)}"
        self.issued[token] = subject
        return httpx.Response(200, json={"access_token": token, "expires_in": 3600, "token_type": "Bearer"})

    def _visible(self, f: dict[str, Any], q: dict[str, str]) -> bool:
        if f["trashed"] and "trashed = false" in q.get("q", ""):
            return False
        if "mimeType != 'application/vnd.google-apps.folder'" in q.get("q", "") and f["mimeType"].endswith(".folder"):
            return False
        if q.get("corpora") == "drive":
            return f.get("driveId") == q.get("driveId")
        return True

    def _list(self, q: dict[str, str]) -> httpx.Response:
        files = [dict(f) for f in self.files.values() if self._visible(f, q)]
        size = min(int(q.get("pageSize", 100)), 1000)
        start = int(q.get("pageToken", "0"))
        page = {"files": files[start : start + size], "incompleteSearch": self.incomplete_search}
        if start + size < len(files):
            page["nextPageToken"] = str(start + size)
        return httpx.Response(200, json=page)

    def _changes(self, q: dict[str, str]) -> httpx.Response:
        start, size = int(q["pageToken"]), min(int(q.get("pageSize", 100)), 1000)
        entries = self.journal[start : start + size]
        out = []
        for e in entries:
            f = self.files.get(e["fileId"])
            if q.get("driveId") and f is not None and f.get("driveId") != q["driveId"]:
                continue
            change: dict[str, Any] = {"fileId": e["fileId"], "removed": e["removed"] or f is None, "changeType": "file"}
            if f is not None and not e["removed"]:
                change["file"] = dict(f)
            out.append(change)
        body: dict[str, Any] = {"changes": out}
        if start + size < len(self.journal):
            body["nextPageToken"] = str(start + size)
        else:
            body["newStartPageToken"] = str(len(self.journal))
        return httpx.Response(200, json=body)

    def _directory(self, path: str, q: dict[str, str]) -> httpx.Response:
        if path.endswith("/users"):
            assert q.get("customer") == "my_customer"
            return httpx.Response(200, json={"users": self.users})
        if path.endswith("/groups"):
            return httpx.Response(200, json={"groups": self.groups})
        if path.endswith("/members"):
            gid = path.split("/")[-2]
            return httpx.Response(200, json={"members": self.members.get(gid, [])})
        return self._404()
