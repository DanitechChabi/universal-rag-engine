# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connecteur M-Files : un coffre M-Files, lecture seule, par l'API gRPC officielle (ADR-0085).

**Non validé sur un coffre réel** (directive 27.5) : le connecteur est testé contre un faux serveur
qui parle le protocole gRPC de M-Files avec les messages du paquet officiel ; il reste « en
développement » tant qu'un coffre de test ne l'a pas confirmé (docs/CONNECTORS.md §4).

Aucun appel n'est supposé : chaque méthode vient du paquet officiel ``mfiles-grpc`` (M-Files, licence
MIT, stubs générés des fichiers .proto) et de la documentation de developer.m-files.com, rappelées
dans l'ADR-0085 :

- connexion : ``mfiles_grpc.MFilesClient`` (canal TLS, métadonnées d'appel, erreurs décodées des
  en-têtes de fin) ; ``IRPCLogin.LogIn`` avec un compte M-Files ou Windows ; ``KeepAlive`` au moins
  toutes les ``keep_alive_interval_in_seconds`` (450 s par défaut, la session tombe après 15 min) ;
  ``UNAUTHENTICATED`` ⇒ nouvelle connexion ; un échec de connexion n'est jamais réessayé en boucle
  (protection du serveur contre les attaques) ; ``LogOut`` libère la licence ;
