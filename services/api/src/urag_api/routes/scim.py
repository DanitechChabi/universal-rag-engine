# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Provisionnement SCIM 2.0 (RFC 7643, RFC 7644) : l'annuaire de l'entreprise crée, tient à jour et désactive
les comptes et les groupes (ADR-0064, docs/ENTREPRISE.md).

Authentification : jeton porteur propre à l'organisation, dont seul le hachage SHA-256 est gardé. Limites voulues :
aucun rôle ni mot de passe par SCIM ; jamais le dernier administrateur actif désactivé ; un groupe créé dans
Ragoria n'est touché que s'il est réclamé par un ``POST`` du même nom.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from urag_core.audit import record

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from .license import check_limit

router = APIRouter(tags=["scim"])

BASE = "/scim/v2"
MEDIA = "application/scim+json"
USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
LIST_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
ERROR_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:Error"
PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
MAX_RESULTS = 100
TOKEN_PREFIX = "scim_"  # noqa: S105 — préfixe public du jeton, pas un secret
TOUCH_EVERY = timedelta(minutes=1)
_FILTER = re.compile(r'^\s*([A-Za-z.]+)\s+eq\s+"((?:[^"\\]|\\.){0,500})"\s*$', re.IGNORECASE)


class ScimError(Exception):
    """Erreur au format SCIM (RFC 7644 §3.12)."""

    def __init__(self, status: int, detail: str, scim_type: str | None = None) -> None:
        super().__init__(detail)
        self.status, self.detail, self.scim_type = status, detail, scim_type


def scim_error_response(exc: ScimError) -> JSONResponse:
    body: dict[str, Any] = {"schemas": [ERROR_SCHEMA], "status": str(exc.status), "detail": exc.detail}
    if exc.scim_type:
        body["scimType"] = exc.scim_type
    return JSONResponse(body, status_code=exc.status, media_type=MEDIA)


def _out(body: dict, status: int = 200, location: str | None = None) -> JSONResponse:
    headers = {"Location": location} if location else None
    return JSONResponse(body, status_code=status, media_type=MEDIA, headers=headers)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class Scim:
    """Organisation authentifiée par son jeton SCIM."""

    def __init__(self, org_id: uuid.UUID, token_id: uuid.UUID, base_url: str) -> None:
        self.org_id, self.token_id, self.base_url = org_id, token_id, base_url


def scim_auth(request: Request, state: AppState = Depends(get_state)) -> Scim:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip().startswith(TOKEN_PREFIX) or len(token) > 200:
        raise ScimError(401, "Jeton SCIM absent ou invalide")
    with state.db.anonymous() as conn:
        row = conn.execute(
            text("SELECT org_id, token_id FROM urag_scim_org(:h)"), {"h": token_hash(token.strip())}
        ).first()
    if row is None:
        raise ScimError(401, "Jeton SCIM absent ou invalide")
    with state.db.org(row.org_id) as conn:
        conn.execute(
            text("""UPDATE scim_tokens SET last_used_at = now()
                    WHERE id = :t AND (last_used_at IS NULL OR last_used_at < now() - :d)"""),
            {"t": row.token_id, "d": TOUCH_EVERY},
        )
    base = (state.settings.public_url or str(request.base_url)).rstrip("/")
    return Scim(row.org_id, row.token_id, f"{base}/api/v1{BASE}")


# — représentations —


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z") if value else None


USER_COLUMNS = """u.id, u.login, u.display_name, u.email, u.status::text AS status, u.external_id,
                  u.created_at, u.updated_at"""


def _user(s: Scim, r) -> dict:
    return {
        "schemas": [USER_SCHEMA],
        "id": str(r.id),
        **({"externalId": r.external_id} if r.external_id else {}),
        "userName": r.login,
        "displayName": r.display_name,
        "name": {"formatted": r.display_name},
        "emails": [{"value": r.email, "type": "work", "primary": True}] if r.email else [],
        "active": r.status == "active",
        "meta": {
            "resourceType": "User",
            "created": _iso(r.created_at),
            "lastModified": _iso(r.updated_at),
            "location": f"{s.base_url}/Users/{r.id}",
        },
    }


