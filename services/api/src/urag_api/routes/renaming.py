# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Renommage assisté des documents (ADR-0040).

Ragoria **propose**, l'utilisateur **autorise** : aucun fichier n'est renommé sans une décision
explicite portant sur le nom exact affiché. Deux verrous fermés par défaut : l'écriture activée
source par source par un administrateur documentaire, et le droit de la personne qui décide
(administrateur documentaire, ou propriétaire pour « Mes documents »).
"""

from __future__ import annotations

import contextlib
import json
import logging
import uuid
from pathlib import PurePosixPath
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from urag_connectors_base import AccessDeniedError, NotFoundError
from urag_core.ai import ChatMessage, DataKind, PolicyError, ProviderError
from urag_core.audit import record
from urag_core.jobs import enqueue
from urag_core.rag import external_details, load_policy
from urag_core.renommage import (
    RuleError,
    assemble,
    build_messages,
    check_fields,
    parse_answer,
    parse_rule,
    safe_filename,
    unique_name,
)
from urag_core.sources import open_connector
from urag_core.usage import external_allowed, record_usage

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, desktop_only, get_state, problem, require
from ..state import AppState

logger = logging.getLogger("urag.api")
router = APIRouter(tags=["renommage"])

RENAMABLE_KINDS = ("local_files", "user_upload")
MAX_BATCH = 100


# ------------------------------------------------------------------ règles de nommage


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    definition: dict
    is_default: bool = False


def _rule_out(r) -> dict:
    return {
        "id": str(r.id),
        "name": r.name,
        "definition": r.definition,
        "is_default": r.is_default,
        "updated_at": r.updated_at.isoformat(),
    }


def _validated(definition: dict) -> dict:
    try:
        parse_rule(definition)
    except (RuleError, TypeError, ValueError, AttributeError) as e:
        raise problem(422, "renaming.invalid_rule", f"Règle invalide : {e}") from e
    return definition


@router.get("/admin/naming-rules")
def list_rules(user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("SELECT id, name, definition, is_default, updated_at FROM naming_rules ORDER BY name")
        ).all()
    return {"items": [_rule_out(r) for r in rows]}


def _save_rule(conn, user: CurrentUser, rule_id: uuid.UUID, body: RuleIn, create: bool) -> None:
    if body.is_default:
        conn.execute(text("UPDATE naming_rules SET is_default = false WHERE is_default AND id <> :i"), {"i": rule_id})
    params = {
        "i": rule_id,
        "o": user.org_id,
        "n": body.name.strip(),
        "d": json.dumps(_validated(body.definition)),
        "df": body.is_default,
        "u": user.user_id,
    }
    if create:
        conn.execute(
            text("""INSERT INTO naming_rules (id, org_id, name, definition, is_default, updated_by)
                    VALUES (:i, :o, :n, CAST(:d AS jsonb), :df, :u)"""),
            params,
        )
    elif not conn.execute(
        text("""UPDATE naming_rules SET name = :n, definition = CAST(:d AS jsonb), is_default = :df,
                       updated_at = now(), updated_by = :u WHERE id = :i"""),
        params,
    ).rowcount:
        raise problem(404, "renaming.rule_not_found", "Règle introuvable")
    record(
        conn,
        user.org_id,
        "naming_rule.create" if create else "naming_rule.update",
        actor=user.user_id,
        target_type="naming_rule",
        target_id=str(rule_id),
        details={"name": body.name.strip(), "template": body.definition.get("template")},
    )


@router.post("/admin/naming-rules", status_code=201, dependencies=[Depends(desktop_only)])
def create_rule(body: RuleIn, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)):
    rule_id = uuid.uuid4()
    from sqlalchemy.exc import IntegrityError

    try:
        with state.db.org(user.org_id) as conn:
            _save_rule(conn, user, rule_id, body, create=True)
    except IntegrityError as e:
        raise problem(409, "renaming.rule_exists", "Une règle porte déjà ce nom") from e
    return {"id": str(rule_id)}


@router.put("/admin/naming-rules/{rule_id}", status_code=204, dependencies=[Depends(desktop_only)])
def update_rule(
    rule_id: uuid.UUID,
    body: RuleIn,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    from sqlalchemy.exc import IntegrityError

    try:
        with state.db.org(user.org_id) as conn:
            _save_rule(conn, user, rule_id, body, create=False)
    except IntegrityError as e:
        raise problem(409, "renaming.rule_exists", "Une règle porte déjà ce nom") from e


@router.delete("/admin/naming-rules/{rule_id}", status_code=204, dependencies=[Depends(desktop_only)])
def delete_rule(
    rule_id: uuid.UUID, user: CurrentUser = Depends(require(*DOC_ADMIN)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        if not conn.execute(text("DELETE FROM naming_rules WHERE id = :i"), {"i": rule_id}).rowcount:
            raise problem(404, "renaming.rule_not_found", "Règle introuvable")
        record(
            conn,
            user.org_id,
            "naming_rule.delete",
            actor=user.user_id,
            target_type="naming_rule",
            target_id=str(rule_id),
        )


# ------------------------------------------------------------------ réglage par source


class SourceRenamingIn(BaseModel):
    enabled: bool
    rule_id: uuid.UUID | None = None


@router.put("/admin/sources/{source_id}/renaming", status_code=204, dependencies=[Depends(desktop_only)])
def set_source_renaming(
    source_id: uuid.UUID,
    body: SourceRenamingIn,
    user: CurrentUser = Depends(require(*DOC_ADMIN)),
    state: AppState = Depends(get_state),
):
    """Verrou de l'administrateur : autoriser Ragoria à renommer les fichiers de cette source."""
    with state.db.org(user.org_id) as conn:
        kind = conn.execute(text("SELECT kind::text FROM sources WHERE id = :s"), {"s": source_id}).scalar()
        if kind is None:
            raise problem(404, "source.not_found", "Source introuvable")
        if kind != "local_files":
            raise problem(422, "renaming.unsupported", "Renommage disponible pour les dossiers locaux seulement")
        if (
            body.rule_id is not None
            and conn.execute(text("SELECT 1 FROM naming_rules WHERE id = :i"), {"i": body.rule_id}).first() is None
        ):
            raise problem(404, "renaming.rule_not_found", "Règle introuvable")
        conn.execute(
            text("UPDATE sources SET rename_enabled = :e, naming_rule_id = :r, updated_at = now() WHERE id = :s"),
            {"e": body.enabled, "r": body.rule_id, "s": source_id},
        )
        record(
            conn,
            user.org_id,
            "source.renaming",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"enabled": body.enabled, "rule_id": str(body.rule_id) if body.rule_id else None},
        )


