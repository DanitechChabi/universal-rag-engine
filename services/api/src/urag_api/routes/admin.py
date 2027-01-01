# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Utilisateurs, espaces, sources, documents, tâches, santé (docs/API.md §2)."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from urag_connectors_base import AccessDeniedError, ConnectorError, load_connector_class

try:  # connecteur de fichiers locaux livré avec le produit
    from urag_connector_local_files import allowed_roots as allowed_local_roots
except ImportError:  # pragma: no cover

    def allowed_local_roots() -> list:
        return []


from urag_core import library
from urag_core import mail as mailer
from urag_core.audit import record
from urag_core.ingestion import HANDWRITING_KEY
from urag_core.jobs import ask_sync
from urag_core.security import WeakPasswordError
from urag_core.sources import DESKTOP_SYNC_MINUTES, is_personal, load_source_secret, open_connector, store_source_secret

from ..deps import DOC_ADMIN, ORG_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState
from . import mail as mailroute
from .license import check_limit

router = APIRouter(tags=["administration"])
SECRET_FIELDS = {"password", "api_key", "token", "secret", "credentials", "client_secret"}

# ------------------------------------------------------------------ utilisateurs


class UserIn(BaseModel):
    login: str = Field(min_length=2, max_length=120)
    display_name: str = Field(min_length=1, max_length=200)
    email: str | None = None
    # Absent : la personne choisit le sien par le lien du courriel de bienvenue (ADR-0075).
    password: str | None = Field(default=None, min_length=1, max_length=1024)
    roles: list[Literal["org_admin", "doc_admin", "user", "auditor"]] = ["user"]
    # Courriel de bienvenue (ADR-0075) : identifiant et lien pour choisir son mot de passe, jamais le mot de passe.
    send_welcome: bool = True
    demo_days: int | None = Field(default=None, ge=1, le=90)  # variante « identifiants de démonstration »


@router.post("/users", status_code=201)
def create_user(
    body: UserIn,
    request: Request,
    background: BackgroundTasks,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    password_hash = None
    if body.password is not None:
        try:
            password_hash = state.hasher.hash(body.password)
        except WeakPasswordError as e:
            raise problem(422, "user.weak_password", f"Mot de passe trop faible : {e}") from e
    try:
        with state.db.org(user.org_id) as conn:
            if password_hash is None and not (
                body.send_welcome and mailer.valid_email(body.email) and mailroute.mail_config(conn, state, user.org_id)
            ):
                raise problem(422, "user.password_required",
                              "Mot de passe requis, sauf si le courriel de bienvenue peut partir")  # fmt: skip
            check_limit(conn, "users")  # licence (§17)
            uid = conn.execute(
                text("""INSERT INTO users (org_id, login, display_name, email, password_hash)
                                       VALUES (:o, :l, :d, :e, :p) RETURNING id"""),
                {"o": user.org_id, "l": body.login, "d": body.display_name, "e": body.email, "p": password_hash},
            ).scalar_one()
            for role in set(body.roles):
                conn.execute(
                    text("INSERT INTO user_roles (org_id, user_id, role) VALUES (:o, :u, CAST(:r AS user_role))"),
                    {"o": user.org_id, "u": uid, "r": role},
                )
            record(
                conn,
                user.org_id,
                "user.create",
                actor=user.user_id,
                target_type="user",
                target_id=str(uid),
                details={"roles": sorted(set(body.roles))},
            )
            welcome = _welcome(conn, request, background, state, user, uid, body)
    except IntegrityError as e:
        # Seul un identifiant déjà pris se dit ainsi : un autre refus de la base est une panne, à voir dans le journal.
        if e.orig is None or getattr(e.orig.diag, "constraint_name", None) != "users_login_uq":
            raise
        raise problem(409, "user.exists", "Cet identifiant est déjà utilisé") from e
    return {"id": str(uid), "welcome": welcome}


def _welcome(conn, request, background, state: AppState, user: CurrentUser, uid, body: UserIn) -> str:
    """off | no_email | not_configured | queued"""
    from .recovery import new_code, reset_link  # recovery dépend d'auth : import tardif

    if not body.send_welcome:
        return "off"
    if not mailer.valid_email(body.email):
        return "no_email"
    config = mailroute.mail_config(conn, state, user.org_id)
    if config is None:
        return "not_configured"
    code, expires = new_code(conn, user.org_id, uid, state.settings.welcome_link_ttl_hours * 60, user.user_id)
    base = mailroute.app_url(request, state)
    message = mailer.welcome(
        org=mailroute.org_name(conn, user.org_id), to=str(body.email), name=body.display_name, login=body.login,
        app_url=base, set_password_url=reset_link(base, body.login, code), expires=expires, demo_days=body.demo_days,
    )  # fmt: skip
    mailroute.deliver(background, state, user.org_id, config, message, actor=user.user_id)
    return "queued"


@router.get("/users")
def list_users(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("""SELECT u.id, u.login, u.display_name, u.status::text AS status, u.managed_by,
                           EXISTS (SELECT 1 FROM user_identities i WHERE i.user_id = u.id) AS sso,
                           coalesce(array_agg(r.role::text) FILTER (WHERE r.role IS NOT NULL), '{}') AS roles
                    FROM users u LEFT JOIN user_roles r ON r.user_id = u.id
                    GROUP BY u.id ORDER BY u.login""")
        ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "login": r.login,
                "display_name": r.display_name,
                "status": r.status,
                "roles": sorted(r.roles),
                # Entreprise (ADR-0064) : compte tenu par l'annuaire (SCIM), connexion par l'annuaire (SSO).
                "managed_by": r.managed_by,
                "sso": r.sso,
            }
            for r in rows
        ]
    }


# ------------------------------------------------------------------ espaces


class SpaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    # Type (ADR-0060) ; « personnel » est réservé aux espaces de Mes documents.
    kind: Literal["general", "equipe", "client", "projet"] = "general"


class Grant(BaseModel):
    principal_type: Literal["user", "group"]
    principal_id: uuid.UUID


