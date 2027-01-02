# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Partage d'un site créé, par un lien (ADR-0101).

Fermé par défaut : seuls les administrateurs partagent, jusqu'à ce que l'un d'eux l'ouvre à tous. La personne voit
avant l'envoi ce que le lien donne à lire (chaque document et le nombre d'informations qui en viennent). Le même lien
suit les corrections du site ; il s'arrête à sa date de fin, à la demande, ou dès que son auteur perd un des droits
qui l'ont permis (``urag_core.sharing.review``)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core import atelier, sharing
from urag_core.audit import record
from urag_core.permissions import AccessScope

from ..deps import CAN_ASK, ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from .chat import _production, _recolored

router = APIRouter(tags=["partage"])

_COLUMNS = """s.id, s.title, s.remote_id, s.secret_id, s.fingerprint, s.documents, s.created_at, s.updated_at,
              s.expires_at, s.stop_reason, s.stopped_at, s.conversation_id, s.message_id, s.user_id"""


def _mark(message_id: uuid.UUID, colors: dict) -> bytes:
    """Ce qui a été envoyé : la réponse et sa palette (une réponse ne change jamais, une correction en crée une)."""
    chosen = ";".join(f"{a}:{b}" for a, b in sorted(colors.items()))
    return hashlib.sha256(f"{message_id}|{chosen}".encode()).digest()


def _why_not(state: AppState, conn, user: CurrentUser) -> str | None:
    """Raison pour laquelle cette personne ne peut pas partager, ou ``None``."""
    if not state.settings.share_site or state.secrets is None:
        return "eteint"
    who = sharing.who_may_share(conn, user.org_id)
    return None if sharing.allowed(who, user.roles) else who


def _out(state: AppState, conn, org_id: uuid.UUID, row, scope: AccessScope | None) -> dict:
    """Un lien, tel que son auteur le voit. ``scope`` absent : vue de l'administrateur, sans le lien lui-même (il
    donnerait la page à lire) ni les titres des documents."""
    over = row.expires_at <= datetime.now(UTC)
    state_ = (
        "arrete" if row.stopped_at and row.stop_reason != "fin"
        else "fini" if row.stopped_at or over
        else "arret" if row.stop_reason
        else "ouvert"
    )  # fmt: skip
    out = {
        "id": str(row.id),
        "titre": row.title,
        "etat": state_,
        "raison": row.stop_reason,
        "cree": row.created_at.isoformat(),
        "maj": row.updated_at.isoformat(),
        "fin": row.expires_at.isoformat(),
        "documents": len({d["document"] for d in row.documents}),
    }
    if scope is None:
        return out
    if state_ == "ouvert":
        keys = sharing.read_keys(conn, state.secrets, org_id, row.id, row.secret_id)
        out["url"] = sharing.link(state.settings.share_site, row.remote_id, keys[0]) if keys else None
        out["modifies"] = _changed(conn, scope, row.documents)
    out["conversation"] = str(row.conversation_id) if row.conversation_id else None
    out["message"] = str(row.message_id) if row.message_id else None
    return out


def _changed(conn, scope: AccessScope, documents: list[dict]) -> list[str]:
    """Titres des documents de la page dont le contenu n'est plus celui qui a servi. Le même fichier, mieux lu depuis,
    n'a pas changé."""
    return list(
        conn.execute(
            text("""SELECT DISTINCT d.title FROM documents d
                    JOIN jsonb_to_recordset(CAST(:sent AS jsonb)) AS s(document uuid, version uuid) ON s.document = d.id
                    LEFT JOIN document_versions used ON used.id = s.version
                    LEFT JOIN document_versions now ON now.id = d.current_version_id
                    WHERE s.version IS NOT NULL AND used.sha256 IS DISTINCT FROM now.sha256
                      AND d.deleted_at IS NULL AND d.acl_status = 'complete'
                      AND urag_doc_visible(d.access_keys, d.deny_keys, CAST(:keys AS text[])) ORDER BY d.title"""),
            {"sent": json.dumps(documents), "keys": list(scope.keys)},
        ).scalars()
    )


def _refusal(e: sharing.ShareError):
    return problem(503, "share.host", e.public)


# ------------------------------------------------------------------ depuis l'aperçu d'un site


