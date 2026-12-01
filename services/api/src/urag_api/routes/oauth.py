"""Connexion par un fournisseur d'identité externe : Google, GitHub (ADR-0031).

Fermé par défaut : un fournisseur n'apparaît sur l'écran de connexion qu'une fois configuré et activé
par un administrateur (identifiant et secret de l'application déclarée chez le fournisseur, secret
chiffré par la clé maîtresse). La connexion externe **ne crée jamais de compte** : elle ouvre la
session du compte actif de l'organisation dont l'adresse électronique est celle, **vérifiée** par le
fournisseur ; domaines autorisés facultatifs. Échange « code d'autorisation » avec PKCE (S256), état
et nonce aléatoires, conservés dans un cookie signé de courte durée. Points d'accès : documentation
officielle de Google (OpenID Connect) et de GitHub (OAuth Apps), rappelés dans l'ADR.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Literal
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from urag_core.ai.catalog import read_secret
from urag_core.audit import record

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from .auth import _client_ip, _open_session, _set_cookies, check_ip_limit

router = APIRouter(tags=["auth"])

Provider = Literal["google", "github"]
PROVIDERS: dict[str, dict[str, str]] = {
    "google": {
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "userinfo": "https://openidconnect.googleapis.com/v1/userinfo",
        "scope": "openid email profile",
    },
    "github": {
        "authorize": "https://github.com/login/oauth/authorize",
        "token": "https://github.com/login/oauth/access_token",
        "userinfo": "https://api.github.com/user/emails",
        "scope": "user:email",
    },
}
STATE_COOKIE = "urag_oauth"
STATE_PATH = "/api/v1/auth/oauth"
STATE_TTL_S = 600
HTTP_TIMEOUT_S = 10.0


def _setting_key(provider: str) -> str:
    return f"auth.oauth.{provider}"


def _purpose(provider: str) -> str:
    return f"oauth:{provider}"


def redirect_uri(request: Request, state: AppState, provider: str) -> str:
    base = state.settings.public_url or str(request.base_url)
    return f"{base.rstrip('/')}{STATE_PATH}/{provider}/callback"


# — état de l'échange : cookie signé (HMAC), jamais interprété sans vérification —


def _sign(state: AppState, payload: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    mac = hmac.new(state.tokens.derive("oauth-state"), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{mac}"


def _unsign(state: AppState, value: str | None) -> dict | None:
    if not value or "." not in value:
        return None
    body, mac = value.rsplit(".", 1)
    expected = hmac.new(state.tokens.derive("oauth-state"), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mac, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    return payload if payload.get("exp", 0) > time.time() else None


def _back(reason: str | None = None) -> RedirectResponse:
    response = RedirectResponse("/connexion" + (f"?oauth={reason}" if reason else ""), status_code=303)
    response.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    return response


def _config(conn, org_id, provider: str) -> dict | None:
    return conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": _setting_key(provider)}
    ).scalar_one_or_none()


@router.get("/auth/oauth/{provider}/start")
def start(provider: Provider, request: Request, state: AppState = Depends(get_state)):
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, _client_ip(request))
        page = conn.execute(text("SELECT org_id, oauth FROM urag_login_page()")).first()
    if page is None or provider not in (page.oauth or []):
        raise problem(404, "oauth.disabled", "Connexion par ce fournisseur non activée")
    with state.db.org(page.org_id) as conn:
        config = _config(conn, page.org_id, provider) or {}
    verifier = secrets.token_urlsafe(48)
    payload = {
        "p": provider,
        "o": str(page.org_id),
        "s": secrets.token_urlsafe(24),
        "n": secrets.token_urlsafe(24),
        "v": verifier,
        "exp": int(time.time()) + STATE_TTL_S,
    }
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = {
        "client_id": config.get("client_id", ""),
        "redirect_uri": redirect_uri(request, state, provider),
        "response_type": "code",
        "scope": PROVIDERS[provider]["scope"],
        "state": payload["s"],
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider == "google":
        params |= {"nonce": payload["n"], "prompt": "select_account"}
        domains = config.get("allowed_domains") or []
        if len(domains) == 1:
            params["hd"] = domains[0]  # simple préférence d'affichage ; le domaine est revérifié au retour
    response = RedirectResponse(f"{PROVIDERS[provider]['authorize']}?{urlencode(params)}", status_code=302)
    # SameSite=Lax : le cookie doit revenir avec la redirection du fournisseur (navigation entre sites).
    response.set_cookie(
        STATE_COOKIE,
        _sign(state, payload),
        max_age=STATE_TTL_S,
        httponly=True,
        secure=state.settings.cookie_secure,
        samesite="lax",
        path=STATE_PATH,
    )
    return response


def _verified_email(provider: str, client: httpx.Client, token: str) -> tuple[str | None, str]:
    """Adresse vérifiée par le fournisseur, ou (None, motif)."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if provider == "google":
        info = client.get(PROVIDERS["google"]["userinfo"], headers=headers).raise_for_status().json()
        if not info.get("email") or info.get("email_verified") is not True:
            return None, "unverified"
        return str(info["email"]), ""
    headers["X-GitHub-Api-Version"] = "2022-11-28"
    emails = client.get(PROVIDERS["github"]["userinfo"], headers=headers).raise_for_status().json()
    primary = next((e for e in emails if isinstance(e, dict) and e.get("primary")), None)
    if not primary or primary.get("verified") is not True:
        return None, "unverified"
    return str(primary["email"]), ""


