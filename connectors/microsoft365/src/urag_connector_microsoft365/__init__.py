# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Microsoft 365 : bibliothèques SharePoint et OneDrive, lecture seule (ADR-0066).

Accès « application » (flux client credentials de Microsoft Entra ID) avec les autorisations
d'application ``Sites.Read.All``, ``Files.Read.All``, ``User.Read.All`` et ``GroupMember.Read.All``.
Tous les points d'accès viennent de la documentation officielle de Microsoft Graph v1.0, rappelée
dans l'ADR ; aucun n'est déduit.

Fermé par défaut :
- seuls les sites et comptes OneDrive désignés sont lus ;
- un utilisateur ou un groupe Entra inconnu, un groupe SharePoint non associé par l'administrateur,
  un lien « tout le monde » ou une permission expirée ne donnent aucun accès ;
- droits illisibles ou aucun droit retenu ⇒ document invisible ;
- le jeton n'est envoyé qu'à ``https://graph.microsoft.com/`` (liens de reprise vérifiés), jamais à
  l'adresse de téléchargement préauthentifiée.

Configuration :
  ``tenant_id`` (GUID ou domaine), ``client_id``, ``sites`` (``hôte/chemin``, ex.
  ``entreprise.sharepoint.com/sites/Juridique``), ``drive_ids`` (bibliothèques retenues, toutes par
  défaut), ``onedrive_users`` (noms d'utilisateur principaux), ``site_groups`` (nom d'un groupe
  SharePoint → identifiant d'objet d'un groupe Entra), ``organization_links`` (``ignore`` | ``space``),
  ``include_extensions``, ``max_bytes``.
Identifiants (chiffrés) : ``{"client_secret": …}``.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import quote, urlsplit

import httpx
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AuthenticationError,
    BaseConnector,
    BrowseItem,
    Capabilities,
    Change,
    ChangeBatch,
    ConnectionReport,
    ConnectorError,
    DocumentAccess,
    DocumentRef,
    ExternalPrincipalRef,
    FetchedFile,
    NotFoundError,
    PrincipalInfo,
    PrincipalSnapshot,
    SourceDocument,
    TransientError,
    UnsupportedError,
)

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
GRAPH_ORIGIN = "https://graph.microsoft.com"
SCOPE = "https://graph.microsoft.com/.default"
SEP = "::"  # identifiant externe : {bibliothèque}::{élément}
DEFAULT_EXTENSIONS = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".rtf", ".html",
                      ".htm", ".md", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".odt", ".ods", ".odp",
                      ".msg", ".eml")  # fmt: skip
ITEM_FIELDS = "id,name,eTag,cTag,size,file,folder,deleted,createdDateTime,lastModifiedDateTime,createdBy,webUrl"
TENANT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$")
SITE_RE = re.compile(r"^(?:https?://)?([A-Za-z0-9.-]+\.[A-Za-z]{2,})(/[^?#\s]*)?/?$")
MAX_RETRY_AFTER = 30  # au-delà, on laisse le moteur réessayer plus tard

TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Microsoft Graph (httpx.MockTransport)


def _time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_site(value: str) -> tuple[str, str]:
    """``entreprise.sharepoint.com/sites/Juridique`` → (hôte, chemin relatif). Chemin vide : site racine."""
    m = SITE_RE.match(value.strip())
    if not m:
        raise UnsupportedError(f"adresse de site SharePoint invalide : {value!r}")
    return m.group(1).lower(), (m.group(2) or "").strip("/")


def split_id(external_id: str) -> tuple[str, str]:
    drive, sep, item = external_id.partition(SEP)
    if not sep or not drive or not item:
        raise NotFoundError(external_id)
    return drive, item


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        body = r.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise TransientError("réponse incomplète de Microsoft")
    return body


