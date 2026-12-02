"""Ouverture de la session locale du mode Desktop (ADR-0033).

La fenêtre Tauri détient le secret de démarrage. Elle demande un code à usage unique (60 s)
puis ouvre ``/desktop/session?code=…`` dans la fenêtre, qui pose les cookies habituels.
Ces routes ne sont enregistrées que si l'API tourne en mode Desktop avec un secret.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
import uuid

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from urag_core.audit import record

from ..deps import get_state, problem
from ..state import AppState
from .auth import _client_ip, _open_session, _set_cookies

router = APIRouter(prefix="/desktop", tags=["desktop"])
CODE_TTL_S = 60
_codes: dict[str, float] = {}  # code → échéance (un seul processus d'API en Desktop)
_lock = threading.Lock()


def _check_secret(state: AppState, given: str | None) -> None:
    expected = state.settings.desktop_secret
    if expected is None or not given or not hmac.compare_digest(given.encode(), expected.get_secret_value().encode()):
        raise problem(403, "desktop.forbidden", "Secret de démarrage invalide")


@router.post("/handoff")
def handoff(
    x_urag_desktop_secret: str | None = Header(default=None), state: AppState = Depends(get_state)
) -> dict[str, str | int]:
    _check_secret(state, x_urag_desktop_secret)
    code = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _lock:
        for k in [k for k, exp in _codes.items() if exp < now]:
            del _codes[k]
        _codes[code] = now + CODE_TTL_S
    return {"code": code, "expires_in": CODE_TTL_S}


@router.get("/session")
def session(code: str, request: Request, state: AppState = Depends(get_state)) -> RedirectResponse:
    with _lock:
        expiry = _codes.pop(code, None)  # usage unique, même en cas d'échec ensuite
    if expiry is None or expiry < time.monotonic():
        raise problem(403, "desktop.code_invalid", "Code d'ouverture de session invalide ou expiré")
    with state.db.anonymous() as conn:
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": state.settings.desktop_login}).first()
    if account is None or account.status != "active":
        raise problem(409, "desktop.no_account", "Compte local introuvable ou désactivé")
    with state.db.org(account.org_id) as conn:
        conn.execute(text("UPDATE users SET last_login_at = now() WHERE id = :u"), {"u": account.user_id})
        access, refresh, _ = _open_session(conn, state, account.org_id, account.user_id, uuid.uuid4(), request)
        record(conn, account.org_id, "auth.login", actor=account.user_id, ip=_client_ip(request),
               details={"methode": "desktop"})  # fmt: skip
    response = RedirectResponse("/", status_code=303)
    _set_cookies(response, state, access, refresh)
    return response
