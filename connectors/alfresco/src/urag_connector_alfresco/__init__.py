# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Alfresco Content Services, éditions Community et Enterprise, en lecture seule (ADR-0113).

Source : API REST v1 publique d'Alfresco (5.2 et suivantes), telle que la décrivent les définitions
``alfresco-core.yaml`` et ``alfresco-auth.yaml`` de api-explorer.alfresco.com, et telle que répondent de
vrais serveurs 26.3 et 7.4 (``docs/reports/ALFRESCO.md``) :

- connexion : ``POST /tickets`` une fois, puis ``Authorization: Basic base64(ticket)``. Le mot de passe ne
  repart pas à chaque demande. Alfresco donne **le même** ticket à toutes les fenêtres d'une personne :
  le supprimer la déconnecterait de son propre Alfresco. Ragoria ne le supprime donc jamais ;
- parcours : ``GET /nodes/{id}/children?include=path,permissions,…`` dossier par dossier. Rien ne dépend du
  moteur de recherche d'Alfresco (Solr ou Elasticsearch), souvent absent ou en retard ;
- contenu : ``GET /nodes/{id}/content`` ;
- droits : ``permissions.inherited`` et ``permissions.locallySet`` de chaque document. Ce que chaque rôle
  ouvre ou ferme a été mesuré sur un vrai serveur, compte par compte : voir ``READ_ROLES`` et
  ``HARMLESS_DENIALS``. Le propriétaire (``cm:owner``, sinon le créateur) lit toujours, les administrateurs
  d'Alfresco aussi ; un refus l'emporte (``security.anyDenyDenies``) ;
- personnes et groupes : ``GET /people`` et ``/service/api/groups/{nom}/children``. L'API v1 des membres
  dépend, elle, de l'index : voir ``_children`` ;
- à la question, les droits de la personne sont relus dans Alfresco (``late_check``).

Un rôle ajouté par une extension du client n'ouvre rien tant qu'il n'est pas déclaré (``read_roles``) :
Ragoria montre moins, jamais plus.

Configuration : ``url`` (adresse du dépôt, terminée par ``/alfresco``), ``username``, ``folder``
(facultatif, par exemple ``Sites/rh/documentLibrary``), ``front_url`` (adresse de Share, pour ouvrir un
document), ``read_roles``, ``include_extensions``, ``max_size_bytes``, ``certificate``
(certificat interne accepté, ADR-0114). Identifiants : ``{"password": …}``.
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import posixpath
import re
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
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
from urag_connectors_base.net import CERTIFICATE_CHANGED, certificate_refused, inside, trust

TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Alfresco (httpx.MockTransport)
USER_AGENT = "Ragoria"
API = "/api/-default-/public/alfresco/versions/1"
TICKETS = "/api/-default-/public/authentication/versions/1/tickets"
PAGE = 1000
INCLUDE = "path,permissions,properties,aspectNames"

EXTENSIONS = (
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".ods", ".odp", ".txt", ".csv", ".rtf",
    ".html", ".htm", ".md", ".eml", ".png", ".jpg", ".jpeg", ".tif", ".tiff",
)  # fmt: skip
# Beaucoup de documents d'une GED n'ont pas d'extension dans leur nom : le type déclaré la donne.
BY_TYPE = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
    "application/vnd.oasis.opendocument.presentation": ".odp",
    "application/rtf": ".rtf",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "text/html": ".html",
    "text/markdown": ".md",
    "message/rfc822": ".eml",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/tiff": ".tif",
}

# Rôles accordés qui laissent lire le contenu, et refus qui n'empêchent pas de le lire : table relevée
# rôle par rôle sur un vrai Alfresco (docs/reports/ALFRESCO.md), conforme à permissionDefinitions.xml.
READ_ROLES = frozenset(
    {"Consumer", "Contributor", "Editor", "Collaborator", "Coordinator", "Administrator", "RecordAdministrator",
     "SiteConsumer", "SiteContributor", "SiteCollaborator", "SiteManager", "All", "FullControl", "Read"}
)  # fmt: skip
HARMLESS_DENIALS = frozenset(
    {"ReadChildren", "Write", "WriteProperties", "WriteContent", "Delete", "DeleteNode", "DeleteChildren",
     "AddChildren", "CreateChildren", "LinkChildren", "Execute", "ExecuteContent", "ReadPermissions",
     "ChangePermissions", "TakeOwnership", "SetOwner", "CheckOut", "CheckIn", "CancelCheckOut", "Lock", "Unlock",
     "ReadAssociations", "CreateAssociations", "DeleteAssociations"}
)  # fmt: skip
EVERYONE = "GROUP_EVERYONE"
ADMINISTRATORS = "GROUP_ALFRESCO_ADMINISTRATORS"

