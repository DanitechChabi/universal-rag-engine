# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Administration des clés d'API et de l'offre de l'organisation (ADR-0084)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, text
from urag_core.api_plans import (
    DEFAULT_SCOPES,
    LIMITS,
    PLAN_SETTING,
    PLANS,
    license_features,
    month_start,
    month_usage,
    resolve_plan,
)
from urag_core.audit import record

from ..api_access import CAN_ASK, allowed_spaces, key_hash, new_key, reach, wider_than
from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["clés d'API"])
Scope = Literal["questions", "search", "documents:read"]
PUBLIC_PREFIX = "/api/public/v1"


def public_base(request: Request, state: AppState) -> str:
    return f"{(state.settings.public_url or str(request.base_url)).rstrip('/')}{PUBLIC_PREFIX}"


class KeyScope(BaseModel):
    account_id: uuid.UUID | None = None  # par défaut : la personne qui crée la clé
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class KeyIn(KeyScope):
    name: str = Field(min_length=1, max_length=80)
    scopes: list[Scope] = Field(default_factory=lambda: list(DEFAULT_SCOPES), min_length=1, max_length=3)
    expires_in_days: int | None = Field(default=None, ge=1, le=730)


class KeyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    scopes: list[Scope] | None = Field(default=None, min_length=1, max_length=3)
    space_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


def _account(conn: Connection, account_id: uuid.UUID):
    row = conn.execute(
        text("""SELECT u.id, u.display_name, u.status::text AS status,
                       coalesce(array_agg(r.role::text) FILTER (WHERE r.role IS NOT NULL), '{}') AS roles
                FROM users u LEFT JOIN user_roles r ON r.user_id = u.id
                WHERE u.id = :u GROUP BY u.id"""),
        {"u": account_id},
    ).first()
    if row is None or row.status != "active":
        raise problem(422, "api.bad_account", "Compte introuvable ou désactivé")
    if not set(row.roles) & set(CAN_ASK):
        raise problem(422, "api.bad_account", "Ce compte ne peut pas poser de questions (rôle auditeur seul)")
    return row


