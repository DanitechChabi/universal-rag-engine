# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Courriels automatiques (ADR-0075) : réglage de l'organisation, essai, envoi après réponse.

Le serveur SMTP est déclaré par l'administrateur de l'organisation (mot de passe chiffré), sinon fourni
par l'installation (`URAG_SMTP_*`). Sans l'un ni l'autre, aucun courriel ne part : les écrans
proposent alors le code remis par un administrateur (§10.2), comme avant.

Les courriels partent **après** la réponse HTTP (tâche d'arrière-plan du processus) : aucun lien ni
code n'est écrit dans la file des tâches ni dans le journal, qui ne garde que le type de courriel et
le domaine du destinataire.
"""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core import mail as mailer
from urag_core.ai.catalog import read_secret
from urag_core.audit import record

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["administration"])
SETTING = "mail.smtp"
PURPOSE = "mail:smtp"


def _setting(conn, org_id) -> dict:
    return (
        conn.execute(
            text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}
        ).scalar_one_or_none()
        or {}
    )


def _installation(state: AppState) -> mailer.MailConfig | None:
    s = state.settings
    if not s.smtp_host or not mailer.valid_email(s.smtp_from) or s.smtp_security not in mailer.SECURITY:
        return None
    return mailer.MailConfig(
        host=s.smtp_host, port=s.smtp_port, security=s.smtp_security, username=s.smtp_username,
        password=s.smtp_password.get_secret_value() if s.smtp_password else None,
        from_email=str(s.smtp_from), from_name=s.smtp_from_name, origin="installation",
    )  # fmt: skip


def mail_config(conn, state: AppState, org_id) -> mailer.MailConfig | None:
    """Serveur à utiliser pour l'organisation, ou None (aucun courriel)."""
    if state.settings.mode == "desktop":
        return None  # application de bureau : pas de courriel automatique
    value = _setting(conn, org_id)
    if value.get("enabled") and value.get("host") and mailer.valid_email(value.get("from_email")):
        password = read_secret(conn, state.secrets, org_id, value.get("secret_id"), PURPOSE)
        return mailer.MailConfig(
            host=value["host"], port=int(value.get("port") or 587), security=value.get("security") or "starttls",
            username=value.get("username") or None, password=password, from_email=value["from_email"],
            from_name=value.get("from_name") or "Ragoria", origin="organisation",
        )  # fmt: skip
    if value.get("enabled") is False and value.get("host"):
        return None  # l'organisation a coupé ses courriels : pas de repli silencieux sur l'installation
    return _installation(state)


def org_name(conn, org_id) -> str:
    return conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": org_id}).scalar_one()


def app_url(request: Request, state: AppState) -> str:
    return (state.settings.public_url or str(request.base_url)).rstrip("/")


def _domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].lower()


def deliver(background: BackgroundTasks, state: AppState, org_id, config: mailer.MailConfig, mail: mailer.Mail,
            actor=None) -> None:  # fmt: skip
    """Envoi après la réponse ; le journal garde le type et le domaine, jamais le contenu."""

    def run() -> None:
        outcome, reason = "success", None
        try:
            mailer.send(config, mail)
        except mailer.MailError as e:
            outcome, reason = "failure", str(e)
        with state.db.org(org_id) as conn:
            record(conn, org_id, "mail.send", actor=actor, outcome=outcome,
                   details={"type": mail.kind, "domaine": _domain(mail.to), "serveur": config.origin,
                            **({"motif": reason} if reason else {})})  # fmt: skip

    background.add_task(run)


# ------------------------------------------------------------------ administration


class MailIn(BaseModel):
    enabled: bool = False
    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    security: str = Field(default="starttls", pattern="^(starttls|ssl|none|brevo_api)$")
    username: str = Field(default="", max_length=255)
    password: str | None = Field(default=None, max_length=1024)  # absent : inchangé
    from_email: str = Field(default="", max_length=254)
    from_name: str = Field(default="Ragoria", max_length=80)


