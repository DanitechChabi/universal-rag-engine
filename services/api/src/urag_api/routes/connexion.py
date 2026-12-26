# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Relier un compte en un clic (ADR-0096) : un bouton, l'accord chez le fournisseur, c'est fini.

Archivexa a déclaré une fois son application chez Microsoft, Google, Dropbox, Notion et Slack ; son relais
(``site/api/connexion``) évite à chaque installation de le refaire. Parcours :

1. ``POST /connexion/{service}`` : Ragoria tire un secret, le garde (cookie signé sur un serveur, mémoire dans
   l'application de bureau) et rend l'adresse du relais, avec la seule empreinte de ce secret ;
2. la personne donne son accord dans la page du fournisseur ;
3. ``GET /connexion/retour`` : elle revient avec un billet de trois minutes, échangé de serveur à serveur contre
   le jeton. Sans le secret gardé au départ, le billet ne vaut rien : un lien piégé ne relie rien à personne.

Comptes personnels (Outlook, Gmail, OneDrive, SharePoint, Google Drive, Dropbox) : mêmes règles que l'ADR-0092,
documents visibles de la seule personne, fermé sur un serveur tant que l'administrateur n'a pas autorisé.
Comptes de l'organisation (Notion, Slack, Google Workspace) : administrateurs seulement. Une application
déclarée par l'organisation elle-même passe toujours avant celle d'Archivexa.
"""

from __future__ import annotations

import html
import re
import secrets
import threading
import time
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import text
from urag_connectors_base import ConnectorError, relais

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from . import connect, connections, drive_personal, oauth

router = APIRouter(tags=["comptes personnels"])

PATH = "/api/v1/connexion"
COOKIE = "urag_connexion"
TICKET = "connexion"
TTL_S = 15 * 60  # comme la demande chez le relais

# Service → (type de source, nom montré)
PERSONAL = {
    "outlook": ("outlook", "Outlook"),
    "gmail": ("gmail", "Gmail"),
    "onedrive": ("onedrive", "OneDrive"),
    "google_drive": ("google_drive", "Google Drive"),
    "dropbox": ("dropbox", "Dropbox"),
    "sharepoint": ("onedrive", "SharePoint"),
}
ORGANISATION = {
    "notion": ("notion", "Notion"),
    "google_workspace": ("google_drive", "Google Drive"),
    "slack": ("slack", "Slack"),
}
NAMES = {k: v[1] for k, v in {**PERSONAL, **ORGANISATION}.items()}
SCOPES = {
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
    "google_drive": "https://www.googleapis.com/auth/drive.readonly",
}
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux fournisseurs (httpx.MockTransport)

# ------------------------------------------------------------------ services ouverts au relais

_offer: tuple[str | None, float, list[str], str | None] = (None, 0.0, [], None)
_offer_lock = threading.Lock()


def offered() -> tuple[list[str], str | None]:
    """(services que le relais sait relier, motif s'il n'en donne aucun), gardé une minute. Rien n'est envoyé."""
    global _offer
    address = relais.url()
    if address is None:
        return [], "eteint"
    with _offer_lock:
        if _offer[0] == address and time.monotonic() < _offer[1]:
            return _offer[2], _offer[3]
        try:
            found, reason, keep = relais.services(), None, 60
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            found, reason, keep = [], "injoignable", 20
        _offer = (address, time.monotonic() + keep, found, reason)
        return found, reason


def _forget_offer() -> None:
    global _offer
    _offer = (None, 0.0, [], None)


def _local(host: str | None) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def _return_url(request: Request, state: AppState) -> str | None:
    """Page de retour, à l'adresse par laquelle la personne voit Ragoria (derrière un nom de site aussi) : c'est
    là que se trouve son cookie. ``None`` : adresse non chiffrée, aucun fournisseur ne l'accepterait."""
    base = request.headers.get("origin") or state.settings.public_url or str(request.base_url)
    parts = urlsplit(base)
    if not parts.hostname or not (parts.scheme == "https" or (parts.scheme == "http" and _local(parts.hostname))):
        return None
    return f"{parts.scheme}://{parts.netloc}{PATH}/retour"


def _own_google(conn, org_id: uuid.UUID) -> bool:
    google = drive_personal._google(conn, org_id)
    return bool(google.get("drive_personal") and google.get("client_id") and google.get("secret_id"))


@router.get("/connexion/services")
def list_services(request: Request, user: CurrentUser = Depends(require(*CAN_ASK)),
                  state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    """Ce qui se relie en un clic ici et maintenant, et pourquoi le reste ne se relie pas."""
    found, reason = offered()
    if reason is None and _return_url(request, state) is None:
        found, reason = [], "https"
    with state.db.org(user.org_id) as conn:
        own_drive = _own_google(conn, user.org_id)
    drive = {"id": "google_drive", "available": True, "own": True}  # ouvert par l'application de l'organisation
    return {
        "personal": [
            drive if s == "google_drive" and own_drive else {"id": s, "available": s in found, "own": False}
            for s in PERSONAL
        ],
        "organisation": [{"id": s, "available": s in found} for s in ORGANISATION] if user.has(*DOC_ADMIN) else [],
        "reason": reason,
    }


# ------------------------------------------------------------------ départ

# Application de bureau : le navigateur de l'ordinateur n'a pas la session Ragoria. L'état du parcours est donc
# gardé ici (un seul processus), à usage unique ; un état inconnu, venu d'un lien reçu, ne relie rien.
_flows: dict[str, dict] = {}
_flows_lock = threading.Lock()


def _remember(flow: dict) -> None:
    with _flows_lock:
        for k in [k for k, f in _flows.items() if f["exp"] < time.time()]:
            del _flows[k]
        _flows[flow["s"]] = flow


@router.post("/connexion/{service}")
def start(service: str, request: Request, response: Response, user: CurrentUser = Depends(require(*CAN_ASK)),
          state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    if service not in NAMES:
        raise problem(404, "connexion.unknown", "Service inconnu")
    personal = service in PERSONAL
    if not personal and not user.has(*DOC_ADMIN):
        raise problem(403, "auth.forbidden", "Réservé aux administrateurs")
    if service == "google_drive":
        with state.db.org(user.org_id) as conn:
            own = _own_google(conn, user.org_id)
        if own:  # l'application Google de l'organisation passe avant celle d'Archivexa
            if drive_personal.desktop_enabled(state):
                url = drive_personal.connect_desktop(request, user, state)["url"]
                etat = parse_qs(urlsplit(url).query)["state"][0]
                _remember({"k": service, "u": str(user.user_id), "s": etat, "used": True, "exp": time.time() + TTL_S})
                return {"url": url, "etat": etat}
            return {"url": f"{drive_personal.PATH}/connect", "etat": None}
    if personal:
        connections._open(state, user)
    connections.slow_down(user)
    found, reason = offered()
    back = _return_url(request, state)
    if reason == "injoignable":
        raise problem(503, "connexion.offline", "Service de connexion injoignable : vérifiez Internet, puis réessayez")
    if back is None:
        raise problem(422, "connexion.https", "Ce Ragoria n'a pas d'adresse sécurisée (https) : elle est obligatoire")
    if service not in found:
        raise problem(404, "connexion.unavailable", f"{NAMES[service]} ne se relie pas encore en un clic")
    flow = {
        "k": service,
        "u": str(user.user_id),
        "o": str(user.org_id),
        "s": secrets.token_urlsafe(24),
        "v": secrets.token_urlsafe(48),
        "exp": int(time.time()) + TTL_S,
    }
    if state.settings.mode == "desktop":
        _remember(flow)
    else:
        response.set_cookie(COOKIE, oauth._sign(state, flow, TICKET), max_age=TTL_S, httponly=True,
                            secure=state.settings.cookie_secure, samesite="lax", path=PATH)  # fmt: skip
    query = {"service": service, "retour": back, "defi": connect._challenge(flow["v"]), "etat": flow["s"]}
    return {"url": f"{relais.url()}/api/connexion/depart?{urlencode(query)}", "etat": flow["s"]}


@router.get("/connexion/suivi")
def follow(etat: str = Query(max_length=200), user: CurrentUser = Depends(require(*CAN_ASK))) -> dict:
    """Application de bureau : où en est l'accord donné dans le navigateur."""
    with _flows_lock:
        flow = _flows.get(etat)
        if flow is None or flow["u"] != str(user.user_id) or flow["exp"] < time.time():
            return {"state": "expired"}
        if "to" not in flow:
            return {"state": "waiting"}
        del _flows[etat]
        return {"state": "done", "to": flow["to"]}


# ------------------------------------------------------------------ retour


class Failed(Exception):
    """Motif montré à la personne (jamais de détail technique ni sensible)."""


def _get(client: httpx.Client, url: str, token: str, method: str = "GET") -> dict:
    r = client.request(method, url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    return r.raise_for_status().json()


def _account(service: str, token: str) -> str:
    """Adresse du compte, dite par le fournisseur lui-même."""
    try:
        with httpx.Client(timeout=15, transport=TRANSPORT, follow_redirects=False) as client:
            if service in ("outlook", "onedrive", "sharepoint"):
                me = _get(client, "https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName", token)
                found = str(me.get("mail") or me.get("userPrincipalName") or "")
            elif service == "dropbox":
                me = _get(client, "https://api.dropboxapi.com/2/users/get_current_account", token, "POST")
                found = str(me.get("email") or "")
            else:
                me = _get(client, oauth.PROVIDERS["google"]["userinfo"], token)
                if me.get("email_verified") is not True:
                    raise Failed("unverified")
                found = str(me.get("email") or "")
    except (httpx.HTTPError, ValueError) as e:
        raise Failed("error") from e
    if "@" not in found:
        raise Failed("unverified")
    return found.strip().lower()


def _config(service: str, account: str) -> dict:
    if service in ("outlook", "gmail"):
        return {"address": account, "days": 365}
    if service in ("onedrive", "sharepoint"):
        return {"service": service}
    if service == "google_drive":
        return {"account_email": account}
    return {}


def _finish(state: AppState, flow: dict, ticket: str) -> dict:
    """Échange le billet, relie le compte, lance la première lecture. Rend ce que l'écran doit dire."""
    service, org_id, user_id = flow["k"], uuid.UUID(flow["o"]), uuid.UUID(flow["u"])
    personal = service in PERSONAL
    # La personne a peut-être été désactivée, ou la fonction fermée, pendant qu'elle donnait son accord.
    with state.db.org(org_id) as conn:
        active = conn.execute(text("SELECT status::text FROM users WHERE id = :u"), {"u": user_id}).scalar_one_or_none()
        if active != "active" or (personal and not connections.allowed(conn, org_id, state)):
            raise Failed("closed")
    if not personal and not connect._still_admin(state, org_id, user_id):
        raise Failed("closed")
    try:
        kept, received = relais.exchange(service, ticket, flow["v"])
    except ConnectorError as e:
        raise Failed("expired" if "expiré" in str(e) else "error") from e
    needed = SCOPES.get(service)
    if needed and needed not in str(received.get("scope") or "").split():
        raise Failed("scope")  # case décochée dans la page de Google
    if personal:
        kind = PERSONAL[service][0]
        account = _account(service, kept["access_token"])
        done = connections.connect_account(state, org_id, user_id, kind, _config(service, account), kept, account)
        return {"connexion": "updated" if done["updated"] else "ok", "service": service, "source": done["id"]}
    try:
        found = connect.found_by_relay(service, kept, received)
    except connect.Refused as e:
        raise Failed(str(e)) from e
    source_id, created = connect._save(state, org_id, user_id, ORGANISATION[service][0], found)
    query = {"connexion": "ok" if created else "updated", "service": service, "source": source_id}
    if service == "slack":
        query["canaux"] = str(found["summary"]["canaux"])
    return query


def _outcome(state: AppState, flow: dict, ticket: str | None, error: str | None) -> dict:
    service = flow["k"]
    if error or not ticket:
        return {"connexion": "admin" if error == "administrateur" else "refused", "service": service}
    try:
        return _finish(state, flow, ticket)
    except Failed as e:
        return {"connexion": str(e), "service": service}
    except HTTPException as e:  # essai de connexion refusé : même contrôle que les formulaires
        detail = e.detail if isinstance(e.detail, dict) else {}
        reason = {"connections.max": "max"}.get(str(detail.get("code")), str(detail.get("motif") or "error"))
        return {"connexion": reason, "service": service}


def page(query: dict) -> str:
    """Écran où la personne avait touché le bouton, avec ce qu'il doit dire."""
    if query["service"] in PERSONAL:
        return f"/parametres?{urlencode({'section': 'connecteurs', **query})}"
    return f"/connecteurs?{urlencode(query)}"


def desktop_done(etat: str, reason: str) -> None:
    """Drive relié par l'application Google de l'organisation (ADR-0033) : même fin que les autres services."""
    with _flows_lock:
        if etat in _flows:
            _flows[etat]["to"] = page({"connexion": reason, "service": "google_drive"})


@router.get("/connexion/retour")
def finish(
    request: Request,
    etat: str = Query(default="", max_length=200),
    billet: str | None = Query(default=None, max_length=8000),
    erreur: str | None = Query(default=None, max_length=40),
    state: AppState = Depends(get_state),
) -> Response:
    if state.settings.mode == "desktop":
        with _flows_lock:
            flow = _flows.get(etat)
            if flow is None or flow.get("used") or flow["exp"] < time.time():
                return _html("expired", None)
            flow["used"] = True
        query = _outcome(state, flow, billet, erreur)
        with _flows_lock:
            flow["to"] = page(query)
        return _html(query["connexion"], flow["k"])
    flow = oauth._unsign(state, request.cookies.get(COOKIE), TICKET)
    if flow is None or not secrets.compare_digest(str(flow.get("s")), etat):
        # Pas de secret ici : parti d'une autre application (Ragoria pour Android) ou lien reçu de quelqu'un.
        return _elsewhere(request, etat, billet, erreur)
    query = _outcome(state, flow, billet, erreur)
    response = RedirectResponse(page(query), status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


# ------------------------------------------------------------------ pages affichées hors de Ragoria

_CSP = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
_TICKET = re.compile(r"[A-Za-z0-9_-]{16,8000}")


def _document(ok: bool, title: str, body: str, status: int = 200) -> Response:
    mark = "✓" if ok else "!"
    page = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Ragoria — {html.escape(title)}</title>
<style>body{{margin:0;min-height:100dvh;display:grid;place-items:center;background:#fff;color:#0f0f11;
font:16px/1.55 system-ui,"Segoe UI",sans-serif}}main{{max-width:440px;padding:32px 24px;text-align:center}}
.m{{width:56px;height:56px;border-radius:50%;display:grid;place-items:center;margin:0 auto 18px;font-size:28px;
border:1px solid #dddde1}}h1{{font-size:22px;line-height:1.3;margin:0 0 8px;text-wrap:balance}}
p{{color:#4c4d54;margin:0 0 20px}}a{{display:block;padding:15px 20px;border-radius:12px;background:#0f0f11;
color:#fff;font-weight:600;text-decoration:none}}a:focus-visible{{outline:2px solid #0f0f11;outline-offset:3px}}
</style><main><div class="m" aria-hidden="true">{mark}</div><h1>{html.escape(title)}</h1>{body}</main></html>"""
    headers = {"Content-Security-Policy": _CSP, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    return Response(page, media_type="text/html; charset=utf-8", status_code=status, headers=headers)


def _html(result: str, service: str | None) -> Response:
    name = NAMES.get(service or "", "Compte")
    if result in ("ok", "updated"):
        return _document(
            True, f"{name} est relié", "<p>Fermez cet onglet et revenez dans Ragoria : la lecture commence.</p>"
        )
    if result == "expired":
        return _document(False, "Demande expirée", "<p>Revenez dans Ragoria et recommencez : un clic suffit.</p>", 400)
    return _document(False, f"{name} n'est pas relié", "<p>Revenez dans Ragoria : la raison y est expliquée.</p>")


def _elsewhere(request: Request, etat: str, billet: str | None, erreur: str | None) -> Response:
    """Rien n'est relié ici. Sur un téléphone Android, l'accord peut être rendu à l'application qui l'a demandé :
    elle seule a le secret, et l'adresse de son serveur n'est jamais prise dans le lien."""
    android = "android" in request.headers.get("user-agent", "").lower()
    given = _TICKET.fullmatch(billet or "") or erreur in ("refus", "administrateur")
    if android and given and _TICKET.fullmatch(etat):
        query = urlencode({"etat": etat, **({"billet": billet} if billet else {"erreur": erreur})})
        link = html.escape(f"intent://connexion?{query}#Intent;scheme=ragoria;package=com.archivexa.ragoria;end")
        body = f'<p>Encore un geste pour terminer dans l\'application.</p><a href="{link}">Revenir dans Ragoria</a>'
        return _document(True, "Votre accord est donné", body)
    body = (
        "<p>Cette page doit s'ouvrir là où vous avez commencé. "
        "Revenez dans Ragoria et touchez de nouveau « Relier ».</p>"
    )
    return _document(False, "Rien n'a été relié", body, 400)