def _group(s: Scim, conn, r, members: bool = True) -> dict:
    body: dict[str, Any] = {
        "schemas": [GROUP_SCHEMA],
        "id": str(r.id),
        **({"externalId": r.external_id} if r.external_id else {}),
        "displayName": r.name,
        "meta": {
            "resourceType": "Group",
            "created": _iso(r.created_at),
            "lastModified": _iso(r.created_at),
            "location": f"{s.base_url}/Groups/{r.id}",
        },
    }
    if members:
        rows = conn.execute(
            text("""SELECT u.id, u.display_name FROM group_members m JOIN users u ON u.id = m.user_id
                    WHERE m.group_id = :g AND u.deprovisioned_at IS NULL ORDER BY u.display_name"""),
            {"g": r.id},
        ).all()
        body["members"] = [
            {"value": str(m.id), "display": m.display_name, "$ref": f"{s.base_url}/Users/{m.id}"} for m in rows
        ]
    return body


def _list(items: list[dict], total: int, start: int) -> dict:
    return {
        "schemas": [LIST_SCHEMA],
        "totalResults": total,
        "startIndex": start,
        "itemsPerPage": len(items),
        "Resources": items,
    }


def _filter(value: str | None, allowed: dict[str, str]) -> tuple[str, dict]:
    """Filtre ``attribut eq "valeur"`` (RFC 7644 §3.4.2.2), seulement sur les attributs prévus."""
    if not value:
        return "", {}
    m = _FILTER.match(value)
    attribute = m.group(1).lower() if m else ""
    if not m or attribute not in allowed:
        raise ScimError(400, 'Filtre non pris en charge (attribut eq "valeur" seulement)', "invalidFilter")
    return f" AND {allowed[attribute]}", {"f": m.group(2).replace('\\"', '"').replace("\\\\", "\\")}


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as e:
        raise ScimError(404, "Ressource introuvable") from e


MAX_BODY = 5 * 1024 * 1024


async def scim_body(request: Request, _: Scim = Depends(scim_auth)) -> dict:
    """Corps de la requête, lu après le contrôle du jeton. Seule cette lecture est asynchrone : le travail en base se
    fait dans un fil à part, sinon un annuaire qui envoie mille comptes figerait Ragoria pour tout le monde."""
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise ScimError(413, "Requête trop volumineuse", "tooMany")
    try:
        body = json.loads(bytes(raw))
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise ScimError(400, "Corps JSON attendu", "invalidSyntax")
    return body


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    raise ScimError(400, "Valeur booléenne attendue pour active", "invalidValue")


def _text(value: Any, field: str, low: int, high: int) -> str:
    if not isinstance(value, str) or not low <= len(value.strip()) <= high:
        raise ScimError(400, f"{field} invalide", "invalidValue")
    return value.strip()


def _email(value: Any) -> str | None:
    if not isinstance(value, list):
        return None
    chosen = next((e for e in value if isinstance(e, dict) and e.get("primary")), None)
    chosen = chosen or next((e for e in value if isinstance(e, dict) and e.get("value")), None)
    email = chosen.get("value") if chosen else None
    return str(email).strip()[:320] if isinstance(email, str) and "@" in email else None


def _name(attrs: dict) -> str | None:
    if isinstance(attrs.get("displayName"), str) and attrs["displayName"].strip():
        return attrs["displayName"].strip()[:200]
    name = attrs.get("name")
    if isinstance(name, dict):
        if isinstance(name.get("formatted"), str) and name["formatted"].strip():
            return name["formatted"].strip()[:200]
        joined = " ".join(str(name[k]).strip() for k in ("givenName", "familyName") if name.get(k))
        if joined:
            return joined[:200]
    return None


# — utilisateurs —


def _user_row(conn, user_id: uuid.UUID):
    row = conn.execute(
        text(f"SELECT {USER_COLUMNS} FROM users u WHERE u.id = :u AND u.deprovisioned_at IS NULL"), {"u": user_id}
    ).first()
    if row is None:
        raise ScimError(404, "Utilisateur introuvable")
    return row


def _guard_last_admin(conn, user_id: uuid.UUID) -> None:
    """Un jeton SCIM ne peut pas fermer l'organisation à ses administrateurs."""
    admin = conn.execute(
        text("SELECT 1 FROM user_roles WHERE user_id = :u AND role IN ('org_admin', 'super_admin')"), {"u": user_id}
    ).first()
    if admin is None:
        return
    others = conn.execute(
        text("""SELECT count(*) FROM users u WHERE u.id <> :u AND u.status = 'active'
                AND EXISTS (SELECT 1 FROM user_roles r WHERE r.user_id = u.id AND r.role = 'org_admin')"""),
        {"u": user_id},
    ).scalar_one()
    if others == 0:
        raise ScimError(
            409, "Dernier administrateur actif : il ne peut pas être désactivé par l'annuaire", "mutability"
        )


