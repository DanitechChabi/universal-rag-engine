# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Nextcloud, et tout espace de fichiers qui parle WebDAV, en lecture seule (ADR-0092).

Sources : manuel du développeur Nextcloud (docs.nextcloud.com, « WebDAV » et « Login Flow ») et
RFC 4918 (WebDAV) :

- fichiers d'une personne : ``<serveur>/remote.php/dav/files/<identifiant>/`` ; l'identifiant réel, qui
  peut différer du nom de connexion, est lu à ``<serveur>/ocs/v1.php/cloud/user`` (``OCS-APIRequest``) ;
- ``PROPFIND`` avec ``Depth: 1``, dossier par dossier : ``d:getetag``, ``d:getcontentlength``,
  ``d:getlastmodified``, ``d:resourcetype``, ``oc:fileid`` ; ``GET`` pour lire un fichier ;
- *Login Flow v2* : la personne approuve dans **sa** page Nextcloud (double authentification comprise) ;
  Ragoria reçoit un mot de passe d'application, qu'elle peut révoquer, et ne voit jamais le sien.
  ``DELETE /ocs/v2.php/core/apppassword`` le supprime à la déconnexion.

Un autre serveur WebDAV se connecte avec l'adresse de son dossier. Un fichier est suivi par son numéro
(``oc:fileid``) : renommé ou déplacé, il n'est pas relu.

Droits : espace personnel, son propriétaire seul ; espace partagé, les membres de l'espace Ragoria qui
le reçoit, si la source hérite des droits de l'espace (fermé par défaut).

Configuration : ``url``, ``login``, ``folder`` (facultatif), ``include_extensions``, ``max_size_bytes``,
``mode`` (``shared`` ou ``personal``). Identifiants (chiffrés) : ``{"password": …}``.
"""

from __future__ import annotations

import json
import mimetypes
import posixpath
import re
import time
import xml.etree.ElementTree as ET  # réponses bornées, sans DOCTYPE (voir _xml)
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import quote, unquote, urlsplit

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
from urag_connectors_base.net import CERTIFICATE_CHANGED, certificate_refused, inside, limited, resolve, trust

TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Nextcloud (httpx.MockTransport)
USER_AGENT = "Ragoria"  # nom montré par Nextcloud dans « Appareils et sessions »
MAX_LISTING = 20 * 1024 * 1024
SMALL = 200_000  # page d'état, connexion
EXTENSIONS = (
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".txt", ".csv", ".rtf",
    ".html", ".htm", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".ods", ".odp", ".eml", ".md",
)  # fmt: skip
IGNORED = re.compile(r"^(\.|~\$|\._|thumbs\.db$|desktop\.ini$)|(\.tmp|\.part|\.crdownload)$", re.IGNORECASE)
DAV, OC = "{DAV:}", "{http://owncloud.org/ns}"
PROPFIND = (
    '<?xml version="1.0" encoding="UTF-8"?><d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop>'
    "<d:getlastmodified/><d:getcontentlength/><d:getcontenttype/><d:resourcetype/><d:getetag/><oc:fileid/>"
    "</d:prop></d:propfind>"
)


class PinnedTransport(httpx.HTTPTransport):
    """Se connecte à l'adresse publique contrôlée ; le certificat reste vérifié sur le nom du serveur."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        address = resolve(host, request.url.port or 443, public_only=True)
        request.headers["Host"] = request.url.netloc.decode("ascii")
        request.extensions = {**request.extensions, "sni_hostname": host}
        request.url = request.url.copy_with(host=address)
        return super().handle_request(request)


def make_client(public_only: bool, auth: tuple[str, str] | None = None, certificate: str = "") -> httpx.Client:
    transport = TRANSPORT or (PinnedTransport() if public_only else None)
    basic = httpx.BasicAuth(*(p.encode("utf-8") for p in auth)) if auth else None
    # Aucune redirection suivie : un serveur ne peut pas renvoyer Ragoria vers une autre adresse.
    return httpx.Client(
        timeout=60,
        transport=transport,
        follow_redirects=False,
        auth=basic,
        headers={"User-Agent": USER_AGENT},
        verify=trust(certificate),
    )


