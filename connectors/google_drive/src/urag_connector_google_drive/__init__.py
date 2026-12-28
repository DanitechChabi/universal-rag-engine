# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur Google Drive, lecture seule (ADR-0032).

Deux modes :

- ``workspace`` : un **compte de service** Google Cloud, autorisé par l'administrateur Google
  Workspace (délégation au niveau du domaine, ``delegated_user`` = un administrateur), lit les
  **Drive partagés** choisis (``shared_drive_ids``) — ou tout ce que voit l'utilisateur délégué. Les
  droits sont ceux de Drive (utilisateurs, groupes, domaine) ; utilisateurs, groupes et appartenances
  viennent de l'annuaire Google (Admin SDK Directory, lecture seule).
  Variante « connexion par lien » (ADR-0071, ``auth: oauth``) : un administrateur Google Workspace
  autorise Ragoria en un clic (OAuth, lecture seule de Drive et de l'annuaire) ; le jeton de
  rafraîchissement remplace la clé du compte de service, et tout ce que voit ce compte est lu.
- ``personal`` : un Drive personnel, avec le jeton de rafraîchissement obtenu quand l'utilisateur a
  autorisé l'accès en lecture. Les documents ne sont visibles que de ce seul compte.

Points d'accès et paramètres : documentation officielle Google (Drive API v3, OAuth 2.0 pour comptes de
service, Admin SDK Directory), rappelée dans l'ADR. Fermé par défaut : droits illisibles ⇒ document
invisible ; Drive ne connaît pas de refus explicite, une identité inconnue de l'annuaire (collaborateur
externe) ne donne simplement aucun accès. Les changements de partage ne figurant pas de façon garantie
dans le journal des changements de Drive, une synchronisation complète périodique est nécessaire.

Identifiants (chiffrés, jamais dans la configuration) :
  workspace : ``{"service_account": {…fichier JSON de la clé…}}``
              ou, connexion par lien : ``{"client_id": …, "client_secret": …, "refresh_token": …}``
  personal  : ``{"client_id": …, "client_secret": …, "refresh_token": …, "account_email": …}``
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator, Sequence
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
    relais,
)

TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - adresse, pas un secret
DRIVE = "https://www.googleapis.com/drive/v3"
DIRECTORY = "https://admin.googleapis.com/admin/directory/v1"
SCOPE_DRIVE = "https://www.googleapis.com/auth/drive.readonly"
SCOPE_USERS = "https://www.googleapis.com/auth/admin.directory.user.readonly"
SCOPE_MEMBERS = "https://www.googleapis.com/auth/admin.directory.group.member.readonly"
SCOPE_GROUPS = "https://www.googleapis.com/auth/admin.directory.group.readonly"

FOLDER = "application/vnd.google-apps.folder"
EXPORTS = {  # formats natifs Google → format bureautique lisible par le moteur
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".pptx",
    ),
}
DEFAULT_EXTENSIONS = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".rtf", ".odt",
                      ".ods", ".odp", ".html", ".htm", ".md", ".eml", ".png", ".jpg", ".jpeg",
                      ".tif", ".tiff")  # fmt: skip
FILE_FIELDS = (
    "id,name,mimeType,size,md5Checksum,modifiedTime,createdTime,trashed,driveId,webViewLink,"
    "owners(displayName,emailAddress)"
)
PERMISSION_FIELDS = "nextPageToken,permissions(id,type,role,emailAddress,domain,deleted,view)"
ALL = "__all__"

SLEEP: Any = time.sleep
WAITS = (2, 8, 20)
RATE = ("rateLimitExceeded", "userRateLimitExceeded")
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Google (httpx.MockTransport)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _error(r: httpx.Response) -> Any:
    try:
        body = r.json()
    except ValueError:
        return None
    return body.get("error") if isinstance(body, dict) else None