def _set_active(conn, s: Scim, user_id: uuid.UUID, active: bool, was: bool) -> None:
    if active == was:
        return
    if active:
        try:
            check_limit(conn, "users")
        except HTTPException as e:  # limite de la licence
            raise ScimError(403, "Limite de la licence atteinte : compte non réactivé") from e
        conn.execute(text("UPDATE users SET status = 'active' WHERE id = :u"), {"u": user_id})
    else:
        _guard_last_admin(conn, user_id)
        conn.execute(text("UPDATE users SET status = 'disabled' WHERE id = :u"), {"u": user_id})
        conn.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u AND revoked_at IS NULL"), {"u": user_id}
        )


def _apply_user(conn, s: Scim, row, changes: dict) -> list[str]:
    """Applique des changements (clés : login, display_name, email, external_id, active) ; renvoie les champs."""
    changed = []
    columns = {"login": row.login, "display_name": row.display_name, "email": row.email, "external_id": row.external_id}
    updates = {k: v for k, v in changes.items() if k in columns and v != columns[k]}
    if updates:
        sets = ", ".join(f"{k} = :{k}" for k in updates)
        try:
            with conn.begin_nested():
                conn.execute(
                    text(f"UPDATE users SET {sets}, managed_by = 'scim', updated_at = now() WHERE id = :u"),
                    {**updates, "u": row.id},
                )
        except IntegrityError as e:
            raise ScimError(409, "userName ou externalId déjà utilisé", "uniqueness") from e
        changed += sorted(updates)
    if "active" in changes:
        before = row.status == "active"
        _set_active(conn, s, row.id, changes["active"], before)
        if changes["active"] != before:
            changed.append("active")
            conn.execute(text("UPDATE users SET updated_at = now() WHERE id = :u"), {"u": row.id})
    return changed


def _user_changes(attrs: dict, full: bool) -> dict:
    """Attributs SCIM → colonnes. ``full`` (PUT, POST) : les attributs absents sont remis à vide."""
    out: dict[str, Any] = {}
    if "userName" in attrs or full:
        out["login"] = _text(attrs.get("userName"), "userName", 2, 120)
    name = _name(attrs)
    if name is not None:
        out["display_name"] = name
    if "emails" in attrs or full:
        out["email"] = _email(attrs.get("emails"))
    if "externalId" in attrs or full:
        ext = attrs.get("externalId")
        out["external_id"] = str(ext).strip()[:255] or None if ext is not None else None
    if "active" in attrs:
        out["active"] = _bool(attrs["active"])
    return out


@router.get(f"{BASE}/Users")
def list_users(
    filter: str | None = Query(default=None, max_length=600),
    startIndex: int = Query(default=1, ge=1),  # noqa: N803 — noms imposés par la RFC 7644
    count: int = Query(default=MAX_RESULTS, ge=0),
    s: Scim = Depends(scim_auth),
    state: AppState = Depends(get_state),
):
    where, params = _filter(
        filter,
        {
            "username": "lower(u.login) = lower(:f)",
            "externalid": "u.external_id = :f",
            "emails.value": "lower(u.email) = lower(:f)",
            "emails": "lower(u.email) = lower(:f)",
            "id": "u.id::text = :f",
        },
    )
    count = min(count, MAX_RESULTS)
    with state.db.org(s.org_id) as conn:
        base = f"FROM users u WHERE u.deprovisioned_at IS NULL{where}"
        total = conn.execute(text(f"SELECT count(*) {base}"), params).scalar_one()
        rows = conn.execute(
            text(f"SELECT {USER_COLUMNS} {base} ORDER BY u.created_at, u.id OFFSET :o LIMIT :n"),
            {**params, "o": startIndex - 1, "n": count},
        ).all()
    return _out(_list([_user(s, r) for r in rows], total, startIndex))


@router.get(BASE + "/Users/{user_id}")
def get_user(user_id: str, s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)):
    with state.db.org(s.org_id) as conn:
        return _out(_user(s, _user_row(conn, _uuid(user_id))))