def clean_url(value: str, *, public_only: bool) -> str:
    """Adresse saisie ou collée depuis le navigateur → adresse du serveur, sans barre finale."""
    raw = value.strip()
    if raw and "://" not in raw:
        raw = f"https://{raw}"
    parts = urlsplit(raw)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
        raise UnsupportedError("adresse du serveur invalide (exemple : https://cloud.exemple.fr)")
    if parts.scheme == "http" and public_only:
        raise UnsupportedError("l'adresse doit commencer par https:// : votre mot de passe doit voyager chiffré")
    path = parts.path
    if "/remote.php/" not in path:
        # Page de Nextcloud copiée telle quelle : https://cloud.exemple.fr/index.php/apps/files/files/123?dir=/…
        path = re.split(r"/(?:index\.php|apps|login|settings|s|f)(?:/|$)", path, maxsplit=1)[0]
    return f"{parts.scheme}://{parts.netloc}{path}".rstrip("/")


def recognize(value: str, certificate: str = "") -> dict[str, str] | None:
    """Nextcloud ou ownCloud à cette adresse ? Sans compte : ``/status.php``, page d'état publique du serveur."""
    raw = value.strip()
    given = [raw] if "://" in raw else [f"https://{raw}", f"http://{raw}"]
    for address in given:
        base = clean_url(address, public_only=False)
        parts = urlsplit(base)
        try:
            if TRANSPORT is None:
                local = inside(parts.hostname or "", parts.port or (443 if parts.scheme == "https" else 80))
                if parts.scheme == "http" and not local:
                    continue  # mot de passe en clair sur Internet : jamais
            with make_client(False, certificate=certificate) as client:
                client.timeout = httpx.Timeout(8, connect=4)
                r = limited(client, "GET", f"{base}/status.php", SMALL)
                state = json.loads(r.content) if r.status_code == 200 else {}
        except (httpx.HTTPError, ConnectorError, ValueError):
            continue
        if isinstance(state, dict) and state.get("installed") and state.get("versionstring"):
            product = str(state.get("productname") or "Nextcloud")
            return {"url": base, "product": product, "version": str(state["versionstring"])}
    return None


@dataclass
class _File:
    path: str  # chemin relatif au dossier racine, sans barre initiale
    size: int
    modified: Any
    etag: str
    file_id: str | None
    mime: str | None


