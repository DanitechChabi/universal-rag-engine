"""Licence de l'installation (cahier des charges §17, ADR-0029)."""

from __future__ import annotations

import base64
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core.audit import record
from urag_core.licensing import LicenseError, LicenseState, state_from, vendor_public_key, verify

from ..deps import ORG_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["administration"])


# Sources comptées par la licence : les Drive personnels des utilisateurs n'en font pas partie (ADR-0032).
# Sources personnelles (Drive personnel, « Mes documents ») hors limite de la licence (ADR-0032, ADR-0038).
COUNTED_SOURCES = (
    "SELECT count(*) FROM sources WHERE NOT (kind = 'google_drive' AND config->>'mode' = 'personal')"
    " AND kind <> 'user_upload'"
)


def current_license(conn) -> LicenseState:
    row = conn.execute(
        text("SELECT payload FROM licenses WHERE status = 'active' ORDER BY activated_at DESC LIMIT 1")
    ).first()
    return state_from(row)


def check_limit(conn, what: str, adding: int = 1) -> None:
    """Refuse un ajout au-delà des limites de la licence (jamais l'usage de ce qui existe déjà)."""
    lic = current_license(conn)
    if what == "users":
        limit = lic.max_users
        used = conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()
        label = "utilisateurs actifs"
    else:
        limit = lic.max_sources
        used = conn.execute(text(COUNTED_SOURCES)).scalar_one()
        label = "sources"
    if limit is not None and used + adding > limit:
        raise problem(403, "license.limit", f"Limite de la licence atteinte : {limit} {label} au plus")


@router.get("/admin/license")
def license_status(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        lic = current_license(conn)
        users = conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()
        sources = conn.execute(text(COUNTED_SOURCES)).scalar_one()
        history = conn.execute(
            text("""SELECT license_id, license_type, activated_at, expires_at, status FROM licenses
                    ORDER BY activated_at DESC LIMIT 20""")
        ).all()
    return {
        **lic.__dict__,
        "usage": {"users": users, "sources": sources},
        "history": [dict(r._mapping) for r in history],
        "verifiable": (state.license_public_key or vendor_public_key()) is not None,
    }


class LicenseIn(BaseModel):
    document: str = Field(min_length=10, max_length=20_000, description="contenu du fichier de licence")


@router.post("/admin/license", status_code=201, dependencies=[Depends(desktop_only)])
def activate_license(
    body: LicenseIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    """Activation hors ligne : signature vérifiée localement ; la licence précédente est remplacée."""
    try:
        payload = verify(body.document, state.license_public_key or vendor_public_key())
    except LicenseError as e:
        raise problem(422, "license.invalid", str(e)) from None
    with state.db.org(user.org_id) as conn:
        org_name = conn.execute(text("SELECT name FROM organizations WHERE id = :o"), {"o": user.org_id}).scalar_one()
        if payload["organization"].strip().casefold() != org_name.strip().casefold():
            raise problem(422, "license.other_organization", f"Licence émise pour « {payload['organization']} »")
        if conn.execute(text("SELECT 1 FROM licenses WHERE license_id = :l"), {"l": payload["license_id"]}).first():
            raise problem(409, "license.exists", "Cette licence est déjà enregistrée")
        conn.execute(text("UPDATE licenses SET status = 'superseded' WHERE status = 'active'"))
        signature = base64.b64decode(json.loads(body.document)["signature"])
        conn.execute(
            text("""INSERT INTO licenses (org_id, license_id, license_type, payload, signature, expires_at,
                                          max_users, max_sources, features)
                    VALUES (:o, :l, :t, CAST(:p AS jsonb), :s, CAST(:e AS timestamptz), :mu, :ms, :f)"""),
            {
                "o": user.org_id,
                "l": payload["license_id"],
                "t": payload["license_type"],
                "p": json.dumps(payload),
                "s": signature,
                "e": payload.get("expires_at"),
                "mu": payload.get("max_users"),
                "ms": payload.get("max_sources"),
                "f": list(payload.get("features") or []),
            },
        )
        record(
            conn,
            user.org_id,
            "license.activate",
            actor=user.user_id,
            details={"licence": payload["license_id"], "type": payload["license_type"]},
        )
    return {"license_id": payload["license_id"]}