@router.post(f"{BASE}/Users")
def create_user(attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)):
    changes = _user_changes(attrs, full=True)
    active = changes.pop("active", True)
    with state.db.org(s.org_id) as conn:
        existing = conn.execute(
            text(f"SELECT {USER_COLUMNS}, u.deprovisioned_at FROM users u WHERE lower(u.login) = lower(:l) FOR UPDATE"),
            {"l": changes["login"]},
        ).first()
        if existing is not None and existing.deprovisioned_at is None:
            raise ScimError(409, "Ce userName existe déjà", "uniqueness")
        if existing is not None:
            # Retiré auparavant, provisionné de nouveau : le même compte revient (historique conservé).
            conn.execute(text("UPDATE users SET deprovisioned_at = NULL WHERE id = :u"), {"u": existing.id})
            changes.setdefault("display_name", existing.display_name)
            _apply_user(conn, s, existing, {**changes, "active": active})
            user_id, action = existing.id, "scim.user.update"
        else:
            if active:
                try:
                    check_limit(conn, "users")
                except HTTPException as e:
                    raise ScimError(403, "Limite de la licence atteinte : compte non créé") from e
            try:
                with conn.begin_nested():
                    user_id = conn.execute(
                        text("""INSERT INTO users (org_id, login, display_name, email, external_id, managed_by, status)
                                VALUES (:o, :l, :d, :e, :x, 'scim', CAST(:st AS account_status)) RETURNING id"""),
                        {
                            "o": s.org_id,
                            "l": changes["login"],
                            "d": changes.get("display_name") or changes["login"],
                            "e": changes.get("email"),
                            "x": changes.get("external_id"),
                            "st": "active" if active else "disabled",
                        },
                    ).scalar_one()
            except IntegrityError as e:
                raise ScimError(409, "userName ou externalId déjà utilisé", "uniqueness") from e
            conn.execute(
                text("INSERT INTO user_roles (org_id, user_id, role) VALUES (:o, :u, 'user')"),
                {"o": s.org_id, "u": user_id},
            )
            action = "scim.user.create"
        record(conn, s.org_id, action, target_type="user", target_id=str(user_id),
               details={"via": "scim", "actif": active})  # fmt: skip
        body = _user(s, _user_row(conn, user_id))
    return _out(body, 201, body["meta"]["location"])


@router.put(BASE + "/Users/{user_id}")
def replace_user(
    user_id: str, attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)
):
    changes = _user_changes(attrs, full=True)
    with state.db.org(s.org_id) as conn:
        row = _user_row(conn, _uuid(user_id))
        changed = _apply_user(conn, s, row, changes)
        _audit_update(conn, s, row.id, changed)
        return _out(_user(s, _user_row(conn, row.id)))


_EMAIL_PATH = re.compile(r'^emails(\[type eq "[a-z]+"\])?(\.value)?$', re.IGNORECASE)


def _patch_user_changes(operations: Any) -> dict:
    """Opérations PATCH (RFC 7644 §3.5.2) → changements ; formes d'Entra ID et d'Okta acceptées."""
    if not isinstance(operations, list) or not operations:
        raise ScimError(400, "Operations attendues", "invalidSyntax")
    out: dict[str, Any] = {}
    for op in operations:
        if not isinstance(op, dict):
            raise ScimError(400, "Opération invalide", "invalidSyntax")
        kind = str(op.get("op", "")).lower()
        if kind not in ("add", "replace", "remove"):
            raise ScimError(400, "Opération inconnue", "invalidSyntax")
        path = op.get("path")
        value = op.get("value")
        if path is None:
            if kind == "remove" or not isinstance(value, dict):
                raise ScimError(400, "Chemin requis", "noTarget")
            out |= _user_changes(value, full=False)
            continue
        path = str(path).strip()
        lowered = path.lower()
        if kind == "remove":
            if lowered == "externalid":
                out["external_id"] = None
            elif _EMAIL_PATH.match(path):
                out["email"] = None
            continue  # autres retraits : sans objet (nom, userName obligatoires)
        if lowered == "active":
            out["active"] = _bool(value)
        elif lowered == "username":
            out["login"] = _text(value, "userName", 2, 120)
        elif lowered == "displayname":
            out["display_name"] = _text(value, "displayName", 1, 200)
        elif lowered in ("name.formatted",):
            out["display_name"] = _text(value, "name", 1, 200)
        elif lowered == "externalid":
            out["external_id"] = str(value).strip()[:255] or None if value is not None else None
        elif _EMAIL_PATH.match(path):
            out["email"] = _email(value) if isinstance(value, list) else (
                str(value).strip()[:320] if isinstance(value, str) and "@" in value else None
            )  # fmt: skip
        # Autres attributs (name.givenName, title…) : ignorés, comme le permet la RFC pour ce qui n'est pas géré.
    return out