@router.post("/spaces", status_code=201)
def create_space(body: SpaceIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        if conn.execute(text("SELECT 1 FROM spaces WHERE lower(name) = lower(:n)"), {"n": body.name.strip()}).first():
            raise problem(409, "space.name_taken", "Un espace porte déjà ce nom")
        sid = conn.execute(
            text("""INSERT INTO spaces (org_id, name, description, kind)
                    VALUES (:o, :n, :d, CAST(:k AS space_kind)) RETURNING id"""),
            {"o": user.org_id, "n": body.name.strip(), "d": body.description, "k": body.kind},
        ).scalar_one()
        record(conn, user.org_id, "space.create", actor=user.user_id, target_type="space", target_id=str(sid))
    return {"id": str(sid)}


@router.put("/spaces/{space_id}")
def update_space(
    space_id: uuid.UUID,
    body: SpaceIn,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Nom, type et description d'un espace (ADR-0060). Les espaces personnels ne se modifient pas."""
    with state.db.org(user.org_id) as conn:
        kind = conn.execute(text("SELECT kind::text FROM spaces WHERE id = :s"), {"s": space_id}).scalar()
        if kind is None:
            raise problem(404, "space.not_found", "Espace introuvable")
        if kind == "personnel":
            raise problem(409, "space.personal", "L'espace « Mes documents » d'une personne ne se modifie pas")
        clash = conn.execute(
            text("SELECT 1 FROM spaces WHERE lower(name) = lower(:n) AND id <> :s"),
            {"n": body.name.strip(), "s": space_id},
        ).first()
        if clash:
            raise problem(409, "space.name_taken", "Un autre espace porte déjà ce nom")
        conn.execute(
            text("""UPDATE spaces SET name = :n, description = :d, kind = CAST(:k AS space_kind) WHERE id = :s"""),
            {"n": body.name.strip(), "d": body.description, "k": body.kind, "s": space_id},
        )
        record(
            conn,
            user.org_id,
            "space.update",
            actor=user.user_id,
            target_type="space",
            target_id=str(space_id),
            details={"type": body.kind},
        )
    return {"id": str(space_id)}


@router.put("/spaces/{space_id}/grants")
def set_grants(
    space_id: uuid.UUID,
    grants: list[Grant],
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        kind = conn.execute(text("SELECT kind::text FROM spaces WHERE id = :s"), {"s": space_id}).scalar()
        if kind is None:
            raise problem(404, "space.not_found", "Espace introuvable")
        if kind == "personnel":  # « Mes documents » : visible de son seul propriétaire, jamais partagé
            raise problem(409, "space.personal", "L'espace « Mes documents » d'une personne ne se partage pas")
        for g in grants:  # le principal doit appartenir à l'organisation
            table = "users" if g.principal_type == "user" else "groups"
            if conn.execute(text(f"SELECT 1 FROM {table} WHERE id = :i"), {"i": g.principal_id}).first() is None:
                raise problem(422, "space.bad_principal", "Utilisateur ou groupe inconnu")
        grants = list({(g.principal_type, g.principal_id): g for g in grants}.values())
        conn.execute(text("DELETE FROM space_grants WHERE space_id = :s"), {"s": space_id})
        for g in grants:
            conn.execute(
                text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                                 VALUES (:o, :s, CAST(:t AS principal_kind), :p)"""),
                {"o": user.org_id, "s": space_id, "t": g.principal_type, "p": g.principal_id},
            )
        record(
            conn,
            user.org_id,
            "space.grants",
            actor=user.user_id,
            target_type="space",
            target_id=str(space_id),
            details={"count": len(grants)},
        )
    return {"count": len(grants)}


# ------------------------------------------------------------------ sources


class SourceIn(BaseModel):
    kind: Literal[
        "local_files",
        "mfiles",
        "simulator",
        "google_drive",
        "microsoft365",
        "notion",
        "slack",
        "imap",
        "webdav",
        "alfresco",
    ]
    name: str = Field(min_length=1, max_length=200)
    space_id: uuid.UUID
    config: dict = Field(default_factory=dict)
    inherit_space_access: bool = False  # décision Q9 : fermé par défaut
    credentials: dict | None = None  # identifiants, chiffrés à part, jamais renvoyés (ADR-0032)


def _check_credentials(kind: str, config: dict, credentials: dict) -> dict:
    """Forme des identifiants attendus par le connecteur ; jamais recopiés dans un message d'erreur."""
    if kind == "google_drive":
        if str(config.get("mode") or "workspace") != "workspace":
            raise problem(422, "source.credentials", "Un Drive personnel se connecte depuis « Mon compte »")
        sa = credentials.get("service_account", credentials)
        if (
            not isinstance(sa, dict)
            or sa.get("type") != "service_account"
            or not sa.get("client_email")
            or not str(sa.get("private_key", "")).startswith("-----BEGIN")
        ):
            raise problem(422, "source.credentials", "Clé de compte de service Google invalide (fichier JSON attendu)")
        return {
            "service_account": {
                k: sa[k]
                for k in ("type", "client_email", "private_key", "client_id", "token_uri", "project_id")
                if k in sa
            }
        }
    if kind == "microsoft365":
        secret = credentials.get("client_secret")
        if not isinstance(secret, str) or not 8 <= len(secret.strip()) <= 1024:
            raise problem(422, "source.credentials", "Secret client Microsoft Entra ID invalide")
        return {"client_secret": secret.strip()}
    if kind == "notion":
        token = credentials.get("token")
        if not isinstance(token, str) or not 20 <= len(token.strip()) <= 512 or any(c.isspace() for c in token.strip()):
            raise problem(422, "source.credentials", "Jeton d'intégration Notion invalide")
        return {"token": token.strip()}
    if kind == "slack":
        token = str(credentials.get("token") or "").strip()
        if not re.fullmatch(r"xox[bp]-[A-Za-z0-9-]{10,500}", token):
            raise problem(422, "source.credentials", "Jeton Slack invalide (jeton de robot « xoxb-… » attendu)")
        return {"token": token}
    if kind in ("mfiles", "alfresco"):
        password = credentials.get("password")
        if not isinstance(password, str) or not 1 <= len(password) <= 1024:
            raise problem(422, "source.credentials", "Mot de passe du compte de connexion invalide")
        return {"password": password}
    if kind in ("imap", "webdav"):
        password = credentials.get("password")
        if not isinstance(password, str) or not 1 <= len(password.strip()) <= 1024:
            raise problem(422, "source.credentials", "Mot de passe invalide")
        return {"password": password.strip()}
    raise problem(422, "source.credentials", "Ce type de source n'utilise pas d'identifiants")


def _refuse_personal(row, user: CurrentUser) -> None:
    """Compte connecté par une personne (ADR-0092) : lui seul en change les réglages ou en voit le contenu.
    L'administrateur peut le suspendre ou le retirer, jamais l'ouvrir."""
    if is_personal(row.kind, row.config) and str((row.config or {}).get("owner_user_id") or "") != str(user.user_id):
        raise problem(403, "source.personal", "Compte personnel d'une autre personne : elle seule peut l'ouvrir")


def check_local_roots(conn, org_id: uuid.UUID, config: dict) -> None:
    """Un dossier (ou un dossier qui le contient, ou qu'il contient) déjà indexé par une autre organisation
    est refusé : sinon ses fichiers deviendraient lisibles par cette organisation."""
    mine = [Path(str(r)).expanduser().resolve() for r in (config.get("roots") or [])]
    others = [
        Path(r).expanduser().resolve()
        for r in conn.execute(text("SELECT * FROM urag_local_roots_elsewhere(:o)"), {"o": org_id}).scalars()
    ]
    if any(m.is_relative_to(o) or o.is_relative_to(m) for m in mine for o in others):
        raise problem(422, "source.root_not_allowed", "Ce dossier est déjà indexé par une autre organisation")


@router.post("/sources", status_code=201, dependencies=[Depends(desktop_only)])
def create_source(
    body: SourceIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    if SECRET_FIELDS & {k.lower() for k in body.config}:
        raise problem(422, "source.secret_in_config", "Les identifiants se saisissent à part (chiffrés)")
    if is_personal(body.kind, body.config):
        raise problem(422, "source.personal", "Un compte personnel se connecte depuis « Mon compte »")
    credentials = _check_credentials(body.kind, body.config, body.credentials) if body.credentials else None
    if body.kind in (
        "local_files",
        "google_drive",
        "microsoft365",
        "notion",
        "slack",
        "mfiles",
        "imap",
        "webdav",
        "alfresco",
    ):
        # Contrôle des paramètres (et, pour les fichiers locaux, des dossiers autorisés par l'installation).
        try:
            load_connector_class(body.kind)(dict(body.config))
        except AccessDeniedError as e:
            raise problem(422, "source.root_not_allowed", str(e)) from None
        except ConnectorError as e:
            raise problem(422, "source.bad_config", str(e)) from None
    with state.db.org(user.org_id) as conn:
        check_limit(conn, "sources")  # licence (§17)
        space_kind = conn.execute(text("SELECT kind::text FROM spaces WHERE id = :s"), {"s": body.space_id}).scalar()
        if space_kind is None:
            raise problem(422, "source.bad_space", "Espace inconnu")
        if space_kind == "personnel":
            raise problem(
                422, "source.personal_space", "L'espace « Mes documents » d'une personne ne reçoit pas de source"
            )
        if body.kind == "local_files":
            check_local_roots(conn, user.org_id, body.config)
            if state.settings.mode == "desktop":  # sur son ordinateur, un nouveau papier est lu tout seul
                body.config.setdefault("sync_minutes", DESKTOP_SYNC_MINUTES)
        sid = conn.execute(
            text("""
            INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
            VALUES (:o, :sp, CAST(:k AS source_kind), :n, CAST(:c AS jsonb), :inh) RETURNING id"""),
            {
                "o": user.org_id,
                "sp": body.space_id,
                "k": body.kind,
                "n": body.name,
                "c": json.dumps(body.config),
                "inh": body.inherit_space_access,
            },
        ).scalar_one()
        if credentials:
            store_source_secret(conn, user.org_id, sid, credentials)
        record(
            conn,
            user.org_id,
            "source.create",
            actor=user.user_id,
            target_type="source",
            target_id=str(sid),
            details={"kind": body.kind},
        )
    return {"id": str(sid)}


def waiting_reason(last: str | None) -> str | None:
    """Pourquoi la source n'est plus lue (disque débranché, dossier soudain vide, serveur injoignable, certificat
    changé, mot de passe refusé), en clair ; ``None`` si tout va bien."""
    try:
        said = json.loads(last or "{}")
    except ValueError:
        return None
    trouble = said.get("trouble") or said.get("error")
    return said.get("waiting") or (f"Dernière lecture interrompue : {trouble}" if trouble else None)


@router.get("/sources")
def list_sources(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("""
            SELECT s.id, s.name, s.kind::text AS kind, s.status::text AS status, s.enabled, s.last_sync_at,
                   s.inherit_space_access, s.space_id, s.rename_enabled, s.naming_rule_id,
                   (s.config->>'sync_minutes')::integer AS cadence, s.last_sync_status AS last,
                   count(d.id) FILTER (WHERE d.deleted_at IS NULL) AS documents,
                   count(d.id) FILTER (WHERE d.status = 'failed') AS errors,
                   (SELECT count(*) FROM external_principals ep JOIN principal_links pl
                        ON pl.external_principal_id = ep.id
                    WHERE ep.source_id = s.id AND NOT pl.verified
                      AND coalesce(s.config->>'mode', '') <> 'personal') AS to_confirm
            FROM sources s LEFT JOIN documents d ON d.source_id = s.id GROUP BY s.id ORDER BY s.name""")
        ).all()
        here = library.installed(conn, user.org_id)
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "kind": r.kind,
                "status": r.status,
                "enabled": r.enabled,
                "last_sync_at": r.last_sync_at,
                "cadence_minutes": r.cadence,
                "waiting": waiting_reason(r.last),
                "documents": r.documents,
                "errors": r.errors,
                # Personnes reconnues dans le service, à confirmer par l'administrateur (ADR-0113).
                "to_confirm": r.to_confirm if user.has(*ORG_ADMIN) else 0,
                "inherit_space_access": r.inherit_space_access,
                "space_id": str(r.space_id),
                "rename_enabled": r.rename_enabled,
                "naming_rule_id": str(r.naming_rule_id) if r.naming_rule_id else None,
                "library": here is not None and here["source_id"] == str(r.id),  # bibliothèque publique (ADR-0106)
            }
            for r in rows
        ],
        # Dossiers que l'installation autorise pour les sources « fichiers locaux » (ADR-0026).
        "local_roots": [str(p) for p in allowed_local_roots()],
    }


def _source_row(conn, source_id):
    row = conn.execute(
        text("SELECT id, kind::text AS kind, config, secret_id FROM sources WHERE id = :s"), {"s": source_id}
    ).first()
    if row is None:
        raise problem(404, "source.not_found", "Source introuvable")
    return row


# Posés par Ragoria à la connexion, inconnus des formulaires : la source reliée deux fois reste une seule, l'accès
# donné par Nextcloud est rendu au retrait, le certificat accepté reste accepté (ADR-0071, 0113, 0114).
CONNECTION_KEYS = ("connect_key", "granted", "certificate")
SAME_SERVER = ("url", "address", "login", "host")


def keep_connection(before: dict, after: dict) -> dict:
    """Paramètres modifiés ; ce que la connexion avait posé reste, tant que serveur et compte sont les mêmes."""
    if any(k in after and after[k] != before.get(k) for k in SAME_SERVER if k in before):
        return {k: v for k, v in after.items() if k not in CONNECTION_KEYS}
    return {**{k: before[k] for k in CONNECTION_KEYS if k in before}, **after}


class SourcePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    config: dict | None = None
    inherit_space_access: bool | None = None


@router.put("/sources/{source_id}", dependencies=[Depends(desktop_only)])
def update_source(
    source_id: uuid.UUID,
    body: SourcePatch,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Nom, paramètres (sans secret) et héritage des droits de l'espace (§10.5). Un changement de
    paramètres ou de droits relance une synchronisation complète : documents et droits recalculés."""
    with state.db.org(user.org_id) as conn:
        row = _source_row(conn, source_id)
    if is_personal(row.kind, row.config) and (body.config is not None or body.inherit_space_access is not None):
        # Racine et propriétaire fixés par l'API « Mes documents » (ADR-0038) : les changer exposerait
        # le dépôt d'une autre personne.
        raise problem(422, "source.personal", "Source personnelle : paramètres non modifiables")
    if body.config is not None:
        if SECRET_FIELDS & {k.lower() for k in body.config}:
            raise problem(422, "source.secret_in_config", "Les identifiants se saisissent à part (chiffrés)")
        if is_personal(row.kind, body.config):
            raise problem(422, "source.personal", "Une source partagée ne devient pas un compte personnel")
        body.config.pop(HANDWRITING_KEY, None)  # réglé par sa propre route (ADR-0046)
        body.config = keep_connection(row.config or {}, body.config)
        try:
            load_connector_class(row.kind)(dict(body.config))  # dossiers autorisés, paramètres valides
        except AccessDeniedError as e:
            raise problem(422, "source.root_not_allowed", str(e)) from None
        except ConnectorError as e:
            raise problem(422, "source.bad_config", str(e)) from None
    resync = body.config is not None or body.inherit_space_access is not None
    with state.db.org(user.org_id) as conn:
        if body.name is not None:
            conn.execute(text("UPDATE sources SET name = :n WHERE id = :s"), {"n": body.name.strip(), "s": source_id})
        if body.config is not None:
            if row.kind == "local_files":
                check_local_roots(conn, user.org_id, body.config)
            conn.execute(
                text("""UPDATE sources SET config = CAST(:c AS jsonb)
                        || jsonb_strip_nulls(jsonb_build_object(CAST(:k AS text), config->CAST(:k AS text)))
                        WHERE id = :s"""),
                {"c": json.dumps(body.config), "k": HANDWRITING_KEY, "s": source_id},
            )
        if body.inherit_space_access is not None:
            conn.execute(
                text("UPDATE sources SET inherit_space_access = :i WHERE id = :s"),
                {"i": body.inherit_space_access, "s": source_id},
            )
        job_id = None
        if resync and conn.execute(text("SELECT enabled FROM sources WHERE id = :s"), {"s": source_id}).scalar_one():
            job_id = ask_sync(conn, user.org_id, source_id)
        record(
            conn,
            user.org_id,
            "source.update",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"champs": sorted(body.model_dump(exclude_none=True)), "resynchronisation": resync},
        )
    return {"resync": resync, "job_id": job_id}


class HandwritingIn(BaseModel):
    enabled: bool


def _handwriting_available(conn, state: AppState, org_id: uuid.UUID) -> tuple[bool, str | None]:
    from urag_core.ai.online import vision_reader

    if vision_reader(conn, org_id, state.secrets) is not None:
        return True, None
    return False, (
        "La lecture du manuscrit utilise l'IA en ligne d'Archivexa : elle demande que la politique d'IA "
        "de l'organisation autorise l'envoi des documents à un service externe (Administration → IA)."
    )


@router.put("/sources/{source_id}/handwriting", dependencies=[Depends(desktop_only)])
def set_handwriting(
    source_id: uuid.UUID,
    body: HandwritingIn,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Lire l'écriture manuscrite de cette source avec l'IA de vision en ligne (ADR-0046). Désactivé par
    défaut ; les pages entières des scans mal lus quittent alors la machine à l'indexation. L'activation
    relance une synchronisation complète : les pages déjà indexées sont relues."""
    with state.db.org(user.org_id) as conn:
        row = _source_row(conn, source_id)
        if is_personal(row.kind, row.config):
            raise problem(422, "source.personal", "Source personnelle : paramètres non modifiables")
        if body.enabled:
            ok, reason = _handwriting_available(conn, state, user.org_id)
            if not ok:
                raise problem(422, "source.handwriting_unavailable", reason)
        conn.execute(
            text(
                "UPDATE sources SET config = config || jsonb_build_object(CAST(:k AS text), CAST(:v AS boolean)) "
                "WHERE id = :s"
            ),
            {"k": HANDWRITING_KEY, "v": body.enabled, "s": source_id},
        )
        job_id = None
        enabled = conn.execute(text("SELECT enabled FROM sources WHERE id = :s"), {"s": source_id}).scalar_one()
        if body.enabled and enabled:
            job_id = ask_sync(conn, user.org_id, source_id)
        record(
            conn,
            user.org_id,
            "source.handwriting_online",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"active": body.enabled},
        )
    return {"enabled": body.enabled, "job_id": str(job_id) if job_id else None}


@router.get("/sources/{source_id}")
def source_detail(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Configuration sans secret (les identifiants chiffrés ne sont jamais renvoyés)."""
    with state.db.org(user.org_id) as conn:
        r = conn.execute(
            text("""
            SELECT s.id, s.name, s.kind::text AS kind, s.status::text AS status, s.enabled, s.config,
                   s.inherit_space_access, s.last_sync_at, s.last_sync_status, s.secret_id, s.space_id,
                   sp.name AS space, s.sync_cursor IS NOT NULL AND NOT s.sync_cursor ? 'empreinte' AS incremental
            FROM sources s JOIN spaces sp ON sp.id = s.space_id WHERE s.id = :s"""),
            {"s": source_id},
        ).first()
    if r is None:
        raise problem(404, "source.not_found", "Source introuvable")
    with state.db.org(user.org_id) as conn:
        available, why = _handwriting_available(conn, state, user.org_id)
    try:
        last = json.loads(r.last_sync_status) if r.last_sync_status else None
    except ValueError:
        last = None
    config = {k: v for k, v in (r.config or {}).items() if k.lower() not in SECRET_FIELDS}
    if is_personal(r.kind, r.config) and config.get("owner_user_id") != str(user.user_id):
        config = {"mode": "personal"}  # adresse et dossiers choisis : l'affaire de la personne
    return {
        "id": str(r.id),
        "name": r.name,
        "kind": r.kind,
        "status": r.status,
        "enabled": r.enabled,
        "config": config,
        "credentials_configured": r.secret_id is not None,
        "inherit_space_access": r.inherit_space_access,
        "space": {"id": str(r.space_id), "name": r.space},
        "last_sync_at": r.last_sync_at,
        "last_sync": last,
        "incremental": r.incremental,
        "handwriting": {"enabled": bool((r.config or {}).get(HANDWRITING_KEY)), "available": available, "reason": why},
    }


# ---------------------------------------------------------------------------------------------
# Radiographie des droits (ADR-0067) : qui, dans Ragoria, voit réellement chaque document d'une
# source, pourquoi les autres restent invisibles, et quoi faire. Lecture seule, calculée avec la
# même règle que la recherche (urag_doc_visible) sur les droits enregistrés à la synchronisation.
# ---------------------------------------------------------------------------------------------

XRAY_MAX_GROUPS = 20_000  # combinaisons de droits distinctes examinées au plus
SP_UNMAPPED = "groupe SharePoint non associé : "
IGNORED_LABELS = {
    "permission expirée": "Partage expiré",
    "lien « tout le monde »": "Lien anonyme « tout le monde »",
    "lien « organisation »": "Lien « toute l'organisation »",
    "lien public": "Lien public",
    "identité non reconnue": "Identité non reconnue",
}


def _suggest_group(sp_name: str, groups: list[dict]) -> dict | None:
    """Groupe Entra dont le nom figure dans celui du groupe SharePoint (« Membres de Juridique » →
    « Juridique ») ; le plus long l'emporte. Une suggestion, jamais appliquée sans l'administrateur."""
    name = sp_name.casefold()
    hits = [g for g in groups if g["name"] and g["name"].casefold() in name]
    return max(hits, key=lambda g: len(g["name"]), default=None)


@router.get("/sources/{source_id}/xray")
def source_xray(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        src = conn.execute(
            text("SELECT kind::text AS kind, config, last_sync_at FROM sources WHERE id = :s"), {"s": source_id}
        ).first()
        if src is None:
            raise problem(404, "source.not_found", "Source introuvable")
        combos = conn.execute(
            text("""
            SELECT access_keys, deny_keys, acl_status::text AS acl, acl_snapshot->>'reason' AS reason, count(*) AS n
            FROM documents WHERE source_id = :s AND deleted_at IS NULL AND NOT excluded
            GROUP BY 1, 2, 3, 4 LIMIT :lim"""),
            {"s": source_id, "lim": XRAY_MAX_GROUPS + 1},
        ).all()
        people = [
            set(r.keys)
            for r in conn.execute(text("SELECT urag_user_access_keys(id) AS keys FROM users WHERE status = 'active'"))
        ]
        ignored_rows = conn.execute(
            text("""
            SELECT CASE WHEN e = ANY(:known) OR e LIKE :sp THEN e ELSE '' END AS label,
                   count(DISTINCT d.id) AS n
            FROM documents d,
                 jsonb_array_elements_text(CASE WHEN jsonb_typeof(d.acl_snapshot->'ignorees') = 'array'
                                                THEN d.acl_snapshot->'ignorees' ELSE '[]'::jsonb END) AS e
            WHERE d.source_id = :s AND d.deleted_at IS NULL AND NOT d.excluded
            GROUP BY 1 ORDER BY 2 DESC"""),
            {"s": source_id, "known": list(IGNORED_LABELS), "sp": SP_UNMAPPED + "%"},
        ).all()
        groups = [
            {"id": r.external_id, "name": r.display_name or r.external_id}
            for r in conn.execute(
                text("""SELECT external_id, display_name FROM external_principals
                        WHERE source_id = :s AND kind = 'group' ORDER BY display_name NULLS LAST LIMIT 500"""),
                {"s": source_id},
            )
        ]
        partial = len(combos) > XRAY_MAX_GROUPS
        combos = combos[:XRAY_MAX_GROUPS]

        audience = {"nobody": 0, "one": 0, "few": 0, "many": 0}
        causes: dict[tuple[str, str], int] = {}
        holder_docs: dict[str, int] = {}
        total = 0
        for c in combos:
            keys, deny = set(c.access_keys), set(c.deny_keys)
            viewers = sum(1 for uk in people if keys & uk and not deny & uk)
            total += c.n
            bucket = "nobody" if viewers == 0 else "one" if viewers == 1 else "few" if viewers <= 10 else "many"
            audience[bucket] += c.n
            if viewers:
                continue
            if c.acl == "uncertain":
                cause = ("uncertain", c.reason or "Droits non fournis par la source")
            elif not keys:
                # Droits complets mais aucune clé : la source ne s'ouvre qu'à l'espace, et l'espace est fermé.
                cause = ("closed", c.reason or "Source non ouverte aux personnes autorisées sur l'espace")
            elif all(k.startswith("sp:") for k in keys - deny):
                # Ouvert à l'espace, mais personne n'y est autorisé : le geste est d'y donner accès.
                cause = ("empty_space", "L'espace de la source n'a encore aucune personne autorisée")
            else:
                cause = ("unlinked", "Les personnes autorisées n'ont pas de compte relié dans Ragoria")
                for k in keys - deny:
                    holder_docs[k] = holder_docs.get(k, 0) + c.n
            causes[cause] = causes.get(cause, 0) + c.n

        holders = _xray_holders(conn, holder_docs)

    ignored = []
    for r in ignored_rows:
        if r.label.startswith(SP_UNMAPPED):
            name = r.label[len(SP_UNMAPPED) :]
            ignored.append(
                {"kind": "sharepoint_group", "label": f"Groupe SharePoint « {name} » non relié", "group": name,
                 "documents": r.n, "suggestion": _suggest_group(name, groups)}
            )  # fmt: skip
        elif r.label:
            ignored.append({"kind": "link", "label": IGNORED_LABELS[r.label], "documents": r.n})
        else:
            ignored.append({"kind": "unknown", "label": "Identité absente de l'annuaire lu", "documents": r.n})
    return {
        "kind": src.kind,
        "last_sync_at": src.last_sync_at,
        "documents": total,
        "people": len(people),
        "audience": audience,
        "causes": [
            {"kind": k, "label": label, "documents": n} for (k, label), n in sorted(causes.items(), key=lambda x: -x[1])
        ],
        "holders": holders,
        "ignored": ignored,
        "entra_groups": groups if src.kind == "microsoft365" else [],
        "partial": partial,
    }


def _xray_holders(conn, holder_docs: dict[str, int]) -> list[dict]:
    """Titulaires de droits que personne dans Ragoria n'incarne : identités externes sans compte
    confirmé, groupes sans membre relié, espaces sans personne autorisée."""
    ids: dict[str, list[uuid.UUID]] = {"x": [], "sp": []}
    for k in holder_docs:
        prefix, _, value = k.partition(":")
        if prefix in ("xu", "xg"):
            ids["x"].append(uuid.UUID(value))
        elif prefix == "sp":
            ids["sp"].append(uuid.UUID(value))
    out = []
    if ids["x"]:
        for r in conn.execute(
            text("""SELECT id, kind::text AS kind, coalesce(display_name, email, login, external_id) AS name
                    FROM external_principals WHERE id = ANY(:ids)"""),
            {"ids": ids["x"]},
        ):
            key = ("xu:" if r.kind == "user" else "xg:") + str(r.id)
            out.append({"kind": r.kind, "name": r.name, "documents": holder_docs.get(key, 0)})
    if ids["sp"]:
        for r in conn.execute(text("SELECT id, name FROM spaces WHERE id = ANY(:ids)"), {"ids": ids["sp"]}):
            out.append({"kind": "space", "name": r.name, "documents": holder_docs.get(f"sp:{r.id}", 0)})
    out.sort(key=lambda h: -h["documents"])
    return out[:12]


class SiteGroupLink(BaseModel):
    sharepoint_group: str = Field(min_length=1, max_length=255)
    entra_group_id: str = Field(min_length=1, max_length=255)


@router.post("/sources/{source_id}/site-groups", dependencies=[Depends(desktop_only)])
def link_site_group(
    source_id: uuid.UUID,
    body: SiteGroupLink,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Relie un groupe SharePoint à un groupe Entra lu dans l'annuaire de la source (ADR-0066,
    ADR-0067) ; une synchronisation complète recalcule alors les droits."""
    with state.db.org(user.org_id) as conn:
        row = _source_row(conn, source_id)
        if row.kind != "microsoft365":
            raise problem(422, "source.bad_kind", "Réservé aux sources Microsoft 365")
        group = conn.execute(
            text("""SELECT display_name FROM external_principals
                    WHERE source_id = :s AND kind = 'group' AND external_id = :g"""),
            {"s": source_id, "g": body.entra_group_id},
        ).first()
        if group is None:
            raise problem(422, "source.unknown_group", "Groupe absent de l'annuaire lu pour cette source")
        name = body.sharepoint_group.strip()
        conn.execute(
            text("""UPDATE sources SET config = jsonb_set(config, '{site_groups}',
                        coalesce(config->'site_groups', '{}'::jsonb)
                        || jsonb_build_object(CAST(:n AS text), CAST(:g AS text)))
                    WHERE id = :s"""),
            {"n": name, "g": body.entra_group_id, "s": source_id},
        )
        job_id = None
        if conn.execute(text("SELECT enabled FROM sources WHERE id = :s"), {"s": source_id}).scalar_one():
            job_id = ask_sync(conn, user.org_id, source_id)
        record(
            conn,
            user.org_id,
            "source.site_group_link",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"groupe_sharepoint": name, "groupe_entra": group.display_name or body.entra_group_id},
        )
    return {"resync": job_id is not None, "job_id": job_id}


@router.post("/sources/{source_id}/disable", status_code=204, dependencies=[Depends(desktop_only)])
def disable_source(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Plus aucune synchronisation ; les documents déjà indexés restent consultables."""
    _set_enabled(state, user, source_id, False)


@router.post("/sources/{source_id}/enable", status_code=204, dependencies=[Depends(desktop_only)])
def enable_source(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    _set_enabled(state, user, source_id, True)


def _set_enabled(state: AppState, user: CurrentUser, source_id: uuid.UUID, enabled: bool) -> None:
    with state.db.org(user.org_id) as conn:
        _source_row(conn, source_id)
        conn.execute(
            text(
                "UPDATE sources SET enabled = :e, status = CAST(:st AS source_status), updated_at = now() WHERE id = :s"
            ),
            {"e": enabled, "st": "active" if enabled else "disabled", "s": source_id},
        )
        record(
            conn,
            user.org_id,
            "source.enable" if enabled else "source.disable",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
        )


@router.delete("/sources/{source_id}", status_code=204, dependencies=[Depends(desktop_only)])
def delete_source(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    """Retire la source et tous ses documents de l'index. **Ne touche jamais la source d'origine.**"""
    with state.db.org(user.org_id) as conn:
        row = _source_row(conn, source_id)
        collection = state.ingestion.profile(conn).collection
        given = load_source_secret(conn, user.org_id, source_id, row.secret_id) if row.kind == "webdav" else None
        conn.execute(text("DELETE FROM jobs WHERE payload->>'source_id' = :s"), {"s": str(source_id)})
        conn.execute(text("DELETE FROM sources WHERE id = :s"), {"s": source_id})  # documents, fragments en cascade
        if row.secret_id is not None:  # identifiants chiffrés effacés avec la source
            conn.execute(text("DELETE FROM secrets WHERE id = :k"), {"k": row.secret_id})
        record(conn, user.org_id, "source.delete", actor=user.user_id, target_type="source", target_id=str(source_id))
    state.vectors.delete_where(collection, user.org_id, "source_id", source_id)
    if row.kind == "webdav" and (row.config or {}).get("granted") and given:
        from urag_connector_webdav import revoke_password

        revoke_password(dict(row.config), given)  # au mieux : Nextcloud peut être injoignable


@router.post("/sources/{source_id}/test", dependencies=[Depends(desktop_only)])
def test_source(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    try:
        with state.db.org(user.org_id) as conn:
            row = _source_row(conn, source_id)
            _refuse_personal(row, user)
            connector = open_connector(conn, user.org_id, row.id, row.kind, row.config, row.secret_id)
        with connector:
            report = connector.test_connection()
    except ConnectorError as e:
        return {"ok": False, "message": str(e)}
    return {"ok": report.ok, "message": report.message, "details": report.details}


class SyncIn(BaseModel):
    mode: Literal["auto", "incremental", "full"] = "auto"


@router.post("/sources/{source_id}/sync", status_code=202, dependencies=[Depends(desktop_only)])
def sync_source(
    source_id: uuid.UUID,
    body: SyncIn | None = None,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """``auto`` (défaut) : incrémental si possible ; ``full`` : liste complète de contrôle."""
    mode = (body or SyncIn()).mode
    with state.db.org(user.org_id) as conn:
        _source_row(conn, source_id)
        if not conn.execute(text("SELECT enabled FROM sources WHERE id = :s"), {"s": source_id}).scalar_one():
            raise problem(409, "source.disabled", "Source désactivée : réactivez-la avant de la synchroniser")
        job_id = ask_sync(conn, user.org_id, source_id, "full" if mode == "full" else "auto")
        record(
            conn,
            user.org_id,
            "source.sync",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"mode": mode},
        )
    return {"job_id": job_id, "already_queued": job_id is None}


# ------------------------------------------------------------------ documents et tâches


@router.get("/admin/jobs")
def list_jobs(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("""SELECT id, kind, status::text AS status, attempts, progress, last_error,
                                           created_at, finished_at FROM jobs ORDER BY id DESC LIMIT 200""")
        ).all()
    return {"items": [dict(r._mapping) for r in rows]}


def _job(conn, job_id: int):
    row = conn.execute(text("SELECT id, status::text AS status FROM jobs WHERE id = :i"), {"i": job_id}).first()
    if row is None:
        raise problem(404, "job.not_found", "Tâche introuvable")
    return row


@router.post("/admin/jobs/{job_id}/retry", status_code=204)
def retry_job(job_id: int, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """Relance une tâche en échec ou annulée (§10.7), avec un nouveau compteur d'essais."""
    with state.db.org(user.org_id) as conn:
        if _job(conn, job_id).status not in ("failed", "cancelled"):
            raise problem(409, "job.not_retryable", "Seule une tâche en échec ou annulée peut être relancée")
        done = conn.execute(
            text("""UPDATE jobs SET status = 'queued', attempts = 0, run_after = now(), last_error = NULL,
                    finished_at = NULL, cancel_requested = false, locked_by = NULL
                    WHERE id = :i AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.dedup_key = jobs.dedup_key
                                                  AND j.org_id = jobs.org_id AND j.status IN ('queued', 'running'))"""),
            {"i": job_id},
        ).rowcount
        if not done:
            raise problem(409, "job.already_queued", "Cette tâche a déjà été relancée : elle attend son tour")
        record(conn, user.org_id, "job.retry", actor=user.user_id, target_type="job", target_id=str(job_id))


@router.post("/admin/jobs/{job_id}/cancel", status_code=204)
def cancel_job(job_id: int, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """Annule une tâche qui n'a pas encore démarré ; une tâche en cours va jusqu'au bout (une
    interruption au milieu d'une indexation laisserait un document à moitié traité)."""
    with state.db.org(user.org_id) as conn:
        if _job(conn, job_id).status != "queued":
            raise problem(409, "job.not_cancellable", "Seule une tâche en attente peut être annulée")
        conn.execute(
            text("UPDATE jobs SET status = 'cancelled', finished_at = now() WHERE id = :i AND status = 'queued'"),
            {"i": job_id},
        )
        record(conn, user.org_id, "job.cancel", actor=user.user_id, target_type="job", target_id=str(job_id))


@router.get("/admin/health")
def health(state: AppState = Depends(get_state)):
    checks = {}
    try:
        with state.db.anonymous() as conn:
            conn.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:  # noqa: BLE001 - état de santé, sans détail technique
        checks["postgres"] = "error"
    try:
        state.vectors.client.get_collections()
        checks["qdrant"] = "ok"
    except Exception:  # noqa: BLE001
        checks["qdrant"] = "error"
    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": status, "services": checks}


# ------------------------------------------------------------------ groupes (§10.7, §11)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def _group_exists(conn, group_id: uuid.UUID) -> None:
    if conn.execute(text("SELECT 1 FROM groups WHERE id = :g"), {"g": group_id}).first() is None:
        raise problem(404, "group.not_found", "Groupe introuvable")


@router.get("/groups")
def list_groups(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("""SELECT g.id, g.name, g.managed_by,
                           coalesce(array_agg(gm.user_id) FILTER (WHERE gm.user_id IS NOT NULL), '{}') AS members
                    FROM groups g LEFT JOIN group_members gm ON gm.group_id = g.id
                    GROUP BY g.id, g.name, g.managed_by ORDER BY g.name""")
        ).all()
    return {
        "items": [
            {"id": str(r.id), "name": r.name, "members": [str(m) for m in r.members], "managed_by": r.managed_by}
            for r in rows
        ]
    }


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    try:
        with state.db.org(user.org_id) as conn:
            gid = conn.execute(
                text("INSERT INTO groups (org_id, name) VALUES (:o, :n) RETURNING id"),
                {"o": user.org_id, "n": body.name.strip()},
            ).scalar_one()
            record(conn, user.org_id, "group.create", actor=user.user_id, target_type="group", target_id=str(gid))
    except IntegrityError as e:
        raise problem(409, "group.exists", "Un groupe porte déjà ce nom") from e
    return {"id": str(gid)}


@router.put("/groups/{group_id}", status_code=204)
def rename_group(
    group_id: uuid.UUID,
    body: GroupIn,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    try:
        with state.db.org(user.org_id) as conn:
            _group_exists(conn, group_id)
            conn.execute(text("UPDATE groups SET name = :n WHERE id = :g"), {"n": body.name.strip(), "g": group_id})
            record(conn, user.org_id, "group.update", actor=user.user_id, target_type="group", target_id=str(group_id))
    except IntegrityError as e:
        raise problem(409, "group.exists", "Un groupe porte déjà ce nom") from e


@router.delete("/groups/{group_id}", status_code=204)
def delete_group(
    group_id: uuid.UUID, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Le groupe et ses autorisations disparaissent ensemble : ses membres perdent immédiatement
    les accès qu'ils tenaient de lui (droits recalculés à chaque question)."""
    with state.db.org(user.org_id) as conn:
        _group_exists(conn, group_id)
        conn.execute(
            text("DELETE FROM space_grants WHERE principal_type = 'group' AND principal_id = :g"), {"g": group_id}
        )
        conn.execute(text("DELETE FROM groups WHERE id = :g"), {"g": group_id})
        record(conn, user.org_id, "group.delete", actor=user.user_id, target_type="group", target_id=str(group_id))


@router.put("/groups/{group_id}/members", status_code=204)
def set_members(
    group_id: uuid.UUID,
    members: list[uuid.UUID],
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Remplace la liste des membres ; effet immédiat sur les droits."""
    wanted = sorted(set(members))
    with state.db.org(user.org_id) as conn:
        _group_exists(conn, group_id)
        known = set(conn.execute(text("SELECT id FROM users WHERE id = ANY(:ids)"), {"ids": wanted}).scalars().all())
        if len(known) != len(wanted):
            raise problem(422, "group.bad_member", "Utilisateur inconnu")
        conn.execute(text("DELETE FROM group_members WHERE group_id = :g"), {"g": group_id})
        for uid in wanted:
            conn.execute(
                text("INSERT INTO group_members (org_id, group_id, user_id) VALUES (:o, :g, :u)"),
                {"o": user.org_id, "g": group_id, "u": uid},
            )
        record(
            conn,
            user.org_id,
            "group.members",
            actor=user.user_id,
            target_type="group",
            target_id=str(group_id),
            details={"members": len(wanted)},
        )


class CredentialsIn(BaseModel):
    credentials: dict


@router.put("/sources/{source_id}/credentials", status_code=204, dependencies=[Depends(desktop_only)])
def set_credentials(
    source_id: uuid.UUID,
    body: CredentialsIn,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Remplace les identifiants chiffrés de la source ; ils ne sont jamais renvoyés."""
    with state.db.org(user.org_id) as conn:
        row = _source_row(conn, source_id)
        if is_personal(row.kind, row.config):
            raise problem(422, "source.personal", "Un compte personnel se reconnecte depuis « Mon compte »")
        value = _check_credentials(row.kind, row.config, body.credentials)
        store_source_secret(conn, user.org_id, source_id, value)
        conn.execute(text("UPDATE sources SET status = 'active' WHERE id = :s AND status = 'error'"), {"s": source_id})
        record(
            conn, user.org_id, "source.credentials", actor=user.user_id, target_type="source", target_id=str(source_id)
        )