def _check_spaces(conn: Connection, account, space_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    unique = list(dict.fromkeys(space_ids))
    if unique:
        allowed = allowed_spaces(conn, account.id, frozenset(account.roles))
        if set(unique) - set(allowed):
            raise problem(
                422,
                "api.bad_scope",
                "Un espace choisi n'est pas accessible au compte de la clé (ou c'est un espace personnel)",
            )
    return unique


def _not_wider(conn: Connection, user: CurrentUser, account_id: uuid.UUID, spaces: list[uuid.UUID]) -> None:
    beyond = wider_than(conn, user.org_id, account_id, user.user_id, spaces)
    if beyond:
        raise problem(
            403,
            "api.account_wider",
            f"Ce compte lit {beyond} document{'s' if beyond > 1 else ''} que vous ne pouvez pas lire : "
            "une clé ne sert pas à contourner vos propres droits. "
            "Limitez les espaces ou demandez à ce compte de créer la clé.",
        )


def _plan(conn: Connection):
    return resolve_plan(conn, license_features(conn))


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z") if value else None


def _out(row, usage: dict[uuid.UUID, tuple[int, int]], spaces: dict[uuid.UUID, str]) -> dict:
    questions, searches = usage.get(row.id, (0, 0))
    return {
        "id": str(row.id),
        "name": row.name,
        "prefix": row.prefix,
        "account": {"id": str(row.account_id), "name": row.account_name, "active": row.account_status == "active"},
        "spaces": [{"id": str(s), "name": spaces.get(s)} for s in row.space_ids],
        "scopes": list(row.scopes),
        "created_at": _iso(row.created_at),
        "created_by": row.created_by_name,
        "expires_at": _iso(row.expires_at),
        "last_used_at": _iso(row.last_used_at),
        "revoked_at": _iso(row.revoked_at),
        "status": "revoked"
        if row.revoked_at
        else ("expired" if row.expires_at and row.expires_at <= datetime.now(UTC) else "active"),
        "usage_month": {"questions": questions, "searches": searches},
    }


KEYS_SQL = """SELECT k.*, u.display_name AS account_name, u.status::text AS account_status,
                     c.display_name AS created_by_name
              FROM api_keys k JOIN users u ON u.id = k.account_id LEFT JOIN users c ON c.id = k.created_by"""


def _listing(conn: Connection, where: str = "", params: dict | None = None) -> list[dict]:
    rows = conn.execute(
        text(f"{KEYS_SQL} {where} ORDER BY k.revoked_at IS NOT NULL, k.created_at DESC"), params or {}
    ).all()
    usage = {
        r.key_id: (r.questions, r.searches)
        for r in conn.execute(
            text("SELECT key_id, questions, searches FROM api_usage WHERE month = :m"), {"m": month_start()}
        )
    }
    spaces = {r.id: r.name for r in conn.execute(text("SELECT id, name FROM spaces"))}
    return [_out(r, usage, spaces) for r in rows]


@router.get("/admin/api-keys")
def list_keys(request: Request, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        plan = _plan(conn)
        usage = month_usage(conn, plan)
        items = _listing(conn, "WHERE k.revoked_at IS NULL OR k.revoked_at > now() - interval '90 days'")
    return {
        "base_url": public_base(request, state),
        "plan": {**plan.public(), "source": plan.source},
        "usage": {
            "used": usage.used,
            "limit": usage.limit,
            "remaining": usage.remaining,
            "resets_at": _iso(usage.resets_at),
            "warning": usage.used >= usage.limit * 0.8,
        },
        "active_keys": sum(1 for i in items if i["status"] == "active"),
        "items": items,
    }


@router.post("/admin/api-keys/reach")
def preview_reach(
    body: KeyScope, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Portée d'une clé avant sa création : espaces et nombre de documents lisibles (aucun titre)."""
    with state.db.org(user.org_id) as conn:
        account = _account(conn, body.account_id or user.user_id)
        spaces = _check_spaces(conn, account, body.space_ids)
        return {
            "account": {"id": str(account.id), "name": account.display_name},
            **reach(conn, user.org_id, account.id, account.roles, spaces),
            "beyond_yours": wider_than(conn, user.org_id, account.id, user.user_id, spaces),
        }


@router.post("/admin/api-keys", status_code=201)
def create_key(
    body: KeyIn,
    request: Request,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Nouvelle clé, montrée une seule fois (seul son hachage est gardé)."""
    token = new_key()
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended('urag.api.keys:' || :o, 0))"), {"o": str(user.org_id)}
        )
        plan = _plan(conn)
        active = conn.execute(
            text(
                "SELECT count(*) FROM api_keys WHERE revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now())"
            )
        ).scalar_one()
        if active >= plan.max_keys:
            raise problem(
                409,
                "api.key_limit",
                f"L'offre {plan.name} permet {plan.max_keys} clés actives : révoquez-en une d'abord",
            )
        account = _account(conn, body.account_id or user.user_id)
        spaces = _check_spaces(conn, account, body.space_ids)
        _not_wider(conn, user, account.id, spaces)
        expires = datetime.now(UTC) + timedelta(days=body.expires_in_days) if body.expires_in_days else None
        key_id = conn.execute(
            text("""INSERT INTO api_keys (org_id, name, token_hash, prefix, account_id, space_ids, scopes,
                                          created_by, expires_at)
                    VALUES (:o, :n, :h, :p, :a, CAST(:s AS uuid[]), CAST(:sc AS text[]), :u, :e) RETURNING id"""),
            {
                "o": user.org_id,
                "n": body.name.strip(),
                "h": key_hash(token),
                "p": token[:12],
                "a": account.id,
                "s": [str(s) for s in spaces],
                "sc": list(dict.fromkeys(body.scopes)),
                "u": user.user_id,
                "e": expires,
            },
        ).scalar_one()
        record(
            conn, user.org_id, "api.key.create", actor=user.user_id, target_type="api_key", target_id=str(key_id),
            details={"compte": str(account.id), "espaces": len(spaces), "permissions": sorted(set(body.scopes))},
        )  # fmt: skip
        item = _listing(conn, "WHERE k.id = :k", {"k": key_id})[0]
        portee = reach(conn, user.org_id, account.id, account.roles, spaces)
    return {**item, "key": token, "base_url": public_base(request, state), "reach": portee}


@router.patch("/admin/api-keys/{key_id}")
def update_key(
    key_id: uuid.UUID,
    body: KeyPatch,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        row = conn.execute(
            text("SELECT id, account_id FROM api_keys WHERE id = :k AND revoked_at IS NULL"), {"k": key_id}
        ).first()
        if row is None:
            raise problem(404, "api.key_not_found", "Clé introuvable ou révoquée")
        changes: dict = {}
        if body.name is not None:
            changes["name"] = body.name.strip()
        if body.scopes is not None:
            changes["scopes"] = list(dict.fromkeys(body.scopes))
        if body.space_ids is not None:
            account = _account(conn, row.account_id)
            checked = _check_spaces(conn, account, body.space_ids)
            _not_wider(conn, user, account.id, checked)
            changes["space_ids"] = [str(s) for s in checked]
        if changes:
            conn.execute(
                text("""UPDATE api_keys SET name = coalesce(:n, name),
                               scopes = coalesce(CAST(:sc AS text[]), scopes),
                               space_ids = coalesce(CAST(:s AS uuid[]), space_ids)
                        WHERE id = :k"""),
                {"k": key_id, "n": changes.get("name"), "sc": changes.get("scopes"), "s": changes.get("space_ids")},
            )
            record(
                conn, user.org_id, "api.key.update", actor=user.user_id, target_type="api_key", target_id=str(key_id),
                details={"champs": sorted(changes)},
            )  # fmt: skip
        return _listing(conn, "WHERE k.id = :k", {"k": key_id})[0]


@router.post("/admin/api-keys/{key_id}/rotate")
def rotate_key(
    key_id: uuid.UUID,
    request: Request,
    user: CurrentUser = Depends(require(*ORG_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Nouvelle valeur pour la même clé (nom, compte, espaces, permissions, consommation et conversations gardés) ;
    l'ancienne valeur est refusée dès l'appel suivant. Utile quand une clé a pu fuiter."""
    token = new_key()
    with state.db.org(user.org_id) as conn:
        done = conn.execute(
            text("""UPDATE api_keys SET token_hash = :h, prefix = :p, last_used_at = NULL
                    WHERE id = :k AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now())"""),
            {"k": key_id, "h": key_hash(token), "p": token[:12]},
        ).rowcount
        if not done:
            raise problem(404, "api.key_not_found", "Clé introuvable, révoquée ou expirée")
        record(conn, user.org_id, "api.key.rotate", actor=user.user_id, target_type="api_key", target_id=str(key_id))
        item = _listing(conn, "WHERE k.id = :k", {"k": key_id})[0]
    return {**item, "key": token, "base_url": public_base(request, state)}


@router.delete("/admin/api-keys/{key_id}", status_code=204)
def revoke_key(
    key_id: uuid.UUID, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Révocation immédiate : l'appel suivant avec cette clé est refusé."""
    with state.db.org(user.org_id) as conn:
        done = conn.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE id = :k AND revoked_at IS NULL"), {"k": key_id}
        ).rowcount
        if not done:
            raise problem(404, "api.key_not_found", "Clé introuvable ou déjà révoquée")
        record(conn, user.org_id, "api.key.revoke", actor=user.user_id, target_type="api_key", target_id=str(key_id))
    return Response(status_code=204)


# — offre de l'organisation —


class PlanIn(BaseModel):
    plan: Literal["gratuit", "particulier", "entreprise"] | None  # None : retour à la licence ou à Gratuit
    monthly_requests: int | None = Field(
        default=None, ge=LIMITS["monthly_requests"][0], le=LIMITS["monthly_requests"][1]
    )
    per_minute: int | None = Field(default=None, ge=LIMITS["per_minute"][0], le=LIMITS["per_minute"][1])
    max_keys: int | None = Field(default=None, ge=LIMITS["max_keys"][0], le=LIMITS["max_keys"][1])


@router.get("/admin/api/plan")
def get_plan(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        plan = _plan(conn)
    return {**plan.public(), "source": plan.source, "plans": [p.public() for p in PLANS.values()]}


@router.put("/admin/api/plan")
def set_plan(body: PlanIn, user: CurrentUser = Depends(require("super_admin")), state: AppState = Depends(get_state)):
    """Offre posée par le super-administrateur de l'installation (Archivexa pour l'hébergement) ; les valeurs
    sur devis ne valent que pour l'offre Entreprise."""
    custom = {k: v for k, v in body.model_dump().items() if k != "plan" and v is not None}
    if custom and body.plan != "entreprise":
        raise problem(422, "api.plan_custom", "Seule l'offre Entreprise accepte des quotas sur devis")
    with state.db.org(user.org_id) as conn:
        if body.plan is None:
            conn.execute(text("DELETE FROM settings WHERE key = :k"), {"k": PLAN_SETTING})
        else:
            conn.execute(
                text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                        ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                        updated_by = EXCLUDED.updated_by"""),
                {"o": user.org_id, "k": PLAN_SETTING, "v": _json({"plan": body.plan, **custom}), "u": user.user_id},
            )
        record(conn, user.org_id, "api.plan", actor=user.user_id, details={"offre": body.plan, **custom})
        plan = _plan(conn)
    return {**plan.public(), "source": plan.source}


def _json(value: dict) -> str:
    import json

    return json.dumps(value)