@router.patch(BASE + "/Users/{user_id}")
def patch_user(
    user_id: str, attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)
):
    body = attrs
    changes = _patch_user_changes(body.get("Operations"))
    with state.db.org(s.org_id) as conn:
        row = _user_row(conn, _uuid(user_id))
        changed = _apply_user(conn, s, row, changes)
        _audit_update(conn, s, row.id, changed)
        return _out(_user(s, _user_row(conn, row.id)))


def _audit_update(conn, s: Scim, user_id, changed: list[str]) -> None:
    if not changed:
        return
    action = "scim.user.disable" if changed == ["active"] else "scim.user.update"
    record(conn, s.org_id, action, target_type="user", target_id=str(user_id),
           details={"via": "scim", "champs": changed})  # fmt: skip


@router.delete(BASE + "/Users/{user_id}", status_code=204)
def delete_user(user_id: str, s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)):
    with state.db.org(s.org_id) as conn:
        row = _user_row(conn, _uuid(user_id))
        _set_active(conn, s, row.id, False, row.status == "active")
        conn.execute(
            text("UPDATE users SET deprovisioned_at = now(), managed_by = 'scim', updated_at = now() WHERE id = :u"),
            {"u": row.id},
        )
        conn.execute(text("DELETE FROM user_identities WHERE user_id = :u"), {"u": row.id})
        record(conn, s.org_id, "scim.user.delete", target_type="user", target_id=str(row.id), details={"via": "scim"})
    return Response(status_code=204)


# — groupes —

GROUP_COLUMNS = "g.id, g.name, g.external_id, g.created_at"


def _group_row(conn, group_id: uuid.UUID):
    row = conn.execute(
        text(f"SELECT {GROUP_COLUMNS} FROM groups g WHERE g.id = :g AND g.managed_by = 'scim'"), {"g": group_id}
    ).first()
    if row is None:
        raise ScimError(404, "Groupe introuvable")
    return row


def _member_ids(value: Any) -> list[uuid.UUID]:
    items = value if isinstance(value, list) else [value] if isinstance(value, dict) else []
    out = []
    for item in items:
        raw = item.get("value") if isinstance(item, dict) else None
        try:
            out.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    return out


def _add_members(conn, s: Scim, group_id, ids: list[uuid.UUID]) -> int:
    added = 0
    for uid in dict.fromkeys(ids):
        known = conn.execute(text("SELECT 1 FROM users WHERE id = :u AND deprovisioned_at IS NULL"), {"u": uid}).first()
        if known is None:
            continue  # personne pas (encore) provisionnée : ignorée, l'annuaire la renverra
        added += conn.execute(
            text("""INSERT INTO group_members (org_id, group_id, user_id) VALUES (:o, :g, :u)
                    ON CONFLICT DO NOTHING"""),
            {"o": s.org_id, "g": group_id, "u": uid},
        ).rowcount
    return added


def _remove_members(conn, group_id, ids: list[uuid.UUID] | None) -> int:
    if ids is None:
        return conn.execute(text("DELETE FROM group_members WHERE group_id = :g"), {"g": group_id}).rowcount
    removed = 0
    for uid in ids:
        removed += conn.execute(
            text("DELETE FROM group_members WHERE group_id = :g AND user_id = :u"), {"g": group_id, "u": uid}
        ).rowcount
    return removed


def _rename_group(conn, group_id, name: str) -> None:
    try:
        with conn.begin_nested():
            conn.execute(text("UPDATE groups SET name = :n WHERE id = :g"), {"n": name, "g": group_id})
    except IntegrityError as e:
        raise ScimError(409, "Un groupe porte déjà ce nom", "uniqueness") from e


