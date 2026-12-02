"""Drive personnel : chaque utilisateur connecte son propre Google Drive (ADR-0032).

Fermé par défaut : proposé seulement si l'administrateur l'a autorisé, en réutilisant l'application
Google déclarée pour la connexion externe (identifiant et secret chiffrés, ADR-0031). Autorisation en
lecture seule (``drive.readonly``), échange « code d'autorisation » avec PKCE, état signé. Le Drive
devient une source « Google Drive » en mode personnel, dans un espace propre à l'utilisateur ; ses
documents ne sont visibles que de lui (son identité Google lui est reliée d'office : il vient de
prouver qu'il contrôle ce compte). Déconnecter retire la source et ses documents de l'index.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import uuid
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import text
from urag_core.ai.catalog import read_secret
from urag_core.audit import record
from urag_core.jobs import enqueue
from urag_core.sources import store_source_secret

from ..deps import CAN_ASK, CurrentUser, get_state, problem, require
from ..state import AppState
from . import oauth

router = APIRouter(tags=["sources"])
COOKIE = "urag_gdrive"
PATH = "/api/v1/me/google-drive"
SCOPES = "openid email https://www.googleapis.com/auth/drive.readonly"


def _redirect_uri(request: Request, state: AppState) -> str:
    base = state.settings.public_url or str(request.base_url)
    return f"{base.rstrip('/')}{PATH}/callback"


def _google(conn, org_id) -> dict:
    return oauth._config(conn, org_id, "google") or {}


def _mine(conn, user_id):
    return conn.execute(
        text("""SELECT s.id, s.status::text AS status, s.last_sync_at, s.config, s.secret_id,
                       (SELECT count(*) FROM documents d WHERE d.source_id = s.id AND d.deleted_at IS NULL) AS documents
                FROM sources s WHERE s.kind = 'google_drive' AND s.config->>'mode' = 'personal'
                  AND s.config->>'owner_user_id' = :u"""),
        {"u": str(user_id)},
    ).first()


@router.get("/me/google-drive")
def status(request: Request, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        google = _google(conn, user.org_id)
        mine = _mine(conn, user.user_id)
    available = bool(google.get("drive_personal") and google.get("client_id") and google.get("secret_id"))
    return {
        "available": available,
        "connected": None
        if mine is None
        else {
            "source_id": str(mine.id),
            "email": (mine.config or {}).get("account_email"),
            "status": mine.status,
            "last_sync_at": mine.last_sync_at,
            "documents": mine.documents,
        },
    }


@router.get("/me/google-drive/connect")
def connect(request: Request, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        google = _google(conn, user.org_id)
    if not (google.get("drive_personal") and google.get("client_id") and google.get("secret_id")):
        raise problem(404, "drive.unavailable", "Connexion des Drive personnels non activée")
    verifier = secrets.token_urlsafe(48)
    payload = {
        "u": str(user.user_id),
        "o": str(user.org_id),
        "s": secrets.token_urlsafe(24),
        "v": verifier,
        "exp": int(time.time()) + oauth.STATE_TTL_S,
    }
    params = {
        "client_id": google["client_id"],
        "redirect_uri": _redirect_uri(request, state),
        "response_type": "code",
        "scope": SCOPES,
        "state": payload["s"],
        "access_type": "offline",  # jeton de rafraîchissement : synchronisations sans l'utilisateur
        "prompt": "consent",
        "include_granted_scopes": "false",
        "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="),
        "code_challenge_method": "S256",
    }
    response = RedirectResponse(f"{oauth.PROVIDERS['google']['authorize']}?{urlencode(params)}", status_code=302)
    response.set_cookie(
        COOKIE,
        oauth._sign(state, payload),
        max_age=oauth.STATE_TTL_S,
        httponly=True,
        secure=state.settings.cookie_secure,
        samesite="lax",
        path=PATH,
    )
    return response


def _back(reason: str) -> RedirectResponse:
    response = RedirectResponse(f"/mon-compte?drive={reason}", status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


def _complete(state: AppState, org_id: uuid.UUID, user_id: uuid.UUID, verifier: str, code: str,
              redirect_uri: str) -> str:  # fmt: skip
    """Échange du code, vérification du compte, création ou mise à jour de la source. « ok » ou un motif."""
    with state.db.org(org_id) as conn:
        google = _google(conn, org_id)
        client_secret = read_secret(conn, state.secrets, org_id, google.get("secret_id"), "oauth:google")
        person = conn.execute(
            text("SELECT display_name, status::text AS status FROM users WHERE id = :u"), {"u": user_id}
        ).first()
    if not google.get("drive_personal") or person is None or person.status != "active":
        return "disabled"
    try:
        with httpx.Client(timeout=oauth.HTTP_TIMEOUT_S, transport=state.oauth_transport) as client:
            tokens = (
                client.post(
                    oauth.PROVIDERS["google"]["token"],
                    data={
                        "client_id": google["client_id"],
                        "client_secret": client_secret or "",
                        "code": code,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code",
                        "code_verifier": verifier,
                    },
                    headers={"Accept": "application/json"},
                )
                .raise_for_status()
                .json()
            )
            if not tokens.get("refresh_token") or SCOPES.split()[-1] not in str(tokens.get("scope", "")).split():
                return "scope"  # lecture du Drive non accordée
            info = (
                client.get(
                    oauth.PROVIDERS["google"]["userinfo"],
                    headers={"Authorization": f"Bearer {tokens['access_token']}", "Accept": "application/json"},
                )
                .raise_for_status()
                .json()
            )
    except (httpx.HTTPError, ValueError, KeyError):
        return "error"
    email = str(info.get("email", "")).lower()
    if not email or info.get("email_verified") is not True:
        return "unverified"

    with state.db.org(org_id) as conn:
        old = _mine(conn, user_id)
        if old is not None:  # reconnexion : même source, nouveaux identifiants
            source_id = old.id
            conn.execute(
                text("UPDATE sources SET config = config || CAST(:c AS jsonb), status = 'active' WHERE id = :s"),
                {"c": json.dumps({"account_email": email}), "s": source_id},
            )
        else:
            space = conn.execute(
                text("""INSERT INTO spaces (org_id, name) VALUES (:o, :n)
                        ON CONFLICT (org_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id"""),
                {"o": org_id, "n": f"Drive personnel · {person.display_name} · {str(user_id)[:8]}"},
            ).scalar_one()
            source_id = conn.execute(
                text("""INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
                        VALUES (:o, :sp, 'google_drive', :n, CAST(:c AS jsonb), false) RETURNING id"""),
                {
                    "o": org_id,
                    "sp": space,
                    "n": f"Google Drive de {person.display_name}",
                    "c": json.dumps({"mode": "personal", "owner_user_id": str(user_id), "account_email": email}),
                },
            ).scalar_one()
        store_source_secret(
            conn,
            org_id,
            source_id,
            {
                "client_id": google["client_id"],
                "client_secret": client_secret or "",
                "refresh_token": tokens["refresh_token"],
                "account_email": email,
            },
        )
        # L'utilisateur vient de prouver qu'il contrôle ce compte Google : correspondance confirmée.
        principal = conn.execute(
            text("""INSERT INTO external_principals (org_id, source_id, kind, external_id, display_name, login, email)
                    VALUES (:o, :s, 'user', :e, :e, :e, :e)
                    ON CONFLICT (source_id, kind, external_id) DO UPDATE SET email = EXCLUDED.email
                    RETURNING id"""),
            {"o": org_id, "s": source_id, "e": email},
        ).scalar_one()
        conn.execute(
            text("""INSERT INTO principal_links (org_id, user_id, external_principal_id, verified)
                    VALUES (:o, :u, :x, true)
                    ON CONFLICT (external_principal_id) DO UPDATE SET user_id = EXCLUDED.user_id, verified = true"""),
            {"o": org_id, "u": user_id, "x": principal},
        )
        enqueue(conn, org_id, "sync_source", {"source_id": str(source_id), "mode": "full"},
                dedup_key=f"sync:{source_id}", priority=20)  # fmt: skip
        record(conn, org_id, "drive.connect", actor=user_id, target_type="source", target_id=str(source_id))
    return "ok"


@router.get("/me/google-drive/callback")
def callback(
    request: Request,
    code: str | None = Query(default=None, max_length=2000),
    state_param: str | None = Query(default=None, alias="state", max_length=200),
    error: str | None = Query(default=None, max_length=200),
    state: AppState = Depends(get_state),
):
    saved = oauth._unsign(state, request.cookies.get(COOKIE))
    if saved is None or not state_param or not secrets.compare_digest(str(saved.get("s")), state_param):
        return _back("expired")
    if error or not code:
        return _back("refused")
    result = _complete(state, uuid.UUID(saved["o"]), uuid.UUID(saved["u"]), saved["v"], code,
                       _redirect_uri(request, state))  # fmt: skip
    if result != "ok":
        return _back(result)
    response = RedirectResponse("/mon-compte?drive=ok", status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


@router.delete("/me/google-drive", status_code=204)
def disconnect(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Retire le Drive personnel et ses documents de l'index (le Drive lui-même n'est jamais modifié)."""
    with state.db.org(user.org_id) as conn:
        mine = _mine(conn, user.user_id)
        if mine is None:
            raise problem(404, "drive.not_connected", "Aucun Drive personnel connecté")
        collection = state.ingestion.profile(conn).collection
        conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(mine.id)})
        space = conn.execute(text("SELECT space_id FROM sources WHERE id = :s"), {"s": mine.id}).scalar_one()
        conn.execute(text("DELETE FROM sources WHERE id = :s"), {"s": mine.id})
        if mine.secret_id is not None:
            conn.execute(text("DELETE FROM secrets WHERE id = :k"), {"k": mine.secret_id})
        conn.execute(
            text("DELETE FROM spaces WHERE id = :sp AND NOT EXISTS (SELECT 1 FROM sources WHERE space_id = :sp)"),
            {"sp": space},
        )
        record(conn, user.org_id, "drive.disconnect", actor=user.user_id, target_type="source", target_id=str(mine.id))
    state.vectors.delete_where(collection, user.org_id, "source_id", mine.id)
    return Response(status_code=204)


