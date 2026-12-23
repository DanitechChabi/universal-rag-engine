"""Comptes connectés par chacun : boîte mail, Nextcloud (ADR-0092), et ceux qui se relient en un clic, Outlook,
Gmail, OneDrive, SharePoint, Google Drive, Dropbox (ADR-0096, départ et retour dans ``connexion.py``).

Même promesse que le Drive personnel (ADR-0032) : un compte connecté devient une source dans un espace
qui n'est qu'à la personne ; ses documents ne sont visibles que d'elle, administrateurs compris.
Lecture seule. Déconnecter retire la source et ses documents de l'index, et révoque le mot de passe
d'application que Nextcloud avait donné à Ragoria.

Fermé par défaut sur un serveur : l'administrateur autorise les comptes personnels d'un geste. Ouvert
dans l'application de bureau (l'ordinateur est celui de la personne). Sur un serveur, un nom qui mène au
réseau interne est refusé (``public_only``) ; les essais de connexion sont limités par personne.

Le mot de passe est essayé **avant** d'être enregistré, puis chiffré ; il n'est jamais renvoyé ni écrit
dans un journal.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_connectors_base import AuthenticationError, ConnectorError, load_connector_class
from urag_core.audit import record
from urag_core.jobs import enqueue
from urag_core.sources import load_source_secret, store_source_secret

from ..deps import CAN_ASK, ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from . import oauth

router = APIRouter(tags=["comptes personnels"])

SETTING = "personal_connections"
KINDS = ("imap", "webdav", "outlook", "gmail", "onedrive", "google_drive", "dropbox")
MAX_ACCOUNTS = 8
ATTEMPTS, WINDOW_S = 12, 600
TICKET = "nextcloud-login"
LABELS = {"imap": "Boîte mail", "webdav": "Nextcloud", "outlook": "Outlook", "gmail": "Gmail", "onedrive": "OneDrive",
          "google_drive": "Google Drive", "dropbox": "Dropbox", "sharepoint": "SharePoint"}  # fmt: skip

_attempts: dict[str, list[float]] = {}
_attempts_lock = threading.Lock()


# ------------------------------------------------------------------ source personnelle (commun, Drive compris)


def create_personal(conn, org_id: uuid.UUID, user_id: uuid.UUID, kind: str, space_name: str, name: str,
                    config: dict) -> uuid.UUID:  # fmt: skip
    """Source dans un espace réservé à la personne, sans héritage de droits."""
    from .me_documents import personal_space

    space = personal_space(conn, org_id, f"{space_name[:150]} · {str(user_id)[:8]}")
    return conn.execute(
        text("""INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
                VALUES (:o, :sp, CAST(:k AS source_kind), :n, CAST(:c AS jsonb), false) RETURNING id"""),
        {
            "o": org_id,
            "sp": space,
            "k": kind,
            "n": name[:200],
            "c": json.dumps({"mode": "personal", "owner_user_id": str(user_id), **config}),
        },
    ).scalar_one()


def prove_account(conn, org_id: uuid.UUID, user_id: uuid.UUID, source_id: uuid.UUID, account: str,
                  email: str | None = None) -> None:  # fmt: skip
    """La personne vient de prouver qu'elle contrôle ce compte : son identité lui est reliée, confirmée."""
    principal = conn.execute(
        text("""INSERT INTO external_principals (org_id, source_id, kind, external_id, display_name, login, email)
                VALUES (:o, :s, 'user', :a, :a, :a, :e)
                ON CONFLICT (source_id, kind, external_id) DO UPDATE SET email = EXCLUDED.email RETURNING id"""),
        {"o": org_id, "s": source_id, "a": account, "e": email or account},
    ).scalar_one()
    conn.execute(
        text("""INSERT INTO principal_links (org_id, user_id, external_principal_id, verified)
                VALUES (:o, :u, :x, true)
                ON CONFLICT (external_principal_id) DO UPDATE SET user_id = EXCLUDED.user_id, verified = true"""),
        {"o": org_id, "u": user_id, "x": principal},
    )


def remove_personal(conn, state: AppState, source_id: uuid.UUID, secret_id: uuid.UUID | None) -> str:
    """Retire la source, ses documents, ses identifiants et son espace. Renvoie la collection vectorielle à
    nettoyer après la transaction."""
    collection = state.ingestion.profile(conn).collection
    conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(source_id)})
    space = conn.execute(text("SELECT space_id FROM sources WHERE id = :s"), {"s": source_id}).scalar_one()
    conn.execute(text("DELETE FROM sources WHERE id = :s"), {"s": source_id})
    if secret_id is not None:
        conn.execute(text("DELETE FROM secrets WHERE id = :k"), {"k": secret_id})
    conn.execute(
        text("DELETE FROM spaces WHERE id = :sp AND NOT EXISTS (SELECT 1 FROM sources WHERE space_id = :sp)"),
        {"sp": space},
    )
    return collection