class WebdavConnector(BaseConnector):
    kind: ClassVar[str] = "webdav"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.mode = str(config.get("mode") or "shared")
        if self.mode not in ("shared", "personal"):
            raise UnsupportedError("mode inconnu (shared ou personal)")
        self.public_only = bool(config.get("public_only", self.mode == "personal"))
        self.url = clean_url(str(config.get("url") or ""), public_only=self.public_only)
        self.login = str(config.get("login") or "").strip()
        if not self.login or ":" in self.login:
            raise UnsupportedError("nom d'utilisateur requis")
        self.folder = posixpath.normpath("/" + str(config.get("folder") or "").strip().strip("/")).strip("/")
        self.extensions = tuple(str(e).lower() for e in config.get("include_extensions") or EXTENSIONS)
        self.max_size = int(config.get("max_size_bytes") or 100 * 1024 * 1024)
        self.max_documents = int(config.get("max_documents") or 20_000)
        # Certificat interne accepté (ADR-0114) : jamais pour un compte personnel, qui vise une adresse publique.
        self.certificate = "" if self.public_only else str(config.get("certificate") or "")
        self._client: httpx.Client | None = None
        self._root: str | None = None  # chemin (encodé) du dossier lu
        self._nextcloud = False
        self._files: dict[str, _File] | None = None

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            password = str(self.secrets.get("password") or "")
            if not password:
                raise AuthenticationError("mot de passe d'application absent")
            if self.url.startswith("http://"):
                self._refuse_public_http()
            self._client = make_client(self.public_only, (self.login, password), self.certificate)

    def _refuse_public_http(self) -> None:
        """Sans chiffrement, seulement sur le réseau local de l'organisation."""
        parts = urlsplit(self.url)
        if TRANSPORT is not None:
            return
        if inside(parts.hostname or "", parts.port or 80):
            return  # adresse interne : accepté
        raise UnsupportedError("l'adresse doit commencer par https:// : le mot de passe doit voyager chiffré")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
        self._files = None

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        self.open()
        assert self._client is not None
        for attempt in range(3):
            try:
                r = limited(self._client, method, url, MAX_LISTING, **kwargs)
            except httpx.HTTPError as e:
                if certificate_refused(e):
                    raise ConnectorError(CERTIFICATE_CHANGED.format(host=urlsplit(self.url).hostname)) from e
                raise TransientError(f"serveur injoignable : {urlsplit(self.url).hostname} ({type(e).__name__})") from e
            if r.status_code == 429 or (r.status_code in (502, 503, 504) and attempt < 2):
                wait = r.headers.get("Retry-After", "")
                time.sleep(min(int(wait) if wait.isdigit() else 2 * (attempt + 1), 30))
                continue
            break
        self._check(r)
        return r

    @staticmethod
    def _check(r: httpx.Response) -> None:
        code = r.status_code
        if code == 401:
            raise AuthenticationError("nom d'utilisateur ou mot de passe d'application refusé")
        if code == 403:
            raise AccessDeniedError("accès refusé par le serveur de fichiers")
        if code == 404:
            raise NotFoundError("dossier ou fichier introuvable sur le serveur")
        if code == 429 or code >= 500:
            raise TransientError(f"serveur de fichiers occupé ({code})")
        if 300 <= code < 400:
            raise ConnectorError("ce serveur renvoie vers une autre adresse : saisissez l'adresse finale")
        if code >= 400:
            raise ConnectorError(f"réponse inattendue du serveur de fichiers ({code})")

    def root(self) -> str:
        """Adresse du dossier lu. Nextcloud est reconnu par son API ; sinon l'adresse saisie est le dossier."""
        if self._root is None:
            base = self.url
            if "/remote.php/" not in base:
                user = self._nextcloud_user()
                if user is not None:
                    self._nextcloud = True
                    base = f"{self.url}/remote.php/dav/files/{quote(user, safe='')}"
            folder = quote(self.folder, safe="/")
            self._root = f"{base}/{folder}".rstrip("/") + "/"
        return self._root

    def _nextcloud_user(self) -> str | None:
        try:
            r = self._request(
                "GET", f"{self.url}/ocs/v1.php/cloud/user?format=json", headers={"OCS-APIRequest": "true"}
            )
            data = json.loads(r.content[:200_000])["ocs"]["data"]
            return str(data["id"]) if data.get("id") else None
        except (AuthenticationError, TransientError):
            raise
        except (ConnectorError, ValueError, KeyError, TypeError):
            return None  # pas un Nextcloud : adresse WebDAV directe

    # ------------------------------------------------------------------ parcours

    def _propfind(self, relative: str) -> list[tuple[str, bool, dict[str, str]]]:
        """Contenu direct d'un dossier : (chemin relatif à la racine, est un dossier, propriétés)."""
        root = self.root()
        r = self._request(
            "PROPFIND", root + quote(relative, safe="/"), content=PROPFIND,
            headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
        )  # fmt: skip
        base = unquote(urlsplit(root).path).rstrip("/") + "/"
        out = []
        for node in _xml(r.content).findall(f"{DAV}response"):
            href = unquote(urlsplit(node.findtext(f"{DAV}href") or "").path)
            if not href.startswith(base):
                continue  # jamais en dehors du dossier demandé
            path = href[len(base) :].strip("/")
            if not path or path == relative.strip("/") or ".." in path.split("/"):
                continue
            props: dict[str, str] = {}
            folder = False
            for stat in node.findall(f"{DAV}propstat"):
                if " 200 " not in f"{stat.findtext(f'{DAV}status') or ''} ":
                    continue
                for prop in stat.iterfind(f"{DAV}prop/*"):
                    if prop.tag == f"{DAV}resourcetype":
                        folder = prop.find(f"{DAV}collection") is not None
                    elif prop.text:
                        props[prop.tag] = prop.text
            out.append((path, folder, props))
        return out

    def _walk(self) -> dict[str, _File]:
        if self._files is not None:
            return self._files
        found: dict[str, _File] = {}
        queue, seen = [""], {""}
        while queue:
            current = queue.pop(0)
            try:
                entries = self._propfind(current)
            except (AccessDeniedError, NotFoundError):
                if not current:
                    raise  # la racine elle-même : à dire à la personne
                continue
            for path, folder, props in entries:
                if IGNORED.search(posixpath.basename(path)):
                    continue
                if folder:
                    if path not in seen:
                        seen.add(path)
                        queue.append(path)
                    continue
                length = (props.get(f"{DAV}getcontentlength") or "").strip()
                size = int(length) if length.isascii() and length.isdigit() and len(length) < 19 else 0
                if posixpath.splitext(path)[1].lower() not in self.extensions or not 0 < size <= self.max_size:
                    continue
                if len(found) >= self.max_documents:
                    self.truncated = True
                    queue.clear()
                    break
                file_id = props.get(f"{OC}fileid")
                found[f"f:{file_id}" if file_id else f"p:{path}"] = _File(
                    path, size, _http_date(props.get(f"{DAV}getlastmodified")),
                    (props.get(f"{DAV}getetag") or props.get(f"{DAV}getlastmodified") or "").strip('"') or str(size),
                    file_id, (props.get(f"{DAV}getcontenttype") or "").partition(";")[0] or None,
                )  # fmt: skip
        self._files = found
        return found

    def list_documents(self) -> Iterator[SourceDocument]:
        for key, f in self._walk().items():
            name = posixpath.basename(f.path)
            stem, ext = posixpath.splitext(name)
            yield SourceDocument(
                # Le chemin est gardé dans la version : l'indexation rouvre le connecteur pour chaque document.
                ref=DocumentRef(key, f"{f.etag}\n{f.path}"),
                title=stem,
                filename=name,
                extension=ext.lower().lstrip("."),
                mime_type=f.mime or mimetypes.guess_type(name)[0],
                size_bytes=f.size,
                modified_at=f.modified,
                location=posixpath.join(self.folder, posixpath.dirname(f.path)) or None,
            )

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        path = (ref.version or "").partition("\n")[2]
        if not path:
            known = self._walk().get(ref.external_id)
            if known is None:
                raise NotFoundError(ref.external_id)
            path = known.path
        if ".." in path.split("/"):
            raise AccessDeniedError("chemin hors du dossier")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"contenu{posixpath.splitext(path)[1].lower()}"
        url = self.root() + quote(path, safe="/")
        assert self._client is not None
        size = 0
        try:
            with self._client.stream("GET", url) as r, dest.open("wb") as out:
                self._check(r)
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > self.max_size:
                        raise UnsupportedError("fichier trop volumineux")
                    out.write(chunk)
        except httpx.HTTPError as e:
            raise TransientError(f"lecture interrompue : {type(e).__name__}") from e
        return FetchedFile(dest, mimetypes.guess_type(path)[0], size)

    def external_link(self, ref: DocumentRef) -> str | None:
        """« Lien interne » de Nextcloud : ouvre le fichier dans Nextcloud, même déplacé depuis."""
        kind, _, file_id = ref.external_id.partition(":")
        if kind != "f" or not file_id.isdigit() or "/remote.php/" in self.url:
            return None
        return f"{self.url}/index.php/f/{file_id}"

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("synchronisation par comparaison complète (pas de curseur)")

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        relative = (container or "").strip("/")
        return [
            BrowseItem(path, posixpath.basename(path), "container")
            for path, folder, _ in self._propfind(relative)
            if folder and not IGNORED.search(posixpath.basename(path))
        ]

    def test_connection(self) -> ConnectionReport:
        try:
            entries = self._propfind("")
        except ConnectorError as e:
            return ConnectionReport(False, str(e)[:1].upper() + str(e)[1:])
        folders = sum(1 for _, folder, _ in entries if folder)
        where = f"dossier « {self.folder} »" if self.folder else "tout l'espace"
        return ConnectionReport(
            True,
            f"Connexion réussie à {urlsplit(self.url).hostname} : {where}, {folders} dossier(s) et "
            f"{len(entries) - folders} fichier(s) au premier niveau. Lecture seule.",
            {"nextcloud": self._nextcloud},
        )

    def scan_report(self) -> dict[str, Any]:
        return {"fichiers": len(self._walk()), "tronque": self.truncated}

    # ------------------------------------------------------------------ droits

    def account(self) -> str:
        return f"{self.login}@{urlsplit(self.url).hostname}".lower()

    def list_principals(self) -> PrincipalSnapshot:
        if self.mode != "personal":
            return PrincipalSnapshot()
        me = ExternalPrincipalRef("user", self.account())
        return PrincipalSnapshot((me,), (), {me: PrincipalInfo(self.login, self.login, None)})

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self.mode == "personal":
            entry = AccessEntry(ExternalPrincipalRef("user", self.account()))
            raw = {"compte": self.account()}
        else:
            entry, raw = AccessEntry("space"), {"regle": "espace partagé : membres de l'espace"}
        return [DocumentAccess(r, (entry,), True, None, raw) for r in refs]