@router.get("/conversations/{conversation_id}/messages/{message_id}/partage")
def prepare(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    couleurs: str | None = Query(default=None, max_length=1000),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Avant d'envoyer : ce que le lien donnera à lire, ce qui reste à compléter, et le lien déjà ouvert pour cette
    conversation s'il y en a un (``change`` : le site a changé depuis)."""
    from ..livrables import revealed, shared_page

    found = _recolored(_production(state, user, conversation_id, message_id, None, {}), couleurs)
    if shared_page(found) is None:
        raise problem(422, "share.not_a_page", "Seul un site ou une page se partage par un lien")
    with state.db.org(user.org_id) as conn:
        why = _why_not(state, conn, user)
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        row = conn.execute(
            text(f"""SELECT {_COLUMNS} FROM shared_pages s WHERE s.user_id = :u AND s.conversation_id = :c
                     AND s.stop_reason IS NULL AND s.expires_at > now() ORDER BY s.created_at DESC LIMIT 1"""),
            {"u": user.user_id, "c": conversation_id},
        ).first()
        lien = _out(state, conn, user.org_id, row, scope) if row else None
    if lien:
        lien["change"] = bytes(row.fingerprint) != _mark(message_id, found.colors)
    return {
        "permis": why is None,
        "motif": why,
        "titre": found.title,
        "documents": [{"titre": t, "informations": n} for t, n in revealed(found)],
        "a_completer": list(dict.fromkeys(atelier.PLACEHOLDER.findall(found.answer))),
        "a_verifier": len(atelier.doubtful(found.answer)) if found.forme == "site" else 0,
        "durees": list(sharing.DAYS),
        "lien": lien,
    }


class ShareIn(BaseModel):
    jours: Literal[7, 30, 90, 365] | None = None
    couleurs: str | None = Field(default=None, max_length=1000)
    lien: uuid.UUID | None = None  # lien déjà envoyé, à mettre à jour


@router.post("/conversations/{conversation_id}/messages/{message_id}/partage", status_code=201)
def share(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    body: ShareIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Crée un lien, ou met à jour la page d'un lien déjà envoyé (``lien``) sans changer son adresse."""
    from ..livrables import shared_page

    with state.db.org(user.org_id) as conn:
        if (why := _why_not(state, conn, user)) is not None:
            raise problem(403, f"share.{why}", "Le partage par lien n'est pas ouvert pour votre compte")
        known = _own(conn, user, body.lien, open_only=True) if body.lien else None
        keys = sharing.read_keys(conn, state.secrets, user.org_id, known.id, known.secret_id) if known else None
        host = sharing.host_for(conn, user.org_id, state.secrets, state.share_transport)
    if known and keys is None:
        raise problem(409, "share.keys", "La clé de ce lien n'est plus lisible : créez un nouveau lien")
    found = _recolored(_production(state, user, conversation_id, message_id, None, {}), body.couleurs)
    page = shared_page(found, sharing.MAX_BYTES - 20_000)
    if page is None:
        raise problem(422, "share.not_a_page", "Seul un site ou une page se partage par un lien")
    if len(page) > sharing.MAX_BYTES:
        raise problem(413, "share.too_large", "Page trop lourde pour être partagée par un lien (2 Mo au plus)")
    title = found.title[:200] or "Page partagée"
    key = keys[0] if keys else sharing.new_key()
    content = sharing.seal(key, title, page)
    try:
        if known:
            end = host.update(known.remote_id, keys[1], content, body.jours)
        else:
            remote_id, manage, end = host.create(content, body.jours or 30)
    except sharing.ShareError as e:
        if known and e.gone:
            sharing.stop(state.db, state.secrets, user.org_id, known.id, "admin", transport=state.share_transport)
            raise problem(409, "share.gone", "Ce lien a été arrêté : créez-en un nouveau") from e
        raise _refusal(e) from e
    share_id = known.id if known else uuid.uuid4()
    with state.db.org(user.org_id) as conn:
        documents = [
            {"document": str(r.document_id), "version": str(r.version_id) if r.version_id else None}
            for r in conn.execute(
                text("SELECT DISTINCT document_id, version_id FROM citations WHERE message_id = :m"), {"m": message_id}
            )
        ]
        values = {
            "s": share_id, "o": user.org_id, "u": user.user_id, "c": conversation_id, "m": message_id, "t": title,
            "f": _mark(message_id, found.colors), "d": json.dumps(documents), "e": end,
        }  # fmt: skip
        if known:
            conn.execute(
                text("""UPDATE shared_pages SET conversation_id = :c, message_id = :m, title = :t, fingerprint = :f,
                        documents = CAST(:d AS jsonb), expires_at = :e, updated_at = now() WHERE id = :s AND org_id = :o
                        AND user_id = :u"""),
                values,
            )
        else:
            secret_id = sharing.keep_keys(conn, state.secrets, user.org_id, share_id, key, manage)
            conn.execute(
                text("""INSERT INTO shared_pages (id, org_id, user_id, conversation_id, message_id, title, remote_id,
                            secret_id, fingerprint, documents, expires_at)
                        VALUES (:s, :o, :u, :c, :m, :t, :r, :k, :f, CAST(:d AS jsonb), :e)"""),
                {**values, "r": remote_id, "k": secret_id},
            )
        record(
            conn, user.org_id, "share.update" if known else "share.create", actor=user.user_id, target_type="share",
            target_id=str(share_id),
            details={"message": str(message_id), "documents": len(documents), "fin": end.date().isoformat()},
        )  # fmt: skip
        return _view(state, conn, user, share_id)


# ------------------------------------------------------------------ mes liens


def _own(conn, user: CurrentUser, share_id: uuid.UUID, open_only: bool = False):
    row = conn.execute(
        text(f"SELECT {_COLUMNS} FROM shared_pages s WHERE s.id = :s AND s.user_id = :u"),
        {"s": share_id, "u": user.user_id},
    ).first()
    if row is None:
        raise problem(404, "share.not_found", "Lien introuvable")
    if open_only and (row.stop_reason or row.expires_at <= datetime.now(UTC)):
        raise problem(409, "share.gone", "Ce lien est arrêté : créez-en un nouveau")
    return row


def _view(state: AppState, conn, user: CurrentUser, share_id: uuid.UUID) -> dict:
    scope = AccessScope.for_user(conn, user.org_id, user.user_id)
    return _out(state, conn, user.org_id, _own(conn, user, share_id), scope)


@router.get("/partages")
def mine(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Mes liens : ouverts d'abord, puis ceux qui ne s'ouvrent plus (90 jours)."""
    with state.db.org(user.org_id) as conn:
        why = _why_not(state, conn, user)
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        rows = conn.execute(
            text(f"""SELECT {_COLUMNS} FROM shared_pages s WHERE s.user_id = :u
                     AND (s.stopped_at IS NULL OR s.stopped_at > now() - interval '90 days')
                     ORDER BY (s.stop_reason IS NULL AND s.expires_at > now()) DESC, s.updated_at DESC LIMIT 200"""),
            {"u": user.user_id},
        ).all()
        return {"permis": why is None, "motif": why, "liens": [_out(state, conn, user.org_id, r, scope) for r in rows]}


class ExtendIn(BaseModel):
    jours: Literal[7, 30, 90, 365]


@router.patch("/partages/{share_id}")
def extend(share_id: uuid.UUID, body: ExtendIn, user: CurrentUser = Depends(require(*CAN_ASK)),
           state: AppState = Depends(get_state)):  # fmt: skip
    """Nouvelle date de fin, comptée à partir d'aujourd'hui."""
    with state.db.org(user.org_id) as conn:
        if (why := _why_not(state, conn, user)) is not None:
            raise problem(403, f"share.{why}", "Le partage par lien n'est pas ouvert pour votre compte")
        row = _own(conn, user, share_id, open_only=True)
        keys = sharing.read_keys(conn, state.secrets, user.org_id, row.id, row.secret_id)
        host = sharing.host_for(conn, user.org_id, state.secrets, state.share_transport)
    if keys is None:
        raise problem(409, "share.keys", "La clé de ce lien n'est plus lisible : créez un nouveau lien")
    try:
        end = host.update(row.remote_id, keys[1], days=body.jours)
    except sharing.ShareError as e:
        raise _refusal(e) from e
    with state.db.org(user.org_id) as conn:
        conn.execute(text("UPDATE shared_pages SET expires_at = :e WHERE id = :s"), {"e": end, "s": share_id})
        record(conn, user.org_id, "share.extend", actor=user.user_id, target_type="share", target_id=str(share_id),
               details={"fin": end.date().isoformat()})  # fmt: skip
        return _view(state, conn, user, share_id)


@router.delete("/partages/{share_id}")
def stop(share_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Arrête un lien : le sien, ou celui d'un collègue pour un administrateur. ``arrete: false`` : l'hébergement ne
    répond pas encore, l'arrêt sera repris tout seul."""
    with state.db.org(user.org_id) as conn:
        owner = conn.execute(text("SELECT user_id FROM shared_pages WHERE id = :s"), {"s": share_id}).scalar()
    if owner is None or (owner != user.user_id and not user.has(*ORG_ADMIN)):
        raise problem(404, "share.not_found", "Lien introuvable")
    reason = "auteur" if owner == user.user_id else "admin"
    done = sharing.stop(state.db, state.secrets, user.org_id, share_id, reason, user.user_id, state.share_transport)
    return {"arrete": done}


# ------------------------------------------------------------------ administration


class SharingIn(BaseModel):
    qui: Literal["personne", "admins", "tous"]


@router.get("/admin/settings/partage")
def settings(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Qui peut partager, et tous les liens ouverts de l'organisation : auteur et dates, jamais le lien lui-même."""
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text(f"""SELECT {_COLUMNS}, u.display_name FROM shared_pages s JOIN users u ON u.id = s.user_id
                     WHERE s.stopped_at IS NULL AND s.expires_at > now() ORDER BY s.created_at DESC LIMIT 500""")
        ).all()
        return {
            "eteint": not state.settings.share_site or state.secrets is None,
            "qui": sharing.who_may_share(conn, user.org_id),
            "liens": [{**_out(state, conn, user.org_id, r, None), "auteur": r.display_name} for r in rows],
        }


@router.put("/admin/settings/partage", status_code=204)
def update_settings(body: SharingIn, tasks: BackgroundTasks, user: CurrentUser = Depends(require(*ORG_ADMIN)),
                    state: AppState = Depends(get_state)) -> None:  # fmt: skip
    """Resserrer la règle arrête aussitôt les liens qu'elle ne permet plus."""
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": sharing.SETTING, "v": json.dumps({"qui": body.qui}), "u": user.user_id},
        )
        record(conn, user.org_id, "settings.sharing", actor=user.user_id, details={"qui": body.qui})
    if state.secrets is not None:
        tasks.add_task(sharing.review, state.db, state.secrets, user.org_id, bool(state.settings.share_site),
                       state.share_transport)  # fmt: skip