# ------------------------------------------------------------------ autorisation


def allowed(conn, org_id: uuid.UUID, state: AppState) -> bool:
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}
    ).scalar_one_or_none()
    if isinstance(value, dict) and "enabled" in value:
        return bool(value["enabled"])
    return state.settings.mode == "desktop"


class AllowIn(BaseModel):
    enabled: bool


@router.put("/admin/settings/personal-connections", status_code=204)
def set_allowed(body: AllowIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Autorise (ou ferme) la connexion de comptes personnels. Fermer n'efface rien : chacun garde ce
    qu'il a connecté et peut le retirer ; plus aucun compte ne peut être ajouté."""
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": SETTING, "v": json.dumps(body.model_dump()), "u": user.user_id},
        )
        record(conn, user.org_id, "settings.personal_connections", actor=user.user_id, details=body.model_dump())
    return Response(status_code=204)


def _open(state: AppState, user: CurrentUser) -> None:
    with state.db.org(user.org_id) as conn:
        if not allowed(conn, user.org_id, state):
            raise problem(403, "connections.disabled", "L'administrateur n'a pas ouvert les comptes personnels")


def slow_down(user: CurrentUser, what: str = "", limit: int = 0) -> None:
    """Un essai de connexion part du serveur : sans limite, il servirait à deviner des mots de passe."""
    now, key = time.monotonic(), f"{what}:{user.user_id}"
    with _attempts_lock:
        recent = [t for t in _attempts.get(key, []) if now - t < WINDOW_S]
        if len(recent) >= (limit or ATTEMPTS):
            raise problem(429, "connections.too_many", "Trop d'essais : réessayez dans quelques minutes")
        _attempts[key] = [*recent, now]


# ------------------------------------------------------------------ comptes connectés


def _mine(conn, user_id: uuid.UUID, source_id: uuid.UUID | None = None):
    return conn.execute(
        text("""SELECT s.id, s.kind::text AS kind, s.status::text AS status, s.config, s.secret_id, s.last_sync_at,
                       s.last_sync_status, s.enabled,
                       count(d.id) FILTER (WHERE d.deleted_at IS NULL) AS documents,
                       count(d.id) FILTER (WHERE d.deleted_at IS NULL AND d.status IN ('pending', 'processing'))
                           AS waiting,
                       min(d.source_modified_at) FILTER (WHERE d.deleted_at IS NULL AND d.status IN
                           ('indexed', 'indexed_with_warning')) AS reached
                FROM sources s LEFT JOIN documents d ON d.source_id = s.id
                WHERE s.kind::text = ANY(:k) AND s.config->>'mode' = 'personal' AND s.config->>'owner_user_id' = :u
                  AND (CAST(:s AS uuid) IS NULL OR s.id = :s)
                GROUP BY s.id ORDER BY s.created_at"""),
        {"k": list(KINDS), "u": str(user_id), "s": source_id},
    ).all()


def _address(config: dict | None) -> str:
    c = config or {}
    return str(c.get("address") or c.get("account") or c.get("account_email") or "")


def _service(kind: str, config: dict | None) -> str:
    """Ce que la personne a relié : OneDrive et SharePoint sont deux services pour un même type de source."""
    return "sharepoint" if kind == "onedrive" and (config or {}).get("service") == "sharepoint" else kind


def _older(row) -> int:
    """Conversations plus anciennes qui restent à lire (lecture par passages d'une boîte en ligne)."""
    try:
        return int(json.loads(row.last_sync_status or "{}").get("remaining") or 0)
    except (ValueError, AttributeError, TypeError):
        return 0


def _error(row) -> str | None:
    if row.status != "error":
        return None
    try:
        return json.loads(row.last_sync_status or "{}").get("error") or "Connexion refusée"
    except (ValueError, AttributeError):
        return "Connexion refusée"


