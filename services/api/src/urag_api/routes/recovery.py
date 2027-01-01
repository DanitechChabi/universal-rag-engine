# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Récupération de compte et écran de connexion (cahier des charges §10.2).

Sans messagerie configurée (réseau local, souvent hors ligne), la récupération passe par un
administrateur : il émet pour l'utilisateur un **code à usage unique** (≈ 60 bits, valable une
heure par défaut), remis de vive voix ou par téléphone ; l'utilisateur saisit ce code et choisit
un nouveau mot de passe. Seul le hachage du code est stocké ; un nouveau code annule le précédent ;
les échecs comptent dans la limite par adresse ; toutes les sessions sont fermées après usage.
L'option est active par défaut et peut être désactivée ou accompagnée d'une consigne
(« Contactez le service informatique, poste 210 ») par l'administrateur de l'organisation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core import mail as mailer
from urag_core.audit import record
from urag_core.security import WeakPasswordError

from ..deps import ORG_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState
from . import mail as mailroute
from .auth import _client_ip, check_ip_limit

router = APIRouter(tags=["auth"])
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O ni 1/I : dicté sans erreur
INVALID = ("auth.reset_invalid", "Identifiant ou code de récupération incorrect, ou code expiré")
SETTING = "auth.recovery"


def _normalize(code: str) -> str:
    return "".join(c for c in code.upper() if c in ALPHABET)


def _hash(code: str) -> str:
    return hashlib.sha256(_normalize(code).encode()).hexdigest()


def _recovery(value) -> dict:
    value = value or {}
    return {"enabled": bool(value.get("enabled", True)), "help": value.get("help") or None}


@router.get("/auth/login-page")
def login_page(state: AppState = Depends(get_state)):
    """Informations publiques de l'écran de connexion (§10.2)."""
    with state.db.anonymous() as conn:
        row = conn.execute(text("SELECT org_id, organization, recovery, oauth FROM urag_login_page()")).first()
    sso: dict = {}
    mail_reset = False
    if row is not None:
        with state.db.org(row.org_id) as conn:
            mail_reset = mailroute.mail_config(conn, state, row.org_id) is not None
    if row is not None and "oidc" in (row.oauth or []):
        from .oauth import sso_settings

        with state.db.org(row.org_id) as conn:
            sso = sso_settings(conn, row.org_id)
    return {
        "organization": row.organization if row else None,
        "recovery": _recovery(row.recovery if row else None),
        "oauth": list(row.oauth or []) if row else [],  # fournisseurs d'identité externes activés (ADR-0031)
        "sso": sso or None,  # annuaire d'entreprise (ADR-0064) : {label, required}
        # Mot de passe oublié par courriel (ADR-0075) : seulement si un serveur de courriel est actif.
        "mail_reset": bool(mail_reset and _recovery(row.recovery if row else None)["enabled"]),
    }


class RecoveryIn(BaseModel):
    enabled: bool = True
    help: str | None = Field(default=None, max_length=300)


