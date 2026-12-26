# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Relier un logiciel de l'entreprise par la seule adresse qu'on ouvre tous les jours (ADR-0113).

On colle l'adresse du navigateur ; Ragoria reconnaît le logiciel et sa version sans demander de compte, puis ne
réclame que ce qui manque :

- **Alfresco** et **M-Files** : nom d'utilisateur et mot de passe. Le coffre M-Files est trouvé tout seul
  (session sur le serveur, puis ``GetVaults``) ; s'il y en a plusieurs, on choisit dans une liste ;
- **Nextcloud** : accord donné dans sa page (Login Flow v2), aucun mot de passe tapé ;
- services en ligne (SharePoint, Google Drive, Notion, Slack…) : reconnus à leur nom de domaine, l'écran
  renvoie vers leur connexion en un clic ;
- adresse mail ou chemin de dossier : même champ, bon formulaire.

Sécurité : réservé aux administrateurs documentaires (administrateur de l'organisation sur la démonstration) ;
essais limités par personne ; l'adresse de métadonnées d'un hébergeur est refusée ; un mot de passe ne part sans
chiffrement que sur le réseau interne ; il est essayé avant d'être enregistré, puis chiffré, jamais renvoyé.

Certificat signé par l'entreprise (ADR-0114) : il est montré à la personne, jamais accepté tout seul. Si elle
l'accepte, son empreinte revient avec la demande ; le certificat est relu sur le serveur et doit être le même.

Droits : la personne qui connecte connaît le mot de passe du compte. Ce que ce compte lit, elle peut déjà le lire :
son identité lui est donc reliée tout de suite si elle l'accepte. Les autres personnes sont proposées par leur
adresse et confirmées ensemble (``identities.py``) ; avant cela, elles ne voient rien.
"""

from __future__ import annotations

import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlsplit

from cryptography import x509
from cryptography.x509.oid import ExtensionOID, NameOID
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_connectors_base import AccessDeniedError, AuthenticationError, ConnectorError, UnsupportedError, net

from ..deps import DOC_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState
from . import oauth
from .connect import _available, _save
from .connections import prove_account, slow_down

router = APIRouter(tags=["sources"], dependencies=[Depends(desktop_only)])

TICKET = "nextcloud-partage"
MAIL = re.compile(r"^[^@\s/\\]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$")
FOLDER = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|//|/(?!/)|~[\\/]|(?:smb|file):)", re.IGNORECASE)
# Services en ligne, reconnus à leur nom de domaine : (domaines, connecteur, l'accord vaut pour l'organisation).
ONLINE: tuple[tuple[tuple[str, ...], str, bool], ...] = (
    (("sharepoint.com",), "microsoft365", True),
    (("drive.google.com", "docs.google.com", "sheets.google.com"), "google_drive", True),
    (("notion.so", "notion.site", "notion.com"), "notion", True),
    (("slack.com",), "slack", True),
    (("dropbox.com",), "dropbox", False),
    (("onedrive.live.com", "onedrive.com", "1drv.ms"), "onedrive", False),
    (("outlook.office.com", "outlook.office365.com", "outlook.live.com", "outlook.cloud.microsoft"), "outlook", False),
    (("mail.google.com", "gmail.com"), "gmail", False),
)


class AddressIn(BaseModel):
    address: str = Field(min_length=2, max_length=2000)
    trust: str = Field(default="", pattern=r"^([0-9a-fA-F]{64})?$")  # empreinte du certificat accepté (ADR-0114)


def by_name(value: str) -> dict | None:
    """Ce qui se reconnaît à l'écriture, sans rien appeler."""
    if MAIL.match(value):
        return {"kind": "imap", "how": "mail", "address": value.lower()}
    if FOLDER.match(value):
        path = unquote(re.sub(r"^file:/{2,3}(?=[A-Za-z]:)|^file:(?=//)|^file:", "", value, flags=re.IGNORECASE))
        if path.lower().startswith("smb://"):
            path = "\\\\" + path[6:].replace("/", "\\")
        return {"kind": "local_files", "how": "folder", "address": path}
    try:
        host = (urlsplit(value if "://" in value else f"https://{value}").hostname or "").lower()
    except ValueError:
        return None
    for domains, kind, organisation in ONLINE:
        if any(host == d or host.endswith(f".{d}") for d in domains):
            return {"kind": kind, "how": "agreement" if organisation else "personal", "address": host}
    return None


def _doors(value: str) -> tuple[str, list[int]]:
    """Nom et ports où un serveur chiffré peut répondre à cette adresse (443, ou 7766 pour M-Files)."""
    parts = urlsplit(value if "://" in value else f"https://{value}")
    try:
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return "", []
    if not host or parts.scheme == "http" or value.lower().startswith("m-files:") or any(c.isspace() for c in host):
        return "", []
    return host, [port] if port else [443, 7766]


def _doubtful(value: str) -> tuple[str, bool, list[net.Doubtful]]:
    """Certificats refusés à cette adresse. ``inside`` écarte d'abord l'adresse de métadonnées d'un hébergeur."""
    host, ports = _doors(value)
    try:
        local = bool(ports) and net.inside(host, ports[0])
        with ThreadPoolExecutor(2) as pool:
            return host, local, [d for d in pool.map(lambda p: net.doubtful(host, p), ports) if d]
    except ConnectorError:
        return host, False, []


def accepted(value: str, fingerprint: str) -> str:
    """Certificat accepté à l'écran, relu sur le serveur. S'il a changé entre-temps, on s'arrête."""
    if not fingerprint:
        return ""
    for d in _doubtful(value)[2]:
        if d.fingerprint == fingerprint.lower():
            return d.pem
    raise problem(422, "connect.certificate", "Le certificat de ce serveur n'est plus celui que vous avez accepté : "
                                              "collez de nouveau son adresse pour le vérifier")  # fmt: skip


def _describe(d: net.Doubtful) -> dict:
    """Ce qu'une personne peut comparer avec son informaticien : pour qui, par qui, jusqu'à quand, empreinte."""
    out = {"why": d.why, "fingerprint": d.fingerprint, "names": [], "issuer": "", "until": None}
    try:
        cert = x509.load_pem_x509_certificate(d.pem.encode())
        out["until"] = cert.not_valid_after_utc.date().isoformat()

        def named(who: x509.Name) -> str:
            found = [*who.get_attributes_for_oid(NameOID.ORGANIZATION_NAME),
                     *who.get_attributes_for_oid(NameOID.COMMON_NAME)]  # fmt: skip
            return " · ".join(dict.fromkeys(str(a.value) for a in found))[:200]

        out["issuer"] = "" if cert.issuer == cert.subject else named(cert.issuer)
        try:
            san = cert.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME).value
            names = [str(n.value) for n in san]  # type: ignore[attr-defined]
        except x509.ExtensionNotFound:
            names = [str(a.value) for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
        out["names"] = names[:4]
    except (ValueError, TypeError):  # certificat mal formé : l'empreinte suffit
        pass
    return out


def by_asking(value: str, certificate: str = "") -> dict | None:
    """Demande au serveur ce qu'il est, sans compte. Les trois questions partent ensemble."""
    import urag_connector_alfresco as alfresco
    import urag_connector_mfiles as mfiles
    import urag_connector_webdav as webdav

    def ask(recognize):
        try:
            return recognize(value, certificate)
        except (UnsupportedError, AccessDeniedError, ConnectorError):
            return None

    with ThreadPoolExecutor(3) as pool:
        a, m, n = pool.map(ask, (alfresco.recognize, mfiles.recognize, webdav.recognize))
    if a:
        version = " ".join(x for x in (a["version"], a["edition"]) if x)
        return {"kind": "alfresco", "how": "password", "address": a["url"], "version": version, "sso": False,
                "clear": a["url"].startswith("http://")}  # fmt: skip
    if m:
        return {"kind": "mfiles", "how": "password", "address": m["address"], "version": m["version"],
                "vault": m["vault"], "sso": m["sso"], "clear": not m["tls"]}  # fmt: skip
    if n:
        return {"kind": "webdav", "how": "approval", "address": n["url"], "version": n["version"],
                "product": n["product"], "clear": n["url"].startswith("http://")}  # fmt: skip
    return None


def why_nothing(value: str, on_server: bool) -> dict:
    """Pourquoi rien n'a été reconnu, et quoi faire : une adresse de bureau ne s'atteint pas d'un serveur en ligne."""
    parts = urlsplit(value if "://" in value else f"https://{value}")
    try:
        host, port = parts.hostname or "", parts.port or 443
    except ValueError:
        host, port = "", 443
    if value.lower().startswith("m-files:") or not host or any(c.isspace() for c in host):
        return {"kind": None, "reason": "address"}
    try:
        local = net.inside(host, port)
        reason = "unknown"
    except AccessDeniedError:
        return {"kind": None, "reason": "address", "host": host}
    except ConnectorError:  # nom introuvable d'ici
        local, reason = "." not in host or host.endswith((".local", ".lan", ".intra", ".internal")), "unreachable"
    return {"kind": None, "reason": "local" if local and on_server else reason, "host": host}


@router.post("/sources/discover")
def discover(body: AddressIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """Quel logiciel répond à cette adresse, et ce qu'il faut pour le relier. Aucun compte n'est demandé."""
    slow_down(user, "adresse", 40)
    value = body.address.strip().strip("\"'<>")
    found = by_name(value) or by_asking(value, accepted(value, body.trust))
    if found is None and not body.trust:
        host, local, refused = _doubtful(value)
        if refused:
            return {"kind": None, "reason": "certificate", "host": host, "local": local,
                    "certificate": _describe(refused[0])}  # fmt: skip
    found = found or why_nothing(value, state.settings.mode != "desktop")
    if body.trust and found["kind"]:
        found["trust"] = body.trust.lower()
    if found.get("sso") and not _available(state):
        found["sso"] = False  # application de bureau : l'accord par lien passe par le compte et son mot de passe
    if found["kind"] == "imap":
        from urag_connector_imap import provider_for

        provider = provider_for(found["address"])
        if provider is not None:
            found |= {"product": provider.name, "blocked": provider.blocked, "help_url": provider.help_url}
    return found


# ------------------------------------------------------------------ Alfresco et M-Files : un compte


class AccountIn(BaseModel):
    address: str = Field(min_length=2, max_length=2000)
    username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    folder: str = Field(default="", max_length=500)  # Alfresco : un dossier seulement
    vault: str = Field(default="", max_length=40)  # M-Files : coffre choisi dans la liste
    trust: str = Field(default="", pattern=r"^([0-9a-fA-F]{64})?$")
    mine: bool = True  # ce que ce compte lit s'ouvre à la personne qui en connaît le mot de passe


def _kept(certificate: str) -> dict:
    return {"certificate": certificate} if certificate else {}


def _noted(fingerprint: str) -> dict:
    """Au journal : quelle empreinte a été acceptée, et par qui."""
    return {"certificat accepté": fingerprint.lower()} if fingerprint else {}


def _sentence(e: Exception) -> str:
    message = str(e).strip()
    return message[:1].upper() + message[1:]


def _refused(e: ConnectorError):
    code = "connect.refused" if isinstance(e, AuthenticationError) else "connect.failed"
    return problem(422, code, _sentence(e))


def _done(state: AppState, user: CurrentUser, kind: str, found: dict, account: str, email: str | None,
          mine: bool, message: str) -> dict:  # fmt: skip
    source_id, created = _save(state, user.org_id, user.user_id, kind, found)
    linked = False
    if mine:
        with state.db.org(user.org_id) as conn:
            other = conn.execute(
                text("""SELECT pl.user_id FROM principal_links pl JOIN external_principals ep
                        ON ep.id = pl.external_principal_id
                        WHERE ep.source_id = :s AND ep.kind = 'user' AND ep.external_id = :a AND pl.verified"""),
                {"s": source_id, "a": account},
            ).scalar()
            if other is None or other == user.user_id:  # jamais repris à la personne déjà confirmée
                prove_account(conn, user.org_id, user.user_id, uuid.UUID(source_id), account, email)
                linked = True
    return {"id": source_id, "created": created, "name": found["name"], "message": message, "linked": linked}


@router.post("/sources/connect/alfresco")
def connect_alfresco(
    body: AccountIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Un compte Alfresco : essayé, enregistré chiffré, première lecture lancée. Droits d'Alfresco respectés."""
    from urag_connector_alfresco import AlfrescoConnector, recognize

    slow_down(user, "compte")
    try:
        certificate = accepted(body.address, body.trust)
        server = recognize(body.address, certificate)
        if server is None:
            raise problem(422, "connect.not_found", "Aucun Alfresco ne répond à cette adresse")
        folder = body.folder.strip().strip("/")
        config = {"url": server["url"], "front_url": server["front_url"], "username": body.username.strip(),
                  "folder": folder, **_kept(certificate)}  # fmt: skip
        with AlfrescoConnector(config, {"password": body.password}) as connector:
            me = connector.account()
            report = connector.test_connection()
    except ConnectorError as e:
        raise _refused(e) from None
    if not report.ok:
        raise problem(422, "connect.failed", report.message)
    host = urlsplit(server["url"]).hostname
    found = {
        "key": f"{server['url'].lower()}|{folder.lower()}",
        "name": f"Alfresco · {host}" + (f" · {folder.rsplit('/', 1)[-1]}" if folder else ""),
        "config": {**config, "username": me["id"]},
        "secrets": {"password": body.password},
        "summary": {"compte": me["id"], "administrateur": me["admin"], **_noted(body.trust)},
    }
    return _done(state, user, "alfresco", found, me["id"], me["email"], body.mine, report.message)


@router.post("/sources/connect/mfiles")
def connect_mfiles(
    body: AccountIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Un compte M-Files ou Windows : le coffre est trouvé, ou choisi dans la liste renvoyée (``choose``)."""
    import urag_connector_mfiles as mf

    slow_down(user, "compte")
    try:
        certificate = accepted(body.address, body.trust)
        server = mf.recognize(body.address, certificate)
        if server is None:
            raise problem(422, "connect.not_found", "Aucun serveur M-Files ne répond à cette adresse")
        address, tls = server["address"], server["tls"]
        wanted = (body.vault.strip() or server["vault"]).upper()
        if body.vault and not mf.GUID_RE.match(wanted):
            raise problem(422, "connect.vault", "Coffre inconnu")
        try:
            vaults = mf.list_vaults(address, tls, body.username, body.password, certificate)
        except AuthenticationError:
            raise
        except ConnectorError:
            if not wanted:  # serveur qui ne donne pas sa liste, et aucun coffre dans l'adresse
                raise
            vaults = [{"guid": wanted, "name": ""}]
        chosen = next((v for v in vaults if v["guid"] == wanted), None) or (vaults[0] if len(vaults) == 1 else None)
        if chosen is None:
            if not vaults:
                raise problem(422, "connect.empty", "Ce compte n'ouvre aucun coffre sur ce serveur M-Files")
            return {"choose": sorted(vaults, key=lambda v: v["name"].casefold())}
        config = {"address": address, "vault_guid": chosen["guid"], "tls": tls, **mf.account_kind(body.username),
                  **_kept(certificate)}  # fmt: skip
        with mf.MFilesConnector(config, {"password": body.password}) as connector:
            report = connector.test_connection()
            account = connector.account_id() if report.ok else ""
    except ConnectorError as e:
        raise _refused(e) from None
    if not report.ok:
        raise problem(422, "connect.failed", report.message)
    found = {
        "key": f"{address.lower()}|{chosen['guid']}",
        "name": f"M-Files · {report.details.get('coffre') or chosen['name'] or chosen['guid']}",
        "config": config,
        "secrets": {"password": body.password},
        "summary": {"compte": body.username.strip(), **_noted(body.trust)},
    }
    return _done(state, user, "mfiles", found, account, None, body.mine, report.message)


# ------------------------------------------------------------------ Nextcloud d'équipe : un accord, aucun mot de passe


class TicketIn(BaseModel):
    ticket: str = Field(min_length=10, max_length=4000)


@router.post("/sources/connect/nextcloud/start")
def start_nextcloud(
    body: AddressIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Demande d'accord (Login Flow v2) : la personne approuve dans sa page Nextcloud."""
    from urag_connector_webdav import recognize, start_login

    slow_down(user, "compte")
    try:
        certificate = accepted(body.address, body.trust)
        server = recognize(body.address, certificate)
        if server is None:
            raise problem(422, "connect.not_found", "Aucun Nextcloud ne répond à cette adresse")
        flow = start_login(server["url"], public_only=False, certificate=certificate)
    except ConnectorError as e:
        raise _refused(e) from None
    payload = {
        "u": str(user.user_id),
        "url": flow["url"],
        "e": flow["endpoint"],
        "t": flow["token"],
        "c": body.trust.lower(),
        "exp": int(time.time()) + 20 * 60,
    }  # fmt: skip — durée de la demande chez Nextcloud
    return {"login_url": flow["login"], "ticket": oauth._sign(state, payload, TICKET)}


@router.post("/sources/connect/nextcloud/wait")
def wait_nextcloud(
    body: TicketIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    from urag_connector_webdav import WebdavConnector, poll_login

    saved = oauth._unsign(state, body.ticket, TICKET)
    if saved is None or saved.get("u") != str(user.user_id):
        raise problem(422, "connections.expired", "Demande expirée : recommencez la connexion")
    try:
        certificate = accepted(saved["url"], saved.get("c", ""))
        got = poll_login(saved["e"], saved["t"], public_only=False, certificate=certificate)
        if got is None:
            return {"state": "waiting"}
        config = {"url": saved["url"], "login": got["login"], "folder": "", "mode": "shared", "granted": True,
                  **_kept(certificate)}  # fmt: skip
        with WebdavConnector(config, {"password": got["password"]}) as connector:
            report = connector.test_connection()
    except ConnectorError as e:
        raise _refused(e) from None
    if not report.ok:
        raise problem(422, "connect.failed", report.message)
    host = urlsplit(saved["url"]).hostname
    found = {
        "key": f"{saved['url'].lower()}|{got['login'].lower()}",
        "name": f"Nextcloud · {host}",
        "config": config,
        "secrets": {"password": got["password"]},
        "summary": {"compte": got["login"], **_noted(saved.get("c", ""))},
        # Nextcloud ne dit pas ici qui lit quoi : espace propre à ces fichiers, ouvert à la seule personne qui
        # vient de donner son accord. Elle l'ouvre ensuite à qui elle veut.
        "space": f"Nextcloud · {host} · {got['login']}",
    }
    source_id, created = _save(state, user.org_id, user.user_id, "webdav", found)
    return {"state": "connected", "id": source_id, "created": created, "name": found["name"],
            "message": report.message}  # fmt: skip