@router.get("/me/connections")
def my_connections(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = _mine(conn, user.user_id)
        is_open = allowed(conn, user.org_id, state)
    return {
        "allowed": is_open,
        "can_allow": user.has(*ORG_ADMIN),
        "max": MAX_ACCOUNTS,
        "items": [
            {
                "id": str(r.id),
                "kind": r.kind,
                "service": _service(r.kind, r.config),
                "account": _address(r.config),
                "status": r.status,
                "error": _error(r),
                "last_sync_at": r.last_sync_at,
                "documents": r.documents,
                "waiting": r.waiting,
                "older": _older(r),
                # La lecture remonte le temps : tout ce qui est plus récent que cette date répond déjà.
                "reached": r.reached if _older(r) else None,
            }
            for r in rows
        ],
    }


def _connect(state: AppState, user: CurrentUser, kind: str, config: dict, secrets: dict, account: str) -> dict:
    done = connect_account(state, user.org_id, user.user_id, kind, config, secrets, account)
    return {"id": done["id"], "message": done["message"]}


def connect_account(state: AppState, org_id: uuid.UUID, user_id: uuid.UUID, kind: str, config: dict, secrets: dict,
                    account: str) -> dict:  # fmt: skip
    """Essaie la connexion, puis enregistre (ou met à jour) le compte et lance la première lecture."""
    config = {**config, "account": account, "mode": "personal", "public_only": state.settings.mode != "desktop"}
    try:
        connector = load_connector_class(kind)(config, secrets)
        with connector:
            report = connector.test_connection()
    except AuthenticationError as e:
        raise problem(422, "connections.refused", str(e)) from None
    except ConnectorError as e:
        raise problem(422, "connections.failed", str(e)) from None
    if not report.ok:
        failed = problem(422, "connections.failed", report.message)
        failed.detail = {**failed.detail, **report.details}  # « motif » lu par l'écran (connexion en un clic)
        raise failed
    if kind == "imap" and connector.host:
        config["host"] = connector.host  # serveur trouvé : plus besoin de le chercher
    service = _service(kind, config)
    with state.db.org(org_id) as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"connections:{user_id}"})
        rows = _mine(conn, user_id)
        name = conn.execute(text("SELECT display_name FROM users WHERE id = :u"), {"u": user_id}).scalar_one()
        old = next((r for r in rows if _service(r.kind, r.config) == service and _address(r.config) == account), None)
        config = {**config, "owner_user_id": str(user_id)}
        if old is not None:  # même compte : nouveaux identifiants ou nouveaux réglages, documents gardés
            source_id = old.id
            conn.execute(
                text("""UPDATE sources SET config = CAST(:c AS jsonb), status = 'active', enabled = true,
                        last_sync_status = NULL WHERE id = :s"""),
                {"c": json.dumps(config), "s": source_id},
            )
        else:
            if len(rows) >= MAX_ACCOUNTS:
                raise problem(409, "connections.max", f"Vous avez déjà connecté {MAX_ACCOUNTS} comptes")
            label = f"{LABELS[service]} · {name}"
            source_id = create_personal(conn, org_id, user_id, kind, label, label, config)
        store_source_secret(conn, org_id, source_id, secrets)
        prove_account(conn, org_id, user_id, source_id, account)
        enqueue(conn, org_id, "sync_source", {"source_id": str(source_id), "mode": "full"},
                dedup_key=f"sync:{source_id}", priority=20)  # fmt: skip
        record(conn, org_id, f"{service}.connect", actor=user_id, target_type="source",
               target_id=str(source_id))  # fmt: skip
    return {"id": str(source_id), "message": report.message, "updated": old is not None}


# ------------------------------------------------------------------ boîte mail


class MailIn(BaseModel):
    address: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    host: str | None = Field(default=None, max_length=253)
    days: int = Field(default=365, ge=7, le=3650)
    newsletters: bool = False


@router.get("/me/connections/mail/provider")
def mail_provider(address: str, user: CurrentUser = Depends(require(*CAN_ASK))):
    """Ce qu'il faut pour cette adresse : fournisseur reconnu, mot de passe d'application, impossibilité.
    Calculé sur place : l'adresse ne quitte pas Ragoria."""
    from urag_connector_imap import provider_for

    p = provider_for(address.strip().lower()) if "@" in address else None
    if p is None:
        return {"known": False}
    return {
        "known": True, "id": p.id, "name": p.name, "app_password": p.app_password, "help_url": p.help_url,
        "blocked": p.blocked,
    }  # fmt: skip


