# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Notion : pages et sous-pages partagées avec une intégration interne, lecture seule (ADR-0068).

Tout vient de la documentation officielle de l'API Notion (developers.notion.com), rappelée dans
l'ADR ; rien n'est déduit :

- authentification ``Authorization: Bearer <jeton>`` et en-tête ``Notion-Version`` obligatoire ;
- ``GET /v1/pages/{id}`` (titre = propriété de type ``title``, ``url``, ``in_trash``) ;
- ``GET /v1/blocks/{id}/children`` : un seul niveau, pagination ``start_cursor`` / ``has_more`` /
  ``next_cursor``, récursion sur ``has_children`` ;
- ``POST /v1/search`` (filtre ``page``) : seulement pour retrouver l'adresse et la date des pages ; la
  documentation précise que la recherche n'est **pas** un inventaire complet, l'inventaire est donc
  le parcours des pages racines désignées ;
- 429 / 529 avec ``Retry-After`` en secondes ; 5xx réessayés seulement pour les lectures ``GET``.

Ce que la documentation ne garantit pas n'est pas supposé : l'identifiant d'un bloc ``child_page``
n'est jamais traité comme celui d'une page (sa page est lue par les enfants de ce bloc), et la date
de modification d'une page n'est pas tenue pour un signal de changement : la version d'un document
est l'empreinte de son texte.

Droits : l'API ne publie aucun droit de partage par page. Une intégration ne lit que ce qu'on lui a
explicitement partagé ; Ragoria ouvre ces pages aux personnes autorisées sur l'espace **seulement**
si l'administrateur coche « hériter de l'espace » (fermé par défaut, comme un dossier local).

Touche propre à Ragoria (ADR-0068) : un **bloc synchronisé** Notion, répété dans plusieurs pages,
n'est indexé qu'une fois, dans la page qui porte l'original ; ses copies renvoient à cette page.
Les réponses ne citent donc pas cinq fois le même passage.

Configuration : ``root_pages`` (adresses ou identifiants de pages), ``max_pages`` (5 000),
``max_depth`` (profondeur d'imbrication des blocs, 25). Identifiants (chiffrés) : ``{"token": …}``.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

import httpx
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AuthenticationError,
    BaseConnector,
    BrowseItem,
    Capabilities,
    ChangeBatch,
    ConnectionReport,
    ConnectorError,
    DocumentAccess,
    DocumentRef,
    FetchedFile,
    NotFoundError,
    SourceDocument,
    TransientError,
    UnsupportedError,
    memoire,
    relais,
)

API = "https://api.notion.com/v1"
ORIGIN = "https://api.notion.com/"
VERSION = "2026-12-01"  # dernière version documentée (en-tête obligatoire)
PAGE_SIZE = 100  # « Most list endpoints default to 100 and accept values from 1 to 100 »
MAX_RETRY_AFTER = 30
ID_RE = re.compile(r"([0-9a-fA-F]{8})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{12})")

TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Notion (httpx.MockTransport)

TEXT_BLOCKS = {
    "paragraph": "",
    "heading_1": "# ",
    "heading_2": "## ",
    "heading_3": "### ",
    "heading_4": "#### ",
    "bulleted_list_item": "- ",
    "numbered_list_item": "1. ",
    "toggle": "",
    "quote": "> ",
    "callout": "",
}


def page_id(value: str) -> str:
    """Identifiant de page Notion (avec ou sans tirets, ou au bout d'une adresse copiée) → forme UUID.
    Seul le dernier identifiant de 32 caractères hexadécimaux compte ; l'API le confirme ensuite."""
    matches = ID_RE.findall(str(value).strip())
    if not matches:
        raise UnsupportedError(f"page Notion invalide : {value!r} (adresse ou identifiant attendu)")
    return "-".join(matches[-1]).lower()


