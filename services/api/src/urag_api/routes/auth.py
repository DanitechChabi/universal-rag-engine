# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Authentification (docs/API.md, ADR-0011)."""

from __future__ import annotations

import hmac
import ipaddress
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core.audit import record
from urag_core.security import AccessClaims, TokenService, hash_refresh_token

from ..deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    CurrentUser,
    bearer_scheme,
    current_user,
    demo_visitor,
    get_state,
    problem,
)
from ..state import AppState

router = APIRouter(prefix="/auth", tags=["auth"])
IP_WINDOW_S = 900  # fenêtre de la limite par adresse
INVALID = ("auth.invalid", "Identifiant ou mot de passe incorrect")  # même message pour tous les cas


class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


def check_ip_limit(conn, state: AppState, ip: str | None) -> None:
    """Même mot de passe (ou code) essayé sur de nombreux comptes : limite par adresse, avant toute
    vérification (le blocage par compte ne voit pas cette attaque)."""
    if (
        ip
        and conn.execute(
            text("SELECT urag_login_failures_from(CAST(:ip AS inet), :w)"), {"ip": ip, "w": IP_WINDOW_S}
        ).scalar_one()
        >= state.settings.login_max_failures_per_ip
    ):
        raise HTTPException(
            429,
            detail={
                "code": "auth.too_many_attempts",
                "title": "Trop d'essais depuis cette adresse, réessayez plus tard",
            },
            headers={"Retry-After": str(IP_WINDOW_S)},
        )


def _client_ip(request: Request) -> str | None:
    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None


def _open_session(conn, state: AppState, org_id, user_id, family_id, request) -> tuple[str, str, list[str]]:
    refresh, digest = TokenService.new_refresh_token()
    session_id = conn.execute(
        text("""
        INSERT INTO sessions (org_id, user_id, refresh_token_hash, family_id, expires_at, ip, user_agent)
        VALUES (:o, :u, :h, :f, :exp, CAST(:ip AS inet), :ua) RETURNING id"""),
        {
            "o": org_id,
            "u": user_id,
            "h": digest,
            "f": family_id,
            "exp": datetime.now(UTC) + state.tokens.refresh_ttl,
            "ip": _client_ip(request),
            "ua": (request.headers.get("user-agent") or "")[:300],
        },
    ).scalar_one()
    roles = conn.execute(text("SELECT role::text FROM user_roles WHERE user_id = :u"), {"u": user_id}).scalars().all()
    access = state.tokens.issue_access(AccessClaims(user_id, org_id, session_id, tuple(roles)))
    return access, f"{org_id}.{refresh}", list(roles)


def _set_cookies(response: Response, state: AppState, access: str, refresh: str) -> str:
    secure = state.settings.cookie_secure
    csrf = secrets.token_urlsafe(24)
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        httponly=True,
        secure=secure,
        samesite="strict",
        max_age=int(state.tokens.access_ttl.total_seconds()),
        path="/api",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        httponly=True,
        secure=secure,
        samesite="strict",
        max_age=int(state.tokens.refresh_ttl.total_seconds()),
        path="/api/v1/auth",
    )
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, secure=secure, samesite="strict", path="/")
    return csrf


def sso_blocks(conn, org_id, user_id) -> bool:
    """Vrai si l'organisation impose la connexion par l'annuaire et que le compte n'est pas administrateur."""
    required = conn.execute(
        text("""SELECT coalesce((value->>'enabled')::boolean AND (value->>'enforce')::boolean, false)
                FROM settings WHERE org_id = :o AND key = 'auth.oauth.oidc'"""),
        {"o": org_id},
    ).scalar()
    if not required:
        return False
    admin = conn.execute(
        text("SELECT 1 FROM user_roles WHERE user_id = :u AND role IN ('org_admin', 'super_admin')"), {"u": user_id}
    ).first()
    return admin is None


class SiteDemoIn(BaseModel):
    login: str = Field(min_length=1, max_length=120)
    ts: int
    nonce: str = Field(pattern=r"^[A-Za-z0-9_-]{16,64}$")
    signature: str = Field(min_length=40, max_length=200)