@router.get("/admin/mail")
def get_mail(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> dict:
    with state.db.org(user.org_id) as conn:
        value = _setting(conn, user.org_id)
        active = mail_config(conn, state, user.org_id)
    return {
        "enabled": bool(value.get("enabled")),
        "host": value.get("host") or "",
        "port": int(value.get("port") or 587),
        "security": value.get("security") or "starttls",
        "username": value.get("username") or "",
        "has_password": bool(value.get("secret_id")),
        "from_email": value.get("from_email") or "",
        "from_name": value.get("from_name") or "Ragoria",
        "active": active.origin if active else None,  # organisation | installation | None
        "installation": _installation(state) is not None,
        "available": state.settings.mode != "desktop",
    }


@router.put("/admin/mail", status_code=204)
def set_mail(body: MailIn, user: CurrentUser = Depends(require(*ORG_ADMIN)),
             state: AppState = Depends(get_state)) -> None:  # fmt: skip
    api = body.security == "brevo_api"  # API web Brevo : ni serveur ni identifiant, une clé API
    host = mailer.BREVO_URL.split("/")[2] if api else body.host.strip()
    from_email = body.from_email.strip()
    if body.enabled and (not host or not mailer.valid_email(from_email)):
        raise problem(422, "mail.incomplete", "Serveur et adresse d'expédition valides requis pour activer")
    if from_email and not mailer.valid_email(from_email):
        raise problem(422, "mail.from_invalid", "Adresse d'expédition invalide")
    if body.password and body.password.strip() and not body.username.strip() and not api:
        # Sans identifiant, le mot de passe serait ignoré : on le dit plutôt que de le jeter en silence.
        raise problem(422, "mail.username_required", "Renseignez l'identifiant du serveur avec le mot de passe")
    if body.security == "none" and body.username.strip() and body.enabled:
        raise problem(422, "mail.insecure", "Pas de mot de passe sans chiffrement : choisissez STARTTLS ou SSL")
    with state.db.org(user.org_id) as conn:
        current = _setting(conn, user.org_id)
        secret_id = current.get("secret_id")
        if body.password is not None and body.password.strip():
            if state.secrets is None:
                raise problem(503, "secrets.unavailable", "Clé maîtresse absente : impossible d'enregistrer le secret")
            nonce, ciphertext = state.secrets.encrypt(user.org_id, PURPOSE, body.password.encode())
            new_id = conn.execute(
                text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                        VALUES (:o, :p, :v, :n, :c) RETURNING id"""),
                {"o": user.org_id, "p": PURPOSE, "v": state.secrets.key_version, "n": nonce, "c": ciphertext},
            ).scalar_one()
            if secret_id:
                conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": secret_id})
            secret_id = str(new_id)
        if api and body.enabled and not secret_id:
            raise problem(422, "mail.key_required", "Collez la clé API Brevo (xkeysib-…)")
        keep = api or bool(body.username.strip())
        value = {
            "enabled": body.enabled, "host": host, "port": 443 if api else body.port, "security": body.security,
            "username": "" if api else body.username.strip(), "secret_id": secret_id if keep else None,
            "from_email": from_email, "from_name": body.from_name.strip() or "Ragoria",
        }  # fmt: skip
        if secret_id and not value["secret_id"]:
            conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": secret_id})  # plus d'identifiant
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": SETTING, "v": json.dumps(value), "u": user.user_id},
        )
        record(conn, user.org_id, "settings.mail", actor=user.user_id,
               details={"actif": body.enabled, "serveur": host, "secret_change": bool(body.password)})  # fmt: skip


class TrialIn(BaseModel):
    to: str | None = Field(default=None, max_length=254)


@router.post("/admin/mail/test")
def test_mail(body: TrialIn, user: CurrentUser = Depends(require(*ORG_ADMIN)),
              state: AppState = Depends(get_state)) -> dict:  # fmt: skip
    """Courriel d'essai, envoyé tout de suite pour rapporter l'erreur exacte à l'administrateur."""
    with state.db.org(user.org_id) as conn:
        config = mail_config(conn, state, user.org_id)
        mine = conn.execute(text("SELECT email FROM users WHERE id = :u"), {"u": user.user_id}).scalar_one()
        org = org_name(conn, user.org_id)
    to = (body.to or mine or "").strip()
    if config is None:
        raise problem(409, "mail.not_configured", "Aucun serveur de courriel n'est actif")
    if not mailer.valid_email(to):
        raise problem(422, "mail.to_invalid", "Indiquez une adresse de destination valide")
    error = None
    try:
        mailer.send(config, mailer.trial_message(org=org, to=to, origin=config.origin))
    except mailer.MailError as e:
        error = str(e)
    with state.db.org(user.org_id) as conn:
        record(conn, user.org_id, "mail.send", actor=user.user_id, outcome="failure" if error else "success",
               details={"type": "test", "domaine": _domain(to), "serveur": config.origin,
                        **({"motif": error} if error else {})})  # fmt: skip
    if error:
        raise problem(422, "mail.failed", error)
    return {"sent_to": to, "server": config.origin}


def user_contact(conn, user_id: uuid.UUID):
    return conn.execute(
        text("SELECT login, display_name, email, status::text AS status FROM users WHERE id = :u"), {"u": user_id}
    ).first()