# ------------------------------------------------------------------ droits


def _source(conn, source_id):
    return conn.execute(
        text("""SELECT id, kind::text AS kind, config, secret_id, enabled, rename_enabled, naming_rule_id
                FROM sources WHERE id = :s"""),
        {"s": source_id},
    ).first()


def _check_right(src, user: CurrentUser) -> None:
    """Qui peut demander et autoriser des renommages sur cette source."""
    if src is None:
        raise problem(404, "source.not_found", "Source introuvable")
    if src.kind == "user_upload":
        if src.config.get("owner_user_id") != str(user.user_id):
            raise problem(404, "source.not_found", "Source introuvable")
        return  # ses propres documents déposés : la personne décide elle-même
    if src.kind not in RENAMABLE_KINDS:
        raise problem(422, "renaming.unsupported", "Renommage non disponible pour ce type de source")
    if not user.has(*DOC_ADMIN):
        raise problem(403, "auth.forbidden", "Droit de renommage réservé aux administrateurs documentaires")
    if not src.rename_enabled:
        raise problem(403, "renaming.disabled", "Le renommage n'est pas autorisé sur cette source")


def _rule(conn, src):
    row = conn.execute(
        text("""SELECT name, definition FROM naming_rules
                WHERE id = :i OR (CAST(:i AS uuid) IS NULL AND is_default)
                ORDER BY is_default LIMIT 1"""),
        {"i": src.naming_rule_id},
    ).first()
    if row is None:
        raise problem(409, "renaming.no_rule", "Aucune règle de nommage : un administrateur doit en créer une")
    return row