# Dossier technique créé par Alfresco à l'installation (modèles, scripts, gabarits de courriel) : son nom
# dépend de la langue du serveur (alfresco/messages/bootstrap-spaces_*.properties, spaces.dictionary.name).
DICTIONARY = frozenset(
    x.casefold()
    for x in ("Data Dictionary", "Dictionnaire de données", "Diccionario de datos", "Datenverzeichnis",
              "Dizionario dati", "Dicionário de dados", "Dataordbog", "Dataordbok", "Datový adresář",
              "Słownik danych", "Tietosanasto", "Словарь данных", "データディクショナリ", "数据字典")
)  # fmt: skip
SKIPPED_ASPECTS = frozenset({"cm:workingcopy", "sys:hidden"})  # copie de travail en cours, fichier système
IGNORED = re.compile(r"^(\.|~\$|\._|thumbs\.db$|desktop\.ini$)|(\.tmp|\.part)$", re.IGNORECASE)
NODE_ID = re.compile(r"^[0-9a-fA-F-]{36}$")
FRONTS = re.compile(r"/(?:share|alfresco|workspace|content-app|aca|adw)(?:[/?#]|$)", re.IGNORECASE)

# Tickets en mémoire seulement, par compte : une question ne rouvre pas de session à chaque fois.
_TICKETS: dict[str, tuple[str, float]] = {}
_LOCK = threading.Lock()
TICKET_S = 1800


def make_client(certificate: str = "") -> httpx.Client:
    # Aucune redirection suivie : un serveur ne peut pas renvoyer Ragoria vers une autre adresse.
    return httpx.Client(
        timeout=60,
        transport=TRANSPORT,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
        verify=trust(certificate),
    )


def guard(url: str) -> None:
    """Un administrateur peut viser son réseau local, jamais l'adresse de métadonnées d'un hébergeur ; et un
    mot de passe ne traverse pas Internet sans chiffrement."""
    if TRANSPORT is not None:
        return
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    try:
        local = inside(parts.hostname or "", parts.port or (443 if secure else 80))
    except TransientError:
        if secure:  # nom connu du seul relais d'entreprise : la connexion dira ce qu'il en est
            return
        raise
    if not secure and not local:
        raise UnsupportedError(
            "cet Alfresco répond sur Internet sans chiffrement (http) : le mot de passe voyagerait en clair. "
            "Donnez son adresse https, ou celle du réseau interne"
        )


def candidates(value: str) -> list[str]:
    """Adresse collée depuis le navigateur → adresses possibles du dépôt, la plus sûre d'abord."""
    raw = value.strip()
    given = "://" in raw
    parts = urlsplit(raw if given else f"https://{raw}")
    try:
        ok = parts.scheme in ("http", "https") and bool(parts.hostname) and not parts.username and (parts.port or 1) > 0
    except ValueError:
        ok = False
    if not ok:
        raise UnsupportedError("adresse invalide (exemple : https://ged.entreprise.bj/share)")
    found = FRONTS.search(f"{parts.path}/")
    prefix = parts.path[: found.start()] if found else ""
    if given and parts.scheme == "https":
        return [f"https://{parts.netloc}{prefix}/alfresco"]
    out = [f"{scheme}://{parts.netloc}{prefix}/alfresco" for scheme in ("https", "http")]
    if parts.port is None:  # port d'une installation d'origine, quand la personne ne donne que le nom
        out.append(f"http://{parts.netloc}:8080{prefix}/alfresco")
    return out


def recognize(value: str, certificate: str = "") -> dict[str, str] | None:
    """Alfresco répond-il à cette adresse ? Sans compte : édition et version (``/service/api/server``), ou, si
    cette page est fermée, le refus signé de l'API publique (``WWW-Authenticate: AlfTicket``)."""

    def ask(url: str) -> dict[str, str] | None:
        try:
            guard(url)
            with make_client(certificate) as client:
                client.timeout = httpx.Timeout(8, connect=4)
                found = _recognize_at(client, url)
                return found and {**found, "front_url": _share(client, url)}
        except (httpx.HTTPError, ConnectorError):
            return None

    urls = candidates(value)
    with ThreadPoolExecutor(len(urls)) as pool:
        return next((found for found in pool.map(ask, urls) if found), None)