@router.get(f"{BASE}/Groups")
def list_groups(
    filter: str | None = Query(default=None, max_length=600),
    startIndex: int = Query(default=1, ge=1),  # noqa: N803
    count: int = Query(default=MAX_RESULTS, ge=0),
    excludedAttributes: str | None = Query(default=None, max_length=200),  # noqa: N803
    s: Scim = Depends(scim_auth),
    state: AppState = Depends(get_state),
):
    where, params = _filter(
        filter,
        {"displayname": "lower(g.name) = lower(:f)", "externalid": "g.external_id = :f", "id": "g.id::text = :f"},
    )
    members = "members" not in (excludedAttributes or "").lower()
    count = min(count, MAX_RESULTS)
    with state.db.org(s.org_id) as conn:
        base = f"FROM groups g WHERE g.managed_by = 'scim'{where}"
        total = conn.execute(text(f"SELECT count(*) {base}"), params).scalar_one()
        rows = conn.execute(
            text(f"SELECT {GROUP_COLUMNS} {base} ORDER BY g.created_at, g.id OFFSET :o LIMIT :n"),
            {**params, "o": startIndex - 1, "n": count},
        ).all()
        items = [_group(s, conn, r, members) for r in rows]
    return _out(_list(items, total, startIndex))


@router.get(BASE + "/Groups/{group_id}")
def get_group(
    group_id: str,
    excludedAttributes: str | None = Query(default=None, max_length=200),  # noqa: N803
    s: Scim = Depends(scim_auth),
    state: AppState = Depends(get_state),
):
    with state.db.org(s.org_id) as conn:
        row = _group_row(conn, _uuid(group_id))
        return _out(_group(s, conn, row, "members" not in (excludedAttributes or "").lower()))


@router.post(f"{BASE}/Groups")
def create_group(attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)):
    name = _text(attrs.get("displayName"), "displayName", 1, 200)
    ext = str(attrs["externalId"]).strip()[:255] or None if attrs.get("externalId") is not None else None
    with state.db.org(s.org_id) as conn:
        existing = conn.execute(
            text("SELECT id, managed_by FROM groups WHERE lower(name) = lower(:n) FOR UPDATE"), {"n": name}
        ).first()
        if existing is not None and existing.managed_by == "scim":
            raise ScimError(409, "Ce groupe existe déjà", "uniqueness")
        try:
            with conn.begin_nested():
                if existing is not None:
                    # Groupe créé dans Ragoria, réclamé par l'annuaire : il devient géré par l'annuaire (tracé).
                    conn.execute(
                        text("UPDATE groups SET managed_by = 'scim', external_id = :x WHERE id = :g"),
                        {"x": ext, "g": existing.id},
                    )
                    group_id, claimed = existing.id, True
                else:
                    group_id = conn.execute(
                        text("""INSERT INTO groups (org_id, name, external_id, managed_by)
                                VALUES (:o, :n, :x, 'scim') RETURNING id"""),
                        {"o": s.org_id, "n": name, "x": ext},
                    ).scalar_one()
                    claimed = False
        except IntegrityError as e:
            raise ScimError(409, "externalId déjà utilisé", "uniqueness") from e
        if "members" in attrs:
            if claimed:
                _remove_members(conn, group_id, None)
            _add_members(conn, s, group_id, _member_ids(attrs.get("members")))
        record(conn, s.org_id, "scim.group.create", target_type="group", target_id=str(group_id),
               details={"via": "scim", "reclame": claimed})  # fmt: skip
        body = _group(s, conn, _group_row(conn, group_id))
    return _out(body, 201, body["meta"]["location"])


@router.put(BASE + "/Groups/{group_id}")
def replace_group(
    group_id: str, attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)
):
    name = _text(attrs.get("displayName"), "displayName", 1, 200)
    with state.db.org(s.org_id) as conn:
        row = _group_row(conn, _uuid(group_id))
        if name != row.name:
            _rename_group(conn, row.id, name)
        _remove_members(conn, row.id, None)
        _add_members(conn, s, row.id, _member_ids(attrs.get("members")))
        record(conn, s.org_id, "scim.group.update", target_type="group", target_id=str(row.id),
               details={"via": "scim", "remplacement": True})  # fmt: skip
        return _out(_group(s, conn, _group_row(conn, row.id)))


_MEMBER_FILTER = re.compile(r'^members\[value eq "([^"]+)"\]$', re.IGNORECASE)