def _batch(conn, batch_id, user: CurrentUser):
    b = conn.execute(
        text(
            "SELECT id, source_id, rule_name, rule_snapshot, created_by, created_at FROM rename_batches WHERE id = :b"
        ),
        {"b": batch_id},
    ).first()
    if b is None or (b.created_by != user.user_id and not user.has(*DOC_ADMIN)):
        raise problem(404, "renaming.batch_not_found", "Lot introuvable")
    src = _source(conn, b.source_id)
    _check_right(src, user)
    return b, src


# ------------------------------------------------------------------ lots de propositions


class BatchIn(BaseModel):
    source_id: uuid.UUID
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_BATCH)
    limit: int = Field(default=20, ge=1, le=MAX_BATCH)


@router.post("/renaming/batches", status_code=201, dependencies=[Depends(desktop_only)])
def create_batch(body: BatchIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Prépare un lot : un nom sera proposé pour chaque document, rien n'est encore renommé."""
    with state.db.org(user.org_id) as conn:
        src = _source(conn, body.source_id)
        _check_right(src, user)
        rule = _rule(conn, src)
        docs = conn.execute(
            text("""SELECT id, filename FROM documents
                    WHERE source_id = :s AND deleted_at IS NULL AND filename IS NOT NULL
                      AND status IN ('indexed', 'indexed_with_warning')
                      AND (CAST(:ids AS uuid[]) IS NULL OR id = ANY(CAST(:ids AS uuid[])))
                    ORDER BY location NULLS FIRST, filename LIMIT :n"""),
            {
                "s": body.source_id,
                "ids": [str(i) for i in body.document_ids] if body.document_ids else None,
                "n": len(body.document_ids) if body.document_ids else body.limit,
            },
        ).all()
        if not docs:
            raise problem(422, "renaming.no_document", "Aucun document indexé à renommer dans cette source")
        batch_id = conn.execute(
            text("""INSERT INTO rename_batches (org_id, source_id, rule_name, rule_snapshot, created_by)
                    VALUES (:o, :s, :n, CAST(:r AS jsonb), :u) RETURNING id"""),
            {
                "o": user.org_id,
                "s": body.source_id,
                "n": rule.name,
                "r": json.dumps(rule.definition),
                "u": user.user_id,
            },
        ).scalar_one()
        for d in docs:
            conn.execute(
                text("""INSERT INTO rename_proposals (org_id, batch_id, document_id, old_name)
                        VALUES (:o, :b, :d, :n)"""),
                {"o": user.org_id, "b": batch_id, "d": d.id, "n": d.filename},
            )
        record(
            conn,
            user.org_id,
            "renaming.batch",
            actor=user.user_id,
            target_type="source",
            target_id=str(body.source_id),
            details={"batch": str(batch_id), "documents": len(docs), "rule": rule.name},
        )
    return _batch_out(state, user, batch_id)


def _proposal_out(p) -> dict:
    return {
        "id": str(p.id),
        "document_id": str(p.document_id),
        "old_name": p.old_name,
        "proposed_name": p.proposed_name,
        "final_name": p.final_name,
        "fields": p.fields,
        "status": p.status,
        "detail": p.detail,
        "decided_at": p.decided_at.isoformat() if p.decided_at else None,
    }


def _batch_out(state: AppState, user: CurrentUser, batch_id) -> dict:
    with state.db.org(user.org_id) as conn:
        b, _ = _batch(conn, batch_id, user)
        rows = conn.execute(
            text("""SELECT id, document_id, old_name, proposed_name, final_name, fields, status::text AS status,
                           detail, decided_at
                    FROM rename_proposals WHERE batch_id = :b ORDER BY created_at, old_name"""),
            {"b": batch_id},
        ).all()
    return {
        "id": str(b.id),
        "source_id": str(b.source_id),
        "rule": {"name": b.rule_name, "template": b.rule_snapshot.get("template")},
        "created_at": b.created_at.isoformat(),
        "proposals": [_proposal_out(p) for p in rows],
    }


@router.get("/renaming/batches")
def list_batches(
    source_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        _check_right(_source(conn, source_id), user)
        rows = conn.execute(
            text("""SELECT b.id, b.rule_name, b.created_at, count(p.id) AS total,
                           count(p.id) FILTER (WHERE p.status = 'applied') AS applied
                    FROM rename_batches b LEFT JOIN rename_proposals p ON p.batch_id = b.id
                    WHERE b.source_id = :s AND (b.created_by = :u OR :admin)
                    GROUP BY b.id ORDER BY b.created_at DESC LIMIT 20"""),
            {"s": source_id, "u": user.user_id, "admin": user.has(*DOC_ADMIN)},
        ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "rule": r.rule_name,
                "created_at": r.created_at.isoformat(),
                "total": r.total,
                "applied": r.applied,
            }
            for r in rows
        ]
    }