# ------------------------------------------------------------------ connexion en un geste (Login Flow v2)


def start_login(url: str, *, public_only: bool, certificate: str = "") -> dict[str, str]:
    """Ouvre une demande : ``login`` (page à approuver) et ``endpoint`` + ``token`` pour attendre la réponse."""
    base = clean_url(url, public_only=public_only)
    with make_client(public_only, certificate=certificate) as client:
        try:
            r = limited(client, "POST", f"{base}/index.php/login/v2", SMALL)
        except httpx.HTTPError as e:
            raise TransientError(f"serveur injoignable : {urlsplit(base).hostname}") from e
    try:
        if r.status_code != 200:
            raise ValueError
        body = json.loads(r.content[:50_000])
        out = {"url": base, "login": str(body["login"]), "endpoint": str(body["poll"]["endpoint"]),
               "token": str(body["poll"]["token"])}  # fmt: skip
    except (ValueError, KeyError, TypeError):
        raise UnsupportedError("cette adresse n'est pas celle d'un Nextcloud") from None
    host = urlsplit(base).hostname
    for key in ("login", "endpoint"):  # la page montrée et l'attente restent sur le serveur choisi
        parts = urlsplit(out[key])
        if parts.hostname != host or parts.scheme != urlsplit(base).scheme:
            raise ConnectorError("réponse inattendue du serveur : adresse d'approbation étrangère")
    return out