@router.get("/admin/settings/recovery")
def get_recovery(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        value = conn.execute(
            text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": user.org_id, "k": SETTING}
        ).scalar_one_or_none()
    return _recovery(value)


@router.put("/admin/settings/recovery", status_code=204)
def set_recovery(
    body: RecoveryIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    value = {"enabled": body.enabled, "help": (body.help or "").strip() or None}
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": SETTING, "v": json.dumps(value), "u": user.user_id},
        )
        record(conn, user.org_id, "settings.recovery", actor=user.user_id, details={"enabled": body.enabled})


@router.post("/users/{user_id}/password-reset", status_code=201)
def issue_code(
    user_id: uuid.UUID, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Code à usage unique, affiché une seule fois à l'administrateur."""
    with state.db.org(user.org_id) as conn:
        target = conn.execute(
            text("""SELECT EXISTS (SELECT 1 FROM user_roles WHERE user_id = u.id AND role = 'super_admin') AS sa
                    FROM users u WHERE u.id = :u"""),
            {"u": user_id},
        ).first()
        if target is None:
            raise problem(404, "user.not_found", "Utilisateur introuvable")
        if target.sa and "super_admin" not in user.roles:
            raise problem(403, "user.protected", "Seul un super-administrateur peut modifier ce compte")
        recovery = _recovery(
            conn.execute(
                text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": user.org_id, "k": SETTING}
            ).scalar_one_or_none()
        )
        if not recovery["enabled"]:
            raise problem(409, "recovery.disabled", "La récupération de compte est désactivée pour l'organisation")
        code, expires = new_code(conn, user.org_id, user_id, state.settings.password_reset_ttl_minutes, user.user_id)
        record(
            conn,
            user.org_id,
            "user.password_reset_issued",
            actor=user.user_id,
            target_type="user",
            target_id=str(user_id),
        )
    return {"code": code, "expires_at": expires}


def new_code(conn, org_id, user_id, minutes: int, created_by=None) -> tuple[str, datetime]:
    """Code à usage unique (≈ 60 bits) ; seul son hachage est gardé ; il annule les codes précédents."""
    code = "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))
    expires = datetime.now(UTC) + timedelta(minutes=minutes)
    conn.execute(
        text("UPDATE password_resets SET used_at = now() WHERE user_id = :u AND used_at IS NULL"), {"u": user_id}
    )
    conn.execute(
        text("""INSERT INTO password_resets (org_id, user_id, code_hash, expires_at, created_by)
                VALUES (:o, :u, :h, :e, :by)"""),
        {"o": org_id, "u": user_id, "h": _hash(code), "e": expires, "by": created_by},
    )
    return code, expires


def reset_link(base: str, login: str, code: str) -> str:
    """Le code voyage après « # » : il n'est jamais envoyé au serveur ni écrit dans ses journaux."""
    return f"{base}/connexion#recuperation={quote(login, safe='')}&code={code}"


SELF_SERVICE_PER_HOUR = 3  # courriels « mot de passe oublié » par compte et par heure


class ForgotIn(BaseModel):
    login: str = Field(min_length=1, max_length=120)


@router.post("/auth/forgot", status_code=202)
def forgot(body: ForgotIn, request: Request, background: BackgroundTasks, state: AppState = Depends(get_state)):
    """Mot de passe oublié par courriel (ADR-0075).

    La réponse est la même que le compte existe ou non (on ne révèle pas qui a un compte) ; elle porte
    le **mot-sceau** que le courriel reprendra, pour reconnaître un vrai courriel de Ragoria.
    """
    seal = secrets.choice(mailer.SEALS)
    ip = _client_ip(request)
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, ip)
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": body.login.strip()}).first()
    answer = {"seal": seal}
    if account is None:
        return answer
    with state.db.org(account.org_id) as conn:
        person = mailroute.user_contact(conn, account.user_id)
        config = mailroute.mail_config(conn, state, account.org_id)
        enabled = _recovery(
            conn.execute(
                text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": account.org_id, "k": SETTING}
            ).scalar_one_or_none()
        )["enabled"]
        recent = conn.execute(
            text("""SELECT count(*) FROM password_resets WHERE user_id = :u AND created_by IS NULL
                    AND created_at > now() - interval '1 hour'"""),
            {"u": account.user_id},
        ).scalar_one()
        motif = None
        if config is None or not enabled:
            motif = "indisponible"
        elif person is None or person.status != "active" or not mailer.valid_email(person.email):
            motif = "sans_adresse"
        elif recent >= SELF_SERVICE_PER_HOUR:
            motif = "trop_de_demandes"
        record(conn, account.org_id, "auth.password_reset_requested", actor=account.user_id, ip=ip,
               outcome="failure" if motif else "success", details={"motif": motif} if motif else None)  # fmt: skip
        if motif:
            return answer
        code, expires = new_code(conn, account.org_id, account.user_id, state.settings.password_reset_ttl_minutes)
        org = mailroute.org_name(conn, account.org_id)
    message = mailer.reset(
        org=org, to=person.email, name=person.display_name, login=person.login, code=code, seal=seal,
        link=reset_link(mailroute.app_url(request, state), person.login, code), expires=expires,
    )  # fmt: skip
    mailroute.deliver(background, state, account.org_id, config, message, actor=account.user_id)
    return answer


class ResetIn(BaseModel):
    login: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=40)
    new_password: str = Field(min_length=1, max_length=1024)