@router.patch(BASE + "/Groups/{group_id}")
def patch_group(
    group_id: str, attrs: dict = Depends(scim_body), s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)
):
    body = attrs
    operations = body.get("Operations")
    if not isinstance(operations, list) or not operations:
        raise ScimError(400, "Operations attendues", "invalidSyntax")
    added = removed = 0
    renamed = False
    with state.db.org(s.org_id) as conn:
        row = _group_row(conn, _uuid(group_id))
        for op in operations:
            if not isinstance(op, dict):
                raise ScimError(400, "Opération invalide", "invalidSyntax")
            kind = str(op.get("op", "")).lower()
            path = str(op.get("path") or "").strip()
            value = op.get("value")
            single = _MEMBER_FILTER.match(path)
            if kind not in ("add", "replace", "remove"):
                raise ScimError(400, "Opération inconnue", "invalidSyntax")
            if not path and isinstance(value, dict):
                if "displayName" in value:
                    _rename_group(conn, row.id, _text(value["displayName"], "displayName", 1, 200))
                    renamed = True
                if "members" in value:
                    if kind == "replace":
                        removed += _remove_members(conn, row.id, None)
                    added += _add_members(conn, s, row.id, _member_ids(value["members"]))
                if "externalId" in value:
                    ext = value["externalId"]
                    conn.execute(
                        text("UPDATE groups SET external_id = :x WHERE id = :g"),
                        {"x": str(ext).strip()[:255] or None if ext is not None else None, "g": row.id},
                    )
            elif path.lower() == "displayname":
                _rename_group(conn, row.id, _text(value, "displayName", 1, 200))
                renamed = True
            elif path.lower() == "externalid":
                conn.execute(
                    text("UPDATE groups SET external_id = :x WHERE id = :g"),
                    {"x": None if kind == "remove" or value is None else str(value).strip()[:255], "g": row.id},
                )
            elif single and kind == "remove":
                removed += _remove_members(conn, row.id, _member_ids({"value": single.group(1)}))
            elif path.lower() == "members":
                if kind == "remove":
                    removed += _remove_members(conn, row.id, _member_ids(value) if value is not None else None)
                else:
                    if kind == "replace":
                        removed += _remove_members(conn, row.id, None)
                    added += _add_members(conn, s, row.id, _member_ids(value))
            else:
                raise ScimError(400, "Chemin non pris en charge", "invalidPath")
        record(conn, s.org_id, "scim.group.update", target_type="group", target_id=str(row.id),
               details={"via": "scim", "ajouts": added, "retraits": removed, "renomme": renamed})  # fmt: skip
        return _out(_group(s, conn, _group_row(conn, row.id)))


@router.delete(BASE + "/Groups/{group_id}", status_code=204)
def delete_group(group_id: str, s: Scim = Depends(scim_auth), state: AppState = Depends(get_state)):
    """Le groupe, ses membres et les accès qu'il donnait disparaissent ensemble (comme dans l'administration)."""
    with state.db.org(s.org_id) as conn:
        row = _group_row(conn, _uuid(group_id))
        for table in ("space_grants", "agent_grants"):
            conn.execute(
                text(f"DELETE FROM {table} WHERE principal_type = 'group' AND principal_id = :g"), {"g": row.id}
            )
        conn.execute(text("DELETE FROM groups WHERE id = :g"), {"g": row.id})
        record(conn, s.org_id, "scim.group.delete", target_type="group", target_id=str(row.id), details={"via": "scim"})
    return Response(status_code=204)


# — découverte (RFC 7644 §4) —


@router.get(f"{BASE}/ServiceProviderConfig")
def service_provider_config(s: Scim = Depends(scim_auth)):
    return _out(
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
            "patch": {"supported": True},
            "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
            "filter": {"supported": True, "maxResults": MAX_RESULTS},
            "changePassword": {"supported": False},
            "sort": {"supported": False},
            "etag": {"supported": False},
            "authenticationSchemes": [
                {
                    "type": "oauthbearertoken",
                    "name": "Jeton porteur",
                    "description": "Jeton SCIM généré dans l'administration de Ragoria",
                    "primary": True,
                }
            ],
            "meta": {"resourceType": "ServiceProviderConfig", "location": f"{s.base_url}/ServiceProviderConfig"},
        }
    )


def _resource_types(s: Scim) -> list[dict]:
    return [
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"],
            "id": name,
            "name": name,
            "endpoint": f"/{name}s",
            "schema": schema,
            "meta": {"resourceType": "ResourceType", "location": f"{s.base_url}/ResourceTypes/{name}"},
        }
        for name, schema in (("User", USER_SCHEMA), ("Group", GROUP_SCHEMA))
    ]