def poll_login(endpoint: str, token: str, *, public_only: bool, certificate: str = "") -> dict[str, str] | None:
    """``None`` tant que la personne n'a pas approuvé ; sinon ``login`` et ``password`` (donnés une seule fois)."""
    with make_client(public_only, certificate=certificate) as client:
        try:
            r = limited(client, "POST", endpoint, SMALL, data={"token": token})
        except httpx.HTTPError as e:
            raise TransientError("serveur injoignable") from e
    if r.status_code == 404:
        return None
    try:
        body = json.loads(r.content[:50_000]) if r.status_code == 200 else {}
        return {"login": str(body["loginName"]), "password": str(body["appPassword"])}
    except (ValueError, KeyError, TypeError):
        raise ConnectorError("réponse inattendue du serveur Nextcloud") from None


def revoke_password(config: dict[str, Any], secrets: dict[str, Any]) -> bool:
    """Supprime chez Nextcloud le mot de passe d'application de Ragoria (à la déconnexion)."""
    connector = WebdavConnector(config, secrets)
    try:
        with connector:
            connector._request(
                "DELETE", f"{connector.url}/ocs/v2.php/core/apppassword", headers={"OCS-APIRequest": "true"}
            )
        return True
    except ConnectorError:
        return False


# ------------------------------------------------------------------ outils


def _xml(content: bytes) -> ET.Element:
    # Octet nul : texte en UTF-16 ou UTF-32, où « <!DOCTYPE » s'écrit autrement et passerait inaperçu.
    if b"\0" in content or any(word in content.upper() for word in (b"<!DOCTYPE", b"<!ENTITY")):
        raise ConnectorError("réponse du serveur refusée (DOCTYPE)")
    try:
        return ET.fromstring(content)  # noqa: S314 — taille bornée, DOCTYPE et entités refusés
    except ET.ParseError:
        raise ConnectorError("cette adresse n'est pas un espace de fichiers WebDAV") from None


def _http_date(value: str | None) -> Any:
    try:
        return parsedate_to_datetime(value) if value else None
    except (TypeError, ValueError):
        return None


__all__ = ["WebdavConnector", "clean_url", "poll_login", "recognize", "revoke_password", "start_login"]
