# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux Alfresco pour les tests : reproduit les réponses relevées sur de vrais serveurs 26.3 et 7.4
(``docs/reports/ALFRESCO.md``), travers compris : membres d'un groupe vides par l'API v1 quand l'index
manque, jeton commun à toutes les fenêtres d'une personne, propriétaire toujours lecteur."""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Iterable
from typing import Any
from urllib.parse import parse_qs, unquote

import httpx

API = "/alfresco/api/-default-/public/alfresco/versions/1"
TICKETS = "/alfresco/api/-default-/public/authentication/versions/1/tickets"
ADMINS = "GROUP_ALFRESCO_ADMINISTRATORS"


class FakeAlfresco:
    host = "ged.essai.test"
    version = "26.3.0 (r2ba3ba1c-b2113)"

    def __init__(self) -> None:
        self.people: dict[str, dict[str, Any]] = {}
        self.passwords: dict[str, str] = {}
        self.groups: dict[str, list[str]] = {ADMINS: []}
        self.nodes: dict[str, dict[str, Any]] = {}
        self.sites: dict[str, str] = {}
        self.tickets: dict[str, str] = {}
        self.logins = 0
        self.requests: list[httpx.Request] = []
        self.saml = self.closed_proxy = self.no_share = False
        self.version_page = True
        self.clock = 0
        self.root = self.node(None, "Company Home", folder=True, inherit=False, local=[("GROUP_EVERYONE", "Consumer")])
        self.person("admin", "Administrator", "", "admin@essai.test")
        self.groups[ADMINS].append("admin")
        self.person("guest", "Guest", "", None, enabled=False)

    # ------------------------------------------------------------------ contenu de l'essai

    def person(self, name: str, first: str, last: str, email: str | None, enabled: bool = True) -> None:
        self.people[name] = {"id": name, "firstName": first, "lastName": last, "email": email, "enabled": enabled}
        self.passwords[name] = f"mdp-{name}"

    def group(self, name: str, members: Iterable[str]) -> None:
        self.groups[f"GROUP_{name}"] = list(members)

    def node(self, parent: str | None, name: str, *, folder: bool = False, content: bytes = b"",
             mime: str = "text/plain", inherit: bool = True, local: Iterable[tuple] = (), creator: str = "admin",
             kind: str | None = None, aspects: Iterable[str] = (), props: dict | None = None) -> str:  # fmt: skip
        node_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{parent}/{name}"))
        self.nodes[node_id] = {
            "id": node_id, "parent": parent, "name": name, "folder": folder, "content": content, "mime": mime,
            "inherit": inherit, "local": [(a, r, x[0] if x else "ALLOWED") for a, r, *x in local],
            "creator": creator, "kind": kind or ("cm:folder" if folder else "cm:content"),
            "aspects": list(aspects), "props": dict(props or {}), "modified": self._tick(),
        }  # fmt: skip
        return node_id

    def write(self, node_id: str, content: bytes) -> None:
        self.nodes[node_id].update(content=content, modified=self._tick())

    def _tick(self) -> str:
        self.clock += 1
        return f"2026-12-23T10:{self.clock // 60:02}:{self.clock % 60:02}.000+0000"

    # ------------------------------------------------------------------ droits, comme Alfresco

    def _aces(self, node: dict) -> tuple[list[tuple], list[tuple]]:
        inherited: list[tuple] = []
        if node["inherit"] and node["parent"]:
            up = self._aces(self.nodes[node["parent"]])
            inherited = [*up[1], *up[0]]
        return inherited, node["local"]

    def groups_of(self, person: str) -> set[str]:
        out, changed = {"GROUP_EVERYONE"}, True
        while changed:
            new = {g for g, m in self.groups.items() if person in m or out & set(m)} - out
            out |= new
            changed = bool(new)
        return out

    def reads(self, person: str, node_id: str) -> bool:
        node, mine = self.nodes[node_id], self.groups_of(person)
        if ADMINS in mine or (node["props"].get("cm:owner") or node["creator"]) == person:
            return True
        reading = ("Consumer", "Contributor", "Editor", "Collaborator", "Coordinator", "SiteConsumer", "SiteManager",
                   "Read", "Lecteur maison")  # fmt: skip
        aces = [(r, x) for part in self._aces(node) for a, r, x in part if a == person or a in mine]
        denied = any(x == "DENIED" and r in (*reading, "ReadContent") for r, x in aces)
        return not denied and any(x == "ALLOWED" and r in reading for r, x in aces)

    def _sees_rights(self, person: str, node: dict) -> bool:
        """« ReadPermissions » : un simple « Consumer » ne l'a pas."""
        mine = self.groups_of(person)
        return ADMINS in mine or any(
            a in mine | {person} and r != "Consumer" and x == "ALLOWED" for part in self._aces(node) for a, r, x in part
        )

    # ------------------------------------------------------------------ réponses

    def _entry(self, node: dict, include: str, person: str) -> dict:
        out = {
            "id": node["id"], "name": node["name"], "nodeType": node["kind"], "isFolder": node["folder"],
            "isFile": not node["folder"], "createdAt": "2026-01-05T09:00:00.000+0000", "modifiedAt": node["modified"],
            "createdByUser": {"id": node["creator"], "displayName": f"Créateur {node['creator']}"},
            "aspectNames": node["aspects"],
        }  # fmt: skip
        if node["props"]:
            out["properties"] = node["props"]
        if not node["folder"]:
            out["content"] = {"mimeType": node["mime"], "sizeInBytes": len(node["content"]), "encoding": "UTF-8"}
        if "path" in include:
            chain, up = [], node["parent"]
            while up:
                chain.insert(0, {"id": up, "name": self.nodes[up]["name"], "nodeType": self.nodes[up]["kind"]})
                up = self.nodes[up]["parent"]
            out["path"] = {"elements": chain, "isComplete": True}
        if "permissions" in include and self._sees_rights(person, node):
            up, local = ([{"authorityId": a, "name": r, "accessStatus": x} for a, r, x in part]
                         for part in self._aces(node))  # fmt: skip
            out["permissions"] = {"isInheritanceEnabled": node["inherit"], "settable": ["Consumer"]}
            if up:
                out["permissions"]["inherited"] = up
            if local:
                out["permissions"]["locallySet"] = local
        return out

    @staticmethod
    def _list(entries: list[dict], q: dict, source: dict | None = None) -> httpx.Response:
        skip, limit = int(q.get("skipCount", 0)), int(q.get("maxItems", 100))
        page = entries[skip : skip + limit]
        body: dict[str, Any] = {
            "pagination": {"count": len(page), "hasMoreItems": skip + len(page) < len(entries),
                           "totalItems": len(entries), "skipCount": skip, "maxItems": limit},
            "entries": [{"entry": e} for e in page],
        }  # fmt: skip
        if source:
            body["source"] = source
        return httpx.Response(200, json={"list": body})

    @staticmethod
    def _error(code: int) -> httpx.Response:
        headers = {"WWW-Authenticate": 'AlfTicket realm="Alfresco -default- tenant"'} if code == 401 else {}
        return httpx.Response(code, json={"error": {"statusCode": code, "briefSummary": "refus"}}, headers=headers)

    def _who(self, request: httpx.Request) -> str | None:
        value = request.headers.get("Authorization", "").removeprefix("Basic ")
        return self.tickets.get(base64.b64decode(value).decode()) if value else None

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host != self.host:
            raise httpx.ConnectError("hôte inconnu", request=request)
        path = unquote(request.url.raw_path.decode().partition("?")[0])
        q = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if path.startswith("/share/page"):
            return httpx.Response(404 if self.no_share else 302, headers={"Content-Type": "text/html"})
        if path == "/alfresco/service/api/server":
            if not self.version_page:
                return httpx.Response(404, text="<html>introuvable</html>")
            return httpx.Response(200, json={"data": {"edition": "Community", "version": self.version}})
        if path == TICKETS and request.method == "POST":
            self.logins += 1
            body = json.loads(request.content)
            name = body["userId"].lower()
            if self.saml:
                return self._error(501)
            if self.passwords.get(name) != body["password"] or not self.people[name]["enabled"]:
                return self._error(403)
            ticket = f"TICKET_{uuid.uuid5(uuid.NAMESPACE_URL, name).hex}"  # le même à chaque fois
            self.tickets[ticket] = name
            return httpx.Response(201, json={"entry": {"id": ticket, "userId": name}})
        me = self._who(request)
        if me is None:
            return self._error(401)
        if path.startswith("/alfresco/service/api/groups/"):
            if self.closed_proxy:
                return httpx.Response(404, text="<html>nginx</html>")
            group = "GROUP_" + path.split("/")[5]
            if group not in self.groups:
                return httpx.Response(404, json={"status": {"code": 404}, "message": "introuvable"})
            data = [
                {"authorityType": "GROUP" if m.startswith("GROUP_") else "USER", "fullName": m,
                 "shortName": m.removeprefix("GROUP_"), "displayName": m}
                for m in self.groups[group]
            ]  # fmt: skip
            return httpx.Response(200, json={"data": data, "paging": {"totalItems": len(data)}})
        return self._v1(path.removeprefix(API), q, me) if path.startswith(API) else self._error(404)

    def _v1(self, path: str, q: dict, me: str) -> httpx.Response:
        admin, parts = ADMINS in self.groups_of(me), path.strip("/").split("/")
        if path == "/people":
            return self._list(list(self.people.values()), q)
        if path == "/groups":
            return self._list([{"id": g} for g in self.groups], q)
        if path == "/sites":
            return self._list([{"id": s, "title": t} for s, t in self.sites.items()], q)
        if parts[0] == "people":
            name = me if parts[1] == "-me-" else parts[1].lower()
            if name not in self.people:
                return self._error(404)
            if len(parts) == 2:
                extra = {"capabilities": {"isAdmin": ADMINS in self.groups_of(name)}} if "include" in q else {}
                return httpx.Response(200, json={"entry": {**self.people[name], **extra}})
            if not admin and name != me:
                return self._error(403)
            return self._list([{"id": g} for g in sorted(self.groups_of(name))], q)
        if parts[0] == "groups":  # index absent : l'API v1 répond « aucun membre » (relevé sur un vrai serveur)
            return self._list([], q) if parts[1] in self.groups else self._error(404)
        if parts[0] != "nodes":
            return self._error(404)
        node_id = self.root if parts[1] == "-root-" else parts[1]
        for name in filter(None, q.get("relativePath", "").split("/")):
            node_id = next((n["id"] for n in self.nodes.values() if n["parent"] == node_id and n["name"] == name), "")
        if node_id not in self.nodes:
            return self._error(404)
        if not self.reads(me, node_id):
            return self._error(403)
        node, include = self.nodes[node_id], q.get("include", "")
        if len(parts) == 2:
            return httpx.Response(200, json={"entry": self._entry(node, include, me)})
        if parts[2] == "content":
            return httpx.Response(200, content=node["content"], headers={"Content-Type": node["mime"]})
        children = [n for n in self.nodes.values() if n["parent"] == node_id and self.reads(me, n["id"])]
        if "isFolder=true" in q.get("where", ""):
            children = [n for n in children if n["folder"]]
        return self._list([self._entry(n, include, me) for n in children], q,
                          self._entry(node, "", me) if q.get("includeSource") == "true" else None)  # fmt: skip

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)