SITE_DEMO_WINDOW_S = 120
_site_demo_nonces: dict[str, float] = {}


def site_demo_message(login: str, ts: int, nonce: str) -> bytes:
    return f"ragoria-site-demo\n{login}\n{ts}\n{nonce}".encode()


@router.post("/site-demo")
def site_demo_login(body: SiteDemoIn, request: Request, state: AppState = Depends(get_state)):
    """Connexion du site vitrine au compte de service de la démonstration (ADR-0077).

    Pas de mot de passe partagé : le site signe (Ed25519) l'identifiant, l'heure et un nombre à usage
    unique ; le serveur ne connaît que la clé publique (``URAG_DEMO_SITE_KEY``). Absente : route
    inexistante. Signature valable 2 minutes, une seule fois, pour le seul compte de service."""
    import base64
    import binascii
    import time

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    key = state.settings.demo_site_key
    if not key:
        raise problem(404, "not_found", "Ressource introuvable")
    now = time.time()
    try:
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(key, validate=True))
        public.verify(
            base64.b64decode(body.signature, validate=True), site_demo_message(body.login, body.ts, body.nonce)
        )
        valid = body.login == state.settings.demo_service_login and abs(now - body.ts) <= SITE_DEMO_WINDOW_S
    except (InvalidSignature, ValueError, binascii.Error):
        valid = False
    for n, t in list(_site_demo_nonces.items()):
        if t < now - 2 * SITE_DEMO_WINDOW_S:
            del _site_demo_nonces[n]
    if not valid or body.nonce in _site_demo_nonces:
        raise problem(401, "auth.invalid", "Signature du site refusée")
    _site_demo_nonces[body.nonce] = now
    with state.db.anonymous() as conn:
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": body.login}).first()
    if account is None or account.status != "active":
        raise problem(401, "auth.invalid", "Compte de service absent ou désactivé")
    with state.db.org(account.org_id) as conn:
        access, refresh, roles = _open_session(conn, state, account.org_id, account.user_id, uuid.uuid4(), request)
        record(conn, account.org_id, "auth.login", actor=account.user_id, ip=_client_ip(request),
               details={"site_demo": True})  # fmt: skip
    return {"access_token": access, "token_type": "bearer", "roles": roles}


# ------------------------------------------------------------------ tickets d'entrée (ADR-0082)
ENTRY_TICKET_TTL = timedelta(minutes=30)


class EntryTicketIn(BaseModel):
    user_id: uuid.UUID


class EntryIn(BaseModel):
    ticket: str = Field(min_length=10, max_length=200)


def _ticket_hash(secret: str) -> bytes:
    import hashlib

    return hashlib.sha256(secret.encode()).digest()


@router.post("/entry-tickets", status_code=201)
def create_entry_ticket(
    body: EntryTicketIn, user: CurrentUser = Depends(current_user), state: AppState = Depends(get_state)
):
    """Ticket d'entrée pour un compte de démonstration que le site vient de créer : le visiteur entre
    dans la démonstration en un geste, sans recopier identifiant et mot de passe sur son téléphone.

    Réservé au compte de service de la démonstration ; le compte visé doit être un simple utilisateur actif
    de la même organisation. Ticket à usage unique, valable 30 minutes ; seul son hachage est gardé."""
    with state.db.org(user.org_id) as conn:
        me = conn.execute(text("SELECT login FROM users WHERE id = :u"), {"u": user.user_id}).scalar()
        if me != state.settings.demo_service_login or not user.has("org_admin"):
            raise problem(403, "auth.forbidden", "Réservé au compte de service de la démonstration")
        target = conn.execute(
            text("""SELECT u.status::text AS status,
                           ARRAY(SELECT r.role::text FROM user_roles r WHERE r.user_id = u.id) AS roles
                    FROM users u WHERE u.id = :u"""),
            {"u": body.user_id},
        ).first()
        if target is None or target.status != "active" or set(target.roles) != {"user"}:
            raise problem(422, "auth.ticket_target", "Ticket réservé à un compte utilisateur actif")
        secret = secrets.token_urlsafe(32)
        conn.execute(
            text("""INSERT INTO sign_in_tickets (org_id, user_id, token_hash, expires_at, created_by)
                    VALUES (:o, :u, :h, :e, :c)"""),
            {
                "o": user.org_id,
                "u": body.user_id,
                "h": _ticket_hash(secret),
                "e": datetime.now(UTC) + ENTRY_TICKET_TTL,
                "c": user.user_id,
            },
        )
        record(conn, user.org_id, "auth.entry_ticket", actor=user.user_id, target_type="user",
               target_id=str(body.user_id))  # fmt: skip
    return {"ticket": f"{user.org_id}.{secret}", "expires_in": int(ENTRY_TICKET_TTL.total_seconds())}