@router.get("/auth/oauth/{provider}/callback")
def callback(
    provider: Provider,
    request: Request,
    code: str | None = Query(default=None, max_length=2000),
    state_param: str | None = Query(default=None, alias="state", max_length=200),
    error: str | None = Query(default=None, max_length=200),
    state: AppState = Depends(get_state),
):
    saved = _unsign(state, request.cookies.get(STATE_COOKIE))
    if (
        saved is None
        or saved.get("p") != provider
        or not state_param
        or not hmac.compare_digest(str(saved.get("s")), state_param)
    ):
        return _back("expired")  # pas d'échange en cours, état falsifié ou expiré : rien n'est tenté
    if error or not code:
        return _back("refused")
    org_id = uuid.UUID(saved["o"])
    ip = _client_ip(request)
    with state.db.org(org_id) as conn:
        config = _config(conn, org_id, provider) or {}
        if not config.get("enabled"):
            return _back("disabled")
        secret = read_secret(conn, state.secrets, org_id, config.get("secret_id"), _purpose(provider))
    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_S, transport=state.oauth_transport) as client:
            token = (
                client.post(
                    PROVIDERS[provider]["token"],
                    data={
                        "client_id": config.get("client_id", ""),
                        "client_secret": secret or "",
                        "code": code,
                        "redirect_uri": redirect_uri(request, state, provider),
                        "grant_type": "authorization_code",
                        "code_verifier": saved["v"],
                    },
                    headers={"Accept": "application/json"},
                )
                .raise_for_status()
                .json()
                .get("access_token")
            )
            if not token:
                return _back("error")
            email, reason = _verified_email(provider, client, token)
    except (httpx.HTTPError, ValueError):
        return _back("error")

    def refuse(motif: str):
        with state.db.org(org_id) as conn:
            record(conn, org_id, "auth.login", outcome="failure", ip=ip, details={"methode": provider, "motif": motif})
        return _back(motif)

    if email is None:
        return refuse(reason)
    domains = [d.lower() for d in config.get("allowed_domains") or []]
    if domains and email.rsplit("@", 1)[-1].lower() not in domains:
        return refuse("domain")
    with state.db.org(org_id) as conn:
        accounts = conn.execute(
            text("""SELECT id, status::text AS status, locked_until FROM users
                    WHERE lower(email) = lower(:e) FOR UPDATE"""),
            {"e": email},
        ).all()
        account = accounts[0] if len(accounts) == 1 else None
        if account is None or account.status != "active":
            record(
                conn, org_id, "auth.login", outcome="failure", ip=ip,
                details={"methode": provider, "motif": "no_account"},
            )  # fmt: skip
            return _back("no_account")
        if account.locked_until is not None and account.locked_until.timestamp() > time.time():
            return _back("locked")
        conn.execute(text("UPDATE users SET last_login_at = now() WHERE id = :u"), {"u": account.id})
        access, refresh, _ = _open_session(conn, state, org_id, account.id, uuid.uuid4(), request)
        record(conn, org_id, "auth.login", actor=account.id, ip=ip, details={"methode": provider})
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    _set_cookies(response, state, access, refresh)
    return response