@router.get("/renaming/batches/{batch_id}")
def get_batch(
    batch_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    return _batch_out(state, user, batch_id)


# ------------------------------------------------------------------ proposition (IA)


def _document_text(conn, document_id) -> str:
    return (
        conn.execute(
            text("""SELECT string_agg(c.text, E'\\n' ORDER BY c.ordinal)
                    FROM (SELECT c.text, c.ordinal FROM chunks c JOIN documents d ON d.current_version_id = c.version_id
                          WHERE d.id = :d AND c.kind <> 'navigation' ORDER BY c.ordinal LIMIT 40) c"""),
            {"d": document_id},
        ).scalar()
        or ""
    )


@router.post("/renaming/proposals/{proposal_id}/propose", dependencies=[Depends(desktop_only)])
def propose(
    proposal_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Relève les champs de la règle dans le document et construit le nom proposé. Un document
    à la fois : l'interface affiche l'avancement, et rien n'est renommé à cette étape."""
    with state.db.org(user.org_id) as conn:
        p = conn.execute(
            text("""SELECT p.id, p.batch_id, p.document_id, p.status::text AS status, d.filename, d.extension,
                           d.source_version, d.external_id, d.location
                    FROM rename_proposals p JOIN documents d ON d.id = p.document_id WHERE p.id = :p"""),
            {"p": proposal_id},
        ).first()
        if p is None:
            raise problem(404, "renaming.proposal_not_found", "Proposition introuvable")
        b, src = _batch(conn, p.batch_id, user)
        if p.status not in ("pending", "proposed", "incomplete", "unchanged", "failed", "stale"):
            raise problem(409, "renaming.already_decided", "Cette proposition a déjà fait l'objet d'une décision")
        rule = parse_rule(b.rule_snapshot)
        document = _document_text(conn, p.document_id)
        policy = load_policy(conn, user.org_id)
        allow_external = external_allowed(conn, user.org_id, user.user_id)
        connector = open_connector(conn, user.org_id, src.id, src.kind, src.config, src.secret_id)
        taken = set(
            conn.execute(
                text("""SELECT coalesce(proposed_name, '') FROM rename_proposals
                        WHERE batch_id = :b AND id <> :p AND status IN ('proposed', 'applied')"""),
                {"b": p.batch_id, "p": proposal_id},
            ).scalars()
        )
    if not document.strip():
        return _store(
            state, user, proposal_id, "incomplete", None, [], "texte du document indisponible", p.source_version
        )
    router_ = state.routers.get(user.org_id) or state.router
    messages = [ChatMessage(role, content) for role, content in build_messages(rule, document)]
    try:
        result, stream = router_.chat(policy, {DataKind.DOCUMENTS}, messages, allow_external=allow_external)
        answer = "".join(stream)
    except (PolicyError, ProviderError) as e:
        logger.warning("renommage : IA indisponible (%s)", e)
        detail = getattr(e, "public", None) or "Le modèle d'IA ne répond pas pour le moment. Réessayez dans un instant."
        raise problem(503, "renaming.ai_unavailable", detail) from e
    with state.db.org(user.org_id) as conn:
        record_usage(conn, user.org_id, user.user_id, result)
        if result.model and result.model.locality == "external":
            record(
                conn,
                user.org_id,
                "ai.external_call",
                actor=user.user_id,
                target_type="rename_proposal",
                target_id=str(proposal_id),
                details=external_details(result),
            )
    values = check_fields(rule, parse_answer(answer), document)
    extension = PurePosixPath(p.filename).suffix
    proposal = assemble(rule, values, extension)
    fields = [
        {"name": v.name, "value": v.value, "evidence": v.evidence, "status": v.status, "reason": v.reason}
        for v in values
    ]
    if not proposal.complete:
        return _store(state, user, proposal_id, "incomplete", None, fields, proposal.detail, p.source_version)
    if proposal.name == p.filename:
        return _store(
            state, user, proposal_id, "unchanged", proposal.name, fields, "nom déjà conforme", p.source_version
        )
    siblings = set(connector.sibling_names(p.external_id)) - {p.filename}
    name = unique_name(proposal.name, siblings | taken)
    return _store(state, user, proposal_id, "proposed", name, fields, "", p.source_version)


def _store(state, user, proposal_id, status, name, fields, detail, fingerprint) -> dict:
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""UPDATE rename_proposals SET status = CAST(:st AS rename_status), proposed_name = :n,
                           fields = CAST(:f AS jsonb), detail = :dt, fingerprint = :fp WHERE id = :p"""),
            {
                "st": status,
                "n": name,
                "f": json.dumps(fields),
                "dt": detail or None,
                "fp": fingerprint,
                "p": proposal_id,
            },
        )
        p = conn.execute(
            text("""SELECT id, document_id, old_name, proposed_name, final_name, fields, status::text AS status,
                           detail, decided_at FROM rename_proposals WHERE id = :p"""),
            {"p": proposal_id},
        ).first()
    return _proposal_out(p)


# ------------------------------------------------------------------ décisions de l'utilisateur


class Decision(BaseModel):
    proposal_id: uuid.UUID
    action: Literal["approve", "refuse"]
    # Nom exact affiché à l'utilisateur et autorisé par lui (proposé, ou corrigé à la main).
    name: str | None = Field(default=None, max_length=255)


class DecisionsIn(BaseModel):
    decisions: list[Decision] = Field(min_length=1, max_length=MAX_BATCH)


@router.post("/renaming/batches/{batch_id}/decisions", dependencies=[Depends(desktop_only)])
def decide(
    batch_id: uuid.UUID,
    body: DecisionsIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Applique les décisions de l'utilisateur. Chaque renommage autorisé est revérifié au moment
    de l'écrire : droits, nom, fichier inchangé depuis la proposition, aucun écrasement."""
    results = []
    applied = 0
    with state.db.org(user.org_id) as conn:
        b, src = _batch(conn, batch_id, user)  # droits revérifiés : le verrou a pu être retiré entre-temps
        connector = open_connector(conn, user.org_id, src.id, src.kind, src.config, src.secret_id)
    for d in body.decisions:
        with state.db.org(user.org_id) as conn:
            outcome = _apply_one(conn, connector, user, b, d)
        applied += outcome["status"] == "applied"
        results.append(outcome)
    if applied:
        with state.db.org(user.org_id) as conn:
            _sync_later(conn, user.org_id, src.id)
    return {"results": results, "applied": applied}


def _apply_one(conn, connector, user: CurrentUser, b, d: Decision) -> dict:
    p = conn.execute(
        text("""SELECT p.id, p.status::text AS status, p.proposed_name, p.fingerprint, p.old_name,
                       d.id AS document_id, d.external_id, d.filename, d.source_version
                FROM rename_proposals p JOIN documents d ON d.id = p.document_id
                WHERE p.id = :p AND p.batch_id = :b FOR UPDATE OF p"""),
        {"p": d.proposal_id, "b": b.id},
    ).first()
    if p is None:
        return {"proposal_id": str(d.proposal_id), "status": "failed", "detail": "proposition introuvable"}

    def done(status: str, detail: str = "", final: str | None = None) -> dict:
        conn.execute(
            text("""UPDATE rename_proposals SET status = CAST(:st AS rename_status), detail = :dt, final_name = :f,
                           decided_by = :u, decided_at = now(),
                           applied_at = CASE WHEN :st = 'applied' THEN now() ELSE applied_at END
                    WHERE id = :p"""),
            {"st": status, "dt": detail or None, "f": final, "u": user.user_id, "p": p.id},
        )
        return {"proposal_id": str(p.id), "status": status, "detail": detail, "final_name": final}

    if p.status not in ("proposed", "incomplete", "unchanged", "stale", "failed"):
        return {"proposal_id": str(p.id), "status": p.status, "detail": "déjà décidé"}
    if d.action == "refuse":
        return done("refused")
    if not d.name:
        return {"proposal_id": str(p.id), "status": p.status, "detail": "nom à autoriser manquant"}
    extension = PurePosixPath(p.filename).suffix
    if not d.name.lower().endswith(extension.lower()) or not extension:
        return {"proposal_id": str(p.id), "status": p.status, "detail": f"l'extension {extension} doit être conservée"}
    try:
        name = safe_filename(d.name[: len(d.name) - len(extension)], extension)
    except RuleError as e:
        return {"proposal_id": str(p.id), "status": p.status, "detail": str(e)}
    if name == p.filename:
        return done("unchanged", "nom déjà en place", name)
    # Le fichier doit être celui pour lequel la proposition a été faite.
    if (
        p.fingerprint is None
        or p.source_version != p.fingerprint
        or connector.current_version(p.external_id) != p.fingerprint
    ):
        return done("stale", "le fichier a changé depuis la proposition : demandez une nouvelle proposition")
    try:
        new_id = connector.rename(p.external_id, name)
    except FileExistsError:
        return done("failed", "un autre fichier porte déjà ce nom")
    except (AccessDeniedError, NotFoundError, PermissionError, OSError) as e:
        return done("failed", f"renommage impossible : {type(e).__name__}")
    try:
        with conn.begin_nested():
            # Une ancienne fiche supprimée portant ce nom céderait sa place (identifiant unique par source).
            conn.execute(
                text("DELETE FROM documents WHERE source_id = :s AND external_id = :x AND deleted_at IS NOT NULL"),
                {"s": b.source_id, "x": new_id},
            )
            conn.execute(
                text("""UPDATE documents SET external_id = :x, filename = :n, title = :t, updated_at = now()
                        WHERE id = :d"""),
                {"x": new_id, "n": name, "t": PurePosixPath(name).stem[:500], "d": p.document_id},
            )
    except IntegrityError:
        # Une synchronisation a vu le nouveau nom avant nous : le fichier reprend le sien, rien n'est à moitié fait.
        with contextlib.suppress(AccessDeniedError, NotFoundError, OSError):
            connector.rename(new_id, p.filename)
        return done("failed", "une synchronisation est en cours : réessayez dans un instant")
    record(
        conn,
        user.org_id,
        "document.rename",
        actor=user.user_id,
        target_type="document",
        target_id=str(p.document_id),
        details={
            "old": p.filename,
            "new": name,
            "batch": str(b.id),
            "rule": b.rule_name,
            "modified_by_user": name != p.proposed_name,
        },
    )
    return done("applied", "", name)


def _sync_later(conn, org_id, source_id) -> None:
    """Synchronisation de contrôle : sans effet si tout est cohérent (même version, pas de
    réindexation), elle rattrape un renommage survenu pendant une synchronisation en cours."""
    payload = {"source_id": str(source_id), "mode": "full"}
    if enqueue(conn, org_id, "sync_source", payload, dedup_key=f"sync:{source_id}", priority=20) is None:
        enqueue(conn, org_id, "sync_source", payload, dedup_key=f"sync:{source_id}:suite", priority=20)


# ------------------------------------------------------------------ retour arrière


@router.post("/renaming/batches/{batch_id}/revert", dependencies=[Depends(desktop_only)])
def revert(batch_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Rend leur ancien nom aux fichiers renommés par ce lot, s'ils n'ont pas changé depuis."""
    results = []
    with state.db.org(user.org_id) as conn:
        b, src = _batch(conn, batch_id, user)
        connector = open_connector(conn, user.org_id, src.id, src.kind, src.config, src.secret_id)
        ids = (
            conn.execute(
                text(
                    "SELECT id FROM rename_proposals WHERE batch_id = :b AND status = 'applied' "
                    "ORDER BY applied_at DESC"
                ),
                {"b": batch_id},
            )
            .scalars()
            .all()
        )
    reverted = 0
    for pid in ids:
        with state.db.org(user.org_id) as conn:
            p = conn.execute(
                text("""SELECT p.id, p.old_name, p.final_name, p.fingerprint, d.id AS document_id, d.external_id,
                               d.filename FROM rename_proposals p JOIN documents d ON d.id = p.document_id
                        WHERE p.id = :p FOR UPDATE OF p"""),
                {"p": pid},
            ).first()
            if p.filename != p.final_name or connector.current_version(p.external_id) != p.fingerprint:
                results.append(
                    {"proposal_id": str(pid), "status": "applied", "detail": "fichier modifié depuis : non annulé"}
                )
                continue
            try:
                old_id = connector.rename(p.external_id, p.old_name)
            except FileExistsError:
                results.append(
                    {
                        "proposal_id": str(pid),
                        "status": "applied",
                        "detail": "l'ancien nom est repris par un autre fichier",
                    }
                )
                continue
            except (AccessDeniedError, NotFoundError, OSError) as e:
                results.append(
                    {
                        "proposal_id": str(pid),
                        "status": "applied",
                        "detail": f"annulation impossible : {type(e).__name__}",
                    }
                )
                continue
            try:
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "DELETE FROM documents WHERE source_id = :s AND external_id = :x AND deleted_at IS NOT NULL"
                        ),
                        {"s": b.source_id, "x": old_id},
                    )
                    conn.execute(
                        text(
                            "UPDATE documents SET external_id = :x, filename = :n, title = :t, updated_at = now() "
                            "WHERE id = :d"
                        ),
                        {"x": old_id, "n": p.old_name, "t": PurePosixPath(p.old_name).stem[:500], "d": p.document_id},
                    )
            except IntegrityError:  # une synchronisation a déjà vu l'ancien nom : même recul qu'à l'aller
                with contextlib.suppress(AccessDeniedError, NotFoundError, OSError):
                    connector.rename(old_id, p.final_name)
                results.append(
                    {
                        "proposal_id": str(pid),
                        "status": "applied",
                        "detail": "une synchronisation est en cours : réessayez dans un instant",
                    }
                )
                continue
            conn.execute(
                text(
                    "UPDATE rename_proposals SET status = 'reverted', decided_by = :u, decided_at = now() WHERE id = :p"
                ),
                {"u": user.user_id, "p": pid},
            )
            record(
                conn,
                user.org_id,
                "document.rename_revert",
                actor=user.user_id,
                target_type="document",
                target_id=str(p.document_id),
                details={"from": p.final_name, "to": p.old_name, "batch": str(batch_id)},
            )
            reverted += 1
            results.append({"proposal_id": str(pid), "status": "reverted", "detail": ""})
    if reverted:
        with state.db.org(user.org_id) as conn:
            _sync_later(conn, user.org_id, src.id)
    return {"results": results, "reverted": reverted}