@router.post("/entry")
def enter_with_ticket(body: EntryIn, request: Request, response: Response, state: AppState = Depends(get_state)):
    """Échange un ticket d'entrée contre une session (cookies posés comme à la connexion)."""
    gone = problem(401, "auth.ticket_invalid", "Ce lien d'accès a déjà servi ou a expiré")
    org_part, _, secret = body.ticket.partition(".")
    try:
        org_id = uuid.UUID(org_part)
    except ValueError:
        raise gone from None
    ip = _client_ip(request)
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, ip)
    with state.db.org(org_id) as conn:
        row = conn.execute(
            text("""UPDATE sign_in_tickets SET used_at = now()
                    WHERE token_hash = :h AND used_at IS NULL AND expires_at > now()
                    RETURNING user_id"""),
            {"h": _ticket_hash(secret)},
        ).first()
        if row is None:
            record(conn, org_id, "auth.login", outcome="failure", ip=ip, details={"motif": "ticket"})
            raise gone
        status = conn.execute(text("SELECT status::text FROM users WHERE id = :u"), {"u": row.user_id}).scalar()
        if status != "active":
            raise gone
        conn.execute(text("UPDATE users SET last_login_at = now() WHERE id = :u"), {"u": row.user_id})
        access, refresh, roles = _open_session(conn, state, org_id, row.user_id, uuid.uuid4(), request)
        record(conn, org_id, "auth.login", actor=row.user_id, ip=ip, details={"ticket": True})
    csrf = _set_cookies(response, state, access, refresh)
    return {"access_token": access, "csrf_token": csrf, "token_type": "bearer", "roles": roles}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, state: AppState = Depends(get_state)):
    ip = _client_ip(request)
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, ip)
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": body.login}).first()
    now = datetime.now(UTC)
    if account is None:
        state.hasher.verify(None, body.password)  # même coût de calcul : pas d'oracle temporel
        raise problem(401, *INVALID)
    with state.db.org(account.org_id) as conn:
        # Ligne du compte verrouillée jusqu'à la fin : des essais envoyés en parallèle passent l'un
        # après l'autre et lisent chacun le compteur à jour (sinon le blocage se contourne).
        current = conn.execute(
            text("SELECT failed_logins, locked_until FROM users WHERE id = :u FOR UPDATE"), {"u": account.user_id}
        ).one()
        locked = current.locked_until is not None and current.locked_until > now
        sso_required = False
        ok = not locked and state.hasher.verify(account.password_hash, body.password) and account.status == "active"
        if locked:
            pass  # aucune vérification du mot de passe pendant le blocage
        elif not ok:
            failures = current.failed_logins + 1
            limit = state.settings.login_max_failures
            until = None
            if failures >= limit:
                until = now + min(timedelta(hours=1), timedelta(minutes=2 ** (failures - limit)))
            conn.execute(
                text("UPDATE users SET failed_logins = :f, locked_until = :l WHERE id = :u"),
                {"f": failures, "l": until, "u": account.user_id},
            )
            record(
                conn,
                account.org_id,
                "auth.login",
                actor=account.user_id,
                outcome="failure",
                ip=_client_ip(request),
                details={"failures": failures},
            )
        elif sso_blocks(conn, account.org_id, account.user_id):
            # SSO obligatoire (ADR-0064) : le mot de passe reste l'accès de secours des seuls administrateurs.
            sso_required = True
            record(
                conn,
                account.org_id,
                "auth.login",
                actor=account.user_id,
                outcome="failure",
                ip=_client_ip(request),
                details={"motif": "sso_required"},
            )
        else:
            conn.execute(
                text("UPDATE users SET failed_logins = 0, locked_until = NULL, last_login_at = now() WHERE id = :u"),
                {"u": account.user_id},
            )
            access, refresh, roles = _open_session(conn, state, account.org_id, account.user_id, uuid.uuid4(), request)
            record(conn, account.org_id, "auth.login", actor=account.user_id, ip=_client_ip(request))
    if sso_required:
        raise problem(403, "auth.sso_required", "Connectez-vous avec l'annuaire de votre entreprise")
    if locked:
        raise problem(423, "auth.locked", "Compte temporairement verrouillé, réessayez plus tard")
    if not ok:
        raise problem(401, *INVALID)
    csrf = _set_cookies(response, state, access, refresh)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "csrf_token": csrf,
        "token_type": "bearer",
        "user_id": str(account.user_id),
        "org_id": str(account.org_id),
        "roles": roles,
    }


