# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Consultation du journal d'audit (cahier des charges §10.7 « gestion des journaux », §12.5).

Réservée aux auditeurs et aux administrateurs de l'organisation (docs/SECURITY.md §7) ; filtres,
pagination et export CSV. Le journal ne contient ni extrait de document ni secret ; le texte des
questions n'y figure que si l'organisation l'a choisi (décision Q5). Chaque export est lui-même
journalisé.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import text
from urag_core.audit import record

from ..deps import CurrentUser, get_state, require
from ..state import AppState

router = APIRouter(tags=["administration"])
AUDIT_READERS = ("auditor", "org_admin")
MAX_EXPORT = 50_000


def _query(conn, action, outcome, actor, start, end, limit, offset):
    where = ["TRUE"]
    params: dict = {"limit": limit, "offset": offset}
    if action:
        where.append("a.action LIKE :action ESCAPE '\\'")
        params["action"] = action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    if outcome:
        where.append("a.outcome = :outcome")
        params["outcome"] = outcome
    if actor:
        where.append("a.actor_user_id = :actor")
        params["actor"] = actor
    if start:
        where.append("a.created_at >= :start")
        params["start"] = datetime.combine(start, time.min)
    if end:
        where.append("a.created_at < :end")
        params["end"] = datetime.combine(end + timedelta(days=1), time.min)
    clause = " AND ".join(where)
    total = conn.execute(text(f"SELECT count(*) FROM audit_log a WHERE {clause}"), params).scalar_one()  # noqa: S608
    rows = conn.execute(
        text(f"""
        SELECT a.id, a.created_at, a.action, a.outcome, a.target_type, a.target_id, host(a.ip) AS ip, a.details,
               a.actor_user_id, u.login AS actor_login, u.display_name AS actor_name
        FROM audit_log a LEFT JOIN users u ON u.id = a.actor_user_id
        WHERE {clause} ORDER BY a.created_at DESC, a.id DESC LIMIT :limit OFFSET :offset"""),  # noqa: S608
        params,
    ).all()
    return total, rows


def _item(r) -> dict:
    return {
        "id": r.id,
        "at": r.created_at,
        "action": r.action,
        "outcome": r.outcome,
        "actor": r.actor_name or r.actor_login,
        "actor_login": r.actor_login,
        "target_type": r.target_type,
        "target_id": r.target_id,
        "ip": r.ip,
        "details": r.details or {},
    }


@router.get("/admin/audit")
def audit(
    action: str | None = Query(default=None, max_length=80, description="préfixe, ex. « auth. »"),
    outcome: str | None = Query(default=None, pattern="^(success|failure|denied)$"),
    actor: uuid.UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    format: str = Query(default="json", pattern="^(json|csv)$"),  # noqa: A002 - nom du paramètre public
    user: CurrentUser = Depends(require(*AUDIT_READERS)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        if format == "csv":
            total, rows = _query(conn, action, outcome, actor, start, end, MAX_EXPORT, 0)
            record(
                conn,
                user.org_id,
                "audit.export",
                actor=user.user_id,
                details={
                    "lignes": len(rows),
                    "filtres": {"action": action, "outcome": outcome, "debut": str(start or ""), "fin": str(end or "")},
                },
            )
        else:
            total, rows = _query(conn, action, outcome, actor, start, end, limit, offset)
            actions = conn.execute(text("SELECT DISTINCT action FROM audit_log ORDER BY action")).scalars().all()
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["date", "action", "résultat", "auteur", "cible", "identifiant cible", "adresse", "détails"])
        for r in rows:
            i = _item(r)
            writer.writerow(
                [
                    i["at"].isoformat(),
                    i["action"],
                    i["outcome"],
                    i["actor_login"] or "",
                    i["target_type"] or "",
                    i["target_id"] or "",
                    i["ip"] or "",
                    json.dumps(i["details"], ensure_ascii=False),
                ]
            )
        return Response(
            "﻿" + buf.getvalue(),  # BOM : accents lisibles à l'ouverture dans un tableur
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="journal-audit-{date.today():%Y%m%d}.csv"',
                "Cache-Control": "no-store",
            },
        )
    return {"total": total, "items": [_item(r) for r in rows], "actions": actions}
