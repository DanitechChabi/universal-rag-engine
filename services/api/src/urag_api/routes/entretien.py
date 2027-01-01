# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""État de Ragoria et remise en état en un geste (ADR-0095).

Chaque ligne répond à une question qu'une personne se pose vraiment : mes documents sont-ils tous
retrouvables ? ai-je une sauvegarde ? reste-t-il de la place ? « Réparer » ne supprime jamais rien : il
reconstruit ce qui manque à partir du texte déjà lu, et relit ce qui avait échoué.
"""

from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends
from sqlalchemy import text
from urag_core.audit import record

from ..deps import ORG_ADMIN, CurrentUser, desktop_only, get_state, require
from ..state import AppState
from .admin import waiting_reason

router = APIRouter(prefix="/admin/entretien", tags=["entretien"])
FAILED_SHOWN = 5


@router.get("")
def health(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> dict:
    with state.db.org(user.org_id) as conn:
        counts = conn.execute(
            text("""SELECT count(*) FILTER (WHERE status IN ('indexed', 'indexed_with_warning')) AS read,
                           count(*) FILTER (WHERE status = 'failed') AS failed,
                           (SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')) AS pending,
                           (SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')
                              AND kind = 'restore_vectors') AS restoring,
                           pg_database_size(current_database()) AS bytes
                    FROM documents WHERE deleted_at IS NULL""")
        ).one()
        failed = conn.execute(
            text("""SELECT id, title, status_detail FROM documents
                    WHERE status = 'failed' AND deleted_at IS NULL ORDER BY updated_at DESC LIMIT :n"""),
            {"n": FAILED_SHOWN},
        ).all()
        backup = conn.execute(
            text("""SELECT max(coalesce(finished_at, started_at)) FROM backups
                    WHERE status IN ('succeeded', 'verified')""")
        ).scalar_one()
        away = [
            {"name": r.name, "reason": reason}
            for r in conn.execute(text("SELECT name, last_sync_status FROM sources WHERE enabled ORDER BY name"))
            if (reason := waiting_reason(r.last_sync_status))
        ]
    try:
        lost: int | None = len(state.ingestion.index_gaps(user.org_id)[0])
    except Exception:  # noqa: BLE001 - index injoignable : c'est justement ce qu'il faut dire
        lost = None
    disk = shutil.disk_usage(state.poste.data) if state.poste is not None else None
    return {
        "documents": counts.read,
        "index": {"available": lost is not None, "lost": lost or 0, "restoring": counts.restoring},
        "failed": {
            "count": counts.failed,
            "items": [{"id": str(r.id), "title": r.title, "reason": r.status_detail} for r in failed],
        },
        "pending": counts.pending,
        "away": away,
        "last_backup": backup,
        "disk": {"free": disk.free, "total": disk.total} if disk else None,
        "database_bytes": counts.bytes,
    }


@router.post("", status_code=202, dependencies=[Depends(desktop_only)])
def repair(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> dict:
    """Reconstruit ce qui manque à l'index et relit les documents en échec. Rien n'est supprimé."""
    done = state.ingestion.repair(user.org_id)
    with state.db.org(user.org_id) as conn:
        record(conn, user.org_id, "maintenance.repair", actor=user.user_id, details=done)
    return done
