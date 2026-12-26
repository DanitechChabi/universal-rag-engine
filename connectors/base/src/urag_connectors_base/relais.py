# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Jetons obtenus par le relais de connexion Archivexa (ADR-0096).

Archivexa déclare une fois son application chez Microsoft, Google, Dropbox, Notion et Slack. Une installation
n'a donc rien à déclarer : elle envoie la personne au relais, reçoit un billet, l'échange ici contre un
jeton, puis le renouvelle ici quand il expire. Le relais ne voit passer que des jetons de connexion, jamais
un document ni une question, et ne garde rien.

Identifiants gardés (chiffrés) par la source : ``{"relais": service, "access_token", "expires_at",
"refresh_token"}``. L'adresse du relais vient des réglages du serveur (``URAG_CONNECT_RELAY``), jamais de la
source ; vide, aucun appel ne part et les comptes reliés par le relais disent pourquoi ils s'arrêtent.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import httpx

from . import AuthenticationError, TransientError

if TYPE_CHECKING:
    from . import BaseConnector

DEFAULT = "https://ragoria.vercel.app"
TIMEOUT_S = 25
EARLY_S = 120  # renouvelé un peu avant la fin : un téléchargement en cours ne tombe pas sur un jeton mort
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux relais (httpx.MockTransport)

_url: str | None = DEFAULT


def configure(url: str | None) -> None:
    """Adresse du relais, fixée au démarrage de l'API et du worker. Vide : fonction éteinte."""
    global _url
    value = (url or "").strip().rstrip("/")
    parts = urlsplit(value)
    local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")
    if value and not (parts.hostname and (parts.scheme == "https" or local)):
        raise ValueError("URAG_CONNECT_RELAY : adresse https attendue (ou vide pour éteindre le relais)")
    _url = value or None


def url() -> str | None:
    return _url


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, transport=TRANSPORT, follow_redirects=False)


def services(timeout: float = 5) -> list[str]:
    """Services que le relais sait relier aujourd'hui. Aucune information n'est envoyée."""
    if _url is None:
        return []
    with _client(timeout) as client:
        body = client.get(f"{_url}/api/connexion", headers={"Accept": "application/json"}).raise_for_status().json()
    return [str(s["id"]) for s in body.get("services") or [] if isinstance(s, dict) and s.get("id")]


def _token(payload: dict[str, str]) -> dict[str, Any]:
    if _url is None:
        raise AuthenticationError("connexions en un clic désactivées sur ce serveur")
    try:
        with _client(TIMEOUT_S) as client:
            r = client.post(f"{_url}/api/connexion/jeton", json=payload, headers={"Accept": "application/json"})
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise TransientError("service de connexion injoignable : nouvel essai plus tard") from e
    if r.status_code == 200 and body.get("access_token"):
        return body
    if r.status_code == 400:
        raise AuthenticationError("accord expiré ou retiré : reconnectez ce compte")
    raise TransientError("service de connexion indisponible : nouvel essai plus tard")


def _kept(service: str, received: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    old = previous or {}
    # Sans durée annoncée (Notion, Slack) : le jeton n'expire pas de lui-même.
    seconds = received.get("expires_in")
    return {
        **old,
        "relais": service,
        "access_token": received["access_token"],
        "expires_at": int(time.time()) + int(seconds) if seconds else 0,
        # Microsoft et Notion donnent un nouveau jeton de renouvellement à chaque fois ; Google et Dropbox gardent
        # le premier.
        "refresh_token": received.get("refresh_token") or old.get("refresh_token") or "",
    }


def exchange(service: str, ticket: str, verifier: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Billet + secret de cette installation → (identifiants à garder, réponse du fournisseur)."""
    received = _token({"billet": ticket, "verificateur": verifier})
    if received.get("service") != service:
        raise AuthenticationError("réponse inattendue du service de connexion")
    return _kept(service, received), received


def token(connector: BaseConnector, *, stale: str | None = None) -> str:
    """Jeton d'accès valable. ``stale`` : jeton que le service vient de refuser, à renouveler quoi qu'il en soit."""

    def valid(s: dict[str, Any]) -> bool:
        until = float(s.get("expires_at") or 0)
        return (
            bool(s.get("access_token")) and s["access_token"] != stale and (not until or until > time.time() + EARLY_S)
        )

    if valid(connector.secrets):
        return str(connector.secrets["access_token"])

    def renew(current: dict[str, Any]) -> dict[str, Any]:
        if valid(current):
            return current  # un autre traitement vient de le renouveler
        if not current.get("refresh_token"):
            raise AuthenticationError("accord expiré ou retiré : reconnectez ce compte")
        service = str(current["relais"])
        return _kept(service, _token({"service": service, "refresh_token": current["refresh_token"]}), current)

    refresh = connector.refresh_secrets
    connector.secrets = refresh(renew) if refresh is not None else renew(dict(connector.secrets))
    return str(connector.secrets["access_token"])


__all__ = ["DEFAULT", "configure", "exchange", "services", "token", "url"]
