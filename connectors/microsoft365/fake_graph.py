# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Microsoft Graph (jeton Entra ID, sites, bibliothèques, delta, contenu, droits, annuaire).

Il ne reproduit que ce que le connecteur utilise, d'après la documentation officielle (ADR-0066), et
vérifie ce que Microsoft vérifierait : formulaire du flux client credentials, jeton porteur sur chaque
appel à Graph, adresse de téléchargement préauthentifiée **sans** jeton, pagination par
``@odata.nextLink``, lien final ``@odata.deltaLink``, réponse 410 pour un jeton trop ancien.
"""

from __future__ import annotations

import base64
import hashlib
import itertools
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"
DOWNLOAD = "https://telechargement.sharepoint.example"


class FakeGraph:
    def __init__(self, tenant: str = "contoso.onmicrosoft.com", page_size: int = 2) -> None:
        self.tenant = tenant
        self.client_id = "app-ragoria"
        self.client_secret = "secret-de-test"  # noqa: S105 - faux secret de test
        self.page_size = page_size
        self.tokens: set[str] = set()
        self.calls: list[str] = []
        self.seq = itertools.count(1)
        self.version = 0  # dernier numéro de changement
        self.sites = {("contoso.sharepoint.com", "sites/Juridique"): {"id": "contoso.sharepoint.com,s1,w1",
                                                                      "displayName": "Juridique"}}  # fmt: skip
        self.site_drives = {"contoso.sharepoint.com,s1,w1": [{"id": "b!jur", "name": "Documents"},
                                                              {"id": "b!arch", "name": "Archives"}]}  # fmt: skip
        self.user_drives = {"alice@contoso.com": [{"id": "b!onedrive-alice", "name": "OneDrive"}]}
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.content: dict[tuple[str, str], bytes] = {}
        self.permissions: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.expired_tokens: set[str] = set()
        self.users = [
            {"id": "u-alice", "displayName": "Alice Martin", "userPrincipalName": "alice@contoso.com",
             "mail": "alice@contoso.com", "accountEnabled": True},
            {"id": "u-bob", "displayName": "Bob Durand", "userPrincipalName": "bob@contoso.com",
             "mail": "bob@contoso.com", "accountEnabled": True},
            {"id": "u-parti", "displayName": "Ancien salarié", "userPrincipalName": "parti@contoso.com",
             "mail": None, "accountEnabled": False},
        ]  # fmt: skip
        self.groups = [{"id": "g-juridique", "displayName": "Juridique", "mail": "juridique@contoso.com"}]
        self.members = {"g-juridique": [{"@odata.type": "#microsoft.graph.user", "id": "u-alice"},
                                        {"@odata.type": "#microsoft.graph.group", "id": "g-imbrique"},
                                        {"@odata.type": "#microsoft.graph.user", "id": "u-bob"}]}  # fmt: skip

    # ------------------------------------------------------------------ données

    def _tick(self) -> int:
        self.version = next(self.seq)
        return self.version

    def add_file(self, name: str, text: str | bytes, drive: str = "b!jur", *, perms=None) -> str:
        item_id = f"item{len(self.items) + 1}"
        data = text.encode() if isinstance(text, str) else text
        self.items[(drive, item_id)] = {"id": item_id, "name": name, "seq": self._tick()}
        self.content[(drive, item_id)] = data
        group = {"id": "g-juridique", "displayName": "Juridique"}
        default = [{"id": "p1", "roles": ["read"], "grantedToV2": {"group": group}}]
        self.permissions[(drive, item_id)] = default if perms is None else perms
        return f"{drive}::{item_id}"

    def add_folder(self, name: str, drive: str = "b!jur") -> None:
        item_id = f"folder{len(self.items) + 1}"
        self.items[(drive, item_id)] = {"id": item_id, "name": name, "folder": {"childCount": 0}, "seq": self._tick()}

    def set_content(self, external_id: str, text: str) -> None:
        key = tuple(external_id.split("::"))
        self.content[key] = text.encode()  # type: ignore[index]
        self.items[key]["seq"] = self._tick()  # type: ignore[index]

    def remove(self, external_id: str) -> None:
        key = tuple(external_id.split("::"))
        self.items[key]["deleted"] = {}  # type: ignore[index]
        self.items[key]["seq"] = self._tick()  # type: ignore[index]

    def _item_json(self, drive: str, item: dict[str, Any]) -> dict[str, Any]:
        out = {k: v for k, v in item.items() if k != "seq"}
        if "deleted" in item:
            return {"id": item["id"], "deleted": {}}
        if "folder" not in item:
            data = self.content[(drive, item["id"])]
            empreinte = hashlib.sha1(data, usedforsecurity=False).digest()  # empreinte fictive stable
            digest = base64.b64encode(empreinte).decode()
            out.update(
                size=len(data),
                file={"mimeType": "text/plain", "hashes": {"quickXorHash": digest}},
                lastModifiedDateTime="2026-12-01T10:00:00Z",
                createdDateTime="2026-11-01T09:00:00Z",
                createdBy={"user": {"displayName": "Alice Martin"}},
                webUrl=f"https://contoso.sharepoint.com/sites/Juridique/{quote(item['name'])}",
                eTag=f'"{item["id"]},{item["seq"]}"',
            )
        return out

    # ------------------------------------------------------------------ transport

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    @staticmethod
    def _json(body: Any, status: int = 200, headers: dict[str, str] | None = None) -> httpx.Response:
        return httpx.Response(status, json=body, headers=headers)

    def _error(self, status: int, code: str) -> httpx.Response:
        return self._json({"error": {"code": code, "message": code}}, status)

    def _page(self, values: list[Any], url: str, skip: int, extra_final: dict[str, Any]) -> httpx.Response:
        chunk = values[skip : skip + self.page_size]
        body: dict[str, Any] = {"value": chunk}
        if skip + self.page_size < len(values):
            sep = "&" if "?" in url else "?"
            body["@odata.nextLink"] = f"{url}{sep}$skiptoken={skip + self.page_size}"
        else:
            body.update(extra_final)
        return self._json(body)

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(f"{request.method} {url}")
        if request.url.host == "login.microsoftonline.com":
            return self._token(request)
        if url.startswith(DOWNLOAD):
            assert "authorization" not in request.headers, "jeton envoyé à l'adresse préauthentifiée"
            key = tuple(unquote(request.url.path.strip("/")).split("/", 1))
            return httpx.Response(200, content=self.content[key])  # type: ignore[index]
        assert request.url.host == "graph.microsoft.com", url
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer ") or auth[7:] not in self.tokens:
            return self._error(401, "InvalidAuthenticationToken")
        path = unquote(request.url.path).removeprefix("/v1.0")
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        skip = int(q.get("$skiptoken", 0))
        base = url.split("?")[0]
        keep = "&".join(f"{k}={v}" for k, v in q.items() if k not in ("$skiptoken", "$select", "$top"))
        page_url = f"{base}?{keep}" if keep else base

        if path == "/sites/getAllSites":  # ADR-0071 : découverte des sites après le consentement
            values = [{"id": v["id"], "displayName": v["displayName"], "isPersonalSite": False,
                       "webUrl": f"https://{h}/{p}".rstrip("/")} for (h, p), v in self.sites.items()]  # fmt: skip
            values.append({"id": "contoso-my.sharepoint.com,p1,w1", "displayName": "Alice", "isPersonalSite": True,
                           "webUrl": "https://contoso-my.sharepoint.com/personal/alice_contoso_com"})  # fmt: skip
            return self._page(values, page_url, skip, {})
        if path.startswith("/sites/") and ":/" in path:
            host, rel = path.removeprefix("/sites/").split(":/", 1)
            site = self.sites.get((host, rel.strip("/")))
            return self._json(site) if site else self._error(404, "itemNotFound")
        if path.startswith("/sites/") and path.endswith("/drives"):
            drives = self.site_drives.get(path.removeprefix("/sites/").removesuffix("/drives"))
            return self._page(drives, page_url, skip, {}) if drives is not None else self._error(404, "itemNotFound")
        if path.startswith("/users/") and path.endswith("/drives"):
            drives = self.user_drives.get(path.removeprefix("/users/").removesuffix("/drives"))
            return self._page(drives, page_url, skip, {}) if drives is not None else self._error(404, "itemNotFound")
        if path == "/users":
            return self._page(self.users, page_url, skip, {})
        if path == "/groups":
            return self._page(self.groups, page_url, skip, {})
        if path.startswith("/groups/") and path.endswith("/transitiveMembers"):
            gid = path.split("/")[2]
            return self._page(self.members.get(gid, []), page_url, skip, {})
        if path.startswith("/drives/"):
            parts = path.split("/")
            drive = parts[2]
            if parts[3:] == ["root", "delta"]:
                return self._delta(drive, q, page_url, skip)
            if len(parts) >= 5 and parts[3] == "items":
                key = (drive, parts[4])
                item = self.items.get(key)
                if item is None or "deleted" in item:
                    return self._error(404, "itemNotFound")
                rest = parts[5:]
                if not rest:
                    return self._json(self._item_json(drive, item))
                if rest == ["content"]:
                    return httpx.Response(302, headers={"Location": f"{DOWNLOAD}/{drive}/{item['id']}?jeton=ephemere"})
                if rest == ["permissions"]:
                    perms = self.permissions.get(key)
                    if perms is None:
                        return self._error(403, "accessDenied")
                    return self._page(perms, page_url, skip, {})
        return self._error(400, "invalidRequest")

    def _token(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if request.url.path != f"/{self.tenant}/oauth2/v2.0/token":
            return self._json({"error": "invalid_tenant"}, 400)
        if (
            form.get("grant_type") != "client_credentials"
            or form.get("scope") != "https://graph.microsoft.com/.default"
        ):
            return self._json({"error": "invalid_request"}, 400)
        if form.get("client_id") != self.client_id or form.get("client_secret") != self.client_secret:
            return self._json({"error": "invalid_client", "error_codes": [7000215]}, 401)
        token = f"jeton-{len(self.tokens) + 1}"  # noqa: S105 - faux jeton de test
        self.tokens.add(token)
        return self._json({"token_type": "Bearer", "expires_in": 3599, "access_token": token})

    def _delta(self, drive: str, q: dict[str, str], page_url: str, skip: int) -> httpx.Response:
        if drive not in {d["id"] for ds in [*self.site_drives.values(), *self.user_drives.values()] for d in ds}:
            return self._error(404, "itemNotFound")
        final = {"@odata.deltaLink": f"{GRAPH}/drives/{drive}/root/delta?token={self.version}"}
        token = q.get("token")
        if token == "latest":  # noqa: S105 - valeur documentée du paramètre, pas un secret
            return self._json({"value": [], **final})
        if token in self.expired_tokens:
            restart = f"{GRAPH}/drives/{drive}/root/delta"
            return httpx.Response(410, json={"error": {"code": "resyncRequired"}}, headers={"Location": restart})
        since = int(token) if token is not None else None
        rows = sorted((i for (d, _), i in self.items.items() if d == drive), key=lambda i: i["seq"])
        # énumération complète : l'état actuel, sans les éléments supprimés ; sinon, les changements
        rows = [i for i in rows if ("deleted" not in i if since is None else i["seq"] > since)]
        values = [self._item_json(drive, i) for i in rows]
        return self._page(values, page_url, skip, final)
