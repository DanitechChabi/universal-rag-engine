"""Connexion des connecteurs par un lien (ADR-0071) : on clique, le service demande son accord, Ragoria
fait le reste (source créée, contenus découverts, première synchronisation lancée).

Tout vient de la documentation officielle de chaque service, rappelée dans l'ADR ; rien n'est déduit :

- **Notion** : intégration publique, OAuth « code d'autorisation »
  (``https://api.notion.com/v1/oauth/authorize`` puis ``POST /v1/oauth/token``, authentification Basic,
  corps JSON). Les pages sont celles que la personne choisit dans la fenêtre de Notion ; les pages
  racines sont retrouvées par ``POST /v1/search`` (pages dont le parent n'est pas partagé).
- **Microsoft 365** : consentement administrateur
  (``https://login.microsoftonline.com/organizations/v2.0/adminconsent``, portée ``/.default``), puis
  jeton d'application pour le locataire renvoyé et ``GET /sites/getAllSites`` (``Sites.Read.All``),
  sites personnels exclus.
- **Slack** : OAuth v2 (``https://slack.com/oauth/v2/authorize`` avec les portées du robot, puis
  ``POST https://slack.com/api/oauth.v2.access``, authentification Basic, corps
  ``application/x-www-form-urlencoded``) ; ``ok`` vérifié, portées accordées comparées aux portées
  demandées ; l'espace de travail est ``team.id``. Les canaux lus sont ceux où l'application est invitée.
- **M-Files** (ADR-0085) : pas d'application à déclarer chez Ragoria. L'extension OAuth du coffre
  (``MFiles.AuthenticationProviders.OAuth`` : M-Files Login Service ou Microsoft Entra ID) est lue sans
  session par ``IRPCLogin.GetAuthenticationConfiguration`` ; code d'autorisation avec PKCE auprès du
  fournisseur d'identité qu'elle désigne, jeton de rafraîchissement exigé (``offline_access``), puis
  ``LogIn`` avec le jeton pour vérifier le coffre. TLS obligatoire. L'administrateur du coffre doit
  autoriser l'adresse de retour de Ragoria chez ce fournisseur.
- **Google Workspace** : OAuth Google (``access_type=offline``, ``prompt=consent``, PKCE) par un
  administrateur, lecture seule de Drive et de l'annuaire ; tout ce que voit ce compte est lu.

Sécurité :
- réservé aux administrateurs documentaires ;
- état aléatoire et vérificateur PKCE dans un cookie signé de 10 minutes, à usage unique ;
- secrets chiffrés (clé maîtresse), jamais renvoyés ;
- droits : ceux du service (Drive, Microsoft 365) ou **personne** tant que l'administrateur n'a pas
  ouvert l'espace (Notion ne publie pas les droits de ses pages) ;
- le locataire renvoyé par Microsoft ne sert qu'à demander le jeton de l'application, jamais à
  authentifier quelqu'un (mise en garde de la documentation).

Applications : déclarées une fois pour l'installation (variables ``URAG_CONNECT_*``) ou par
l'administrateur de l'organisation ; Google Drive peut réutiliser l'application Google de la connexion
(ADR-0031). Sans application, le formulaire manuel reste proposé.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import uuid
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core.ai.catalog import read_secret
from urag_core.audit import record
from urag_core.jobs import enqueue
from urag_core.sources import store_source_secret

from ..deps import DOC_ADMIN, ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from . import oauth
from .license import check_limit

router = APIRouter(tags=["sources"])

Kind = Literal["notion", "microsoft365", "google_drive", "slack"]
KINDS: tuple[str, ...] = ("notion", "microsoft365", "google_drive", "slack")
PATH = "/api/v1/sources/connect"
COOKIE = "urag_connect"
MAX_SITES = 500
MAX_ROOTS = 200

NOTION_AUTHORIZE = "https://api.notion.com/v1/oauth/authorize"
MS_CONSENT = "https://login.microsoftonline.com/organizations/v2.0/adminconsent"
GOOGLE_EXTRA = "openid email"

SPACES = {"notion": "Notion", "microsoft365": "Microsoft 365", "google_drive": "Google Drive", "slack": "Slack",
          "mfiles": "M-Files", "alfresco": "Alfresco"}  # fmt: skip


def _setting_key(kind: str) -> str:
    return f"connect.app.{kind}"


def _purpose(kind: str) -> str:
    return f"connect:{kind}"


def redirect_uri(request: Request, state: AppState, kind: str) -> str:
    base = state.settings.public_url or str(request.base_url)
    return f"{base.rstrip('/')}{PATH}/{kind}/callback"


def _app(conn, state: AppState, org_id: uuid.UUID, kind: str) -> tuple[str, str, str] | None:
    """(identifiant, secret, origine) de l'application du service, ou None si aucune n'est déclarée."""
    mine = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": _setting_key(kind)}
    ).scalar_one_or_none()
    if mine and mine.get("client_id") and mine.get("secret_id"):
        secret = read_secret(conn, state.secrets, org_id, mine["secret_id"], _purpose(kind))
        if secret:
            return mine["client_id"], secret, "organisation"
    if kind == "google_drive":  # l'application Google déclarée pour la connexion (ADR-0031)
        google = oauth._config(conn, org_id, "google") or {}
        if google.get("client_id") and google.get("secret_id"):
            secret = read_secret(conn, state.secrets, org_id, google["secret_id"], "oauth:google")
            if secret:
                return google["client_id"], secret, "connexion"
    cid = getattr(state.settings, f"connect_{kind}_client_id", None)
    sec = getattr(state.settings, f"connect_{kind}_client_secret", None)
    if cid and sec is not None and sec.get_secret_value():
        return cid, sec.get_secret_value(), "installation"
    return None


def _available(state: AppState) -> bool:
    return state.settings.mode != "desktop"  # application de bureau : formulaires manuels (ADR-0033)


@router.get("/sources/connect")
def connect_status(request: Request, user: CurrentUser = Depends(require(*DOC_ADMIN)),
                   state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    """Services connectables par un simple lien pour cette organisation."""
    with state.db.org(user.org_id) as conn:
        items = [
            {"kind": k, "available": _available(state) and _app(conn, state, user.org_id, k) is not None} for k in KINDS
        ]
    # M-Files : aucune application à déclarer ; l'adresse de retour est à autoriser chez le fournisseur du coffre.
    items.append({"kind": "mfiles", "available": _available(state), "needs_address": True,
                  "redirect_uri": redirect_uri(request, state, "mfiles")})  # fmt: skip
    return {"items": items, "possible": _available(state)}


# ------------------------------------------------------------------ applications (administration)


class AppIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=300)
    client_secret: str | None = Field(default=None, max_length=1024)


@router.get("/admin/connect/apps")
def list_apps(request: Request, user: CurrentUser = Depends(require(*ORG_ADMIN)),
              state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    with state.db.org(user.org_id) as conn:
        items = []
        for k in KINDS:
            mine = (
                conn.execute(
                    text("SELECT value FROM settings WHERE org_id = :o AND key = :k"),
                    {"o": user.org_id, "k": _setting_key(k)},
                ).scalar_one_or_none()
                or {}
            )
            app = _app(conn, state, user.org_id, k)
            items.append(
                {
                    "kind": k,
                    "configured": app is not None,
                    "origin": app[2] if app else None,
                    "client_id": mine.get("client_id") or None,
                    "redirect_uri": redirect_uri(request, state, k),
                }
            )
    return {"items": items}


@router.put("/admin/connect/apps/{kind}", status_code=204)
def update_app(kind: Kind, body: AppIn, user: CurrentUser = Depends(require(*ORG_ADMIN)),
               state: AppState = Depends(get_state)) -> None:  # fmt: skip
    with state.db.org(user.org_id) as conn:
        current = (
            conn.execute(
                text("SELECT value FROM settings WHERE org_id = :o AND key = :k"),
                {"o": user.org_id, "k": _setting_key(kind)},
            ).scalar_one_or_none()
            or {}
        )
        secret_id = current.get("secret_id")
        if body.client_secret and body.client_secret.strip():
            if state.secrets is None:
                raise problem(503, "secrets.unavailable", "Clé maîtresse absente : impossible d'enregistrer le secret")
            nonce, ciphertext = state.secrets.encrypt(user.org_id, _purpose(kind), body.client_secret.strip().encode())
            new_id = conn.execute(
                text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                        VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
                {"o": user.org_id, "p": _purpose(kind), "v": state.secrets.key_version, "n": nonce, "c": ciphertext},
            ).scalar_one()
            if secret_id:
                conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": secret_id})
            secret_id = str(new_id)
        if not secret_id:
            raise problem(422, "connect.incomplete", "Le secret de l'application est requis")
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {
                "o": user.org_id,
                "k": _setting_key(kind),
                "v": json.dumps({"client_id": body.client_id.strip(), "secret_id": secret_id}),
                "u": user.user_id,
            },
        )
        record(conn, user.org_id, "connect.app_update", actor=user.user_id, target_type="connector", target_id=kind,
               details={"secret_change": bool(body.client_secret)})  # fmt: skip


@router.delete("/admin/connect/apps/{kind}", status_code=204)
def delete_app(kind: Kind, user: CurrentUser = Depends(require(*ORG_ADMIN)),
               state: AppState = Depends(get_state)) -> None:  # fmt: skip
    with state.db.org(user.org_id) as conn:
        current = conn.execute(
            text("DELETE FROM settings WHERE org_id = :o AND key = :k RETURNING value"),
            {"o": user.org_id, "k": _setting_key(kind)},
        ).scalar_one_or_none()
        if current and current.get("secret_id"):
            conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": current["secret_id"]})
        record(conn, user.org_id, "connect.app_delete", actor=user.user_id, target_type="connector", target_id=kind)


# ------------------------------------------------------------------ départ


def _challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


# ------------------------------------------------------------------ M-Files (ADR-0085)
# Routes déclarées avant les routes génériques « {kind} » : M-Files n'a pas d'application chez Ragoria.


def _mfiles():
    import urag_connector_mfiles as mf

    return mf


def _mfiles_discover(address: str, vault: str) -> tuple[str, str, object]:
    """(adresse, coffre, réglages OAuth) lus sans session ; ``Refused`` sinon."""
    from mfiles_grpc import MFilesError, sso

    mf = _mfiles()
    vault = vault.strip()
    if vault and not mf.GUID_RE.match(vault):
        raise Refused("vault")
    try:
        address = mf.parse_address(address)
        with mf.anonymous_client(address, vault) as client:
            settings = sso.find_oauth_config(client, vault)
    except mf.UnsupportedError as e:
        raise Refused("address") from e
    except sso.SsoError as e:
        raise Refused("nooauth") from e  # coffre sans connexion d'entreprise : formulaire classique
    except (MFilesError, OSError) as e:
        raise Refused("unreachable") from e
    vault = vault or settings.vault_guid
    if not mf.GUID_RE.match(vault or ""):
        raise Refused("vault")
    for url in (settings.authorization_endpoint, settings.token_endpoint):
        if urlsplit(url).scheme != "https":
            raise Refused("nooauth")
    return address, vault, settings


def _mfiles_connect(address: str, vault: str, code: str, back: str, verifier: str) -> dict:
    from mfiles import IRPCVault_pb2, IRPCVault_pb2_grpc
    from mfiles_grpc import MFilesError, sso

    mf = _mfiles()
    address, vault, settings = _mfiles_discover(address, vault)
    try:
        tokens = mf.token_request(settings, settings.client_secret,
                                  {"grant_type": "authorization_code", "code": code, "redirect_uri": back,
                                   "client_id": settings.client_id, "code_verifier": verifier})  # fmt: skip
    except mf.AuthenticationError as e:
        raise Refused("refused") from e
    except mf.ConnectorError as e:
        raise Refused("error") from e
    if not tokens.get("refresh_token"):
        raise Refused("offline")  # sans « offline_access », les synchronisations s'arrêteraient vite
    try:
        with mf.anonymous_client(address, vault) as client:
            client.config.vault = vault
            session = client.log_in_with_token(sso.token_for_log_in(settings, tokens), settings.plugin_name,
                                               settings.configuration_scope, settings.vault_guid)  # fmt: skip
            name = client.stub(IRPCVault_pb2_grpc.IRPCVaultStub).GetVault(IRPCVault_pb2.GetVaultRequest()).vault
    except (MFilesError, sso.SsoError, RuntimeError) as e:
        raise Refused("refused") from e
    account = session.account_name or ""
    return {
        "key": f"{address.lower()}|{vault.upper()}",
        "name": f"M-Files · {name.display_name or vault}",
        "config": {
            "address": address,
            "vault_guid": vault,
            "tls": True,
            "auth": "oauth",
            "username": account,
            "oauth": mf.oauth_settings(settings),
        },  # fmt: skip
        "secrets": {
            "refresh_token": tokens["refresh_token"],
            **({"client_secret": settings.client_secret} if settings.client_secret else {}),
        },  # fmt: skip
        "summary": {"compte": account},
    }


@router.get("/sources/connect/mfiles")
def start_mfiles(request: Request, address: str = Query(min_length=1, max_length=300),
                 vault: str = Query(default="", max_length=40), user: CurrentUser = Depends(require(*DOC_ADMIN)),
                 state: AppState = Depends(get_state)) -> RedirectResponse:  # fmt: skip
    from mfiles_grpc import sso

    if not _available(state):
        raise problem(404, "connect.unavailable", "Connexion par lien indisponible dans l'application de bureau")
    try:
        address, vault, settings = _mfiles_discover(address, vault)
    except Refused as r:
        return _back({"connexion": str(r), "service": "mfiles"})
    payload = {
        "k": "mfiles",
        "u": str(user.user_id),
        "o": str(user.org_id),
        "s": secrets.token_urlsafe(24),
        "v": secrets.token_urlsafe(48),
        "a": address,
        "g": vault,
        "exp": int(time.time()) + oauth.STATE_TTL_S,
    }
    url = sso.authorization_url(settings, redirect_uri(request, state, "mfiles"), payload["s"],
                                _challenge(payload["v"]))  # fmt: skip
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(COOKIE, oauth._sign(state, payload), max_age=oauth.STATE_TTL_S, httponly=True,
                        secure=state.settings.cookie_secure, samesite="lax", path=PATH)  # fmt: skip
    return response


@router.get("/sources/connect/mfiles/callback")
def callback_mfiles(
    request: Request,
    code: str | None = Query(default=None, max_length=4000),
    state_param: str | None = Query(default=None, alias="state", max_length=200),
    error: str | None = Query(default=None, max_length=200),
    state: AppState = Depends(get_state),
) -> RedirectResponse:
    saved = oauth._unsign(state, request.cookies.get(COOKIE))
    if (
        saved is None
        or saved.get("k") != "mfiles"
        or not state_param
        or not secrets.compare_digest(str(saved.get("s")), state_param)
    ):
        return _back({"connexion": "expired", "service": "mfiles"})
    if error or not code:
        return _back({"connexion": "refused", "service": "mfiles"})
    org_id, user_id = uuid.UUID(saved["o"]), uuid.UUID(saved["u"])
    if not _still_admin(state, org_id, user_id):
        return _back({"connexion": "refused", "service": "mfiles"})
    try:
        found = _mfiles_connect(str(saved["a"]), str(saved["g"]), code, redirect_uri(request, state, "mfiles"),
                                str(saved["v"]))  # fmt: skip
    except Refused as r:
        return _back({"connexion": str(r), "service": "mfiles"})
    source_id, created = _save(state, org_id, user_id, "mfiles", found)
    return _back({"connexion": "ok" if created else "updated", "service": "mfiles", "source": source_id})


def _still_admin(state: AppState, org_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    with state.db.org(org_id) as conn:
        person = conn.execute(
            text("""SELECT u.status::text AS status, array_agg(r.role::text) AS roles FROM users u
                    LEFT JOIN user_roles r ON r.user_id = u.id WHERE u.id = :u GROUP BY u.status"""),
            {"u": user_id},
        ).first()
    return person is not None and person.status == "active" and bool(set(person.roles or []) & set(DOC_ADMIN))


@router.get("/sources/connect/{kind}")
def start(kind: Kind, request: Request, user: CurrentUser = Depends(require(*DOC_ADMIN)),
          state: AppState = Depends(get_state)) -> RedirectResponse:  # fmt: skip
    if not _available(state):
        raise problem(404, "connect.unavailable", "Connexion par lien indisponible dans l'application de bureau")
    with state.db.org(user.org_id) as conn:
        app = _app(conn, state, user.org_id, kind)
    if app is None:
        raise problem(404, "connect.unavailable", "Aucune application déclarée pour ce service")
    client_id = app[0]
    payload = {
        "k": kind,
        "u": str(user.user_id),
        "o": str(user.org_id),
        "s": secrets.token_urlsafe(24),
        "v": secrets.token_urlsafe(48),
        "exp": int(time.time()) + oauth.STATE_TTL_S,
    }
    back = redirect_uri(request, state, kind)
    if kind == "notion":
        params = {"client_id": client_id, "response_type": "code", "owner": "user", "redirect_uri": back,
                  "state": payload["s"]}  # fmt: skip
        url = f"{NOTION_AUTHORIZE}?{urlencode(params)}"
    elif kind == "slack":
        params = {"client_id": client_id, "scope": ",".join(_slack().SCOPES), "redirect_uri": back,
                  "state": payload["s"]}  # fmt: skip
        url = f"{_slack().AUTHORIZE}?{urlencode(params)}"
    elif kind == "microsoft365":
        params = {"client_id": client_id, "scope": _m365().SCOPE, "redirect_uri": back, "state": payload["s"]}
        url = f"{MS_CONSENT}?{urlencode(params)}"
    else:
        g = _google()
        params = {
            "client_id": client_id,
            "redirect_uri": back,
            "response_type": "code",
            "scope": " ".join((GOOGLE_EXTRA, g.SCOPE_DRIVE, g.SCOPE_USERS, g.SCOPE_GROUPS, g.SCOPE_MEMBERS)),
            "state": payload["s"],
            "access_type": "offline",  # jeton de rafraîchissement : synchronisations sans l'administrateur
            "prompt": "consent",
            "include_granted_scopes": "false",
            "code_challenge": _challenge(payload["v"]),
            "code_challenge_method": "S256",
        }
        url = f"{oauth.PROVIDERS['google']['authorize']}?{urlencode(params)}"
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(COOKIE, oauth._sign(state, payload), max_age=oauth.STATE_TTL_S, httponly=True,
                        secure=state.settings.cookie_secure, samesite="lax", path=PATH)  # fmt: skip
    return response


# ------------------------------------------------------------------ retour


class Refused(Exception):
    """Motif d'échec affiché à l'administrateur (jamais de détail sensible)."""


def _m365():
    import urag_connector_microsoft365 as m365

    return m365


def _notion():
    import urag_connector_notion as notion

    return notion


def _google():
    import urag_connector_google_drive as google

    return google


def _slack():
    import urag_connector_slack as slack

    return slack


def _client(transport) -> httpx.Client:
    return httpx.Client(timeout=oauth.HTTP_TIMEOUT_S, transport=transport, follow_redirects=False)


def _notion_connect(client_id: str, secret: str, code: str, back: str) -> dict:
    n = _notion()
    basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    headers = {"Notion-Version": n.VERSION, "Content-Type": "application/json", "Accept": "application/json"}
    try:
        with _client(n.TRANSPORT) as client:
            r = client.post(f"{n.API}/oauth/token", headers={**headers, "Authorization": f"Basic {basic}"},
                            json={"grant_type": "authorization_code", "code": code, "redirect_uri": back})  # fmt: skip
            if r.status_code != 200:
                raise Refused("refused" if r.status_code in (400, 401) else "error")
            tokens = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Refused("error") from e
    token = str(tokens.get("access_token") or "")
    refresh = {"refresh_token": tokens["refresh_token"]} if tokens.get("refresh_token") else {}
    return _notion_found(tokens, {"token": token, **refresh})


def _notion_found(tokens: dict, kept: dict) -> dict:
    """Pages que la personne a choisies dans la fenêtre de Notion ; ``kept`` : identifiants à garder."""
    n = _notion()
    token = tokens.get("access_token")
    if not token:
        raise Refused("error")
    auth = {"Notion-Version": n.VERSION, "Content-Type": "application/json", "Accept": "application/json",
            "Authorization": f"Bearer {token}"}  # fmt: skip
    try:
        with _client(n.TRANSPORT) as client:
            pages: list[dict] = []
            cursor = None
            while len(pages) < 5000:
                body: dict = {"filter": {"property": "object", "value": "page"}, "page_size": 100}
                if cursor:
                    body["start_cursor"] = cursor
                page = client.post(f"{n.API}/search", headers=auth, json=body).raise_for_status().json()
                pages += [p for p in page.get("results", []) if p.get("object") == "page" and not p.get("in_trash")]
                cursor = page.get("next_cursor") if page.get("has_more") else None
                if not cursor:
                    break
    except (httpx.HTTPError, ValueError) as e:
        raise Refused("error") from e
    ids = {str(p.get("id", "")).replace("-", "") for p in pages}

    def parent_id(p: dict) -> str | None:
        parent = p.get("parent") or {}
        kind = parent.get("type")
        return None if kind == "workspace" else str(parent.get(kind) or "").replace("-", "") or None

    roots = [str(p["id"]) for p in pages if parent_id(p) not in ids][:MAX_ROOTS]
    if not roots:
        raise Refused("empty")  # aucune page cochée dans la fenêtre de Notion
    workspace = str(tokens.get("workspace_id") or tokens.get("bot_id") or "")
    return {
        "key": workspace,
        "name": f"Notion · {tokens.get('workspace_name') or 'espace de travail'}",
        "config": {"root_pages": roots},
        "secrets": kept,
        "summary": {"pages": len(roots)},
    }


def _slack_connect(client_id: str, secret: str, code: str, back: str) -> dict:
    sl = _slack()
    basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    try:
        with _client(sl.TRANSPORT) as client:
            r = client.post(f"{sl.API}oauth.v2.access", data={"code": code, "redirect_uri": back},
                            headers={"Authorization": f"Basic {basic}", "Accept": "application/json"})  # fmt: skip
            tokens = r.json() if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError) as e:
        raise Refused("error") from e
    if not tokens.get("ok"):
        raise Refused("refused" if r.status_code in (200, 400, 401) else "error")
    return _slack_found(tokens)


def _slack_found(tokens: dict) -> dict:
    sl = _slack()
    token = str(tokens.get("access_token") or "")
    team = tokens.get("team") or {}
    granted = set(str(tokens.get("scope") or "").split(","))
    if not token.startswith("xoxb-") or not team.get("id"):
        raise Refused("error")
    if not set(sl.SCOPES) <= granted:
        raise Refused("scope")
    try:
        with _client(sl.TRANSPORT) as client:
            # Canaux déjà rejoints : seulement pour le dire à l'administrateur (jamais bloquant).
            listing = client.get(f"{sl.API}conversations.list", headers={"Authorization": f"Bearer {token}"},
                                 params={"types": "public_channel,private_channel", "exclude_archived": "true",
                                         "limit": 200}).json()  # fmt: skip
            joined = sum(1 for c in listing.get("channels") or [] if c.get("is_member")) if listing.get("ok") else 0
    except (httpx.HTTPError, ValueError) as e:
        raise Refused("error") from e
    return {
        "key": str(team["id"]),
        "name": f"Slack · {team.get('name') or 'espace de travail'}",
        "config": {},
        "secrets": {"token": token},
        "summary": {"canaux": joined},
    }


def _site(web_url: str) -> str | None:
    parts = urlsplit(web_url)
    if parts.scheme != "https" or not parts.hostname:
        return None
    path = parts.path.strip("/")
    return f"{parts.hostname}/{path}" if path else parts.hostname


def _m365_connect(client_id: str, secret: str, tenant: str) -> dict:
    m = _m365()
    if not m.TENANT_RE.match(tenant):
        raise Refused("refused")
    try:
        with _client(m.TRANSPORT) as client:
            r = client.post(
                f"{m.LOGIN}/{tenant}/oauth2/v2.0/token",
                data={
                    "client_id": client_id,
                    "client_secret": secret,
                    "scope": m.SCOPE,
                    "grant_type": "client_credentials",
                },  # fmt: skip
                headers={"Accept": "application/json"},
            )
            if r.status_code != 200:
                raise Refused("pending")  # l'autorisation se propage chez Microsoft : réessayer dans une minute
            auth = {"Authorization": f"Bearer {r.json()['access_token']}", "Accept": "application/json"}
            sites: list[str] = []
            url: str | None = f"{m.GRAPH}/sites/getAllSites?$select=id,webUrl,isPersonalSite,displayName"
            while url and len(sites) < MAX_SITES:
                page = client.get(url, headers=auth)
                if page.status_code == 403:
                    raise Refused("scope")  # Sites.Read.All non accordé
                body = page.raise_for_status().json()
                for s in body.get("value", []):
                    site = None if s.get("isPersonalSite") else _site(str(s.get("webUrl", "")))
                    if site and site not in sites:
                        sites.append(site)
                nxt = body.get("@odata.nextLink")
                url = nxt if isinstance(nxt, str) and nxt.startswith(f"{m.GRAPH}/") else None
    except (httpx.HTTPError, ValueError, KeyError) as e:
        raise Refused("error") from e
    if not sites:
        raise Refused("empty")
    host = sites[0].split("/", 1)[0].split(".", 1)[0]
    return {
        "key": tenant.lower(),
        "name": f"SharePoint / OneDrive · {host}",
        "config": {"tenant_id": tenant, "client_id": client_id, "sites": sites[:MAX_SITES]},
        "secrets": {"client_secret": secret},
        "summary": {"sites": len(sites)},
    }


def _google_connect(state: AppState, client_id: str, secret: str, code: str, back: str, verifier: str) -> dict:
    try:
        with _client(state.oauth_transport) as client:
            r = client.post(
                oauth.PROVIDERS["google"]["token"],
                data={
                    "client_id": client_id,
                    "client_secret": secret,
                    "code": code,
                    "redirect_uri": back,
                    "grant_type": "authorization_code",
                    "code_verifier": verifier,
                },  # fmt: skip
                headers={"Accept": "application/json"},
            )
            if r.status_code != 200:
                raise Refused("refused")
            tokens = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Refused("error") from e
    kept = {"client_id": client_id, "client_secret": secret, "refresh_token": tokens.get("refresh_token")}
    return _google_found(state.oauth_transport, tokens, kept)


def _google_found(transport, tokens: dict, kept: dict) -> dict:
    g = _google()
    needed = {g.SCOPE_DRIVE, g.SCOPE_USERS, g.SCOPE_GROUPS, g.SCOPE_MEMBERS}
    if not tokens.get("refresh_token") or not needed <= set(str(tokens.get("scope", "")).split()):
        raise Refused("scope")
    try:
        with _client(transport) as client:
            info = client.get(oauth.PROVIDERS["google"]["userinfo"],
                              headers={"Authorization": f"Bearer {tokens['access_token']}",
                                       "Accept": "application/json"}).raise_for_status().json()  # fmt: skip
    except (httpx.HTTPError, ValueError, KeyError) as e:
        raise Refused("error") from e
    email = str(info.get("email", "")).lower()
    if not email or "@" not in email or info.get("email_verified") is not True:
        raise Refused("unverified")
    domain = email.rsplit("@", 1)[1]
    return {
        "key": domain,
        "name": f"Google Drive · {domain}",
        "config": {"mode": "workspace", "auth": "oauth", "admin_email": email},
        "secrets": {**kept, "account_email": email},
        "summary": {"account": email},
    }


def found_by_relay(service: str, kept: dict, received: dict) -> dict:
    """Espace de travail relié par l'application d'Archivexa (ADR-0096) : même découverte que les nôtres."""
    if service == "notion":
        return _notion_found(received, kept)
    if service == "slack":  # jeton de robot sans expiration : le connecteur le lit tel quel
        return _slack_found(received)
    from . import connexion

    return _google_found(connexion.TRANSPORT, received, kept)


def _save(state: AppState, org_id: uuid.UUID, user_id: uuid.UUID, kind: str, found: dict) -> tuple[str, bool]:
    """Crée la source (ou met à jour celle du même espace de travail) et lance la synchronisation."""
    with state.db.org(org_id) as conn:
        old = conn.execute(
            text("""SELECT id, config FROM sources WHERE kind = CAST(:k AS source_kind)
                    AND config->>'connect_key' = :key"""),
            {"k": kind, "key": found["key"]},
        ).first()
        config = {**found["config"], "connect_key": found["key"]}
        if old is not None:  # reconnexion : même source, nouveaux identifiants et contenus découverts
            source_id = old.id
            kept = {k: v for k, v in (old.config or {}).items() if k not in config}
            conn.execute(
                text("UPDATE sources SET config = CAST(:c AS jsonb), status = 'active', enabled = true WHERE id = :s"),
                {"c": json.dumps({**kept, **config}), "s": source_id},
            )
            created = False
        else:
            check_limit(conn, "sources")
            own = found.get("space")  # service sans droits par document : espace propre, ouvert à qui connecte
            space, fresh = conn.execute(
                text("""INSERT INTO spaces (org_id, name) VALUES (:o, :n)
                        ON CONFLICT (org_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id, xmax = 0"""),
                {"o": org_id, "n": own or SPACES[kind]},
            ).one()
            if own and fresh:
                conn.execute(
                    text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                            VALUES (:o, :sp, 'user', :u)"""),
                    {"o": org_id, "sp": space, "u": user_id},
                )
            source_id = conn.execute(
                text("""INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
                        VALUES (:o, :sp, CAST(:k AS source_kind), :n, CAST(:c AS jsonb), :inh) RETURNING id"""),
                {
                    "o": org_id,
                    "sp": space,
                    "k": kind,
                    "n": found["name"],
                    "c": json.dumps(config),
                    "inh": bool(own),
                },  # fmt: skip
            ).scalar_one()
            created = True
        store_source_secret(conn, org_id, source_id, found["secrets"])
        enqueue(conn, org_id, "sync_source", {"source_id": str(source_id), "mode": "full"},
                dedup_key=f"sync:{source_id}", priority=20)  # fmt: skip
        record(conn, org_id, "source.connect", actor=user_id, target_type="source", target_id=str(source_id),
               details={"kind": kind, "nouvelle": created, **found["summary"]})  # fmt: skip
    return str(source_id), created