@router.post("/me/connections/mail", status_code=201)
def connect_mail(body: MailIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    _open(state, user)
    slow_down(user)
    address = body.address.strip().lower()
    config: dict = {"address": address, "days": body.days, "newsletters": body.newsletters}
    if body.host and body.host.strip():
        config["host"] = re.sub(r"^\w+://", "", body.host.strip().lower()).strip("/")
    return _connect(state, user, "imap", config, {"password": body.password.strip()}, address)


# ------------------------------------------------------------------ Nextcloud


class NextcloudStartIn(BaseModel):
    url: str = Field(min_length=3, max_length=500)


class NextcloudWaitIn(BaseModel):
    ticket: str = Field(min_length=10, max_length=4000)


@router.post("/me/connections/nextcloud/start")
def start_nextcloud(
    body: NextcloudStartIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Connexion en un geste (Login Flow v2) : la personne approuve dans sa page Nextcloud. Le ticket, signé et
    lié à elle, permet d'attendre la réponse sans rien garder sur le serveur."""
    from urag_connector_webdav import start_login

    _open(state, user)
    slow_down(user)
    try:
        flow = start_login(body.url, public_only=state.settings.mode != "desktop")
    except ConnectorError as e:
        raise problem(422, "connections.failed", str(e)) from None
    payload = {
        "u": str(user.user_id),
        "url": flow["url"],
        "e": flow["endpoint"],
        "t": flow["token"],
        "exp": int(time.time()) + 20 * 60,
    }  # fmt: skip — durée de la demande chez Nextcloud
    ticket = oauth._sign(state, payload, TICKET)
    return {"login_url": flow["login"], "ticket": ticket}


@router.post("/me/connections/nextcloud/wait")
def wait_nextcloud(
    body: NextcloudWaitIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    from urag_connector_webdav import poll_login

    saved = oauth._unsign(state, body.ticket, TICKET)
    if saved is None or saved.get("u") != str(user.user_id):
        raise problem(422, "connections.expired", "Demande expirée : recommencez la connexion")
    _open(state, user)
    try:
        got = poll_login(saved["e"], saved["t"], public_only=state.settings.mode != "desktop")
    except ConnectorError as e:
        raise problem(422, "connections.failed", str(e)) from None
    if got is None:
        return {"state": "waiting"}
    return {"state": "connected", **_nextcloud(state, user, saved["url"], got["login"], got["password"], "", True)}


class NextcloudIn(BaseModel):
    url: str = Field(min_length=3, max_length=500)
    login: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1024)
    folder: str = Field(default="", max_length=500)


@router.post("/me/connections/nextcloud", status_code=201)
def connect_nextcloud(
    body: NextcloudIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Autre serveur WebDAV, ou Nextcloud avec un mot de passe d'application créé à la main."""
    _open(state, user)
    slow_down(user)
    return _nextcloud(state, user, body.url, body.login.strip(), body.password.strip(), body.folder, False)


def _nextcloud(state: AppState, user: CurrentUser, url: str, login: str, password: str, folder: str,
               granted: bool) -> dict:  # fmt: skip
    from urag_connector_webdav import WebdavConnector

    config = {"url": url, "login": login, "folder": folder, "mode": "personal",
              "public_only": state.settings.mode != "desktop"}  # fmt: skip
    try:
        account = WebdavConnector(config).account()
    except ConnectorError as e:
        raise problem(422, "connections.failed", str(e)) from None
    # « granted » : mot de passe donné par Nextcloud à Ragoria, donc révoqué à la déconnexion.
    return _connect(state, user, "webdav", {**config, "granted": granted}, {"password": password}, account)


# ------------------------------------------------------------------ actualiser, retirer


def _one(conn, user: CurrentUser, source_id: uuid.UUID):
    rows = _mine(conn, user.user_id, source_id)
    if not rows:
        raise problem(404, "connections.not_found", "Compte introuvable")
    return rows[0]


@router.post("/me/connections/{source_id}/sync", status_code=202)
def sync_mine(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        row = _one(conn, user, source_id)
        if row.status == "error":
            raise problem(409, "connections.refused", "Reconnectez d'abord ce compte")
        job = enqueue(conn, user.org_id, "sync_source", {"source_id": str(source_id), "mode": "full"},
                      dedup_key=f"sync:{source_id}", priority=20)  # fmt: skip
    return {"already_queued": job is None}


@router.delete("/me/connections/{source_id}", status_code=204)
def disconnect(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Toujours permis, même fonction fermée. Rien n'est modifié dans la boîte ni dans les fichiers d'origine."""
    with state.db.org(user.org_id) as conn:
        row = _one(conn, user, source_id)
        secrets = load_source_secret(conn, user.org_id, source_id, row.secret_id)
        collection = remove_personal(conn, state, source_id, row.secret_id)
        record(conn, user.org_id, f"{row.kind}.disconnect", actor=user.user_id, target_type="source",
               target_id=str(source_id))  # fmt: skip
    state.vectors.delete_where(collection, user.org_id, "source_id", source_id)
    if row.kind == "webdav" and (row.config or {}).get("granted") and secrets:
        from urag_connector_webdav import revoke_password

        revoke_password(dict(row.config), secrets)  # au mieux : Nextcloud peut être injoignable
    return Response(status_code=204)
