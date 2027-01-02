# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Indexation en cours, vue par l'utilisateur connecté (indicateur de l'interface).

``refining`` : documents déjà lus, donc déjà dans les réponses, dont le sens se calcule encore (ADR-0145).
``battery`` : ordinateur sur batterie ; les documents qui attendent le courant n'y sont comptés qu'une fois (ADR-0151).

Administrateurs documentaires : toute l'organisation. Autres utilisateurs : leurs seuls dépôts
« Mes documents » (ADR-0038). Ne renvoie que des noms de fichiers que l'utilisateur peut déjà voir
dans « Documents » ou « Mes documents », jamais de contenu.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from urag_core.jobs import DEEP, UNDERSTAND
from urag_core.sources import personal_sql

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, get_state, require
from ..state import AppState

router = APIRouter(tags=["documents"])
RECENT = "10 minutes"  # traitements terminés comptés dans la progression
NAMES = 3


@router.get("/indexing")
def indexing_status(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    admin = user.has(*DOC_ADMIN)
    # Portée : toute l'organisation (administrateurs) ou les sources de dépôt de l'utilisateur.
    battery = state.courant.etat() if state.courant is not None else None
    # Sur batterie, une tâche longue qui n'a pas commencé ne va pas commencer : elle n'est ni en attente ni en cours.
    waits = f"(j.status = 'queued' AND j.priority >= {DEEP})"
    now = f"NOT {waits}" if battery else "TRUE"
    mine = "coalesce(s.config->>'owner_user_id', '') = :u"
    scope = "TRUE" if admin else f"{personal_sql()} AND {mine}"
    with state.db.org(user.org_id) as conn:
        params = {"u": str(user.user_id)}
        docs = conn.execute(
            text(f"""
                SELECT j.status::text AS status, j.progress, j.finished_at,
                       CASE WHEN {personal_sql()} AND NOT {mine} THEN 'Document personnel' ELSE d.filename END
                           AS filename  -- le nom d'un courriel ou d'un fichier personnel ne se montre à personne
                FROM jobs j
                JOIN documents d ON d.id = (j.payload->>'document_id')::uuid
                JOIN sources s ON s.id = d.source_id
                WHERE j.kind = 'ingest_document' AND ({scope}) AND {now}
                  AND (j.status IN ('queued', 'running')
                       OR j.finished_at > now() - CAST(:recent AS interval))
                ORDER BY j.status = 'running' DESC, j.id"""),  # noqa: S608 - portée fixe, valeurs liées
            {**params, "recent": RECENT},
        ).all()
        scanning = conn.execute(
            text(f"""
                SELECT count(*) FROM jobs j JOIN sources s ON s.id = (j.payload->>'source_id')::uuid
                WHERE j.kind = 'sync_source' AND j.status IN ('queued', 'running') AND ({scope})"""),  # noqa: S608
            params,
        ).scalar_one()
        refining = conn.execute(
            text(f"""
                SELECT count(*) FROM jobs j
                JOIN documents d ON d.id = (j.payload->>'document_id')::uuid
                JOIN sources s ON s.id = d.source_id
                WHERE j.kind = :kind AND j.status IN ('queued', 'running') AND ({scope}) AND {now}"""),  # noqa: S608
            {**params, "kind": UNDERSTAND},
        ).scalar_one()
        if battery:
            battery["waiting"] = conn.execute(
                text(f"""
                    SELECT count(DISTINCT d.id) FROM jobs j
                    JOIN documents d ON d.id = (j.payload->>'document_id')::uuid
                    JOIN sources s ON s.id = d.source_id
                    WHERE j.kind IN ('ingest_document', :kind) AND {waits} AND ({scope})"""),  # noqa: S608
                {**params, "kind": UNDERSTAND},
            ).scalar_one()
    running = [r for r in docs if r.status == "running"]
    queued = sum(r.status == "queued" for r in docs)
    done = sum(r.status == "succeeded" for r in docs)
    failed = sum(r.status in ("failed", "cancelled") for r in docs)
    return {
        "active": bool(running or queued or scanning),
        "scanning": scanning > 0,
        "running": [{"name": r.filename, "progress": r.progress} for r in running[:NAMES]],
        "running_count": len(running),
        "queued": queued,
        "done": done,
        "failed": failed,
        "refining": refining,
        "battery": battery if battery and battery["waiting"] else None,
    }


@router.post("/indexing/battery")
def read_on_battery(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    """« Étudier quand même » : la personne préfère ses documents à sa batterie, jusqu'au retour du courant ou à la
    réserve."""
    if state.courant is None:
        raise HTTPException(404, "Cet ordinateur n'a pas de batterie à garder.")
    state.courant.continuer()
    return indexing_status(user, state)
