# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Visite guidée (ADR-0078) : de quoi poser une vraie première question.

Renvoie au plus trois titres de documents prêts que l'utilisateur a le droit de lire, les plus récents
d'abord. La visite propose alors « Résume le document « … » » : la première réponse que voit un
débutant est réelle, citée, et tirée de ses propres documents. Rien d'autre n'est révélé : ni nombre
total, ni document inaccessible.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from urag_core.permissions import AccessScope

from ..deps import CurrentUser, current_user, get_state
from ..state import AppState

router = APIRouter(tags=["visite guidée"])


@router.get("/tour")
def tour(user: CurrentUser = Depends(current_user), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        titles: list[str] = []
        if scope.keys:
            titles = conn.execute(
                text("""SELECT d.title FROM documents d
                        WHERE d.deleted_at IS NULL AND NOT d.excluded AND d.acl_status = 'complete'
                          AND d.status::text IN ('indexed', 'indexed_with_warning')
                          AND coalesce(trim(d.title), '') <> ''
                          AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[]))
                        ORDER BY d.updated_at DESC, d.id LIMIT 3"""),
                {"keys": list(scope.keys)},
            ).scalars().all()  # fmt: skip
    return {"documents": [t[:120] for t in titles]}