def _time(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _plain(rich: list[dict[str, Any]] | None) -> str:
    return "".join(str(r.get("plain_text") or "") for r in rich or [])


def _title(page: dict[str, Any]) -> str:
    for prop in (page.get("properties") or {}).values():
        if isinstance(prop, dict) and prop.get("type") == "title":
            return _plain(prop.get("title")).strip()
    return ""


@dataclass
class _Page:
    id: str
    title: str
    path: tuple[str, ...]
    lines: list[str] = field(default_factory=list)
    url: str | None = None
    created: datetime | None = None
    edited: datetime | None = None


@dataclass
class _Scan:
    pages: dict[str, _Page]
    order: list[str]
    synced_copies: int = 0  # copies de blocs synchronisés renvoyées à l'original
    databases: int = 0  # bases de données rencontrées, non lues
    truncated: bool = False


class NotionConnector(BaseConnector):
    kind: ClassVar[str] = "notion"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        roots = [str(r) for r in config.get("root_pages") or [] if str(r).strip()]
        if not roots:
            raise UnsupportedError("aucune page Notion désignée (pages racines)")
        self.roots = list(dict.fromkeys(page_id(r) for r in roots))
        self.max_pages = int(config.get("max_pages") or 5000)
        self.max_depth = int(config.get("max_depth") or 25)
        self._client: httpx.Client | None = None
        self._scan: _Scan | None = None

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=60, transport=TRANSPORT, follow_redirects=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
        self._scan = None

    def _request(self, method: str, path: str, *, params=None, json=None) -> Any:
        url = f"{API}{path}"
        if not url.startswith(ORIGIN):
            raise ConnectorError("adresse hors de l'API Notion refusée")  # le jeton ne part jamais ailleurs
        by_relay = bool(self.secrets.get("relais"))  # relié en un clic (ADR-0096)
        token = relais.token(self) if by_relay else str(self.secrets.get("token") or "")
        if not token:
            raise AuthenticationError("jeton d'intégration Notion absent")
        headers = {"Authorization": f"Bearer {token}", "Notion-Version": VERSION, "Accept": "application/json"}
        self.open()
        assert self._client is not None
        for attempt in range(4):
            try:
                r = self._client.request(method, url, params=params, json=json, headers=headers)
            except httpx.HTTPError as e:
                raise TransientError(f"Notion injoignable : {e}") from e
            last = attempt == 3
            if r.status_code == 401 and by_relay:
                by_relay, token = False, relais.token(self, stale=token)  # jeton expiré : renouvelé une fois
                headers["Authorization"] = f"Bearer {token}"
                continue
            if r.status_code in (429, 529) and not last:
                wait = r.headers.get("Retry-After", "")
                if wait.isdigit() and int(wait) <= MAX_RETRY_AFTER:
                    time.sleep(int(wait))
                    continue
            elif r.status_code in (500, 502, 503, 504) and method == "GET" and attempt == 0:
                continue  # lecture idempotente : une seule nouvelle tentative (documentation Notion)
            break
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                raise TransientError("réponse incomplète de Notion") from None
        self._raise(r)

    @staticmethod
    def _raise(r: httpx.Response) -> None:
        try:
            body = r.json()
            code, message = str(body.get("code") or ""), str(body.get("message") or "")
        except ValueError:
            code, message = "", ""
        if r.status_code == 401:
            raise AuthenticationError("jeton d'intégration Notion refusé")
        if r.status_code in (429, 529) or r.status_code >= 500:
            raise TransientError(f"Notion occupé ({r.status_code} {code})".strip())
        if r.status_code == 404:
            raise NotFoundError(message or "page introuvable ou non partagée avec l'intégration")
        if r.status_code == 403:
            raise AccessDeniedError(message or code or "accès refusé par Notion")
        raise ConnectorError(f"erreur Notion {r.status_code} {code} {message}".strip())

    def _children(self, block_id: str) -> Iterator[dict[str, Any]]:
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"page_size": PAGE_SIZE}
            if cursor:
                params["start_cursor"] = cursor
            body = self._request("GET", f"/blocks/{block_id}/children", params=params)
            yield from body.get("results") or []
            if not body.get("has_more"):
                return
            cursor = body.get("next_cursor")
            if not cursor:  # « encore » sans curseur : liste peut-être tronquée, jamais appliquée
                raise TransientError("liste Notion incomplète : nouvelle tentative plus tard")

    def _root(self, pid: str) -> dict[str, Any]:
        try:
            return self._request("GET", f"/pages/{pid}")
        except NotFoundError as e:
            raise AccessDeniedError(f"page Notion {pid} introuvable ou non partagée avec l'intégration") from e

    # ------------------------------------------------------------------ parcours

    def _render(self, block_id: str, page: _Page, scan: _Scan, depth: int, pending: list) -> None:
        if depth > self.max_depth:
            scan.truncated = True
            return
        for b in self._children(block_id):
            kind = b.get("type")
            data = (b.get(kind) or {}) if isinstance(kind, str) else {}
            if kind == "child_page":
                sub_title = str(data.get("title") or "").strip() or "Sans titre"
                page.lines.append(f"Sous-page : {sub_title}")
                self._visit(b["id"], sub_title, (*page.path, page.title), scan, pending, created=b.get("created_time"))
                continue
            if kind == "child_database":
                scan.databases += 1
                continue
            if kind == "synced_block":
                origin = (data.get("synced_from") or {}).get("block_id") if data.get("synced_from") else None
                if origin:  # copie : remplacée par un renvoi, ou par son texte si l'original est hors d'atteinte
                    marker = f"\x00synced:{origin}:{b['id']}"
                    page.lines.append(marker)
                    pending.append((page.id, origin, b["id"], depth))
                    continue
                page.lines.append(f"\x00origin:{b['id']}")
            elif kind in TEXT_BLOCKS:
                text = _plain(data.get("rich_text")).strip()
                if text:
                    page.lines.append(TEXT_BLOCKS[kind] + text)
            elif kind == "to_do":
                text = _plain(data.get("rich_text")).strip()
                if text:
                    page.lines.append(("- [x] " if data.get("checked") else "- [ ] ") + text)
            elif kind == "code":
                text = _plain(data.get("rich_text"))
                if text.strip():
                    page.lines.append(f"```\n{text}\n```")
            if b.get("has_children") and kind not in ("child_page", "child_database"):
                self._render(b["id"], page, scan, depth + 1, pending)

    def _visit(self, block_id: str, title: str, path: tuple[str, ...], scan: _Scan, pending: list, **meta) -> None:
        if block_id in scan.pages:
            return
        if len(scan.pages) >= self.max_pages:
            scan.truncated = True
            return
        page = _Page(block_id, title, path, created=_time(meta.get("created")), url=meta.get("url"))
        page.edited = _time(meta.get("edited"))
        scan.pages[block_id] = page
        scan.order.append(block_id)
        self._render(block_id, page, scan, 0, pending)

    def scan(self) -> _Scan:
        """Parcourt une fois, pendant la session, les pages racines et leurs sous-pages."""
        if self._scan is not None:
            return self._scan
        scan = _Scan({}, [])
        pending: list[tuple[str, str, str, int]] = []
        for pid in self.roots:
            root = self._root(pid)
            if root.get("in_trash"):
                continue
            title = _title(root) or "Sans titre"
            self._visit(pid, title, (), scan, pending, url=root.get("url"), created=root.get("created_time"),
                        edited=root.get("last_edited_time"))  # fmt: skip
        self._resolve_synced(scan, pending)
        self._enrich(scan)
        self._scan, self.truncated = scan, scan.truncated
        memoire.keep(self._memory_key(), {pid: self._text(scan.pages[pid]) for pid in scan.order})
        return scan

    def _memory_key(self) -> str | None:
        return memoire.key_of(self.kind, self.config, self.secrets)

    def _resolve_synced(self, scan: _Scan, pending: list[tuple[str, str, str, int]]) -> None:
        """Chaque bloc synchronisé n'est indexé qu'une fois : dans la page de l'original s'il a été lu,
        sinon dans la première page qui en porte une copie (lue par les enfants de cette copie)."""
        home: dict[str, str] = {}
        for pid in scan.order:
            for line in scan.pages[pid].lines:
                if line.startswith("\x00origin:"):
                    home.setdefault(line.split(":", 1)[1], pid)
        replacement: dict[str, list[str]] = {}
        for pid, origin, copy_id, depth in pending:
            marker = f"\x00synced:{origin}:{copy_id}"
            if origin in home and home[origin] != pid:
                scan.synced_copies += 1
                where = scan.pages[home[origin]].title
                replacement[marker] = [f"(Contenu synchronisé : indexé une seule fois, dans « {where} ».)"]
                continue
            if origin in home:  # copie dans la page même de l'original : rien à répéter
                scan.synced_copies += 1
                replacement[marker] = []
                continue
            holder = scan.pages[pid]
            inner = _Page(pid, holder.title, holder.path)
            try:
                self._render(copy_id, inner, scan, depth + 1, [])
            except (NotFoundError, AccessDeniedError):
                replacement[marker] = ["(Contenu synchronisé non accessible à l'intégration.)"]
                continue
            home[origin] = pid
            replacement[marker] = inner.lines
        for page in scan.pages.values():
            lines: list[str] = []
            for line in page.lines:
                lines.extend(replacement.get(line, []) if line.startswith("\x00synced:") else [line])
            page.lines = [x for x in lines if not x.startswith("\x00")]  # marqueurs internes, jamais indexés

    def _enrich(self, scan: _Scan) -> None:
        """Adresse et date des pages que la recherche Notion connaît (par identifiant identique
        seulement) ; la recherche n'étant pas un inventaire complet, une page absente garde ``None``."""
        body: dict[str, Any] = {"filter": {"property": "object", "value": "page"}, "page_size": PAGE_SIZE}
        seen = 0
        while seen < self.max_pages:
            try:
                res = self._request("POST", "/search", json=body)
            except (TransientError, AccessDeniedError):
                return  # enrichissement facultatif : jamais bloquant
            for p in res.get("results") or []:
                page = scan.pages.get(str(p.get("id") or ""))
                if page is not None:
                    page.url = page.url or p.get("url")
                    page.edited = page.edited or _time(p.get("last_edited_time"))
                seen += 1
            if not res.get("has_more") or not res.get("next_cursor"):
                return
            body["start_cursor"] = res["next_cursor"]

    # ------------------------------------------------------------------ documents

    def _text(self, page: _Page) -> str:
        return f"# {page.title}\n\n" + "\n\n".join(page.lines) + "\n"

    def _document(self, page: _Page) -> SourceDocument:
        text = self._text(page)
        version = memoire.version_of(text)
        return SourceDocument(
            ref=DocumentRef(page.id, version),
            title=page.title,
            filename=f"{page.title[:120]}.md",
            extension="md",
            mime_type="text/markdown",
            size_bytes=len(text.encode()),
            created_at=page.created,
            modified_at=page.edited,
            location=" › ".join(page.path) or None,
            source_metadata={"id": page.id, "url": page.url},
            content_hash=version,
        )

    def list_documents(self) -> Iterator[SourceDocument]:
        scan = self.scan()
        for pid in scan.order:
            yield self._document(scan.pages[pid])

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        text = memoire.recall(self._memory_key(), ref.external_id, ref.version) if self._scan is None else None
        if text is None:
            page = self.scan().pages.get(ref.external_id)
            if page is None:
                raise NotFoundError(ref.external_id)
            text = self._text(page)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "page.md"
        dest.write_text(text, encoding="utf-8")
        return FetchedFile(dest, "text/markdown", dest.stat().st_size)

    def external_link(self, ref: DocumentRef) -> str | None:
        page = (self._scan.pages if self._scan else {}).get(ref.external_id)
        if page is not None and page.url:
            return page.url
        try:  # une seule lecture, celle de la page : jamais tout l'espace pour ouvrir un document
            return self._root(page_id(ref.external_id)).get("url")
        except ConnectorError:
            return None

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("Notion n'a pas de journal de changements : comparaison complète")

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        return [BrowseItem(pid, _title(self._root(pid)) or pid, "container") for pid in self.roots]

    def test_connection(self) -> ConnectionReport:
        try:
            titles = [_title(self._root(pid)) or "Sans titre" for pid in self.roots]
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        n = len(titles)
        return ConnectionReport(
            True,
            f"Connexion à Notion réussie : {n} page{'s' if n > 1 else ''} racine{'s' if n > 1 else ''} "
            f"({', '.join(titles)})",
            {"pages_racines": n},
        )

    def scan_report(self) -> dict[str, Any]:
        scan = self.scan()
        return {"pages": len(scan.pages), "copies_synchronisees": scan.synced_copies,
                "bases_non_lues": scan.databases, "tronque": scan.truncated}  # fmt: skip

    # ------------------------------------------------------------------ droits

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        # Aucun droit par page dans l'API Notion : l'espace seulement, et seulement si l'administrateur
        # l'a ouvert (inherit_space_access) ; sinon, personne.
        return [
            DocumentAccess(r, (AccessEntry("space"),), True, None, {"regle": "pages partagées avec l'intégration"})
            for r in refs
        ]