- liste : ``IRPCSearch.SearchObjects`` avec une seule liste de conditions (ET), pagination par clé
  (tri -102 sur l'identifiant, condition « identifiant > dernier vu »), « non supprimé », classe
  (propriété 100, choix multiple pour un OU) ; puis
  ``IRPCObjectOperations.GetObjectVersionAndPropertiesOfMultipleObjects`` (dernières versions) ;
- contenu : ``DownloadFile_Begin`` / ``DownloadFile_ReadBlock`` (4 Mio au plus) / ``DownloadFile_Stop``
  (toujours appelé) ; l'empreinte MD5 donnée par M-Files est vérifiée ;
- droits : ``GetEffectivePermissions`` : M-Files lui-même liste chaque utilisateur qui peut voir la
  version (listes nommées, groupes, pseudo-utilisateurs, droits automatiques et refus compris) ;
  ``GetSecurityOfMultipleObjects`` garde la liste brute pour l'audit ;
- identités : ``IRPCVault.GetUsersAndUserContainers`` (identifiants, noms, groupes et membres) ;
  si le compte a le droit « gérer les utilisateurs » : ``IRPCUsersAdmin.GetUsers`` (nom de connexion)
  et ``IRPCLoginsAdmin.GetLogins`` (adresse électronique) pour proposer les correspondances.

Changements (pas de journal M-Files documenté) : documents dont la propriété 21 « Dernière
modification » est postérieure au repère, avec une marge de 10 minutes et la mémoire des versions
déjà vues (aucun doublon) ; objets supprimés si le compte peut les voir. Les objets détruits, les
fichiers retirés et les changements de droits sans nouvelle version sont rattrapés par le contrôle
complet quotidien.

Touches propres à Ragoria : M-Files décide qui voit quoi (aucune règle recalculée, donc aucun écart
possible) ; les droits sont **revérifiés auprès de M-Files à chaque question** (``late_check``) ;
l'empreinte de chaque fichier est contrôlée au téléchargement ; le test de connexion dit ce que le
compte technique peut réellement lire.

Configuration : ``address`` (``hôte:port`` ; port 443 pour M-Files Cloud, 7766 par défaut sur site),
``vault_guid`` (``{…}``), ``tls`` (vrai par défaut), ``ca_certificate`` (PEM, autorité interne),
``certificate`` (PEM, certificat accepté à l'écran, ADR-0114),
``auth`` (``mfiles`` | ``windows`` | ``oauth`` : connexion en un clic par l'extension OAuth du coffre),
``username``, ``domain`` (Windows), ``oauth`` (réglages de l'extension, sans secret), ``object_types`` (``[0]`` :
documents), ``classes`` (identifiants ; vide = toutes), ``include_extensions``, ``max_bytes``,
``page_size``. Identifiants (chiffrés) : ``{"password": …}`` ou, en un clic,
``{"refresh_token": …, "client_secret"?: …}`` (renouvelés sous verrou par ``refresh_secrets``,
enregistrés avant usage).
"""

from __future__ import annotations

import contextlib
import hashlib
import mimetypes
import os
import re
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import unquote, urlsplit

import grpc
import httpx
from cryptography import x509
from cryptography.x509.oid import NameOID
from mfiles import (
    IRPCLogin_pb2,
    IRPCLogin_pb2_grpc,
    IRPCLoginsAdmin_pb2,
    IRPCLoginsAdmin_pb2_grpc,
    IRPCObjectOperations_pb2,
    IRPCObjectOperations_pb2_grpc,
    IRPCPropertyDefs_pb2,
    IRPCPropertyDefs_pb2_grpc,
    IRPCQueryVersion_pb2,
    IRPCQueryVersion_pb2_grpc,
    IRPCSearch_pb2,
    IRPCSearch_pb2_grpc,
    IRPCUsersAdmin_pb2,
    IRPCUsersAdmin_pb2_grpc,
    IRPCVault_pb2,
    IRPCVault_pb2_grpc,
    IRPCVaults_pb2,
    IRPCVaults_pb2_grpc,
    enums_pb2,
    structs_pb2,
)
from mfiles_grpc import Config, MFilesClient, MFilesError, decode_version, sso
from mfiles_grpc import client as mfiles_client
from mfiles_grpc.values import (
    integer,
    is_not_deleted,
    is_object_type,
    lookup,
    multi_select_lookup,
    property_condition,
    status_condition,
    timestamp,
)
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
from urag_connectors_base.net import inside

# Identifiants fixes, d'après la documentation (guides « Search » et « Read an object ») :
PROP_TITLE, PROP_CREATED, PROP_LAST_MODIFIED, PROP_CREATED_BY, PROP_CLASS = 0, 20, 21, 25, 100
VALUE_LIST_CLASSES = 1  # la propriété 100 « Classe » est une référence à la liste 1
SORT_BY_OBJECT_ID = -102  # tri croissant seulement (guide « Paging »)
BLOCK = 4 * 1024 * 1024  # DownloadFile_ReadBlock : 4 Mio au plus
MARGIN = timedelta(minutes=10)  # marge de reprise des changements (horodatage d'écriture non garanti)
CALL_TIMEOUT = 120  # secondes, par appel
ZERO_MD5 = "0" * 32  # empreinte non fournie

# Codes d'erreur M-Files (page « Errors »), en entiers non signés.
E_AUTHENTICATION_FAILED = 0x8004001A
E_NOT_FOUND = 0x8004000B
E_NOT_FOUND_X = 0x800408A4
E_ACCESS_DENIED = 0x800407E4
E_LACKING_VAULT_RIGHTS = 0x800400A9
E_LACKING_DOC_RIGHTS = 0x800400AA
E_UNKNOWN_VAULT = 0x80040020
E_INVALID_VAULT_GUID = 0x80040034
E_LOGIN_REQUIRED = 0x80040043
E_NOTIMPL = 0x80004001
RETRY_LATER = {0x80040061, 0x80040178, 0x80040924, 0x80040086, 0x80040044, 0x80040019}

DEFAULT_EXTENSIONS = (
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".txt",
    ".csv",
    ".rtf",
    ".html",
    ".htm",
    ".md",
    ".odt",
    ".ods",
    ".odp",
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".msg",
    ".eml",
)
GUID_RE = re.compile(r"^\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}$")
ADDRESS_RE = re.compile(r"^(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::(\d{1,5}))?$")
EXTERNAL_ID_RE = re.compile(r"^(-?\d+)-(\d+)-(\d+)$")  # {type d'objet}-{objet}-{fichier}
CLOUD_SUFFIX = ".cloudvault.m-files.com"

CLIENT_FACTORY: Callable[[Config], MFilesClient] | None = None  # tests : client vers le faux serveur
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux fournisseur d'identité (httpx.MockTransport)


def parse_address(value: str) -> str:
    """``hôte[:port]`` → ``hôte:port`` ; sans port : 443 pour M-Files Cloud, 7766 sur site (page « Connecting »)."""
    value = value.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
    m = ADDRESS_RE.match(value)
    if not m:
        raise UnsupportedError(f"adresse du serveur M-Files invalide : {value!r} (attendu : hôte:port)")
    if m.group(1):
        if not 0 < int(m.group(1)) < 65536:
            raise UnsupportedError("port du serveur M-Files invalide")
        return value
    return f"{value}:{443 if value.lower().endswith(CLOUD_SUFFIX) else 7766}"


# ------------------------------------------------------------------ connexion par la seule adresse (ADR-0113)

SERVER_LEVEL = "{00000000-0000-0000-0000-000000000000}"  # session sur le serveur, sans coffre (page « Authentication »)
GUID_ANYWHERE = re.compile(r"\{?([0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12})\}?")
PROBE_S = 6


def vault_in(value: str) -> str:
    """Identifiant de coffre lu dans une adresse collée (``m-files://show/…``, M-Files Web), sinon vide."""
    m = GUID_ANYWHERE.search(unquote(value))
    return f"{{{m.group(1).upper()}}}" if m else ""


def endpoints(value: str) -> list[tuple[str, bool]]:
    """Adresse collée → (``hôte:port``, chiffré) à essayer, le plus sûr d'abord. Ports de la page
    « Connecting » : 443 chez M-Files Cloud, 7766 par défaut sur site, où le serveur parle en clair tant que son
    administrateur n'a pas posé de certificat. Le clair n'est proposé que sur le réseau interne."""
    raw = value.strip()
    if raw.lower().startswith("m-files:"):
        raise UnsupportedError("ce lien M-Files ne dit pas sur quel serveur il ouvre : donnez l'adresse du serveur")
    parts = urlsplit(raw if "://" in raw else f"//{raw}")
    try:
        host, port = parts.hostname or "", parts.port
    except ValueError:
        host, port = "", None
    if not ADDRESS_RE.match(f"[{host}]" if ":" in host else host):
        raise UnsupportedError("adresse du serveur M-Files invalide (exemple : mfiles.entreprise.bj)")
    name = f"[{host}]" if ":" in host else host
    if host.lower().endswith(CLOUD_SUFFIX):
        return [(f"{name}:{port or 443}", True)]
    ports = [port, 7766] if port and port != 7766 else [7766, 443]
    local = CLIENT_FACTORY is not None or inside(host, ports[0])
    out = [(f"{name}:{p}", True) for p in ports]
    return out + ([(f"{name}:{p}", False) for p in ports if p != 443] if local else [])


def _open(cfg: Config, certificate: str = "", *, authority: str = "") -> MFilesClient:
    """Canal vers le serveur. ``certificate`` : celui que la personne a accepté à l'écran, lui seul (ADR-0114) ;
    ``authority`` : autorité de l'entreprise collée par l'administrateur, vérification ordinaire."""
    factory = CLIENT_FACTORY or (lambda c: MFilesClient(c, client_name="Ragoria"))
    pem = certificate or authority
    if not (pem and cfg.tls):
        return factory(cfg)
    fd, cfg.ca_cert = tempfile.mkstemp(suffix=".pem")  # le paquet lit un fichier : copie retirée aussitôt lue
    try:
        with os.fdopen(fd, "w") as f:
            f.write(pem)
        client = factory(cfg)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(cfg.ca_cert)
    if certificate and CLIENT_FACTORY is None:
        _expect(client, cfg, certificate)
    return client


def _expect(client: MFilesClient, cfg: Config, certificate: str) -> None:
    """gRPC compare toujours le nom du certificat à l'adresse. Un serveur ouvert par son nom court présente souvent
    un autre nom : c'est alors celui du certificat accepté qui est attendu. Le paquet n'a pas de réglage pour cela ;
    son canal est refait à l'identique, avec ce nom en plus."""
    name = _name_in(certificate)
    if not name or name == urlsplit(f"//{cfg.address}").hostname:
        return
    client._channel.close()
    client._channel = grpc.secure_channel(
        cfg.address,
        grpc.ssl_channel_credentials(root_certificates=certificate.encode()),
        options=[
            ("grpc.max_receive_message_length", mfiles_client.MAX_RECEIVE_MESSAGE_BYTES),
            ("grpc.max_send_message_length", mfiles_client.MAX_SEND_MESSAGE_BYTES),
            ("grpc.ssl_target_name_override", name),
        ],
    )
    client.channel = grpc.intercept_channel(client._channel, mfiles_client._MetadataInterceptor(client))
    client.login = IRPCLogin_pb2_grpc.IRPCLoginStub(client.channel)


def _name_in(certificate: str) -> str:
    try:
        cert = x509.load_pem_x509_certificate(certificate.encode())
        try:
            names = [str(n.value) for n in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value]
        except x509.ExtensionNotFound:
            names = [str(a.value) for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    except ValueError:
        return ""
    return names[0].replace("*.", "ragoria.", 1) if names else ""  # *.mairie.bj vaut pour tout nom de ce domaine


def recognize(value: str, certificate: str = "") -> dict[str, Any] | None:
    """M-Files répond-il à cette adresse ? ``QueryVersion`` est permis sans session (page « Authentication »)."""

    def ask(endpoint: tuple[str, bool]) -> dict[str, Any] | None:
        address, tls = endpoint
        client = _open(Config(address=address, vault="", tls=tls), certificate)
        try:
            stub = client.stub(IRPCQueryVersion_pb2_grpc.IRPCQueryVersionStub)
            version = stub.QueryVersion(IRPCQueryVersion_pb2.QueryVersionRequest(), timeout=PROBE_S).server_version
            if not version:
                return None
            return {"address": address, "tls": tls, "version": decode_version(version), "vault": vault_in(value),
                    "sso": tls and _has_sso(client, vault_in(value))}  # fmt: skip
        except (MFilesError, grpc.RpcError):
            return None
        finally:
            client.close()

    found = endpoints(value)
    with ThreadPoolExecutor(len(found)) as pool:
        return next((r for r in pool.map(ask, found) if r), None)


def _has_sso(client: MFilesClient, vault: str) -> bool:
    """Connexion d'entreprise proposée par le serveur (extension OAuth) : l'accord se donne alors en un clic."""
    try:
        settings = sso.find_oauth_config(client, vault)
        return bool(vault or settings.vault_guid)
    except (sso.SsoError, MFilesError, grpc.RpcError, OSError):
        return False


def account_kind(username: str) -> dict[str, str]:
    """``DOMAINE\\nom`` : compte Windows ; ``nom`` : compte M-Files. Une seule tentative, jamais les deux : un
    mot de passe faux essayé deux fois rapprocherait la personne du blocage de son compte."""
    domain, sep, name = username.strip().partition("\\")
    if sep and domain and name:
        return {"auth": "windows", "domain": domain, "username": name}
    return {"auth": "mfiles", "username": username.strip()}


def list_vaults(address: str, tls: bool, username: str, password: str, certificate: str = "") -> list[dict[str, str]]:
    """Coffres ouverts à ce compte : session sur le serveur (coffre nul), puis ``IRPCVaults.GetVaults``."""
    config = {"address": address, "vault_guid": SERVER_LEVEL, "tls": tls, "certificate": certificate}
    connector = MFilesConnector({**config, **account_kind(username)}, {"password": password})
    with connector:
        r = connector._call(
            IRPCVaults_pb2_grpc.IRPCVaultsStub,
            "GetVaults",
            IRPCVaults_pb2.GetVaultsRequest(exclude_vaults_user_cannot_access=True),
        )
    return [{"guid": v.guid.upper(), "name": v.display_name or v.guid} for v in r.vaults]


def object_key(object_type: int, object_id: int) -> str:
    return f"{object_type}-{object_id}"


def split_id(external_id: str) -> tuple[int, int, int]:
    m = EXTERNAL_ID_RE.match(external_id)
    if not m:
        raise NotFoundError(external_id)
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def _obj_id(object_type: int, object_id: int) -> structs_pb2.ObjID:
    return structs_pb2.ObjID(type=object_type, item_id=structs_pb2.ItemID(internal_id=object_id))


def _when(ts: Any) -> datetime | None:
    if ts is None or (ts.seconds == 0 and ts.nanos == 0):
        return None
    return ts.ToDatetime(tzinfo=UTC)


def _format(value: structs_pb2.TypedValue) -> Any:
    """Valeur typée → valeur JSON lisible (guide « Read an object » : selon le membre renseigné)."""
    if value.is_null_value:
        return None
    data = value.data
    kind = data.WhichOneof("data")
    if kind in ("text", "multi_line_text", "decimal_number"):
        return getattr(data, kind)
    if kind in ("integer", "integer64", "real_number", "boolean"):
        return getattr(data, kind)
    if kind in ("date", "timestamp", "time", "filetime"):
        when = _when(getattr(data, kind))
        return when.date().isoformat() if kind == "date" and when else (when.isoformat() if when else None)
    if kind == "lookup":
        return data.lookup.value_list_item_info.name or None
    if kind == "multi_select_lookup":
        return [x.value_list_item_info.name for x in data.multi_select_lookup.values if x.value_list_item_info.name]
    return None


def anonymous_client(address: str, vault: str = "") -> MFilesClient:
    """Canal TLS sans session, pour les appels permis sans connexion (``QueryVersion``,
    ``GetAuthenticationConfiguration``) : sert au départ de la connexion en un clic."""
    return _open(Config(address=parse_address(address), vault=vault, tls=True))


def oauth_config(values: dict[str, Any]) -> sso.OAuthConfig:
    """Réglages de l'extension OAuth du coffre, gardés dans la configuration de la source (sans secret)."""
    required = ("plugin_name", "client_id", "authorization_endpoint", "token_endpoint")
    if not all(values.get(k) for k in required):
        raise UnsupportedError("réglages de connexion M-Files incomplets : refaire la connexion en un clic")
    for key in ("authorization_endpoint", "token_endpoint"):
        if urlsplit(str(values[key])).scheme != "https":
            raise UnsupportedError("adresse du fournisseur d'identité non sécurisée (https exigé)")
    return sso.OAuthConfig(
        plugin_name=str(values["plugin_name"]),
        configuration_scope=str(values.get("configuration_scope") or ""),
        vault_guid=str(values.get("vault_guid") or ""),
        client_id=str(values["client_id"]),
        authorization_endpoint=str(values["authorization_endpoint"]),
        token_endpoint=str(values["token_endpoint"]),
        scopes=tuple(str(x) for x in values.get("scopes") or ()),
        redirect_uri=str(values.get("redirect_uri") or ""),
        resource=str(values.get("resource") or ""),
        use_id_token=values.get("use_id_token", True) is not False,
    )


def oauth_settings(config: sso.OAuthConfig) -> dict[str, Any]:
    """Inverse de ``oauth_config`` : ce qui est gardé en clair (le secret client éventuel part à part)."""
    return {
        "plugin_name": config.plugin_name,
        "configuration_scope": config.configuration_scope,
        "vault_guid": config.vault_guid,
        "client_id": config.client_id,
        "authorization_endpoint": config.authorization_endpoint,
        "token_endpoint": config.token_endpoint,
        "scopes": list(config.scopes),
        "resource": config.resource,
        "use_id_token": config.use_id_token,
    }


def token_request(config: sso.OAuthConfig, client_secret: Any, form: dict[str, str]) -> dict[str, Any]:
    """Appel au point de jeton du fournisseur d'identité (formulaire, réponse JSON)."""
    if urlsplit(config.token_endpoint).scheme != "https":
        raise AuthenticationError("point de jeton non sécurisé refusé")
    if client_secret:
        form = {**form, "client_secret": str(client_secret)}
    try:
        with httpx.Client(timeout=30, transport=TRANSPORT, follow_redirects=False) as http:
            r = http.post(config.token_endpoint, data=form, headers={"Accept": "application/json"})
    except httpx.HTTPError as e:
        raise TransientError(f"fournisseur d'identité injoignable : {e}") from e
    if r.status_code >= 500:
        raise TransientError(f"fournisseur d'identité indisponible ({r.status_code})")
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code != 200 or not isinstance(body, dict):
        code = body.get("error") if isinstance(body, dict) else None
        if code == "invalid_grant":
            raise AuthenticationError("connexion M-Files expirée : refaites la connexion en un clic")
        raise AuthenticationError(f"fournisseur d'identité : refus ({code or r.status_code})")
    return body


class MFilesConnector(BaseConnector):
    kind: ClassVar[str] = "mfiles"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=True, access=True, late_check=True, browse=True)

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.address = parse_address(str(config.get("address") or ""))
        self.vault = str(config.get("vault_guid") or "").strip()
        if not GUID_RE.match(self.vault):
            raise UnsupportedError("identifiant du coffre M-Files invalide (attendu : {xxxxxxxx-xxxx-…})")
        self.tls = config.get("tls", True) is not False
        self.ca_certificate = str(config.get("ca_certificate") or "").strip()  # autorité collée par l'administrateur
        self.certificate = str(config.get("certificate") or "").strip()  # accepté à l'écran (ADR-0114)
        self.auth = str(config.get("auth") or "mfiles")
        if self.auth not in ("mfiles", "windows", "oauth"):
            raise UnsupportedError("mode d'authentification M-Files inconnu (mfiles, windows ou oauth)")
        self.oauth: sso.OAuthConfig | None = None
        if self.auth == "oauth":  # connexion en un clic : extension OAuth du coffre (ADR-0085)
            self.oauth = oauth_config(config.get("oauth") or {})
            if not self.tls:
                raise UnsupportedError("la connexion en un clic exige TLS (jetons jamais envoyés en clair)")
        self.username = str(config.get("username") or "").strip()
        self.domain = str(config.get("domain") or "").strip()
        if not self.username and self.auth != "oauth":
            raise UnsupportedError("compte technique M-Files manquant")
        self.object_types = [int(t) for t in config.get("object_types") or [0]]
        self.classes = [int(c) for c in config.get("classes") or []]
        self.extensions = tuple(e.lower() for e in config.get("include_extensions") or DEFAULT_EXTENSIONS)
        self.max_bytes = int(config.get("max_bytes") or 100 * 1024 * 1024)
        self.page_size = max(1, min(int(config.get("page_size") or 200), 1000))
        self._client: MFilesClient | None = None
        self._alive_at = 0.0
        self._alive_every = 450.0
        self._connected_once = False
        self._session: structs_pb2.SessionData | None = None
        self._props: dict[int, str] | None = None
        self._classes: dict[int, str] | None = None
        self._vault_name: str | None = None
        self._known: set[ExternalPrincipalRef] | None = None
        self._latest: dict[str, structs_pb2.ObjVer] = {}  # objet → dernière version vue
        self._email_note: str | None = None

    # ------------------------------------------------------------------ connexion

    def _new_client(self) -> MFilesClient:
        cfg = Config(
            address=self.address,
            vault=self.vault,
            tls=self.tls,
            username=self.username,
            password=str(self.secrets.get("password") or ""),
        )
        return _open(cfg, self.certificate, authority=self.ca_certificate)

    def _log_in(self, client: MFilesClient) -> None:
        if self.auth == "oauth":
            self._log_in_oauth(client)
            return
        password = str(self.secrets.get("password") or "")
        if not password:
            raise AuthenticationError("mot de passe du compte technique M-Files absent")
        try:
            if self.auth == "windows":  # page « Authentication » : identifiants Windows avec leur domaine
                credentials = structs_pb2.Credentials(
                    type=enums_pb2.CREDENTIALS_TYPE_WINDOWS,
                    username=self.username,
                    password=password,
                    domain=self.domain,
                )
                auth = structs_pb2.AuthDataClient(
                    type=enums_pb2.AUTH_DATA_TYPE_CREDENTIALS,
                    data=structs_pb2.AuthDataClientUnion(credentials=credentials),
                )
                session = client._log_in(auth)
            else:
                session = client.log_in_with_password(self.username, password)
        except MFilesError as e:
            raise self._translate(e, login=True) from None
        except RuntimeError as e:  # authentification en plusieurs étapes : non prise en charge ici
            raise AuthenticationError(f"connexion M-Files incomplète : {e}") from None
        self._started(session)

    def _started(self, session: structs_pb2.SessionData) -> None:
        self._session = session
        self._alive_every = float(session.keep_alive_interval_in_seconds or 450)
        self._alive_at = time.monotonic()
        self._connected_once = True

    # ------------------------------------------------------------------ connexion en un clic (OAuth)

    def _rotate(self, current: dict[str, Any]) -> dict[str, Any]:
        """Jeton pour ``LogIn`` : celui déjà obtenu s'il vit encore 2 minutes, sinon un nouveau, obtenu
        avec le jeton de rafraîchissement (page « Authentication » : le nouveau jeton de rafraîchissement
        éventuel remplace l'ancien et doit être enregistré avant tout usage)."""
        assert self.oauth is not None
        if current.get("login_token") and float(current.get("login_token_expires") or 0) > time.time() + 120:
            return current
        refresh_token = str(current.get("refresh_token") or "")
        if not refresh_token:
            raise AuthenticationError("connexion M-Files à refaire : aucun jeton de rafraîchissement")
        tokens = token_request(self.oauth, current.get("client_secret"),
                               {"grant_type": "refresh_token", "refresh_token": refresh_token,
                                "client_id": self.oauth.client_id})  # fmt: skip
        return {
            **current,
            "refresh_token": tokens.get("refresh_token") or refresh_token,
            "login_token": sso.token_for_log_in(self.oauth, tokens),
            # durée lue à chaque fois dans la réponse, jamais supposée (page « Authentication »)
            "login_token_expires": time.time() + max(60, int(tokens.get("expires_in") or 300)),
        }

    def _log_in_oauth(self, client: MFilesClient) -> None:
        assert self.oauth is not None
        if self.refresh_secrets is not None:
            self.secrets = self.refresh_secrets(self._rotate)
        else:
            self.secrets = self._rotate(dict(self.secrets))
        try:
            session = client.log_in_with_token(str(self.secrets["login_token"]), self.oauth.plugin_name,
                                               self.oauth.configuration_scope, self.oauth.vault_guid)  # fmt: skip
        except MFilesError as e:
            raise self._translate(e, login=True) from None
        except RuntimeError as e:
            raise AuthenticationError(f"connexion M-Files incomplète : {e}") from None
        self._started(session)

    def open(self) -> None:
        if self._client is not None:
            return
        client = self._new_client()
        try:
            self._log_in(client)
        except BaseException:
            client.close()
            raise
        self._client = client

    def close(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            with contextlib.suppress(Exception):
                client.close()  # LogOut : libère la licence de la session
        self._latest.clear()

    @property
    def client(self) -> MFilesClient:
        self.open()
        assert self._client is not None
        return self._client

    def _translate(self, e: MFilesError, login: bool = False) -> ConnectorError:
        code = e.hresult
        status = e.status
        if status == grpc.StatusCode.UNAVAILABLE:
            if self._connected_once:
                return TransientError(f"serveur M-Files injoignable : {e.message}")
            return ConnectorError(f"serveur M-Files injoignable ({self.address}) : vérifiez l'adresse, le port et TLS")
        if status in (grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.CANCELLED):
            return TransientError("délai dépassé en attendant M-Files")
        if status == grpc.StatusCode.UNIMPLEMENTED or code == E_NOTIMPL:
            return UnsupportedError("fonction absente de ce serveur M-Files (version trop ancienne ?)")
        if status == grpc.StatusCode.UNAUTHENTICATED:
            return AuthenticationError("session M-Files refusée")
        if code is not None and e.has(E_AUTHENTICATION_FAILED):
            return AuthenticationError("identifiants M-Files refusés (compte, mot de passe ou connexion bloquée)")
        if code in (E_UNKNOWN_VAULT, E_INVALID_VAULT_GUID):
            return AuthenticationError("coffre M-Files introuvable sur ce serveur : vérifiez son identifiant")
        if code is not None and (code in RETRY_LATER or any(c in RETRY_LATER for c in e.codes)):
            return TransientError(f"M-Files occupé ou coffre hors ligne ({e.hresult_hex})")
        if code is not None and (
            e.has(E_ACCESS_DENIED) or e.has(E_LACKING_VAULT_RIGHTS) or e.has(E_LACKING_DOC_RIGHTS)
        ):
            return AccessDeniedError("accès refusé par M-Files au compte technique")
        if code is not None and (e.has(E_NOT_FOUND) or e.has(E_NOT_FOUND_X)):
            return NotFoundError("élément introuvable dans M-Files")
        if login:
            return AuthenticationError(f"connexion M-Files refusée ({e.hresult_hex or status.name})")
        return ConnectorError(f"erreur M-Files {e.hresult_hex or status.name} : {e.message}".strip())

    def _call(self, stub_class: Any, method: str, request: Any) -> Any:
        """Un appel, avec maintien de la session et une reconnexion si elle a expiré."""
        for attempt in range(2):
            client = self.client
            if time.monotonic() - self._alive_at > self._alive_every * 0.8:
                with contextlib.suppress(MFilesError):
                    client.login.KeepAlive(IRPCLogin_pb2.KeepAliveRequest(), timeout=CALL_TIMEOUT)
                self._alive_at = time.monotonic()
            try:
                return getattr(client.stub(stub_class), method)(request, timeout=CALL_TIMEOUT)
            except MFilesError as e:
                if e.status == grpc.StatusCode.UNAUTHENTICATED and attempt == 0:
                    client.session_id = b""  # session expirée : on se reconnecte une fois
                    self._log_in(client)
                    continue
                raise self._translate(e) from None
        raise ConnectorError("appel M-Files impossible")

    # ------------------------------------------------------------------ structure du coffre

    def _vault(self) -> str:
        if self._vault_name is None:
            try:
                r = self._call(IRPCVault_pb2_grpc.IRPCVaultStub, "GetVault", IRPCVault_pb2.GetVaultRequest())
                self._vault_name = r.vault.display_name or self.vault
            except ConnectorError:
                self._vault_name = self.vault
        return self._vault_name

    def _property_names(self) -> dict[int, str]:
        if self._props is None:
            r = self._call(
                IRPCPropertyDefs_pb2_grpc.IRPCPropertyDefsStub,
                "GetPropertyDefs",
                IRPCPropertyDefs_pb2.GetPropertyDefsRequest(),
            )
            self._props = {p.id: p.name for p in r.property_defs}
        return self._props

    def _class_names(self) -> dict[int, str]:
        if self._classes is None:
            r = self._call(
                IRPCPropertyDefs_pb2_grpc.IRPCPropertyDefsStub,
                "GetObjectClassesAndGroups",
                IRPCPropertyDefs_pb2.GetObjectClassesAndGroupsRequest(),
            )
            self._classes = {
                c.base_info.item_info.obj_id.item_id.internal_id: c.base_info.item_info.name
                for c in r.classes
                if c.object_type in self.object_types
            }
        return self._classes

    def browse(self, container: str | None = None) -> list[BrowseItem]:
        return [BrowseItem(str(i), n, "document_class") for i, n in sorted(self._class_names().items())]

    # ------------------------------------------------------------------ recherche

    def _conditions(self, object_type: int, *extra: structs_pb2.SearchCondition, deleted: bool = False) -> list:
        conditions = [is_object_type(object_type)]
        if deleted:
            conditions.append(
                status_condition(
                    enums_pb2.STATUS_TYPE_IS_DELETED,
                    enums_pb2.CONDITION_TYPE_EQUAL,
                    structs_pb2.TypedValue(
                        type=enums_pb2.DATATYPE_BOOLEAN, data=structs_pb2.TypedValueUnion(boolean=True)
                    ),
                )
            )
        else:
            conditions.append(is_not_deleted())
        if self.classes:  # OU sur une référence : égalité à une valeur à choix multiple (concept « Search »)
            value = (
                lookup(VALUE_LIST_CLASSES, self.classes[0])
                if len(self.classes) == 1
                else multi_select_lookup(VALUE_LIST_CLASSES, *self.classes)
            )
            conditions.append(property_condition(PROP_CLASS, enums_pb2.CONDITION_TYPE_EQUAL, value))
        conditions.extend(extra)
        return [structs_pb2.SearchConditionArray(value=conditions)]

    def _search_page(self, conditions: list, after: int, limit: int) -> tuple[list, bool]:
        """Une page, triée par identifiant croissant, au-delà de ``after`` (guide « Paging »)."""
        conds = [
            structs_pb2.SearchConditionArray(
                value=[
                    *conditions[0].value,
                    status_condition(
                        enums_pb2.STATUS_TYPE_OBJECT_ID, enums_pb2.CONDITION_TYPE_GREATER_THAN, integer(after)
                    ),
                ]
            )
        ]
        sorting = structs_pb2.SearchResultsSorting(
            rules=structs_pb2.SortRuleValueArray(values=[structs_pb2.SortRule(key=SORT_BY_OBJECT_ID)])
        )
        r = self._call(
            IRPCSearch_pb2_grpc.IRPCSearchStub,
            "SearchObjects",
            IRPCSearch_pb2.SearchObjectsRequest(conditions=conds, sorting=sorting, limit=limit),
        )
        return list(r.results), bool(r.has_more_results)

    def _read(self, items: Sequence[structs_pb2.ObjID]) -> list[tuple[Any, Any]]:
        """Dernières versions et propriétés ; les objets disparus ou illisibles sont simplement absents."""
        if not items:
            return []
        request = IRPCObjectOperations_pb2.GetObjectVersionAndPropertiesOfMultipleObjectsRequest(
            obj_vers=[structs_pb2.ObjVer(obj_id=i) for i in items],
            latest_versions=True,
            allow_missing_object_versions=True,
        )
        r = self._call(
            IRPCObjectOperations_pb2_grpc.IRPCObjectOperationsStub,
            "GetObjectVersionAndPropertiesOfMultipleObjects",
            request,
        )
        out = []
        for ov, props in zip(r.objects, r.properties, strict=False):
            oid = ov.object_info.obj_id
            self._latest[object_key(oid.type, oid.item_id.internal_id)] = structs_pb2.ObjVer(
                obj_id=oid, version=ov.version_info.version
            )
            out.append((ov, props))
        return out

    def _documents(self, ov: Any, props: Any) -> list[SourceDocument]:
        """Un document Ragoria par fichier de l'objet (identifiant externe = objet + fichier)."""
        info, version = ov.object_info, ov.version_info
        otype, oid = info.obj_id.type, info.obj_id.item_id.internal_id
        names = self._property_names()
        values: dict[int, Any] = {p.property_def: p.value for p in props.value}
        properties = {names.get(k, str(k)): _format(v) for k, v in values.items()}
        doc_class = _format(values[PROP_CLASS]) if PROP_CLASS in values else None
        author = _format(values[PROP_CREATED_BY]) if PROP_CREATED_BY in values else None
        created = _when(values[PROP_CREATED].data.timestamp) if PROP_CREATED in values else _when(info.created_at_utc)
        files = list(version.files)
        docs = []
        for f in files:
            if f.is_missing:
                continue
            ext = f".{f.extension.lower()}" if f.extension else ""
            if ext not in self.extensions:
                continue
            file_id = f.file_ver.file_id.internal_id
            title = (
                version.title if (version.is_single_file_object or len(files) == 1) else f"{version.title} · {f.title}"
            )
            md5 = f.md5_checksum.lower() if f.md5_checksum and f.md5_checksum != ZERO_MD5 else None
            docs.append(
                SourceDocument(
                    ref=DocumentRef(f"{otype}-{oid}-{file_id}", str(version.version.internal_version)),
                    title=title or f.title,
                    filename=f"{f.title}{ext}",
                    extension=ext.lstrip(".") or None,
                    mime_type=mimetypes.guess_type(f"x{ext}")[0],
                    size_bytes=int(f.size) if f.size else None,
                    created_at=created,
                    modified_at=_when(version.last_modified_at_utc),
                    author=author if isinstance(author, str) else None,
                    doc_class=doc_class if isinstance(doc_class, str) else None,
                    location=" · ".join(x for x in ("M-Files", self._vault(), doc_class) if isinstance(x, str) and x),
                    metadata={k: v for k, v in properties.items() if v not in (None, "", [])},
                    source_metadata={
                        "vault": self.vault,
                        "objectType": otype,
                        "objectId": oid,
                        "objectVersion": version.version.internal_version,
                        "objectGuid": info.guid,
                        "fileId": file_id,
                        "fileVersion": f.file_ver.internal_version,
                        "md5": md5,
                    },
                    content_hash=md5,
                )
            )
        return docs

    def _scan(self, conditions: list, after: int) -> Iterator[tuple[list, int, bool]]:
        """Pages successives : (objets lus, dernier identifiant, d'autres pages suivent ?)."""
        while True:
            results, more = self._search_page(conditions, after, self.page_size)
            if not results:
                return
            after = results[-1].object.object_info.obj_id.item_id.internal_id
            yield self._read([r.object.object_info.obj_id for r in results]), after, more
            if not more:
                return

    def list_documents(self) -> Iterator[SourceDocument]:
        for otype in self.object_types:
            for page, _after, _more in self._scan(self._conditions(otype), 0):
                for ov, props in page:
                    yield from self._documents(ov, props)

    def account_id(self) -> str:
        """Identifiant, dans le coffre, du compte connecté (celui des droits lus)."""
        self.open()
        assert self._session is not None
        return str(self._session.vault_data.user_id)

    def test_connection(self) -> ConnectionReport:
        try:
            self.open()
            version = self._call(
                IRPCQueryVersion_pb2_grpc.IRPCQueryVersionStub,
                "QueryVersion",
                IRPCQueryVersion_pb2.QueryVersionRequest(),
            )
            vault = self._vault()
            classes = self._class_names()
            self.list_principals()
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        rights = self._session.access_rights.vault_access if self._session else None
        details: dict[str, Any] = {
            "serveur": decode_version(version.server_version),
            "coffre": vault,
            "classes": len(classes),
            "voit_tout_le_coffre": bool(rights and rights.see_all_objects),
            "voit_les_suppressions": bool(rights and rights.see_deleted_objects),
            "adresses_lisibles": self._email_note is None,
        }
        notes = []
        if not details["voit_tout_le_coffre"]:
            notes.append("le compte ne lit que les documents qui lui sont ouverts")
        if not details["voit_les_suppressions"]:
            notes.append("suppressions vues au contrôle quotidien seulement")
        if self._email_note:
            notes.append(self._email_note)
        message = f"Connexion au coffre « {vault} » réussie (M-Files {details['serveur']})"
        return ConnectionReport(True, message + (f" ; {' ; '.join(notes)}" if notes else ""), details)

    # ------------------------------------------------------------------ contenu

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        otype, oid, file_id = split_id(ref.external_id)
        read = self._read([_obj_id(otype, oid)])
        if not read or read[0][0].object_info.options.is_deleted:
            raise NotFoundError(ref.external_id)
        ov = read[0][0]
        f = next((x for x in ov.version_info.files if x.file_ver.file_id.internal_id == file_id), None)
        if f is None or f.is_missing:
            raise NotFoundError(ref.external_id)
        if f.size and int(f.size) > self.max_bytes:
            raise UnsupportedError("fichier trop volumineux")
        stub = IRPCObjectOperations_pb2_grpc.IRPCObjectOperationsStub
        begin = self._call(
            stub,
            "DownloadFile_Begin",
            IRPCObjectOperations_pb2.DownloadFile_BeginRequest(
                obj_file_ver=structs_pb2.ObjFileVer(obj_id=ov.object_info.obj_id, file_ver=f.file_ver),
                format=enums_pb2.FILE_FORMAT_NATIVE,
                prepare_file_for_downloading=True,
                need_checksum=True,
            ),
        )
        dest_dir.mkdir(parents=True, exist_ok=True)
        ext = f".{f.extension.lower()}" if f.extension else ""
        dest = dest_dir / f"content{ext}"
        digest = hashlib.md5(usedforsecurity=False)
        written = 0
        try:
            with dest.open("wb") as out:
                while True:
                    block = self._call(
                        stub,
                        "DownloadFile_ReadBlock",
                        IRPCObjectOperations_pb2.DownloadFile_ReadBlockRequest(
                            download_id=begin.download_id, block_size=BLOCK, offset=written
                        ),
                    ).data
                    written += len(block)
                    if written > self.max_bytes:
                        raise UnsupportedError("fichier trop volumineux")
                    digest.update(block)
                    out.write(block)
                    if len(block) < BLOCK:
                        break
        finally:  # toujours appelé, même quand le serveur a déjà fermé la session (documentation)
            with contextlib.suppress(ConnectorError):
                self._call(
                    stub,
                    "DownloadFile_Stop",
                    IRPCObjectOperations_pb2.DownloadFile_StopRequest(download_id=begin.download_id),
                )
        expected = begin.file_outline.md5_checksum.lower()
        if expected and expected != ZERO_MD5 and expected != digest.hexdigest():
            dest.unlink(missing_ok=True)
            raise TransientError("fichier M-Files reçu incomplet (empreinte MD5 différente) : nouvelle tentative")
        return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], written)

    # ------------------------------------------------------------------ changements

    def _modified_since(self, otype: int, since: datetime) -> structs_pb2.SearchCondition:
        # Guide « Search » : propriété 21 (horodatage) comparée par « supérieur ou égal ».
        return property_condition(
            PROP_LAST_MODIFIED, enums_pb2.CONDITION_TYPE_GREATER_THAN_OR_EQUAL, timestamp(since.replace(tzinfo=None))
        )

    def _newest(self) -> datetime | None:
        """Dernière modification la plus récente du périmètre (horloge du serveur, pas la nôtre)."""
        newest = None
        sorting = structs_pb2.SearchResultsSorting(
            rules=structs_pb2.SortRuleValueArray(
                values=[
                    structs_pb2.SortRule(key=PROP_LAST_MODIFIED, options=enums_pb2.SortRuleFlags(sort_descending=True))
                ]
            )
        )
        for otype in self.object_types:
            r = self._call(
                IRPCSearch_pb2_grpc.IRPCSearchStub,
                "SearchObjects",
                IRPCSearch_pb2.SearchObjectsRequest(conditions=self._conditions(otype), sorting=sorting, limit=1),
            )
            for item in r.results:
                when = _when(item.object.version_info.last_modified_at_utc)
                if when and (newest is None or when > newest):
                    newest = when
        return newest

    def current_cursor(self) -> dict[str, Any]:
        """Repère de départ : la plus récente modification du coffre, et les versions vues dans la marge."""
        newest = self._newest() or datetime(2000, 1, 1, tzinfo=UTC)
        seen: dict[str, list] = {}
        for otype in self.object_types:
            for page, _after, _more in self._scan(
                self._conditions(otype, self._modified_since(otype, newest - MARGIN)), 0
            ):
                for ov, _props in page:
                    oid = ov.object_info.obj_id
                    seen[object_key(oid.type, oid.item_id.internal_id)] = [
                        ov.version_info.version.internal_version,
                        (_when(ov.version_info.last_modified_at_utc) or newest).isoformat(),
                    ]
        return {"w": newest.isoformat(), "known": {k: v[0] for k, v in seen.items()}, "phase": None}

    def list_changes(self, cursor) -> ChangeBatch:
        if not cursor or "w" not in cursor:
            return ChangeBatch((), self.current_cursor(), complete=True)
        state = {k: v for k, v in cursor.items()}
        w = datetime.fromisoformat(state["w"])
        known: dict[str, int] = dict(state.get("known") or {})
        if not state.get("phase"):  # nouvelle passe
            state.update(phase="objects", type_index=0, after=0, seen={}, deleted=[])
        seen: dict[str, list] = dict(state.get("seen") or {})
        changes: list[Change] = []
        since = w - MARGIN
        while state["type_index"] < len(self.object_types):
            otype = self.object_types[state["type_index"]]
            deleted = state["phase"] == "deleted"
            conditions = self._conditions(otype, self._modified_since(otype, since), deleted=deleted)
            results, more = self._search_page(conditions, int(state["after"]), self.page_size)
            if results:
                state["after"] = results[-1].object.object_info.obj_id.item_id.internal_id
            if deleted:
                for item in results:
                    ov = item.object
                    oid = ov.object_info.obj_id
                    key = object_key(oid.type, oid.item_id.internal_id)
                    version = ov.version_info.version.internal_version
                    seen[key] = [version, (_when(ov.version_info.last_modified_at_utc) or w).isoformat()]
                    if known.get(key) == version:
                        continue  # suppression déjà signalée
                    for f in ov.version_info.files:
                        ref = DocumentRef(f"{oid.type}-{oid.item_id.internal_id}-{f.file_ver.file_id.internal_id}")
                        changes.append(Change("delete", ref))
            else:
                for ov, props in self._read([r.object.object_info.obj_id for r in results]):
                    oid = ov.object_info.obj_id
                    key = object_key(oid.type, oid.item_id.internal_id)
                    version = ov.version_info.version.internal_version
                    modified = _when(ov.version_info.last_modified_at_utc) or w
                    seen[key] = [version, modified.isoformat()]
                    if known.get(key) == version:
                        continue  # déjà vu à cette version : aucun doublon
                    for doc in self._documents(ov, props):
                        changes.append(Change("upsert", doc.ref, doc))
            if results and more:
                state["seen"] = seen
                return ChangeBatch(tuple(changes), state, complete=False)
            # Type d'objet terminé dans cette phase : phase suivante, ou type suivant.
            state["after"] = 0
            if state["phase"] == "objects":
                state["phase"] = "deleted"
            else:
                state["phase"] = "objects"
                state["type_index"] += 1
            if changes:  # un lot rendu dès qu'il contient quelque chose
                state["seen"] = seen
                if state["type_index"] < len(self.object_types):
                    return ChangeBatch(tuple(changes), state, complete=False)
                break
        # Passe terminée : nouveau repère et mémoire des versions comprises dans la marge.
        newest = max([w, *(datetime.fromisoformat(v[1]) for v in seen.values())])
        floor = newest - MARGIN
        merged = {k: v for k, v in known.items()}
        merged.update({k: v[0] for k, v in seen.items()})
        recent = {k: merged[k] for k, v in seen.items() if datetime.fromisoformat(v[1]) >= floor}
        recent.update({k: v for k, v in known.items() if k not in seen and newest == w})
        return ChangeBatch(tuple(changes), {"w": newest.isoformat(), "known": recent, "phase": None}, complete=True)

    # ------------------------------------------------------------------ identités et droits

    def list_principals(self) -> PrincipalSnapshot:
        r = self._call(
            IRPCVault_pb2_grpc.IRPCVaultStub,
            "GetUsersAndUserContainers",
            IRPCVault_pb2.GetUsersAndUserContainersRequest(),
        )
        logins = self._logins()
        info: dict[ExternalPrincipalRef, PrincipalInfo] = {}
        for u in r.users:
            ref = ExternalPrincipalRef("user", str(u.key))
            login, email = logins.get(u.key, (None, None))
            info[ref] = PrincipalInfo(u.name or None, login, email)
        memberships: list[tuple[ExternalPrincipalRef, ExternalPrincipalRef]] = []
        for g in r.groups:
            group = ExternalPrincipalRef("group", str(g.id))
            info[group] = PrincipalInfo(g.name or None, None, None)
            for member in g.members:  # identifiants d'utilisateurs ou de groupes : seuls les utilisateurs comptent
                user = ExternalPrincipalRef("user", str(member))
                if user in info:
                    memberships.append((group, user))
        self._known = {p for p in info if p.kind == "user"}
        return PrincipalSnapshot(tuple(info), tuple(dict.fromkeys(memberships)), info)

    def _logins(self) -> dict[int, tuple[str | None, str | None]]:
        """Nom de connexion et adresse de chaque utilisateur, si le compte a le droit « gérer les utilisateurs »."""
        try:
            users = self._call(
                IRPCUsersAdmin_pb2_grpc.IRPCUsersAdminStub, "GetUsers", IRPCUsersAdmin_pb2.GetUsersRequest()
            ).results
            logins = self._call(
                IRPCLoginsAdmin_pb2_grpc.IRPCLoginsAdminStub, "GetLogins", IRPCLoginsAdmin_pb2.GetLoginsRequest()
            ).values
        except (AccessDeniedError, UnsupportedError):
            self._email_note = "adresses des utilisateurs illisibles (droit « gérer les utilisateurs » absent)"
            return {}
        self._email_note = None
        by_name: dict[str, str] = {}
        for lg in logins:
            email = (lg.email_address or "").strip().lower()
            if not email or not lg.user_name:
                continue
            by_name[lg.user_name.casefold()] = email
            if lg.domain_name:
                by_name[f"{lg.domain_name}\\{lg.user_name}".casefold()] = email
        out: dict[int, tuple[str | None, str | None]] = {}
        for u in users:
            name = u.login_name or None
            out[u.id] = (name, by_name.get((name or "").casefold()))
        return out

    def _versions(self, keys: Sequence[str]) -> dict[str, structs_pb2.ObjVer]:
        """Dernières versions des objets (déjà connues ou relues en un appel)."""
        missing = [k for k in dict.fromkeys(keys) if k not in self._latest]
        if missing:
            self._read([_obj_id(*(int(x) for x in k.rsplit("-", 1))) for k in missing])
        return {k: self._latest[k] for k in keys if k in self._latest}

    def _effective(self, obj_ver: structs_pb2.ObjVer) -> list[Any]:
        return list(
            self._call(
                IRPCObjectOperations_pb2_grpc.IRPCObjectOperationsStub,
                "GetEffectivePermissions",
                IRPCObjectOperations_pb2.GetEffectivePermissionsRequest(obj_ver=obj_ver),
            ).permissions
        )

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        if self._known is None:
            self.list_principals()
        known = self._known or set()
        keys: dict[DocumentRef, str] = {}
        for ref in refs:
            with contextlib.suppress(NotFoundError):
                otype, oid, _file = split_id(ref.external_id)
                keys[ref] = object_key(otype, oid)
        versions = self._versions(list(keys.values()))
        acls: dict[str, Any] = {}
        if versions:
            with contextlib.suppress(ConnectorError):  # liste brute : pour l'audit seulement
                order = list(versions)
                r = self._call(
                    IRPCObjectOperations_pb2_grpc.IRPCObjectOperationsStub,
                    "GetSecurityOfMultipleObjects",
                    IRPCObjectOperations_pb2.GetSecurityOfMultipleObjectsRequest(obj_vers=[versions[k] for k in order]),
                )
                acls = dict(zip(order, r.acls, strict=False))
        cache: dict[str, tuple[list[Any] | None, str | None]] = {}
        result = []
        for ref in refs:
            key = keys.get(ref)
            if key is None or key not in versions:
                result.append(DocumentAccess(ref, (), False, "objet introuvable ou illisible dans M-Files"))
                continue
            if key not in cache:
                try:
                    cache[key] = (self._effective(versions[key]), None)
                except UnsupportedError:
                    cache[key] = (None, "serveur M-Files trop ancien pour donner les droits effectifs")
                except ConnectorError as e:
                    cache[key] = (None, f"droits illisibles : {e}")
            perms, error = cache[key]
            if perms is None:
                result.append(DocumentAccess(ref, (), False, error))
                continue
            entries, ignored = [], []
            for p in perms:
                user = ExternalPrincipalRef("user", str(p.user_id))
                if not p.permissions.can_user_see:
                    continue
                if user in known:
                    entries.append(AccessEntry(user))
                else:
                    ignored.append(user.external_id)
            acl = acls.get(key)
            raw: dict[str, Any] = {
                "objectVersion": versions[key].version.internal_version,
                "effective": [
                    {"user": p.user_id, "see": p.permissions.can_user_see, "edit": p.permissions.can_user_edit}
                    for p in perms
                ],
                "namedAcl": acl.custom_component.named_acl_id
                if acl is not None and acl.custom_component.has_named_acl
                else None,
                "ignores": ignored,
            }
            reason = None if entries else "aucun utilisateur n'a accès à ce document dans M-Files"
            result.append(DocumentAccess(ref, tuple(dict.fromkeys(entries)), bool(entries), reason, raw))
        return result

    def check_access(self, principal: ExternalPrincipalRef, refs: Sequence[DocumentRef]) -> dict[DocumentRef, bool]:
        """Revérification à la question : M-Files dit, à l'instant, si cet utilisateur voit le document."""
        verdict = {ref: False for ref in refs}
        if principal.kind != "user":
            return verdict
        keys: dict[DocumentRef, str] = {}
        for ref in refs:
            with contextlib.suppress(NotFoundError):
                otype, oid, _file = split_id(ref.external_id)
                keys[ref] = object_key(otype, oid)
        self._latest.clear()  # toujours la version actuelle, pas celle de l'indexation
        versions = self._versions(list(keys.values()))
        allowed: dict[str, bool] = {}
        for key, obj_ver in versions.items():
            perms = self._effective(obj_ver)
            allowed[key] = any(str(p.user_id) == principal.external_id and p.permissions.can_user_see for p in perms)
        for ref, key in keys.items():
            verdict[ref] = allowed.get(key, False)
        return verdict


__all__ = [
    "MFilesConnector",
    "anonymous_client",
    "oauth_config",
    "oauth_settings",
    "object_key",
    "parse_address",
    "split_id",
    "token_request",
]