@router.get(f"{BASE}/ResourceTypes")
def resource_types(s: Scim = Depends(scim_auth)):
    items = _resource_types(s)
    return _out(_list(items, len(items), 1))


def _attr(name: str, kind: str = "string", **extra) -> dict:
    return {
        "name": name,
        "type": kind,
        "multiValued": False,
        "required": False,
        "caseExact": False,
        "mutability": "readWrite",
        "returned": "default",
        "uniqueness": "none",
        **extra,
    }


@router.get(f"{BASE}/Schemas")
def schemas(s: Scim = Depends(scim_auth)):
    items = [
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:Schema"],
            "id": USER_SCHEMA,
            "name": "User",
            "attributes": [
                _attr("userName", required=True, uniqueness="server"),
                _attr("displayName"),
                _attr("name", "complex", subAttributes=[_attr("formatted"), _attr("givenName"), _attr("familyName")]),
                _attr(
                    "emails",
                    "complex",
                    multiValued=True,
                    subAttributes=[_attr("value"), _attr("type"), _attr("primary", "boolean")],
                ),  # fmt: skip
                _attr("active", "boolean"),
            ],
            "meta": {"resourceType": "Schema", "location": f"{s.base_url}/Schemas/{USER_SCHEMA}"},
        },
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:Schema"],
            "id": GROUP_SCHEMA,
            "name": "Group",
            "attributes": [
                _attr("displayName", required=True, uniqueness="server"),
                _attr("members", "complex", multiValued=True, subAttributes=[_attr("value"), _attr("display")]),
            ],
            "meta": {"resourceType": "Schema", "location": f"{s.base_url}/Schemas/{GROUP_SCHEMA}"},
        },
    ]
    return _out(_list(items, len(items), 1))


# — administration du jeton —


def _base_url(request: Request, state: AppState) -> str:
    return f"{(state.settings.public_url or str(request.base_url)).rstrip('/')}/api/v1{BASE}"


@router.get("/admin/scim")
def scim_status(
    request: Request, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        token = conn.execute(
            text("""SELECT t.prefix, t.created_at, t.last_used_at, u.display_name AS created_by
                    FROM scim_tokens t LEFT JOIN users u ON u.id = t.created_by
                    WHERE t.revoked_at IS NULL"""),
        ).first()
        users = conn.execute(
            text("SELECT count(*) FROM users WHERE managed_by = 'scim' AND deprovisioned_at IS NULL")
        ).scalar_one()
        groups = conn.execute(text("SELECT count(*) FROM groups WHERE managed_by = 'scim'")).scalar_one()
    return {
        "enabled": token is not None,
        "base_url": _base_url(request, state),
        "token": {
            "prefix": token.prefix,
            "created_at": _iso(token.created_at),
            "last_used_at": _iso(token.last_used_at),
            "created_by": token.created_by,
        }
        if token
        else None,
        "managed": {"users": users, "groups": groups},
    }


@router.post("/admin/scim/token", status_code=201)
def create_token(
    request: Request, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Nouveau jeton, montré une seule fois ; l'ancien est révoqué dans la même transaction."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    with state.db.org(user.org_id) as conn:
        replaced = conn.execute(text("UPDATE scim_tokens SET revoked_at = now() WHERE revoked_at IS NULL")).rowcount
        conn.execute(
            text("""INSERT INTO scim_tokens (org_id, token_hash, prefix, created_by) VALUES (:o, :h, :p, :u)"""),
            {"o": user.org_id, "h": token_hash(token), "p": token[:12], "u": user.user_id},
        )
        record(conn, user.org_id, "scim.token.create", actor=user.user_id, details={"remplace": bool(replaced)})
    return {"token": token, "prefix": token[:12], "base_url": _base_url(request, state)}


@router.delete("/admin/scim/token", status_code=204)
def revoke_token(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        revoked = conn.execute(text("UPDATE scim_tokens SET revoked_at = now() WHERE revoked_at IS NULL")).rowcount
        if not revoked:
            raise problem(404, "scim.no_token", "Aucun jeton SCIM actif")
        record(conn, user.org_id, "scim.token.revoke", actor=user.user_id)
    return Response(status_code=204)