def _back(query: dict) -> RedirectResponse:
    response = RedirectResponse(f"/connecteurs?{urlencode(query)}", status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


@router.get("/sources/connect/{kind}/callback")
def callback(
    kind: Kind,
    request: Request,
    code: str | None = Query(default=None, max_length=2000),
    state_param: str | None = Query(default=None, alias="state", max_length=200),
    error: str | None = Query(default=None, max_length=200),
    tenant: str | None = Query(default=None, max_length=253),
    admin_consent: str | None = Query(default=None, max_length=10),
    state: AppState = Depends(get_state),
) -> RedirectResponse:
    saved = oauth._unsign(state, request.cookies.get(COOKIE))
    if (
        saved is None
        or saved.get("k") != kind
        or not state_param
        or not secrets.compare_digest(str(saved.get("s")), state_param)
    ):
        return _back({"connexion": "expired", "service": kind})
    if error:
        return _back({"connexion": "refused", "service": kind})
    org_id, user_id = uuid.UUID(saved["o"]), uuid.UUID(saved["u"])
    with state.db.org(org_id) as conn:
        person = conn.execute(
            text("""SELECT u.status::text AS status, array_agg(r.role::text) AS roles FROM users u
                    LEFT JOIN user_roles r ON r.user_id = u.id WHERE u.id = :u GROUP BY u.status"""),
            {"u": user_id},
        ).first()
        app = _app(conn, state, org_id, kind)
    if person is None or person.status != "active" or not set(person.roles or []) & set(DOC_ADMIN) or app is None:
        return _back({"connexion": "refused", "service": kind})
    client_id, secret, _ = app
    back = redirect_uri(request, state, kind)
    try:
        if kind == "notion":
            if not code:
                raise Refused("refused")
            found = _notion_connect(client_id, secret, code, back)
        elif kind == "slack":
            if not code:
                raise Refused("refused")
            found = _slack_connect(client_id, secret, code, back)
        elif kind == "microsoft365":
            if str(admin_consent).lower() != "true" or not tenant:
                raise Refused("refused")
            found = _m365_connect(client_id, secret, tenant)
        else:
            if not code:
                raise Refused("refused")
            found = _google_connect(state, client_id, secret, code, back, saved["v"])
    except Refused as r:
        return _back({"connexion": str(r), "service": kind})
    source_id, created = _save(state, org_id, user_id, kind, found)
    query = {"connexion": "ok" if created else "updated", "service": kind, "source": source_id}
    if kind == "slack":
        query["canaux"] = str(found["summary"]["canaux"])  # aucun : l'écran dit d'inviter l'application
    return _back(query)