@router.post("/auth/reset-password", status_code=204)
def reset_password(body: ResetIn, request: Request, state: AppState = Depends(get_state)):
    ip = _client_ip(request)
    with state.db.anonymous() as conn:
        check_ip_limit(conn, state, ip)
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": body.login}).first()
    if account is None:
        raise problem(400, *INVALID)
    try:
        new_hash = state.hasher.hash(body.new_password)  # avant tout : refus d'un mot de passe trop faible
    except WeakPasswordError as e:
        raise problem(422, "user.weak_password", f"Mot de passe trop faible : {e}") from e
    digest = _hash(body.code)
    with state.db.org(account.org_id) as conn:
        conn.execute(text("SELECT 1 FROM users WHERE id = :u FOR UPDATE"), {"u": account.user_id})  # un essai à la fois
        candidates = conn.execute(
            text("""SELECT id, code_hash FROM password_resets
                    WHERE user_id = :u AND used_at IS NULL AND expires_at > now()"""),
            {"u": account.user_id},
        ).all()
        match = next((r.id for r in candidates if hmac.compare_digest(r.code_hash, digest)), None)
        enabled = _recovery(
            conn.execute(
                text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": account.org_id, "k": SETTING}
            ).scalar_one_or_none()
        )["enabled"]
        if not enabled:
            match = None  # option désactivée depuis l'émission du code : plus aucun code n'est accepté
        if match is None:
            # Compté comme un échec de connexion : la limite par adresse s'applique aussi aux codes.
            record(
                conn,
                account.org_id,
                "auth.login",
                actor=account.user_id,
                outcome="failure",
                ip=ip,
                details={"recuperation": True},
            )
        else:
            conn.execute(text("UPDATE password_resets SET used_at = now() WHERE id = :i"), {"i": match})
            conn.execute(
                text("""UPDATE users SET password_hash = :h, failed_logins = 0, locked_until = NULL
                        WHERE id = :u"""),
                {"h": new_hash, "u": account.user_id},
            )
            conn.execute(
                text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"),
                {"u": account.user_id},
            )
            record(conn, account.org_id, "auth.password_reset", actor=account.user_id, ip=ip)
    if match is None:
        raise problem(400, *INVALID)


# ------------------------------------------------------------------ conservation (décisions Q3, Q4)

RETENTION = {"conversations": "retention.conversations_days", "audit": "retention.audit_days"}


class RetentionIn(BaseModel):
    conversations_days: int = Field(ge=30, le=3650)
    audit_days: int = Field(ge=30, le=3650)  # jamais moins de 30 jours (aussi imposé par la base)