# — administration —


class ProviderIn(BaseModel):
    enabled: bool = False
    client_id: str = Field(default="", max_length=300)
    client_secret: str | None = Field(default=None, max_length=500)  # absent : secret inchangé
    allowed_domains: list[str] = Field(default_factory=list, max_length=20)
    drive_personal: bool = False  # Google : les utilisateurs peuvent connecter leur Drive personnel (ADR-0032)

    @field_validator("allowed_domains")
    @classmethod
    def _domains(cls, value: list[str]) -> list[str]:
        clean = [d.strip().lower().lstrip("@") for d in value if d.strip()]
        for d in clean:
            if "." not in d or any(c in d for c in " /@:"):
                raise ValueError(f"domaine invalide : {d}")
        return clean


@router.get("/admin/auth/providers")
def list_providers(
    request: Request, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        items = []
        for provider in PROVIDERS:
            config = _config(conn, user.org_id, provider) or {}
            items.append(
                {
                    "provider": provider,
                    "enabled": bool(config.get("enabled")),
                    "client_id": config.get("client_id", ""),
                    "has_secret": bool(config.get("secret_id")),
                    "allowed_domains": config.get("allowed_domains") or [],
                    "redirect_uri": redirect_uri(request, state, provider),
                    "drive_personal": bool(config.get("drive_personal")) if provider == "google" else None,
                    "drive_redirect_uri": (
                        f"{(state.settings.public_url or str(request.base_url)).rstrip('/')}"
                        "/api/v1/me/google-drive/callback"
                    )
                    if provider == "google"
                    else None,
                }
            )
    return {"items": items}


@router.put("/admin/auth/providers/{provider}", status_code=204)
def update_provider(
    provider: Provider,
    body: ProviderIn,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        current = _config(conn, user.org_id, provider) or {}
        secret_id = current.get("secret_id")
        if body.client_secret:
            if state.secrets is None:
                raise problem(503, "secrets.unavailable", "Clé maîtresse absente : impossible d'enregistrer le secret")
            nonce, ciphertext = state.secrets.encrypt(user.org_id, _purpose(provider), body.client_secret.encode())
            new_id = conn.execute(
                text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                        VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
                {
                    "o": user.org_id,
                    "p": _purpose(provider),
                    "v": state.secrets.key_version,
                    "n": nonce,
                    "c": ciphertext,
                },
            ).scalar_one()
            if secret_id:
                conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": secret_id})
            secret_id = str(new_id)
        if body.enabled and (not body.client_id.strip() or not secret_id):
            raise problem(422, "oauth.incomplete", "Identifiant et secret de l'application requis pour activer")
        value = {
            "enabled": body.enabled,
            "client_id": body.client_id.strip(),
            "secret_id": secret_id,
            "allowed_domains": body.allowed_domains,
            "drive_personal": body.drive_personal and provider == "google",
        }
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": _setting_key(provider), "v": json.dumps(value), "u": user.user_id},
        )
        record(
            conn,
            user.org_id,
            "auth.provider_update",
            actor=user.user_id,
            target_type="oauth",
            target_id=provider,
            details={
                "actif": body.enabled,
                "domaines": body.allowed_domains,
                "secret_change": bool(body.client_secret),
            },
        )
