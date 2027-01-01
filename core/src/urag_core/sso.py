# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connexion unique par l'annuaire de l'entreprise : OpenID Connect (ADR-0064, docs/ENTREPRISE.md).

Normes : OpenID Connect Discovery 1.0 §4 (configuration lue à ``<émetteur>/.well-known/openid-configuration``),
OpenID Connect Core 1.0 §3.1.3.7 (validation du jeton d'identité). Le jeton d'identité est reçu directement du
point de jeton en TLS : la validation TLS tient lieu de vérification de signature (§3.1.3.7, point 6) ; ``iss``,
``aud``, ``azp``, ``exp`` et ``nonce`` sont toujours vérifiés.
"""

from __future__ import annotations

import base64
import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .audit import record

CLOCK_SKEW_S = 120
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}$")


class SsoError(Exception):
    """Refus motivé : ``code`` court, repris dans l'adresse de retour de l'écran de connexion."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def normalize_issuer(value: str) -> str:
    """Émetteur saisi par l'administrateur : ``https://`` obligatoire, sans espace ni barre finale."""
    issuer = value.strip().rstrip("/")
    parts = urlsplit(issuer)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment or len(issuer) > 500:
        raise SsoError("bad_issuer", "L'émetteur doit être une adresse https:// sans paramètre")
    return issuer


def discovery_url(issuer: str) -> str:
    return f"{issuer}/.well-known/openid-configuration"


def check_discovery(issuer: str, document: dict) -> dict:
    """Points d'accès retenus d'un document de découverte, après contrôle (Discovery 1.0 §4.3 : l'``issuer``
    annoncé doit être exactement l'émetteur configuré ; adresses en https)."""
    if not isinstance(document, dict) or str(document.get("issuer", "")).rstrip("/") != issuer:
        raise SsoError("issuer_mismatch", "Le document de découverte annonce un autre émetteur")
    endpoints = {}
    for key, name in (("authorization_endpoint", "authorization"), ("token_endpoint", "token")):
        url = document.get(key)
        if not isinstance(url, str) or urlsplit(url).scheme != "https":
            raise SsoError("bad_discovery", f"Adresse {key} absente ou non https")
        endpoints[name] = url
    userinfo = document.get("userinfo_endpoint")
    if isinstance(userinfo, str) and urlsplit(userinfo).scheme == "https":
        endpoints["userinfo"] = userinfo
    return endpoints


def id_token_claims(id_token: str) -> dict:
    """Contenu du jeton d'identité (JWT compact : en-tête.contenu.signature)."""
    parts = id_token.split(".") if isinstance(id_token, str) else []
    if len(parts) != 3:
        raise SsoError("bad_token", "Jeton d'identité mal formé")
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError as e:
        raise SsoError("bad_token", "Jeton d'identité illisible") from e
    if not isinstance(payload, dict):
        raise SsoError("bad_token", "Jeton d'identité illisible")
    return payload


def check_claims(claims: dict, issuer: str, client_id: str, nonce: str, now: float | None = None) -> None:
    """OpenID Connect Core §3.1.3.7 : émetteur, destinataire, expiration et nonce."""
    now = time.time() if now is None else now
    if str(claims.get("iss", "")).rstrip("/") != issuer:
        raise SsoError("bad_token", "Émetteur du jeton inattendu")
    aud = claims.get("aud")
    audiences = [aud] if isinstance(aud, str) else aud if isinstance(aud, list) else []
    if client_id not in audiences:
        raise SsoError("bad_token", "Jeton destiné à une autre application")
    if len(audiences) > 1 and claims.get("azp") != client_id:
        raise SsoError("bad_token", "Partie autorisée (azp) inattendue")
    exp = claims.get("exp")
    if not isinstance(exp, int | float) or exp + CLOCK_SKEW_S < now:
        raise SsoError("bad_token", "Jeton expiré")
    if not nonce or claims.get("nonce") != nonce:
        raise SsoError("bad_token", "Nonce inattendu")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not 1 <= len(sub) <= 255:
        raise SsoError("bad_token", "Identifiant de la personne (sub) absent")


@dataclass(frozen=True)
class Person:
    subject: str
    email: str | None
    name: str | None


def person_from(claims: dict, userinfo: dict | None = None) -> Person:
    """La personne : ``sub`` du jeton, adresse et nom du jeton ou du point ``userinfo`` (dont le ``sub`` doit être
    le même, Core §5.3.4). Une adresse explicitement non vérifiée est refusée."""
    info = dict(claims)
    if userinfo:
        if userinfo.get("sub") != claims.get("sub"):
            raise SsoError("bad_token", "Réponse userinfo d'une autre personne")
        for key in ("email", "email_verified", "name", "given_name", "family_name", "preferred_username"):
            if info.get(key) is None and userinfo.get(key) is not None:
                info[key] = userinfo[key]
    if info.get("email_verified") is False or str(info.get("email_verified")).lower() == "false":
        raise SsoError("unverified", "Adresse non vérifiée par l'annuaire")
    email = info.get("email")
    email = str(email).strip().lower() if isinstance(email, str) and _EMAIL.match(email.strip()) else None
    name = info.get("name") or " ".join(x for x in (info.get("given_name"), info.get("family_name")) if x) or None
    return Person(str(claims["sub"]), email, str(name)[:200] if name else None)


def resolve_account(
    conn,
    org_id: uuid.UUID,
    issuer: str,
    person: Person,
    config: dict,
    before_create: Callable[[object], None] | None = None,
) -> tuple[uuid.UUID, bool]:
    """Compte de la personne : identité déjà rattachée, sinon compte actif unique de même adresse (rattaché),
    sinon création à la première connexion si l'administrateur l'a permise. Renvoie (compte, créé).
    ``before_create`` : contrôle avant création (limite de la licence), qui lève s'il refuse."""
    domains = [d.lower() for d in config.get("allowed_domains") or []]
    if person.email and domains and person.email.rsplit("@", 1)[-1] not in domains:
        raise SsoError("domain")
    linked = conn.execute(
        text("""SELECT u.id, u.status::text AS status, u.locked_until FROM user_identities i
                JOIN users u ON u.org_id = i.org_id AND u.id = i.user_id
                WHERE i.issuer = :i AND i.subject = :s FOR UPDATE OF u"""),
        {"i": issuer, "s": person.subject},
    ).first()
    if linked is not None:
        _usable(linked)
        conn.execute(
            text("UPDATE user_identities SET last_login_at = now() WHERE issuer = :i AND subject = :s"),
            {"i": issuer, "s": person.subject},
        )
        return linked.id, False
    if not person.email:
        raise SsoError("no_email", "L'annuaire ne transmet pas d'adresse électronique")
    accounts = conn.execute(
        text("""SELECT id, status::text AS status, locked_until FROM users
                WHERE lower(email) = :e AND deprovisioned_at IS NULL FOR UPDATE"""),
        {"e": person.email},
    ).all()
    if len(accounts) > 1:
        raise SsoError("no_account")
    if accounts:
        account = accounts[0]
        _usable(account)
        # Une adresse déjà rattachée à une autre identité du même annuaire n'ouvre pas ce compte : une adresse
        # réattribuée chez le fournisseur ne donne pas accès au compte de l'ancienne personne.
        other = conn.execute(
            text("SELECT 1 FROM user_identities WHERE user_id = :u AND issuer = :i"),
            {"u": account.id, "i": issuer},
        ).first()
        if other is not None:
            raise SsoError("conflict")
        _link(conn, org_id, account.id, issuer, person.subject)
        record(conn, org_id, "auth.identity_link", actor=account.id, target_type="user", target_id=str(account.id),
               details={"methode": "sso"})  # fmt: skip
        return account.id, False
    if not config.get("jit"):
        raise SsoError("no_account")
    if not domains:
        raise SsoError("domain")  # création à la première connexion : domaines autorisés obligatoires
    if before_create is not None:
        before_create(conn)
    try:
        with conn.begin_nested():  # identifiant pris ailleurs sur l'installation : refus, sans tout annuler
            user_id = conn.execute(
                text("INSERT INTO users (org_id, login, display_name, email) VALUES (:o, :l, :n, :e) RETURNING id"),
                {"o": org_id, "l": person.email, "n": person.name or person.email.split("@")[0], "e": person.email},
            ).scalar_one()
    except IntegrityError as e:
        raise SsoError("no_account") from e
    conn.execute(
        text("INSERT INTO user_roles (org_id, user_id, role) VALUES (:o, :u, 'user')"), {"o": org_id, "u": user_id}
    )
    _link(conn, org_id, user_id, issuer, person.subject)
    record(conn, org_id, "user.create", actor=user_id, target_type="user", target_id=str(user_id),
           details={"methode": "sso", "roles": ["user"]})  # fmt: skip
    return user_id, True


def _usable(account) -> None:
    if account.status != "active":
        raise SsoError("no_account")
    if account.locked_until is not None and account.locked_until.timestamp() > time.time():
        raise SsoError("locked")


def _link(conn, org_id, user_id, issuer: str, subject: str) -> None:
    conn.execute(
        text("""INSERT INTO user_identities (org_id, user_id, issuer, subject, last_login_at)
                VALUES (:o, :u, :i, :s, now())"""),
        {"o": org_id, "u": user_id, "i": issuer, "s": subject},
    )