def _reason(r: httpx.Response) -> str:
    error = _error(r)
    if not isinstance(error, dict):
        return str(error or "")
    first = (error.get("errors") or [{}])[0]
    return str(first.get("reason") or "") if isinstance(first, dict) else ""


def _time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class GoogleDriveConnector(BaseConnector):
    kind: ClassVar[str] = "google_drive"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=True, access=True, late_check=False, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.mode = str(config.get("mode") or "workspace")
        if self.mode not in ("workspace", "personal"):
            raise UnsupportedError("mode inconnu (workspace ou personal)")
        self.shared_drive_ids = [str(d) for d in config.get("shared_drive_ids") or [] if str(d).strip()]
        self.delegated_user = (config.get("delegated_user") or "").strip() or None
        self.public_links = str(config.get("public_links") or "ignore")  # ignore | space
        self.extensions = tuple(e.lower() for e in config.get("include_extensions") or DEFAULT_EXTENSIONS)
        self.max_bytes = int(config.get("max_bytes") or 100 * 1024 * 1024)
        self.oauth = self.mode == "personal" or str(config.get("auth") or "") == "oauth"
        if (
            self.mode == "workspace"
            and not self.oauth
            and not self.delegated_user
            and config.get("_require_delegation", True)
        ):
            raise UnsupportedError("compte délégué (administrateur Google Workspace) requis pour lire l'annuaire")
        self._client: httpx.Client | None = None
        self._token: tuple[str, float] | None = None
        self._permissions: dict[str, list[dict[str, Any]]] = {}
        self._known: set[ExternalPrincipalRef] | None = None
        self._drive_names: dict[str, str] = {}

    # ------------------------------------------------------------------ connexion

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=60, transport=TRANSPORT)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @property
    def http(self) -> httpx.Client:
        self.open()
        assert self._client is not None
        return self._client

    def _service_account(self) -> dict[str, Any]:
        sa = self.secrets.get("service_account")
        if isinstance(sa, str):
            sa = json.loads(sa)
        if not isinstance(sa, dict) or not sa.get("client_email") or not sa.get("private_key"):
            raise AuthenticationError("clé du compte de service absente ou incomplète")
        return sa

    def _assertion(self, sa: dict[str, Any]) -> str:
        """JWT signé RS256 du compte de service (claims iss, scope, aud, iat, exp ≤ 1 h, sub si délégation)."""
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding

        now = int(time.time())
        claims = {
            "iss": sa["client_email"],
            "scope": " ".join((SCOPE_DRIVE, SCOPE_USERS, SCOPE_GROUPS, SCOPE_MEMBERS)),
            "aud": TOKEN_URL,
            "iat": now,
            "exp": now + 3600,
        }
        if self.delegated_user:
            claims["sub"] = self.delegated_user
        header = {"alg": "RS256", "typ": "JWT"}
        signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
        try:
            key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
        except ValueError as e:
            raise AuthenticationError("clé privée du compte de service illisible") from e
        signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())  # type: ignore[union-attr]
        return f"{signing_input}.{_b64(signature)}"

    def _access_token(self) -> str:
        if self.secrets.get("relais"):  # relié en un clic : jeton renouvelé par le relais (ADR-0096)
            return relais.token(self)
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        if not self.oauth:
            data = {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": self._assertion(
                self._service_account())}  # fmt: skip
        else:
            needed = ("client_id", "refresh_token")
            if any(not self.secrets.get(k) for k in needed):
                raise AuthenticationError("autorisation Google absente : reconnectez Google Drive")
            data = {
                "grant_type": "refresh_token",
                "client_id": self.secrets["client_id"],
                "client_secret": self.secrets.get("client_secret", ""),
                "refresh_token": self.secrets["refresh_token"],
            }
        try:
            r = self.http.post(TOKEN_URL, data=data, headers={"Accept": "application/json"})
        except httpx.HTTPError as e:
            raise TransientError(f"Google injoignable : {e}") from e
        if r.status_code >= 500:
            raise TransientError(f"Google indisponible ({r.status_code})")
        if r.status_code != 200:
            raise AuthenticationError(f"autorisation refusée par Google : {_error(r) or r.status_code}")
        try:
            body = r.json()
            self._token = (str(body["access_token"]), time.time() + int(body.get("expires_in") or 3600))
        except (ValueError, KeyError, TypeError):
            raise TransientError("réponse incomplète de Google") from None
        return self._token[0]

    def _get(self, url: str, params: dict[str, Any] | None = None, *, stream_to: Path | None = None) -> Any:
        """Lecture ; jeton refusé (révoqué ou expiré avant l'heure) renouvelé une fois, limite de débit attendue un
        moment, comme Google le demande (attente croissante)."""
        token, renewed, waits = self._access_token(), False, list(WAITS)
        while True:
            r = self._once(url, params, token, stream_to)
            if isinstance(r, int):
                return r
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    raise TransientError("réponse incomplète de Google") from None
            if r.status_code == 401 and not renewed:
                renewed, token = True, self._renewed(token)
                continue
            if waits and (r.status_code == 429 or (r.status_code == 403 and _reason(r) in RATE)):
                SLEEP(waits.pop(0))
                continue
            self._raise(r)

    def _renewed(self, stale: str) -> str:
        if self.secrets.get("relais"):
            return relais.token(self, stale=stale)
        self._token = None
        return self._access_token()

    def _once(self, url: str, params: dict[str, Any] | None, token: str, stream_to: Path | None) -> Any:
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        try:
            if stream_to is None:
                r = self.http.get(url, params=params, headers=headers)
            else:
                with self.http.stream("GET", url, params=params, headers=headers) as r:
                    if r.status_code == 200:
                        written = 0
                        with stream_to.open("wb") as out:
                            for chunk in r.iter_bytes():
                                written += len(chunk)
                                if written > self.max_bytes:
                                    raise UnsupportedError("fichier trop volumineux")
                                out.write(chunk)
                        return written
                    r.read()
        except httpx.HTTPError as e:
            raise TransientError(f"Google injoignable : {e}") from e
        return r

    @staticmethod
    def _raise(r: httpx.Response) -> None:
        error, reason = _error(r), _reason(r)
        message = str(error.get("message") or "") if isinstance(error, dict) else ""
        if r.status_code == 401:
            raise AuthenticationError("jeton Google refusé")
        if r.status_code == 429 or r.status_code >= 500 or reason in RATE:
            raise TransientError(f"Google occupé ({r.status_code} {reason})")
        if r.status_code == 404:
            raise NotFoundError(message or "élément introuvable")
        if r.status_code == 403:
            if reason in ("exportSizeLimitExceeded",):
                raise UnsupportedError("document Google trop volumineux pour l'export (10 Mo)")
            raise AccessDeniedError(message or reason or "accès refusé par Google")
        raise ConnectorError(f"erreur Google {r.status_code} {reason} {message}".strip())

    # ------------------------------------------------------------------ documents

    def _scopes(self) -> list[dict[str, Any]]:
        """Paramètres de liste : un Drive partagé à la fois, ou tout ce que voit le compte."""
        if self.shared_drive_ids:
            return [
                {"corpora": "drive", "driveId": d, "includeItemsFromAllDrives": "true", "supportsAllDrives": "true"}
                for d in self.shared_drive_ids
            ]
        corpora = "user" if self.mode == "personal" else "allDrives"
        return [{"corpora": corpora, "includeItemsFromAllDrives": "true", "supportsAllDrives": "true"}]

    def _wanted(self, f: dict[str, Any]) -> bool:
        if f.get("trashed") or f.get("mimeType") == FOLDER:
            return False
        if f.get("mimeType") in EXPORTS:
            return True
        if str(f.get("mimeType", "")).startswith("application/vnd.google-apps."):
            return False  # formulaires, dessins, raccourcis… : non indexés
        return Path(f.get("name", "")).suffix.lower() in self.extensions

    def _document(self, f: dict[str, Any]) -> SourceDocument:
        native = EXPORTS.get(f.get("mimeType", ""))
        name = f.get("name") or f["id"]
        filename = name if not native or name.lower().endswith(native[1]) else f"{name}{native[1]}"
        version = f.get("md5Checksum") or f.get("modifiedTime") or "0"
        owners = f.get("owners") or []
        drive = self._drive_names.get(f.get("driveId", ""), "")
        return SourceDocument(
            ref=DocumentRef(f["id"], version),
            title=Path(name).stem if not native else name,
            filename=filename,
            extension=Path(filename).suffix.lstrip(".").lower() or None,
            mime_type=native[0] if native else f.get("mimeType"),
            size_bytes=int(f["size"]) if f.get("size") else None,
            created_at=_time(f.get("createdTime")),
            modified_at=_time(f.get("modifiedTime")),
            author=(owners[0].get("displayName") if owners else None),
            location=drive or ("Mon Drive" if self.mode == "personal" else None),
            source_metadata={
                "id": f["id"],
                "mimeType": f.get("mimeType"),
                "driveId": f.get("driveId"),
                "webViewLink": f.get("webViewLink"),
            },  # fmt: skip
        )

    def _files(self) -> Iterator[dict[str, Any]]:
        for scope in self._scopes():
            token = None
            while True:
                params = {
                    **scope,
                    "q": f"trashed = false and mimeType != '{FOLDER}'",
                    "pageSize": 1000,
                    "fields": f"nextPageToken,incompleteSearch,files({FILE_FIELDS})",
                }
                if token:
                    params["pageToken"] = token
                page = self._get(f"{DRIVE}/files", params)
                if page.get("incompleteSearch"):
                    # Une liste incomplète ferait retirer de l'index des documents encore présents.
                    raise TransientError("liste Google Drive incomplète : nouvelle tentative plus tard")
                yield from page.get("files", [])
                token = page.get("nextPageToken")
                if not token:
                    break

    def _load_drive_names(self) -> None:
        for d in self.shared_drive_ids:
            if d not in self._drive_names:
                try:
                    self._drive_names[d] = self._get(f"{DRIVE}/drives/{d}", {"fields": "id,name"}).get("name", d)
                except NotFoundError as e:
                    raise AccessDeniedError(f"Drive partagé inaccessible : {d}") from e

    def list_documents(self) -> Iterator[SourceDocument]:
        self._load_drive_names()
        for f in self._files():
            if self._wanted(f):
                yield self._document(f)

    def test_connection(self) -> ConnectionReport:
        try:
            self._access_token()
            self._load_drive_names()
            scope = self._scopes()[0]
            page = self._get(f"{DRIVE}/files", {**scope, "pageSize": 1, "q": "trashed = false",
                                                "fields": "files(id)"})  # fmt: skip
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        where = ", ".join(self._drive_names.values()) or ("Mon Drive" if self.mode == "personal" else "Drive")
        return ConnectionReport(True, f"Connexion à Google Drive réussie ({where})",
                                {"exemple_trouve": bool(page.get("files"))})  # fmt: skip

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        items, token = [], None
        while True:
            params: dict[str, Any] = {"pageSize": 100, "fields": "nextPageToken,drives(id,name)"}
            if token:
                params["pageToken"] = token
            page = self._get(f"{DRIVE}/drives", params)
            items += [BrowseItem(d["id"], d.get("name", d["id"]), "container") for d in page.get("drives", [])]
            token = page.get("nextPageToken")
            if not token:
                return items

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        f = self._get(f"{DRIVE}/files/{ref.external_id}", {"fields": FILE_FIELDS, "supportsAllDrives": "true"})
        if f.get("trashed"):
            raise NotFoundError(ref.external_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        native = EXPORTS.get(f.get("mimeType", ""))
        if native:
            dest = dest_dir / f"content{native[1]}"
            size = self._get(f"{DRIVE}/files/{ref.external_id}/export", {"mimeType": native[0]}, stream_to=dest)
            return FetchedFile(dest, native[0], int(size))
        if str(f.get("mimeType", "")).startswith("application/vnd.google-apps."):
            raise UnsupportedError(f"type Google non pris en charge : {f.get('mimeType')}")
        if f.get("size") and int(f["size"]) > self.max_bytes:
            raise UnsupportedError("fichier trop volumineux")
        dest = dest_dir / f"content{Path(f.get('name', '')).suffix.lower()}"
        params = {"alt": "media", "supportsAllDrives": "true"}
        size = self._get(f"{DRIVE}/files/{ref.external_id}", params, stream_to=dest)
        return FetchedFile(dest, f.get("mimeType"), int(size))

    def external_link(self, ref: DocumentRef) -> str | None:
        return f"https://drive.google.com/open?id={ref.external_id}"

    # ------------------------------------------------------------------ changements

    def current_cursor(self) -> dict[str, Any]:
        tokens: dict[str, str] = {}
        for key in self.shared_drive_ids or [ALL]:
            params: dict[str, Any] = {"supportsAllDrives": "true"}
            if key != ALL:
                params["driveId"] = key
            tokens[key] = self._get(f"{DRIVE}/changes/startPageToken", params)["startPageToken"]
        return {"tokens": tokens}

    def list_changes(self, cursor) -> ChangeBatch:
        tokens = dict((cursor or {}).get("tokens") or {})
        if not tokens:
            return ChangeBatch((), self.current_cursor(), complete=True)
        self._load_drive_names()
        changes: list[Change] = []
        more = False
        for key, token in list(tokens.items()):
            params: dict[str, Any] = {
                "pageToken": token,
                "includeItemsFromAllDrives": "true",
                "supportsAllDrives": "true",
                "includeRemoved": "true",
                "pageSize": 500,
                "fields": f"nextPageToken,newStartPageToken,changes(fileId,removed,changeType,file({FILE_FIELDS}))",
            }
            if key != ALL:
                params["driveId"] = key
            page = self._get(f"{DRIVE}/changes", params)
            for c in page.get("changes", []):
                if c.get("changeType") == "drive":
                    continue
                f = c.get("file")
                if c.get("removed") or f is None or f.get("trashed") or not self._wanted(f):
                    changes.append(Change("delete", DocumentRef(c["fileId"])))
                else:
                    doc = self._document(f)
                    changes.append(Change("upsert", doc.ref, doc))
            if page.get("nextPageToken"):
                tokens[key], more = page["nextPageToken"], True
            else:
                tokens[key] = page.get("newStartPageToken", token)
        return ChangeBatch(tuple(changes), {"tokens": tokens}, complete=not more)

    # ------------------------------------------------------------------ identités et droits

    def _account(self) -> ExternalPrincipalRef:
        email = str(self.secrets.get("account_email") or "").strip().lower()
        if not email:
            raise AuthenticationError("compte Google du Drive personnel inconnu : reconnectez le Drive")
        return ExternalPrincipalRef("user", email)

    def list_principals(self) -> PrincipalSnapshot:
        if self.mode == "personal":
            me = self._account()
            snap = PrincipalSnapshot((me,), (), {me: PrincipalInfo(me.external_id, me.external_id, me.external_id)})
            self._known = {me}
            return snap
        info: dict[ExternalPrincipalRef, PrincipalInfo] = {}
        memberships: list[tuple[ExternalPrincipalRef, ExternalPrincipalRef]] = []
        domains: set[str] = set()
        for u in self._directory("users", {"customer": "my_customer", "maxResults": 500}, "users"):
            email = str(u.get("primaryEmail", "")).lower()
            if not email or u.get("suspended"):
                continue
            ref = ExternalPrincipalRef("user", email)
            info[ref] = PrincipalInfo((u.get("name") or {}).get("fullName"), email, email)
            domains.add(email.rsplit("@", 1)[-1])
        users = list(info)
        for g in self._directory("groups", {"customer": "my_customer", "maxResults": 200}, "groups"):
            email = str(g.get("email", "")).lower()
            if not email:
                continue
            group = ExternalPrincipalRef("group", email)
            info[group] = PrincipalInfo(g.get("name") or email, email, email)
            params = {"includeDerivedMembership": "true", "maxResults": 200}
            for m in self._directory(f"groups/{g.get('id') or email}/members", params, "members"):
                member = ExternalPrincipalRef("user", str(m.get("email", "")).lower())
                if m.get("type") == "USER" and member in info:
                    memberships.append((group, member))
        for domain in sorted(domains):  # partage « tout le domaine » : groupe implicite des comptes du domaine
            group = ExternalPrincipalRef("group", f"domain:{domain}")
            info[group] = PrincipalInfo(f"Tout le domaine {domain}", None, None)
            memberships += [(group, u) for u in users if u.external_id.endswith(f"@{domain}")]
        self._known = set(info)
        return PrincipalSnapshot(tuple(info), tuple(memberships), info)

    def _directory(self, path: str, params: dict[str, Any], key: str) -> Iterator[dict[str, Any]]:
        token = None
        while True:
            p = dict(params, **({"pageToken": token} if token else {}))
            page = self._get(f"{DIRECTORY}/{path}", p)
            yield from page.get(key, []) or []
            token = page.get("nextPageToken")
            if not token:
                return

    def _file_permissions(self, file_id: str) -> list[dict[str, Any]]:
        if file_id in self._permissions:
            return self._permissions[file_id]
        perms, token = [], None
        while True:
            params: dict[str, Any] = {"supportsAllDrives": "true", "pageSize": 100, "fields": PERMISSION_FIELDS}
            if token:
                params["pageToken"] = token
            page = self._get(f"{DRIVE}/files/{file_id}/permissions", params)
            perms += page.get("permissions", [])
            token = page.get("nextPageToken")
            if not token:
                break
        self._permissions[file_id] = perms
        return perms

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self.mode == "personal":
            me = self._account()
            return [DocumentAccess(r, (AccessEntry(me),), True, None, {"compte": me.external_id}) for r in refs]
        if self._known is None:
            self.list_principals()
        known = self._known or set()
        result = []
        for ref in refs:
            try:
                perms = self._file_permissions(ref.external_id)
            except (AccessDeniedError, NotFoundError) as e:
                result.append(DocumentAccess(ref, (), False, f"droits illisibles : {e}"))
                continue
            entries, ignored = [], []
            for p in perms:
                if p.get("deleted"):
                    continue
                if p.get("view"):  # vue publiée ou métadonnées seulement : ce n'est pas un droit de lire le fichier
                    ignored.append(f"vue {p['view']}")
                    continue
                kind = p.get("type")
                if kind == "anyone":
                    if self.public_links == "space":
                        entries.append(AccessEntry("space"))
                    else:
                        ignored.append("lien public")
                    continue
                if kind == "domain":
                    principal = ExternalPrincipalRef("group", f"domain:{str(p.get('domain', '')).lower()}")
                elif kind in ("user", "group"):
                    principal = ExternalPrincipalRef(kind, str(p.get("emailAddress", "")).lower())
                else:
                    ignored.append(str(kind))
                    continue
                # Drive n'a pas de refus explicite : une identité hors de l'annuaire ne donne aucun accès.
                if principal in known:
                    entries.append(AccessEntry(principal))
                else:
                    ignored.append(principal.external_id)
            result.append(
                DocumentAccess(
                    ref,
                    tuple(dict.fromkeys(entries)),
                    bool(perms),
                    None if perms else "aucun droit lisible",
                    {"permissions": perms, "ignorees": ignored},
                )
            )
        return result


__all__ = ["GoogleDriveConnector"]