class RefreshIn(BaseModel):
    refresh_token: str | None = None


@router.post("/refresh")
def refresh(request: Request, response: Response, body: RefreshIn | None = None, state: AppState = Depends(get_state)):
    raw = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE) or ""
    org_part, _, token = raw.partition(".")
    try:
        org_id = uuid.UUID(org_part)
    except ValueError:
        raise problem(401, "auth.invalid_token", "Session expirée ou invalide") from None
    with state.db.org(org_id) as conn:
        session = conn.execute(
            text("""
            SELECT s.id, s.user_id, s.family_id, s.revoked_at, s.expires_at, u.status::text AS status
            FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.refresh_token_hash = :h"""),
            {"h": hash_refresh_token(token)},
        ).first()
        if session is None:
            raise problem(401, "auth.invalid_token", "Session expirée ou invalide")
        if session.revoked_at is not None:
            # Réutilisation d'un jeton déjà échangé : vol probable, toute la famille est révoquée.
            conn.execute(
                text("UPDATE sessions SET revoked_at = now() WHERE family_id = :f AND revoked_at IS NULL"),
                {"f": session.family_id},
            )
            record(conn, org_id, "auth.refresh_reuse", actor=session.user_id, outcome="denied", ip=_client_ip(request))
            reused = True
        else:
            reused = False
            if session.expires_at <= datetime.now(UTC) or session.status != "active":
                raise problem(401, "auth.invalid_token", "Session expirée ou invalide")
            conn.execute(text("UPDATE sessions SET revoked_at = now() WHERE id = :s"), {"s": session.id})
            access, new_refresh, roles = _open_session(conn, state, org_id, session.user_id, session.family_id, request)
    if reused:
        raise problem(401, "auth.invalid_token", "Session expirée ou invalide")
    csrf = _set_cookies(response, state, access, new_refresh)
    return {"access_token": access, "refresh_token": new_refresh, "csrf_token": csrf, "roles": roles}


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    state: AppState = Depends(get_state),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Ferme la session. Après expiration du jeton d'accès (15 min), la session est retrouvée par le cookie
    de rafraîchissement : sans cela, elle restait ouverte 12 h alors que la personne s'était déconnectée."""
    try:
        user: CurrentUser | None = current_user(request, state, credentials)
    except HTTPException as e:
        if e.status_code != 401:
            raise
        user = None
    if user is not None:
        with state.db.org(user.org_id) as conn:
            conn.execute(text("UPDATE sessions SET revoked_at = now() WHERE id = :s"), {"s": user.session_id})
            record(conn, user.org_id, "auth.logout", actor=user.user_id)
    else:
        raw = request.cookies.get(REFRESH_COOKIE) or ""
        org_part, _, token = raw.partition(".")
        sent, expected = request.headers.get("x-csrf-token", ""), request.cookies.get(CSRF_COOKIE, "")
        try:
            org_id = uuid.UUID(org_part)
        except ValueError:
            org_id = None
        if org_id is not None and token and expected and hmac.compare_digest(sent, expected):
            with state.db.org(org_id) as conn:
                closed = conn.execute(
                    text("""UPDATE sessions SET revoked_at = now()
                            WHERE refresh_token_hash = :h AND revoked_at IS NULL RETURNING user_id"""),
                    {"h": hash_refresh_token(token)},
                ).scalar()
                if closed is not None:
                    record(conn, org_id, "auth.logout", actor=closed)
    # Mêmes chemins et attributs qu'à la création, sinon le navigateur garde les cookies.
    secure = state.settings.cookie_secure
    for name, path in ((ACCESS_COOKIE, "/api"), (REFRESH_COOKIE, "/api/v1/auth"), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, secure=secure, httponly=name != CSRF_COOKIE, samesite="strict")


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        row = conn.execute(
            text("""SELECT u.login, u.display_name, o.name AS org_name, u.status::text AS status
                                   FROM users u JOIN organizations o ON o.id = u.org_id WHERE u.id = :u"""),
            {"u": user.user_id},
        ).first()
        sess = conn.execute(text("SELECT revoked_at FROM sessions WHERE id = :s"), {"s": user.session_id}).first()
        mode = conn.execute(
            text("SELECT mode::text FROM ai_policies WHERE org_id = :o"), {"o": user.org_id}
        ).scalar_one_or_none()
        from urag_core.ai import DataKind
        from urag_core.rag import WEB_SEARCH_KEY, load_policy, org_setting

        # Recherche web (ADR-0056) : proposée seulement si l'organisation l'a activée et l'autorise.
        web_search = bool(org_setting(conn, user.org_id, WEB_SEARCH_KEY, False)) and load_policy(
            conn, user.org_id
        ).allows_external({DataKind.QUESTION})
    if row is None or row.status != "active" or sess is None or sess.revoked_at is not None:
        raise problem(401, "auth.invalid_token", "Session expirée ou invalide")
    return {
        "user_id": str(user.user_id),
        "login": row.login,
        "display_name": row.display_name,
        "organization": row.org_name,
        "roles": sorted(user.roles),
        "ai_mode": mode or "local_only",
        "web_search": web_search,
        "demo": state.settings.demo or demo_visitor(user, state),  # fonctions grisées (ADR-0047)
    }


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChangeIn,
    request: Request,
    user: CurrentUser = Depends(current_user),
    state: AppState = Depends(get_state),
):
    """Changement de son mot de passe (§11.3) : l'ancien est exigé ; les autres sessions sont fermées."""
    from urag_core.security import WeakPasswordError

    ip = _client_ip(request)
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, ip)
    try:
        new_hash = state.hasher.hash(body.new_password)
    except WeakPasswordError as e:
        raise problem(422, "user.weak_password", f"Mot de passe trop faible : {e}") from e
    with state.db.org(user.org_id) as conn:
        stored = conn.execute(
            text("SELECT password_hash FROM users WHERE id = :u FOR UPDATE"), {"u": user.user_id}
        ).scalar_one()
        ok = state.hasher.verify(stored, body.current_password)
        if ok:
            conn.execute(text("UPDATE users SET password_hash = :h WHERE id = :u"), {"h": new_hash, "u": user.user_id})
            conn.execute(
                text("""UPDATE sessions SET revoked_at = now()
                        WHERE user_id = :u AND id <> :s AND revoked_at IS NULL"""),
                {"u": user.user_id, "s": user.session_id},
            )
            record(conn, user.org_id, "auth.password_change", actor=user.user_id, ip=ip)
        else:
            # Compté comme un échec de connexion : la limite par adresse s'applique.
            record(
                conn,
                user.org_id,
                "auth.login",
                actor=user.user_id,
                outcome="failure",
                ip=ip,
                details={"changement_mot_de_passe": True},
            )
    if not ok:
        raise problem(400, "auth.password_invalid", "Mot de passe actuel incorrect")