class Microsoft365Connector(BaseConnector):
    kind: ClassVar[str] = "microsoft365"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=True, access=True, late_check=False, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.tenant = str(config.get("tenant_id") or "").strip()
        self.client_id = str(config.get("client_id") or "").strip()
        if not TENANT_RE.match(self.tenant):
            raise UnsupportedError("identifiant du locataire Microsoft 365 manquant ou invalide")
        if not self.client_id:
            raise UnsupportedError("identifiant de l'application (client) manquant")
        self.sites = [parse_site(str(s)) for s in config.get("sites") or [] if str(s).strip()]
        self.onedrive_users = [str(u).strip() for u in config.get("onedrive_users") or [] if str(u).strip()]
        if not self.sites and not self.onedrive_users:
            raise UnsupportedError("aucun site SharePoint ni compte OneDrive désigné")
        self.drive_filter = {str(d) for d in config.get("drive_ids") or [] if str(d).strip()}
        self.site_groups = {
            str(k).strip().casefold(): str(v).strip() for k, v in (config.get("site_groups") or {}).items() if v
        }
        self.organization_links = str(config.get("organization_links") or "ignore")  # ignore | space
        self.extensions = tuple(e.lower() for e in config.get("include_extensions") or DEFAULT_EXTENSIONS)
        self.max_bytes = int(config.get("max_bytes") or 100 * 1024 * 1024)
        self._client: httpx.Client | None = None
        self._token: tuple[str, float] | None = None
        self._drives: dict[str, str] | None = None  # id → « Site · Bibliothèque »
        self._known: set[ExternalPrincipalRef] | None = None

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=60, transport=TRANSPORT, follow_redirects=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @property
    def http(self) -> httpx.Client:
        self.open()
        assert self._client is not None
        return self._client

    def _access_token(self) -> str:
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        secret = str(self.secrets.get("client_secret") or "")
        if not secret:
            raise AuthenticationError("secret client Microsoft 365 absent")
        data = {
            "client_id": self.client_id,
            "client_secret": secret,
            "scope": SCOPE,
            "grant_type": "client_credentials",
        }
        try:
            r = self.http.post(f"{LOGIN}/{quote(self.tenant)}/oauth2/v2.0/token", data=data)
        except httpx.HTTPError as e:
            raise TransientError(f"Microsoft Entra ID injoignable : {e}") from e
        if r.status_code >= 500:
            raise TransientError(f"Microsoft Entra ID indisponible ({r.status_code})")
        if r.status_code != 200:
            try:
                code = r.json().get("error", r.status_code)
            except ValueError:
                code = r.status_code
            raise AuthenticationError(f"autorisation refusée par Microsoft : {code}")
        body = _json(r)
        if not body.get("access_token"):
            raise TransientError("réponse incomplète de Microsoft Entra ID")
        self._token = (str(body["access_token"]), time.time() + int(body.get("expires_in") or 3599))
        return self._token[0]

    def _request(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        if not url.startswith(f"{GRAPH_ORIGIN}/"):
            raise ConnectorError("adresse hors de Microsoft Graph refusée")  # le jeton ne part jamais ailleurs
        headers = {"Authorization": f"Bearer {self._access_token()}", "Accept": "application/json"}
        for attempt in range(2):
            try:
                r = self.http.get(url, params=params, headers=headers)
            except httpx.HTTPError as e:
                raise TransientError(f"Microsoft Graph injoignable : {e}") from e
            if r.status_code == 429 and attempt == 0:
                wait = r.headers.get("Retry-After", "")
                if wait.isdigit() and int(wait) <= MAX_RETRY_AFTER:
                    time.sleep(int(wait))
                    continue
            return r
        return r

    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        r = self._request(url, params)
        if r.status_code == 200:
            return _json(r)
        self._raise(r)

    @staticmethod
    def _raise(r: httpx.Response) -> None:
        try:
            error = r.json().get("error", {})
            code = error.get("code", "") if isinstance(error, dict) else str(error)
            message = error.get("message", "") if isinstance(error, dict) else ""
        except ValueError:
            code, message = "", r.text[:200]
        if r.status_code == 401:
            raise AuthenticationError("jeton Microsoft Graph refusé")
        if r.status_code == 429 or r.status_code >= 500:
            raise TransientError(f"Microsoft Graph occupé ({r.status_code} {code})".strip())
        if r.status_code == 404:
            raise NotFoundError(message or "élément introuvable")
        if r.status_code == 403:
            raise AccessDeniedError(message or code or "accès refusé par Microsoft Graph")
        raise ConnectorError(f"erreur Microsoft Graph {r.status_code} {code} {message}".strip())

    def _pages(self, url: str, params: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        page = self._get(url, params)
        while True:
            yield from page.get("value", []) or []
            following = page.get("@odata.nextLink")
            if not following:
                return
            page = self._get(following)

    # ------------------------------------------------------------------ bibliothèques

    def drives(self) -> dict[str, str]:
        """Bibliothèques lues : celles des sites désignés (filtrées par ``drive_ids``) et les OneDrive."""
        if self._drives is not None:
            return self._drives
        found: dict[str, str] = {}
        for host, path in self.sites:
            site_url = f"{GRAPH}/sites/{host}:/{quote(path)}" if path else f"{GRAPH}/sites/{host}"
            try:
                site = self._get(site_url, {"$select": "id,displayName,webUrl"})
            except NotFoundError as e:
                raise AccessDeniedError(f"site SharePoint introuvable : {host}/{path}") from e
            name = site.get("displayName") or path or host
            for d in self._pages(f"{GRAPH}/sites/{quote(site['id'], safe=',')}/drives", {"$select": "id,name"}):
                if not self.drive_filter or d["id"] in self.drive_filter:
                    found[d["id"]] = f"{name} · {d.get('name') or 'Documents'}"
        for upn in self.onedrive_users:
            try:
                for d in self._pages(f"{GRAPH}/users/{quote(upn)}/drives", {"$select": "id,name"}):
                    found[d["id"]] = f"OneDrive · {upn}"
            except NotFoundError as e:
                raise AccessDeniedError(f"OneDrive introuvable pour {upn}") from e
        self._drives = found
        return found

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        return [BrowseItem(i, n, "container") for i, n in self.drives().items()]

    # ------------------------------------------------------------------ documents

    def _wanted(self, item: dict[str, Any]) -> bool:
        if "deleted" in item or "folder" in item or "file" not in item:
            return False
        return Path(item.get("name", "")).suffix.lower() in self.extensions

    def _document(self, drive_id: str, item: dict[str, Any]) -> SourceDocument:
        name = item.get("name") or item["id"]
        file = item.get("file") or {}
        hashes = file.get("hashes") or {}
        version = hashes.get("quickXorHash") or item.get("cTag") or item.get("eTag") or item.get("lastModifiedDateTime")
        author = ((item.get("createdBy") or {}).get("user") or {}).get("displayName")
        return SourceDocument(
            ref=DocumentRef(f"{drive_id}{SEP}{item['id']}", str(version or "0")),
            title=Path(name).stem,
            filename=name,
            extension=Path(name).suffix.lstrip(".").lower() or None,
            mime_type=file.get("mimeType"),
            size_bytes=int(item["size"]) if item.get("size") is not None else None,
            created_at=_time(item.get("createdDateTime")),
            modified_at=_time(item.get("lastModifiedDateTime")),
            author=author,
            location=(self._drives or {}).get(drive_id),
            source_metadata={"driveId": drive_id, "id": item["id"], "webUrl": item.get("webUrl")},
        )

    def _delta(self, drive_id: str) -> Iterator[dict[str, Any]]:
        """Énumération complète d'une bibliothèque (journal ``delta`` sans jeton), jusqu'au lien final."""
        page = self._get(f"{GRAPH}/drives/{quote(drive_id)}/root/delta", {"$select": ITEM_FIELDS})
        while True:
            yield from page.get("value", []) or []
            following = page.get("@odata.nextLink")
            if not following:
                if not page.get("@odata.deltaLink"):
                    # Ni page suivante ni lien final : liste peut-être interrompue, jamais appliquée.
                    raise TransientError("liste SharePoint incomplète : nouvelle tentative plus tard")
                return
            page = self._get(following)

    def list_documents(self) -> Iterator[SourceDocument]:
        for drive_id in self.drives():
            for item in self._delta(drive_id):
                if self._wanted(item):
                    yield self._document(drive_id, item)

    def test_connection(self) -> ConnectionReport:
        try:
            self._access_token()
            drives = self.drives()
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        if not drives:
            return ConnectionReport(False, "aucune bibliothèque de documents trouvée dans les sites désignés")
        return ConnectionReport(
            True,
            f"Connexion à Microsoft 365 réussie ({', '.join(sorted(drives.values()))})",
            {"bibliotheques": len(drives)},
        )

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        drive_id, item_id = split_id(ref.external_id)
        base = f"{GRAPH}/drives/{quote(drive_id)}/items/{quote(item_id)}"
        item = self._get(base, {"$select": ITEM_FIELDS})
        if "deleted" in item or "file" not in item:
            raise NotFoundError(ref.external_id)
        if item.get("size") and int(item["size"]) > self.max_bytes:
            raise UnsupportedError("fichier trop volumineux")
        r = self._request(f"{base}/content")
        if r.status_code not in (301, 302, 303, 307, 308):
            if r.status_code == 200:
                raise ConnectorError("réponse de téléchargement inattendue (redirection attendue)")
            self._raise(r)
        location = r.headers.get("Location", "")
        if urlsplit(location).scheme != "https":
            raise ConnectorError("adresse de téléchargement non sécurisée refusée")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"content{Path(item.get('name', '')).suffix.lower()}"
        written = 0
        try:  # adresse préauthentifiée et éphémère : surtout pas de jeton (documentation Microsoft)
            with self.http.stream("GET", location) as resp:
                if resp.status_code != 200:
                    resp.read()
                    self._raise(resp)
                with dest.open("wb") as out:
                    for chunk in resp.iter_bytes():
                        written += len(chunk)
                        if written > self.max_bytes:
                            raise UnsupportedError("fichier trop volumineux")
                        out.write(chunk)
        except httpx.HTTPError as e:
            raise TransientError(f"téléchargement interrompu : {e}") from e
        return FetchedFile(dest, (item.get("file") or {}).get("mimeType"), written)

    # ------------------------------------------------------------------ changements

    def current_cursor(self) -> dict[str, Any]:
        links: dict[str, str] = {}
        for drive_id in self.drives():
            page = self._get(f"{GRAPH}/drives/{quote(drive_id)}/root/delta", {"token": "latest"})
            link = page.get("@odata.deltaLink")
            if not link:
                raise TransientError("jeton de changements SharePoint indisponible")
            links[drive_id] = link
        return {"links": links}

    def list_changes(self, cursor) -> ChangeBatch:
        links = dict((cursor or {}).get("links") or {})
        drives = self.drives()
        if not links:
            return ChangeBatch((), self.current_cursor(), complete=True)
        for drive_id in drives:  # bibliothèque ajoutée au périmètre : suivie à partir de maintenant
            if drive_id not in links:
                page = self._get(f"{GRAPH}/drives/{quote(drive_id)}/root/delta", {"token": "latest"})
                links[drive_id] = page.get("@odata.deltaLink", "")
        changes: list[Change] = []
        more = False
        for drive_id, link in list(links.items()):
            if drive_id not in drives:
                links.pop(drive_id)
                continue
            r = self._request(link)
            if r.status_code == 410:  # jeton trop ancien : Microsoft fournit une nouvelle énumération
                restart = r.headers.get("Location", "")
                if not restart.startswith(f"{GRAPH_ORIGIN}/"):
                    restart = f"{GRAPH}/drives/{quote(drive_id)}/root/delta"
                links[drive_id], more = restart, True
                continue
            if r.status_code != 200:
                self._raise(r)
            page = _json(r)
            for item in page.get("value", []) or []:
                ref = DocumentRef(f"{drive_id}{SEP}{item['id']}")
                if "folder" in item:
                    continue
                if self._wanted(item):
                    doc = self._document(drive_id, item)
                    changes.append(Change("upsert", doc.ref, doc))
                else:
                    changes.append(Change("delete", ref))
            if page.get("@odata.nextLink"):
                links[drive_id], more = page["@odata.nextLink"], True
            elif page.get("@odata.deltaLink"):
                links[drive_id] = page["@odata.deltaLink"]
            else:
                raise TransientError("journal SharePoint incomplet : nouvelle tentative plus tard")
        return ChangeBatch(tuple(changes), {"links": links}, complete=not more)

    # ------------------------------------------------------------------ identités et droits

    def list_principals(self) -> PrincipalSnapshot:
        info: dict[ExternalPrincipalRef, PrincipalInfo] = {}
        params = {"$select": "id,displayName,userPrincipalName,mail,accountEnabled", "$top": 999}
        for u in self._pages(f"{GRAPH}/users", params):
            if u.get("accountEnabled") is False:
                continue
            ref = ExternalPrincipalRef("user", u["id"])
            email = (u.get("mail") or u.get("userPrincipalName") or "").lower() or None
            info[ref] = PrincipalInfo(u.get("displayName"), u.get("userPrincipalName"), email)
        memberships: list[tuple[ExternalPrincipalRef, ExternalPrincipalRef]] = []
        for g in self._pages(f"{GRAPH}/groups", {"$select": "id,displayName,mail", "$top": 999}):
            group = ExternalPrincipalRef("group", g["id"])
            info[group] = PrincipalInfo(g.get("displayName"), None, (g.get("mail") or "").lower() or None)
            members = f"{GRAPH}/groups/{quote(g['id'])}/transitiveMembers"
            for m in self._pages(members, {"$select": "id", "$top": 999}):
                member = ExternalPrincipalRef("user", m.get("id", ""))
                if m.get("@odata.type") == "#microsoft.graph.user" and member in info:
                    memberships.append((group, member))
        self._known = set(info)
        return PrincipalSnapshot(tuple(info), tuple(memberships), info)

    def _identities(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        found = [p["grantedToV2"]] if isinstance(p.get("grantedToV2"), dict) else []
        found += [x for x in p.get("grantedToIdentitiesV2") or [] if isinstance(x, dict)]
        return found

    def _entries(self, perms: list[dict[str, Any]], known: set[ExternalPrincipalRef]) -> tuple[list, list[str]]:
        entries: list[AccessEntry] = []
        ignored: list[str] = []
        now = datetime.now(UTC)
        for p in perms:
            expires = _time(p.get("expirationDateTime"))
            if expires is not None and expires.year > 1 and expires < now:
                ignored.append("permission expirée")
                continue
            scope = str((p.get("link") or {}).get("scope") or "")
            if scope == "anonymous":
                ignored.append("lien « tout le monde »")
                continue
            if scope == "organization":
                if self.organization_links == "space":
                    entries.append(AccessEntry("space"))
                else:
                    ignored.append("lien « organisation »")
                continue
            for ident in self._identities(p):
                principal = None
                if (ident.get("user") or {}).get("id"):
                    principal = ExternalPrincipalRef("user", ident["user"]["id"])
                elif (ident.get("group") or {}).get("id"):
                    principal = ExternalPrincipalRef("group", ident["group"]["id"])
                else:
                    sp = ident.get("sharePointGroup") or ident.get("siteGroup")
                    if isinstance(sp, dict):
                        mapped = self.site_groups.get(str(sp.get("displayName") or "").casefold())
                        if mapped:
                            principal = ExternalPrincipalRef("group", mapped)
                        else:
                            ignored.append(f"groupe SharePoint non associé : {sp.get('displayName')}")
                            continue
                if principal is None:
                    ignored.append("identité non reconnue")
                elif principal in known:
                    entries.append(AccessEntry(principal))
                else:
                    ignored.append(principal.external_id)
        return list(dict.fromkeys(entries)), ignored

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self._known is None:
            self.list_principals()
        known = self._known or set()
        result = []
        for ref in refs:
            try:
                drive_id, item_id = split_id(ref.external_id)
                perms = list(self._pages(f"{GRAPH}/drives/{quote(drive_id)}/items/{quote(item_id)}/permissions"))
            except (AccessDeniedError, NotFoundError) as e:
                result.append(DocumentAccess(ref, (), False, f"droits illisibles : {e}"))
                continue
            entries, ignored = self._entries(perms, known)
            reason = None if entries else ("aucun droit lisible" if not perms else "aucun droit retenu")
            result.append(
                DocumentAccess(ref, tuple(entries), bool(entries), reason, {"permissions": perms, "ignorees": ignored})
            )
        return result


__all__ = ["Microsoft365Connector", "parse_site", "split_id"]