# ------------------------------------------------------------------ application de bureau (ADR-0033)
#
# Google n'accepte pas la connexion dans une fenêtre intégrée. Pour une application installée, sa
# documentation prévoit l'ouverture dans le navigateur du système et un retour sur l'adresse de
# bouclage du poste (« Loopback IP address », client de type « Application de bureau », PKCE) :
# redirect_uri = http://127.0.0.1:<port>. Le navigateur du système n'a pas la session Ragoria : l'état
# du parcours est donc gardé côté serveur (un seul processus en Desktop), à usage unique, 10 minutes.

_pending: dict[str, dict] = {}
_pending_lock = threading.Lock()


def desktop_enabled(state: AppState) -> bool:
    return state.settings.mode == "desktop" and state.settings.desktop_secret is not None


def _loopback(request: Request) -> str:
    return f"http://127.0.0.1:{request.url.port}"


@router.get("/me/google-drive/connect-desktop")
def connect_desktop(request: Request, user: CurrentUser = Depends(require(*CAN_ASK)),
                    state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    if not desktop_enabled(state):
        raise problem(404, "drive.unavailable", "Réservé à l'application de bureau")
    with state.db.org(user.org_id) as conn:
        google = _google(conn, user.org_id)
    if not (google.get("drive_personal") and google.get("client_id") and google.get("secret_id")):
        raise problem(404, "drive.unavailable", "Connexion des Drive personnels non activée")
    verifier, token, now = secrets.token_urlsafe(48), secrets.token_urlsafe(32), time.time()
    redirect = _loopback(request)
    with _pending_lock:
        for k in [k for k, v in _pending.items() if v["exp"] < now]:
            del _pending[k]
        _pending[token] = {"u": user.user_id, "o": user.org_id, "v": verifier, "r": redirect,
                           "exp": now + oauth.STATE_TTL_S}  # fmt: skip
    params = {
        "client_id": google["client_id"],
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": SCOPES,
        "state": token,
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="),
        "code_challenge_method": "S256",
    }
    return {"url": f"{oauth.PROVIDERS['google']['authorize']}?{urlencode(params)}", "expires_in": oauth.STATE_TTL_S}


DESKTOP_MESSAGES = {
    "ok": ("Google Drive connecté", "Vous pouvez fermer cet onglet et revenir dans Ragoria : vos fichiers s'indexent."),
    "refused": ("Connexion annulée", "Google n'a pas donné l'accès. Recommencez depuis Ragoria → Mon compte."),
    "scope": ("Accès incomplet", "Cochez l'accès à Google Drive dans la fenêtre de Google, puis recommencez."),
    "unverified": ("Adresse non vérifiée", "Ce compte Google n'a pas d'adresse électronique vérifiée."),
    "disabled": ("Fonction désactivée", "L'administrateur n'a pas activé la connexion des Drive personnels."),
    "expired": ("Lien expiré", "Recommencez depuis Ragoria → Mon compte (le lien est valable 10 minutes)."),
    "error": ("Échec de la connexion", "Google n'a pas répondu comme prévu. Réessayez dans un instant."),
}


def owns_desktop_callback(params) -> bool:
    """Le retour de Google arrive sur « / » : seulement si l'état est l'un des nôtres."""
    token = params.get("state")
    with _pending_lock:
        return bool(token) and token in _pending


def desktop_callback(state: AppState, params) -> Response:
    with _pending_lock:
        flow = _pending.pop(params.get("state", ""), None)  # usage unique
    if flow is None or flow["exp"] < time.time():
        result = "expired"
    elif params.get("error") or not params.get("code"):
        result = "refused"
    else:
        result = _complete(state, flow["o"], flow["u"], flow["v"], params["code"], flow["r"])
    title, text_ = DESKTOP_MESSAGES.get(result, DESKTOP_MESSAGES["error"])
    ok = result == "ok"
    html = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Ragoria — {title}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0f0f0f;color:#f2f1ee;
font:16px/1.55 system-ui,"Segoe UI",sans-serif}}main{{max-width:440px;padding:32px;text-align:center}}
.m{{width:56px;height:56px;border-radius:50%;display:grid;place-items:center;margin:0 auto 18px;font-size:28px;
background:{"#1f3a26" if ok else "#3a1f1f"};color:{"#5cc27e" if ok else "#f2716b"}}}h1{{font-size:22px;margin:0 0 8px}}
p{{color:#b4b1aa;margin:0}}</style>
<main><div class="m">{"✓" if ok else "!"}</div><h1>{title}</h1><p>{text_}</p></main></html>"""
    csp = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"  # page sans script ni ressource
    return Response(html, media_type="text/html; charset=utf-8", status_code=200 if ok else 400,
                    headers={"Content-Security-Policy": csp, "Cache-Control": "no-store"})  # fmt: skip
