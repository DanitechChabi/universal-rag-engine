# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Notion : pages, blocs (enfants paginés), blocs synchronisés, recherche, limitation de débit.

Il ne reproduit que ce que le connecteur utilise, d'après la documentation officielle (ADR-0068),
et vérifie ce que Notion vérifierait : jeton porteur, en-tête ``Notion-Version`` obligatoire,
pagination par ``start_cursor`` / ``next_cursor``, réponse 404 pour une page non partagée,
429 avec ``Retry-After`` en secondes.
"""

from __future__ import annotations

import itertools
import json
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

API = "https://api.notion.com/v1"


def new_id() -> str:
    return str(uuid.uuid4())


ANY_REDIRECT = object()  # code valable quel que soit le retour (tests de bout en bout)


class FakeNotion:
    def __init__(self, page_size: int = 2) -> None:
        self.token = "ntn_faux_jeton_de_test"  # noqa: S105 - faux jeton de test
        # Intégration publique (ADR-0071) : échange du code contre le jeton, comme l'API officielle.
        self.client_id = "app-notion-ragoria"
        self.client_secret = "secret-notion-de-test"  # noqa: S105 - faux secret de test
        self.codes: dict[str, str] = {}  # code d'autorisation → adresse de retour attendue
        self.workspace = {"workspace_id": "a1b2c3d4-0000-4000-8000-00000000cafe", "workspace_name": "Cabinet Démo"}
        self.page_size = page_size
        self.pages: dict[str, dict[str, Any]] = {}  # pages racines (objet page)
        self.children: dict[str, list[dict[str, Any]]] = {}  # bloc → enfants
        self.shared: set[str] = set()  # pages partagées avec l'intégration (et leurs descendants)
        self.hidden_from_search: set[str] = set()
        self.calls: list[str] = []
        self.throttle_once = False
        self._clock = itertools.count(1)

    # ------------------------------------------------------------------ construction

    def add_root(self, title: str, *, shared: bool = True) -> str:
        pid = new_id()
        self.pages[pid] = {
            "object": "page",
            "id": pid,
            "created_time": "2026-11-01T09:00:00.000Z",
            "last_edited_time": "2026-12-01T10:00:00.000Z",
            "in_trash": False,
            "url": f"https://app.notion.com/p/{title.replace(' ', '-')}-{pid.replace('-', '')}",
            "parent": {"type": "workspace", "workspace": True},
            "properties": {"Nom": {"id": "title", "type": "title", "title": self._rich(title)}},
        }
        self.children[pid] = []
        if shared:
            self.shared.add(pid)
        return pid

    @staticmethod
    def _rich(text: str) -> list[dict[str, Any]]:
        return [{"type": "text", "text": {"content": text, "link": None}, "plain_text": text, "href": None}]

    def _block(self, parent: str, kind: str, data: dict[str, Any], children: bool = False) -> str:
        bid = new_id()
        block = {
            "object": "block",
            "id": bid,
            "type": kind,
            kind: data,
            "has_children": children,
            "in_trash": False,
            "created_time": "2026-11-02T09:00:00.000Z",
            "last_edited_time": f"2026-12-0{1 + next(self._clock) % 8}T10:00:00.000Z",
        }
        self.children.setdefault(parent, []).append(block)
        if children:
            self.children.setdefault(bid, [])
        return bid

    def text(self, parent: str, text: str, kind: str = "paragraph") -> str:
        return self._block(parent, kind, {"rich_text": self._rich(text), "color": "default"})

    def toggle(self, parent: str, text: str) -> str:
        bid = self._block(parent, "toggle", {"rich_text": self._rich(text), "color": "default"}, children=True)
        return bid

    def sub_page(self, parent: str, title: str) -> str:
        bid = self._block(parent, "child_page", {"title": title}, children=True)
        # Une sous-page est aussi une page, lisible par le même identifiant (documentation « child_page »).
        self.pages[bid] = {**self.pages[self.add_root(title, shared=False)], "id": bid}
        self.hidden_from_search.add(bid)
        return bid

    def database(self, parent: str, title: str) -> str:
        return self._block(parent, "child_database", {"title": title}, children=True)

    def synced_original(self, parent: str) -> str:
        bid = self._block(parent, "synced_block", {"synced_from": None}, children=True)
        return bid

    def synced_copy(self, parent: str, original: str) -> str:
        # Une copie a des enfants : ceux de l'original (rendus ici par le même contenu).
        bid = self._block(parent, "synced_block", {"synced_from": {"type": "block_id", "block_id": original}}, True)
        self.children[bid] = self.children.get(original, [])
        return bid

    def unsupported(self, parent: str) -> str:
        return self._block(parent, "unsupported", {"block_type": "form"})

    def edit(self, block_id: str, text: str) -> None:
        for blocks in self.children.values():
            for b in blocks:
                if b["id"] == block_id:
                    b[b["type"]]["rich_text"] = self._rich(text)
                    return
        raise KeyError(block_id)

    def remove(self, block_id: str) -> None:
        for blocks in self.children.values():
            blocks[:] = [b for b in blocks if b["id"] != block_id]

    # ------------------------------------------------------------------ accès

    def _reachable(self, block_id: str) -> bool:
        """Un bloc est lisible s'il descend d'une page partagée avec l'intégration."""
        if block_id in self.shared:
            return True
        for parent, blocks in self.children.items():
            if any(b["id"] == block_id for b in blocks):
                return self._reachable(parent)
        return False

    # ------------------------------------------------------------------ transport

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    @staticmethod
    def _error(status: int, code: str, headers: dict[str, str] | None = None) -> httpx.Response:
        body = {"object": "error", "status": status, "code": code, "message": code}
        return httpx.Response(status, json=body, headers=headers)

    def _page(self, items: list[Any], cursor: str | None, size: int) -> dict[str, Any]:
        start = int(cursor) if cursor else 0
        chunk = items[start : start + size]
        more = start + size < len(items)
        cursor_next = str(start + size) if more else None
        return {"object": "list", "results": chunk, "has_more": more, "next_cursor": cursor_next}

    def authorize(self, redirect_uri: str) -> str:
        """La personne a choisi ses pages dans la fenêtre de Notion : un code est émis pour ce retour."""
        code = new_id()
        self.codes[code] = redirect_uri
        return code

    def authorize_any(self) -> str:
        """Code émis d'avance, valable pour n'importe quel retour (parcours de bout en bout)."""
        code = new_id()
        self.codes[code] = ANY_REDIRECT
        return code

    def _oauth_token(self, request: httpx.Request) -> httpx.Response:
        import base64

        expected = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        if request.headers.get("Authorization") != f"Basic {expected}":
            return self._error(401, "unauthorized")
        if not request.headers.get("Notion-Version"):
            return self._error(400, "missing_version")
        body = json.loads(request.content or b"{}")
        expected = self.codes.pop(body.get("code"), None)
        if body.get("grant_type") != "authorization_code" or (
            expected is not ANY_REDIRECT and expected != body.get("redirect_uri")
        ):
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(
            200,
            json={
                "access_token": self.token,
                "token_type": "bearer",
                "refresh_token": "nrt_faux_rafraichissement",
                "bot_id": "b0b0b0b0-0000-4000-8000-000000000001",
                "workspace_icon": None,
                "owner": {"type": "user", "user": {"object": "user", "id": "u-1"}},
                "duplicated_template_id": None,
                **self.workspace,
            },
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        self.calls.append(f"{request.method} {url.path}")
        assert url.scheme == "https" and url.netloc == "api.notion.com", "requête hors de l'API Notion"
        if request.method == "POST" and url.path == "/v1/oauth/token":
            return self._oauth_token(request)
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return self._error(401, "unauthorized")
        if not request.headers.get("Notion-Version"):
            return self._error(400, "missing_version")
        if self.throttle_once:
            self.throttle_once = False
            return self._error(429, "rate_limited", {"Retry-After": "0"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        size = min(int(q.get("page_size", 100)), self.page_size)
        path = url.path.removeprefix("/v1")
        if request.method == "GET" and path.startswith("/pages/"):
            pid = path.split("/")[2]
            if pid not in self.pages or not self._reachable(pid):
                return self._error(404, "object_not_found")
            return httpx.Response(200, json=self.pages[pid])
        if request.method == "GET" and path.startswith("/blocks/") and path.endswith("/children"):
            bid = path.split("/")[2]
            if bid not in self.children or not self._reachable(bid):
                return self._error(404, "object_not_found")
            return httpx.Response(200, json=self._page(self.children[bid], q.get("start_cursor"), size))
        if request.method == "POST" and path == "/search":
            body = json.loads(request.content or b"{}")
            assert body.get("filter") in (None, {"property": "object", "value": "page"})
            found = [p for pid, p in self.pages.items() if self._reachable(pid) and pid not in self.hidden_from_search]
            size = min(body.get("page_size", 100), self.page_size)
            return httpx.Response(200, json=self._page(found, body.get("start_cursor"), size))
        return self._error(404, "object_not_found")