def _recognize_at(client: httpx.Client, url: str) -> dict[str, str] | None:
    r = client.get(f"{url}/service/api/server")
    if r.status_code == 200:
        try:
            data = r.json()["data"]
            return {"url": url, "edition": str(data["edition"]), "version": str(data["version"]).split(" ")[0]}
        except (ValueError, KeyError, TypeError):
            pass
    r = client.get(f"{url}{API}/nodes/-root-")
    if r.status_code == 401 and "alfresco" in r.headers.get("WWW-Authenticate", "").lower():
        return {"url": url, "edition": "", "version": ""}
    return None


def _share(client: httpx.Client, url: str) -> str:
    """Adresse de Share à côté du dépôt, si elle existe : sert à ouvrir un document dans Alfresco."""
    front = url.removesuffix("/alfresco") + "/share"
    try:
        r = client.get(f"{front}/page/")
    except httpx.HTTPError:
        return ""
    return front if r.status_code in (200, 302) and "text/html" in r.headers.get("Content-Type", "text/html") else ""


class AlfrescoConnector(BaseConnector):
    kind: ClassVar[str] = "alfresco"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, late_check=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        parts = urlsplit(str(config.get("url") or "").strip().rstrip("/"))
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query:
            raise UnsupportedError("adresse d'Alfresco invalide (exemple : https://ged.entreprise.bj/alfresco)")
        self.url = f"{parts.scheme}://{parts.netloc}{parts.path or '/alfresco'}"
        self.username = str(config.get("username") or "").strip()
        if not self.username:
            raise UnsupportedError("compte Alfresco requis")
        self.folder = posixpath.normpath("/" + str(config.get("folder") or "").strip().strip("/")).strip("/")
        self.front_url = str(config.get("front_url") or "").strip().rstrip("/")
        self.read_roles = READ_ROLES | {str(r).strip() for r in config.get("read_roles") or [] if str(r).strip()}
        self.extensions = tuple(str(e).lower() for e in config.get("include_extensions") or EXTENSIONS)
        self.max_size = int(config.get("max_size_bytes") or 100 * 1024 * 1024)
        self.certificate = str(config.get("certificate") or "")
        self._client: httpx.Client | None = None
        self._nodes: dict[str, dict[str, Any]] | None = None
        self._people: dict[str, dict[str, Any]] | None = None
        self._groups: dict[str, frozenset[str]] = {}  # groupe → personnes, sous-groupes compris
        self._belongs: dict[str, frozenset[str]] = {}  # personne → ses groupes
        self._by_person: dict[str, list[str]] | None = None  # secours : groupes demandés personne par personne
        self._sites: dict[str, str] | None = None
        self._account: str | None = None
        self.unknown_roles: set[str] = set()
        self.unreadable = 0

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            if not self.secrets.get("password"):
                raise AuthenticationError("mot de passe du compte Alfresco absent")
            guard(self.url)
            self._client = make_client(self.certificate)

    def close(self) -> None:
        """Le ticket n'est pas supprimé : c'est aussi celui de la personne dans son propre Alfresco."""
        if self._client is not None:
            self._client.close()
            self._client = None
        self._nodes = None

    def _key(self) -> str:
        secret = f"{self.url}\n{self.username}\n{self.secrets.get('password')}"
        return hashlib.sha256(secret.encode()).hexdigest()

    def _ticket(self, renew: bool = False) -> str:
        key = self._key()
        with _LOCK:
            known = _TICKETS.get(key)
            if known and not renew and known[1] > time.monotonic():
                return known[0]
            _TICKETS.pop(key, None)
        r = self._send("POST", f"{self.url}{TICKETS}",
                       json={"userId": self.username, "password": str(self.secrets.get("password") or "")})  # fmt: skip
        if r.status_code in (401, 403):
            raise AuthenticationError("nom d'utilisateur ou mot de passe refusé par Alfresco")
        if r.status_code == 501:
            raise UnsupportedError("cet Alfresco n'accepte que la connexion d'entreprise (SAML) : demandez un compte "
                                   "propre à Alfresco à son administrateur")  # fmt: skip
        self._check(r)
        try:
            ticket = str(r.json()["entry"]["id"])
        except (ValueError, KeyError, TypeError):
            raise ConnectorError("cette adresse n'est pas celle d'un Alfresco") from None
        with _LOCK:
            _TICKETS[key] = (ticket, time.monotonic() + TICKET_S)
        return ticket

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        self.open()
        assert self._client is not None
        host = urlsplit(self.url).hostname
        for attempt in range(3):
            try:
                r = self._client.request(method, url, **kwargs)
            except httpx.HTTPError as e:
                if certificate_refused(e):
                    raise ConnectorError(CERTIFICATE_CHANGED.format(host=host)) from e
                raise TransientError(f"Alfresco injoignable : {host} ({type(e).__name__})") from e
            if r.status_code in (429, 502, 503, 504) and attempt < 2:
                wait = r.headers.get("Retry-After", "")
                time.sleep(min(int(wait) if wait.isdigit() else 2 * (attempt + 1), 30))
                continue
            break
        return r

    def _headers(self, renew: bool = False) -> dict[str, str]:
        return {"Authorization": "Basic " + base64.b64encode(self._ticket(renew).encode()).decode()}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        r = self._send("GET", f"{self.url}{API}{path}", params=params, headers=self._headers())
        if r.status_code == 401:  # ticket expiré : une seule nouvelle session
            r = self._send("GET", f"{self.url}{API}{path}", params=params, headers=self._headers(renew=True))
        self._check(r)
        try:
            return r.json()
        except ValueError:
            raise ConnectorError("réponse inattendue d'Alfresco") from None

    @staticmethod
    def _check(r: httpx.Response) -> None:
        code = r.status_code
        if code == 401:
            raise AuthenticationError("session refusée par Alfresco")
        if code == 403:
            raise AccessDeniedError("accès refusé par Alfresco")
        if code == 404:
            raise NotFoundError("élément introuvable dans Alfresco")
        if code == 429 or code >= 500:
            raise TransientError(f"Alfresco occupé ou en panne ({code})")
        if 300 <= code < 400:
            raise ConnectorError("Alfresco renvoie vers une autre adresse : saisissez l'adresse finale")
        if code >= 400:
            raise ConnectorError(f"réponse inattendue d'Alfresco ({code})")

    def _all(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Liste entière. Une liste qui change pendant la lecture est relue : un document sauté entre deux
        pages passerait sinon pour supprimé."""
        out: dict[str, dict[str, Any]] = {}
        for _ in range(3):
            out, total, skip = {}, None, 0
            while True:
                listing = self._get(path, {**(params or {}), "skipCount": skip, "maxItems": PAGE})["list"]
                for e in listing["entries"]:
                    out[str(e["entry"]["id"])] = e["entry"]
                page = listing["pagination"]
                total = page.get("totalItems", total)
                skip += int(page.get("count") or 0)
                if not page.get("hasMoreItems") or not page.get("count"):
                    break
            if total is None or skip <= PAGE or skip == total:
                break
        return list(out.values())

    # ------------------------------------------------------------------ parcours

    def _root(self) -> str:
        """Dossier lu : la racine d'Alfresco (« Entrepôt »), ou le dossier choisi."""
        if not self.folder:
            return "-root-"
        listing = self._get("/nodes/-root-/children",
                            {"relativePath": self.folder, "includeSource": "true", "maxItems": 1})["list"]  # fmt: skip
        return str(listing["source"]["id"])

    def _walk(self) -> dict[str, dict[str, Any]]:
        if self._nodes is not None:
            return self._nodes
        found: dict[str, dict[str, Any]] = {}
        root = self._root()
        queue, seen = [root], {root}
        while queue:
            current = queue.pop(0)
            try:
                children = self._all(f"/nodes/{current}/children", {"include": INCLUDE})
            except (AccessDeniedError, NotFoundError):
                if current == root:
                    raise  # la racine elle-même : à dire à la personne
                continue
            for node in children:
                node_id, name = str(node["id"]), str(node.get("name") or "")
                if node_id in seen or SKIPPED_ASPECTS & set(node.get("aspectNames") or ()):
                    continue
                seen.add(node_id)
                if node.get("isFolder"):
                    if not (root == current == "-root-" and name.casefold() in DICTIONARY):
                        queue.append(node_id)
                elif node.get("isFile") and self._wanted(node, name):
                    found[node_id] = node
        self._nodes = found
        return found

    def _wanted(self, node: dict[str, Any], name: str) -> bool:
        size = int((node.get("content") or {}).get("sizeInBytes") or 0)
        return not IGNORED.search(name) and 0 < size <= self.max_size and self._extension(node) in self.extensions

    @staticmethod
    def _extension(node: dict[str, Any]) -> str:
        ext = posixpath.splitext(str(node.get("name") or ""))[1].lower()
        if ext in EXTENSIONS:
            return ext
        return BY_TYPE.get(str((node.get("content") or {}).get("mimeType") or ""), ext)

    def _site_titles(self) -> dict[str, str]:
        if self._sites is None:
            try:
                self._sites = {str(s["id"]): str(s.get("title") or s["id"]) for s in self._all("/sites")}
            except ConnectorError:
                self._sites = {}
        return self._sites

    def _location(self, node: dict[str, Any]) -> str | None:
        """« Site Projet Essai / Marchés » plutôt que « /Company Home/Sites/essai/documentLibrary/Marchés »."""
        elements = [e for e in (node.get("path") or {}).get("elements") or [] if e.get("name")]
        names = [str(e["name"]) for e in elements[1:]]  # la racine a le même nom partout
        for i, e in enumerate(elements[1:]):
            if e.get("nodeType") == "st:site":
                rest = names[i + 1 :]
                rest = rest[1:] if rest[:1] == ["documentLibrary"] else rest
                names = [f"Site {self._site_titles().get(names[i], names[i])}", *rest]
                break
        return " / ".join(names) or None

    def list_documents(self) -> Iterator[SourceDocument]:
        for node_id, node in self._walk().items():
            name, content = str(node["name"]), node.get("content") or {}
            props = node.get("properties") or {}
            kind = str(node.get("nodeType") or "")
            creator = (node.get("createdByUser") or {}).get("displayName")
            ext = self._extension(node)
            stem = name[: -len(ext)] if name.lower().endswith(ext) else name
            yield SourceDocument(
                ref=DocumentRef(node_id, f"{node.get('modifiedAt')}|{content.get('sizeInBytes')}"),
                title=str(props.get("cm:title") or "").strip() or stem,
                filename=stem + ext,
                extension=ext.lstrip("."),
                mime_type=content.get("mimeType"),
                size_bytes=int(content.get("sizeInBytes") or 0),
                created_at=_when(node.get("createdAt")),
                modified_at=_when(node.get("modifiedAt")),
                author=str(props.get("cm:author") or "").strip() or creator,
                doc_class=None if kind in ("", "cm:content") else kind.partition(":")[2],
                location=self._location(node),
                metadata=_readable(props),
            )

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("synchronisation par comparaison complète (pas de curseur)")

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        nodes = self._all(f"/nodes/{container or '-root-'}/children", {"where": "(isFolder=true)"})
        return [
            BrowseItem(str(n["id"]), str(n["name"]), "container")
            for n in nodes
            if container or str(n["name"]).casefold() not in DICTIONARY
        ]

    # ------------------------------------------------------------------ contenu

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        if not NODE_ID.match(ref.external_id):
            raise NotFoundError(ref.external_id)
        node = (self._nodes or {}).get(ref.external_id) or self._get(f"/nodes/{ref.external_id}")["entry"]
        mime = (node.get("content") or {}).get("mimeType")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"contenu{self._extension(node)}"
        url, size = f"{self.url}{API}/nodes/{ref.external_id}/content", 0
        assert self._client is not None or self.open() is None
        assert self._client is not None
        try:
            with self._client.stream("GET", url, headers=self._headers()) as r, dest.open("wb") as out:
                self._check(r)
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > self.max_size:
                        raise UnsupportedError("fichier trop volumineux")
                    out.write(chunk)
        except httpx.HTTPError as e:
            raise TransientError(f"lecture interrompue : {type(e).__name__}") from e
        return FetchedFile(dest, mime or mimetypes.guess_type(dest.name)[0], size)

    def external_link(self, ref: DocumentRef) -> str | None:
        """Page du document dans Share, où la personne se connecte avec son propre compte."""
        if not self.front_url.endswith("/share") or not NODE_ID.match(ref.external_id):
            return None
        return f"{self.front_url}/page/document-details?nodeRef=workspace://SpacesStore/{ref.external_id}"

    # ------------------------------------------------------------------ personnes et groupes

    def _directory(self) -> dict[str, dict[str, Any]]:
        """Comptes actifs, par identifiant en minuscules (Alfresco ne distingue pas la casse des noms)."""
        if self._people is None:
            fields = "id,firstName,lastName,email,enabled"
            people = self._all("/people", {"fields": fields})
            self._people = {
                str(p["id"]).lower(): p for p in people if p.get("enabled") is not False and p["id"] != "guest"
            }
        return self._people

    def _members(self, group: str) -> frozenset[str] | None:
        """Personnes d'un groupe, sous-groupes compris ; ``None`` : ce groupe n'existe plus."""
        directory = self._directory()
        if group == EVERYONE:
            return frozenset(directory)
        if group in self._groups:
            return self._groups[group]
        people, queue, seen = set(), [group], {group}
        while queue:
            current = queue.pop()
            children = self._children(current)
            if children is None:
                if current == group:
                    return None
                continue
            for member, is_group in children:
                if not is_group:
                    people |= {member.lower()} & directory.keys()
                elif member not in seen:
                    seen.add(member)
                    queue.append(member)
        self._groups[group] = frozenset(people)
        return self._groups[group]

    def _children(self, group: str) -> list[tuple[str, bool]] | None:
        """Membres directs : (identifiant, est un groupe).

        ``/service/api/groups/{nom}/children``, l'API de la console d'administration, lit la base. Celle de
        l'API v1 (``/groups/{id}/members``) passe par le moteur de recherche : sans index à jour, un vrai
        serveur répond « aucun membre » pour un groupe qui en a. Elle ne sert donc jamais ici ; si la première
        est fermée (relais d'entreprise), les groupes de chaque personne sont demandés un par un."""
        if self._by_person is None:
            path = f"{self.url}/service/api/groups/{quote(group.removeprefix('GROUP_'), safe='')}/children"
            r = self._send("GET", path, headers=self._headers())
            if r.status_code == 401:
                r = self._send("GET", path, headers=self._headers(renew=True))
            try:
                body = r.json()
            except ValueError:
                body = None
            if r.status_code == 200 and isinstance(body, dict) and isinstance(body.get("data"), list):
                return [
                    (str(m["fullName"] if m["authorityType"] == "GROUP" else m["shortName"]),
                     m["authorityType"] == "GROUP")
                    for m in body["data"]
                    if m.get("authorityType") in ("GROUP", "USER")
                ]  # fmt: skip
            if r.status_code == 404 and isinstance(body, dict):
                return None  # réponse d'Alfresco lui-même : ce groupe n'existe pas
            if r.status_code == 429 or r.status_code >= 500:
                raise TransientError(f"Alfresco occupé ou en panne ({r.status_code})")
            self._by_person = {}
            for person in self._directory().values():
                for name in self._groups_of(str(person["id"])):
                    self._by_person.setdefault(name, []).append(str(person["id"]))
        return [(p, False) for p in self._by_person.get(group, [])]

    def list_principals(self) -> PrincipalSnapshot:
        """Tous les comptes actifs, et seulement les groupes que les documents citent : une GED de mille
        sites en a cinq mille, presque tous sans objet ici."""
        directory = self._directory()
        cited = {ADMINISTRATORS} | {
            a for node in self._walk().values() for a, _, _ in _entries(node) if a.startswith("GROUP_")
        }
        users = {k: ExternalPrincipalRef("user", str(p["id"])) for k, p in directory.items()}
        groups, memberships = [], []
        for name in sorted(cited):
            people = self._members(name)
            if people is None:
                continue
            ref = ExternalPrincipalRef("group", name)
            groups.append(ref)
            memberships += [(ref, users[p]) for p in sorted(people)]
        info = {
            users[k]: PrincipalInfo(
                " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x) or str(p["id"]),
                str(p["id"]),
                str(p.get("email") or "").strip() or None,
            )
            for k, p in directory.items()
        }
        for g in groups:
            info[g] = PrincipalInfo("Tout le monde" if g.external_id == EVERYONE else g.external_id[6:], None, None)
        return PrincipalSnapshot((*users.values(), *groups), tuple(memberships), info)

    # ------------------------------------------------------------------ droits

    def _node(self, ref: DocumentRef) -> dict[str, Any]:
        node = (self._nodes or {}).get(ref.external_id)
        if node is None:
            if not NODE_ID.match(ref.external_id):
                raise NotFoundError(ref.external_id)
            node = self._get(f"/nodes/{ref.external_id}", {"include": "permissions"})["entry"]
        return node

    def _access(self, ref: DocumentRef) -> DocumentAccess:
        try:
            node = self._node(ref)
        except NotFoundError:
            return DocumentAccess(ref, (), False, "document introuvable dans Alfresco")
        except AccessDeniedError:
            return DocumentAccess(ref, (), False, "document fermé au compte de connexion")
        if not isinstance(node.get("permissions"), dict):
            # Simple lecteur : Alfresco lui tait les droits. Une chose est sûre, lui peut lire ce document.
            self.unreadable += 1
            me = AccessEntry(ExternalPrincipalRef("user", self._me()))
            return DocumentAccess(ref, (me,), True, None, {"alfresco": "droits non visibles du compte de connexion"})
        directory, owner = self._directory(), _owner(node)
        entries: dict[AccessEntry, None] = {}
        unknown: set[str] = set()
        raw = [f"{a} · {role} · {'accordé' if ok else 'refusé'}" for a, role, ok in _entries(node)]
        for authority, role, allow in _entries(node):
            if allow and role not in self.read_roles:
                if role not in HARMLESS_DENIALS and role not in ("ReadContent", "ReadProperties"):
                    unknown.add(role)
                continue
            if not allow and role in HARMLESS_DENIALS:
                continue
            principal = self._principal(authority, directory)
            if principal is None:  # compte inactif, invité ou groupe supprimé : personne à autoriser ni à refuser
                continue
            if not allow and principal.kind == "user" and principal.external_id.lower() == owner:
                continue  # Alfresco laisse le propriétaire lire son document malgré un refus à son nom
            entries[AccessEntry(principal, allow)] = None
        if owner in directory:
            entries[AccessEntry(ExternalPrincipalRef("user", str(directory[owner]["id"])))] = None
        entries[AccessEntry(ExternalPrincipalRef("group", ADMINISTRATORS))] = None
        self.unknown_roles |= unknown
        details: dict[str, Any] = {"alfresco": raw, "proprietaire": owner}
        if unknown:
            details["roles_non_reconnus"] = sorted(unknown)
        return DocumentAccess(ref, tuple(entries), True, None, details)

    def _principal(self, authority: str, directory: dict[str, dict[str, Any]]) -> ExternalPrincipalRef | None:
        if authority.startswith("GROUP_"):
            return ExternalPrincipalRef("group", authority) if self._members(authority) is not None else None
        if authority.startswith("ROLE_"):
            return None  # propriétaire et administrateurs : traités à part
        person = directory.get(authority.lower())
        return ExternalPrincipalRef("user", str(person["id"])) if person else None

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        return [self._access(r) for r in refs]

    def _groups_of(self, person: str) -> frozenset[str]:
        """Groupes d'une personne, à l'instant. Réservé aux administrateurs d'Alfresco ; sinon, l'appartenance
        est cherchée dans les groupes que le document cite."""
        if person not in self._belongs:
            path = f"/people/{quote(person, safe='')}/groups"
            self._belongs[person] = frozenset(str(g["id"]) for g in self._all(path))
        return self._belongs[person]

    def check_access(self, principal: ExternalPrincipalRef, refs: Sequence[DocumentRef]) -> dict[DocumentRef, bool]:
        """Droits relus dans Alfresco pour cette personne ; tout doute vaut refus."""
        closed = dict.fromkeys(refs, False)
        if principal.kind != "user":
            return closed
        person = principal.external_id.lower()
        try:
            account = self._get(f"/people/{quote(principal.external_id, safe='')}")["entry"]
        except (NotFoundError, AccessDeniedError):
            return closed
        if account.get("enabled") is False or person == "guest":
            return closed
        try:
            groups: frozenset[str] | None = self._groups_of(principal.external_id) | {EVERYONE}
        except AccessDeniedError:
            groups = None

        def concerns(authority: str) -> bool:
            if not authority.startswith("GROUP_"):
                return authority.lower() == person
            if groups is not None:
                return authority in groups
            return authority == EVERYONE or person in (self._members(authority) or ())

        self._nodes = None  # toujours l'état de l'instant, jamais celui d'une liste déjà lue
        everything = concerns(ADMINISTRATORS)

        def reads(ref: DocumentRef) -> bool:
            try:
                node = self._node(ref)
            except (NotFoundError, AccessDeniedError):
                return False
            if not isinstance(node.get("permissions"), dict):
                return person == self._me().lower()  # la lecture vient de réussir avec ce compte
            if everything or _owner(node) == person:
                return True
            mine = [(role, allow) for authority, role, allow in _entries(node) if concerns(authority)]
            if any(not allow and role not in HARMLESS_DENIALS for role, allow in mine):
                return False
            return any(allow and role in self.read_roles for role, allow in mine)

        # Une question porte sur des dizaines de documents : relus ensemble, pour ne pas la faire attendre.
        with ThreadPoolExecutor(8) as pool:
            return dict(zip(refs, pool.map(reads, refs), strict=True))

    # ------------------------------------------------------------------ essai

    def _me(self) -> str:
        """Identifiant exact du compte de connexion."""
        if self._account is None:
            self._account = str(self._get("/people/-me-", {"fields": "id"})["entry"]["id"])
        return self._account

    def account(self) -> dict[str, Any]:
        """Compte de connexion : identifiant exact, nom, courriel, administrateur ou non."""
        me = self._get("/people/-me-", {"include": "capabilities"})["entry"]
        name = " ".join(x for x in (me.get("firstName"), me.get("lastName")) if x)
        return {
            "id": str(me["id"]),
            "name": name or str(me["id"]),
            "email": str(me.get("email") or "").strip() or None,
            "admin": bool((me.get("capabilities") or {}).get("isAdmin")),
        }

    def test_connection(self) -> ConnectionReport:
        try:
            me = self.account()
            children = self._all(f"/nodes/{self._root()}/children", {"include": "permissions"})
            sites = len(self._site_titles())
            server = _recognize_at(self._client, self.url) if self._client else None
        except NotFoundError:
            return ConnectionReport(False, f"Dossier « {self.folder} » introuvable dans Alfresco.")
        except (ConnectorError, httpx.HTTPError) as e:
            return ConnectionReport(False, str(e)[:1].upper() + str(e)[1:])
        version = " ".join(x for x in ((server or {}).get("version"), (server or {}).get("edition")) if x)
        rights = all(isinstance(c.get("permissions"), dict) for c in children)
        where = f"dossier « {self.folder} »" if self.folder else f"tout l'entrepôt, {sites} site(s)"
        reach = "" if me["admin"] else f" Ce que « {me['id']} » ne voit pas dans Alfresco ne sera pas lu."
        if not rights:
            reach += " Alfresco lui cache aussi les droits de certains documents : ceux-là ne seront ouverts qu'à lui."
        if not me["admin"]:
            reach += " Pour toute l'équipe, prenez un compte administrateur."
        return ConnectionReport(
            True,
            f"Connexion réussie à Alfresco{f' {version}' if version else ''} avec le compte « {me['id']} » : {where}. "
            f"Lecture seule, droits d'Alfresco respectés.{reach}",
            {"version": version or None, "administrateur": me["admin"], "sites": sites, "droits_lisibles": rights},
        )

    def scan_report(self) -> dict[str, Any]:
        return {
            "fichiers": len(self._nodes or {}),
            "droits_illisibles": self.unreadable,
            "roles_non_reconnus": sorted(self.unknown_roles),
        }


# ------------------------------------------------------------------ outils


def _entries(node: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """(autorité, rôle, accordé) de tous les droits du document, hérités et propres."""
    permissions = node.get("permissions") or {}
    return [
        (str(p.get("authorityId") or ""), str(p.get("name") or ""), p.get("accessStatus") == "ALLOWED")
        for p in [*(permissions.get("inherited") or []), *(permissions.get("locallySet") or [])]
    ]


def _owner(node: dict[str, Any]) -> str:
    """Propriétaire : ``cm:owner`` s'il est posé, sinon le créateur (rôle ROLE_OWNER d'Alfresco)."""
    owner = (node.get("properties") or {}).get("cm:owner")
    if isinstance(owner, dict):  # personne donnée sous forme d'objet : son identifiant
        owner = owner.get("id") or owner.get("userName")
    return str(owner or (node.get("createdByUser") or {}).get("id") or "").lower()


TECHNICAL = re.compile(r"^(cm:(title|author|owner|versionLabel|versionType|lastThumbnail.*|autoVersion.*|initialVersion"
                       r"|taggable|categories|template|lockOwner|.*[Hh]its?|.*Count|.*Rating.*)|sys:|app:|exif:|audio:"
                       r"|qshare:|rn:|ver2?:|webdav:|imap:|st:|cm:content.*)")  # fmt: skip


def _readable(props: dict[str, Any]) -> dict[str, Any]:
    """Métadonnées du modèle documentaire du client (numéro de contrat, échéance…), sans la technique."""
    out: dict[str, Any] = {}
    for key, value in props.items():
        if TECHNICAL.match(key) or value in (None, "", []):
            continue
        if isinstance(value, dict):
            value = value.get("displayName") or value.get("id")
        elif isinstance(value, list):
            value = ", ".join(str(v) for v in value if isinstance(v, str | int | float))
        if isinstance(value, str | int | float) and value != "":
            out[key.partition(":")[2] or key] = value
    return out


def _when(value: Any) -> datetime | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%S.%f%z") if value else None
    except ValueError:
        return None


__all__ = ["AlfrescoConnector", "candidates", "recognize"]