@router.get("/admin/settings/retention")
def get_retention(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = dict(
            conn.execute(
                text("SELECT key, value FROM settings WHERE org_id = :o AND key = ANY(:k)"),
                {"o": user.org_id, "k": list(RETENTION.values())},
            ).all()
        )
    return {
        "conversations_days": int(rows.get(RETENTION["conversations"], 365)),
        "audit_days": int(rows.get(RETENTION["audit"], 365)),
    }


@router.put("/admin/settings/retention", status_code=204)
def set_retention(
    body: RetentionIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        for key, value in (
            (RETENTION["conversations"], body.conversations_days),
            (RETENTION["audit"], body.audit_days),
        ):
            conn.execute(
                text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                        ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                        updated_by = EXCLUDED.updated_by"""),
                {"o": user.org_id, "k": key, "v": json.dumps(value), "u": user.user_id},
            )
        record(
            conn,
            user.org_id,
            "settings.retention",
            actor=user.user_id,
            details={"conversations_days": body.conversations_days, "audit_days": body.audit_days},
        )


# ------------------------------------------------------------------ paramètres RAG (§10.7, décision Q5)


class RagSettingsIn(BaseModel):
    log_question_text: bool  # Q5 : texte des questions dans l'audit (oui par défaut)
    context_passages: int = Field(ge=2, le=12)  # extraits transmis au modèle
    reconstruction: bool = True  # ADR-0046 : texte mal reconnu reconstitué, signalé
    general_knowledge: bool | None = None  # ADR-0089 : réponse générale, signalée, si les documents se taisent


@router.get("/admin/settings")
def get_settings_rag(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    from urag_core.rag import GENERAL_KEY, org_setting

    with state.db.org(user.org_id) as conn:
        return {
            "log_question_text": bool(org_setting(conn, user.org_id, "audit.log_question_text", True)),
            "context_passages": int(
                org_setting(conn, user.org_id, "rag.context_passages", state.settings.context_passages)
            ),
            "reconstruction": bool(org_setting(conn, user.org_id, "rag.reconstruction", True)),
            "general_knowledge": bool(org_setting(conn, user.org_id, GENERAL_KEY, True)),
            "installation": {
                "context_passages": state.settings.context_passages,
                "retrieval_candidates": state.settings.retrieval_candidates,
                "rerank_candidates": state.settings.rerank_candidates if state.settings.rerank_backend != "none" else 0,
            },
        }


@router.put("/admin/settings", status_code=204)
def set_settings_rag(
    body: RagSettingsIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    from urag_core.rag import GENERAL_KEY

    with state.db.org(user.org_id) as conn:
        for key, value in (
            ("audit.log_question_text", body.log_question_text),
            ("rag.context_passages", body.context_passages),
            ("rag.reconstruction", body.reconstruction),
            (GENERAL_KEY, body.general_knowledge),
        ):
            if value is None:
                continue  # réglage inconnu de l'appelant (ancien écran) : laissé tel quel
            conn.execute(
                text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                        ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                        updated_by = EXCLUDED.updated_by"""),
                {"o": user.org_id, "k": key, "v": json.dumps(value), "u": user.user_id},
            )
        record(conn, user.org_id, "settings.rag", actor=user.user_id, details=body.model_dump())


# ------------------------------------------------------------------ sauvegardes (§10.7, §16)


@router.get("/admin/backups")
def list_backups(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Historique des sauvegardes (faites par le serveur : chaque nuit, ou à la demande)."""
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("""SELECT id, kind, status, location, size_bytes, started_at, finished_at, error
                    FROM backups ORDER BY started_at DESC LIMIT 60""")
        ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "kind": r.kind,
                "status": r.status,
                "name": r.location.rstrip("/").rsplit("/", 1)[-1] if r.location else None,
                "size_bytes": r.size_bytes,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
                "error": r.error,
            }
            for r in rows
        ]
    }


@router.post("/admin/backup", status_code=202, dependencies=[Depends(desktop_only)])
def request_backup(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Demande une sauvegarde complète et vérifiée ; le serveur l'exécute dans la minute qui suit
    (backup.sh --if-requested, planifié à l'installation) avec ses propres droits."""
    with state.db.org(user.org_id) as conn:
        pending = conn.execute(
            text("SELECT count(*) FROM backups WHERE status IN ('requested', 'running')")
        ).scalar_one()
        if pending:
            raise problem(409, "backup.pending", "Une sauvegarde est déjà demandée ou en cours")
        conn.execute(
            text("""INSERT INTO backups (org_id, kind, status, location)
                    VALUES (:o, 'manual', 'requested', '')"""),
            {"o": user.org_id},
        )
        record(conn, user.org_id, "backup.request", actor=user.user_id)
