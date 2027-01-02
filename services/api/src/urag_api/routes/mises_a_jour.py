# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La version de Ragoria, ce qu'elle apporte, et celle qui la suit (ADR-0141).

Chacun lit ce qui a changé après une mise à jour. Prévenir d'une version plus récente ne concerne que l'application
Windows installée par l'installateur : le Microsoft Store met la sienne à jour, un serveur a son administrateur.
"""

from __future__ import annotations

from contextlib import suppress

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import Connection
from urag_core import __version__
from urag_core import mises_a_jour as versions
from urag_core.rag import merge_setting

from ..deps import ORG_ADMIN, CurrentUser, current_user, get_state, problem, require
from ..state import AppState

router = APIRouter(prefix="/mises-a-jour", tags=["mises à jour"])


def _followed(state: AppState, user: CurrentUser) -> bool:
    s = state.settings
    return s.mode == "desktop" and not s.store and bool(s.update_site) and user.has(*ORG_ADMIN)


def _view(state: AppState, user: CurrentUser, conn: Connection) -> dict:
    followed = _followed(state, user)
    updated = versions.arrived(conn, user.org_id)
    kept = versions.reading(conn, user.org_id)
    return {
        "version": __version__,
        "nouveautes": versions.changes(user.has(*ORG_ADMIN)) if updated else [],
        "store": state.settings.store,
        "suivie": followed,
        "prevenir": kept.get("prevenir") is not False,
        "verifie": kept.get("verifie") if followed else None,
        "suivante": versions.following(kept) if followed else None,
    }


@router.get("")
def show(user: CurrentUser = Depends(current_user), state: AppState = Depends(get_state)) -> dict:
    """La version, et ce qu'elle apporte si Ragoria vient d'être mis à jour. Le site est interrogé au passage, au plus
    une fois par jour ; s'il ne répond pas, ce qu'il avait dit la veille reste affiché."""
    if _followed(state, user):
        with state.db.org(user.org_id) as conn:
            kept = versions.reading(conn, user.org_id)
        if versions.due(kept):
            with suppress(versions.Unreachable):
                versions.check(state.db, user.org_id, state.settings.update_site, state.update_transport)
    with state.db.org(user.org_id) as conn:
        return _view(state, user, conn)


def _owner(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> CurrentUser:
    if not _followed(state, user):
        raise problem(404, "update.elsewhere", "Les mises à jour ne se cherchent pas ici sur cette installation")
    return user


@router.post("/verifier")
def look(user: CurrentUser = Depends(_owner), state: AppState = Depends(get_state)) -> dict:
    """« Chercher une nouvelle version »."""
    try:
        versions.check(state.db, user.org_id, state.settings.update_site, state.update_transport)
    except versions.Unreachable:
        raise problem(
            503, "update.unreachable",
            "Le site de Ragoria ne répond pas. Vérifiez la connexion à Internet, puis réessayez.",
        ) from None  # fmt: skip
    with state.db.org(user.org_id) as conn:
        return _view(state, user, conn)


class Choice(BaseModel):
    prevenir: bool


@router.put("")
def choose(body: Choice, user: CurrentUser = Depends(_owner), state: AppState = Depends(get_state)) -> dict:
    with state.db.org(user.org_id) as conn:
        merge_setting(conn, user.org_id, versions.SETTING, prevenir=body.prevenir)
        return _view(state, user, conn)
