# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Agents IA personnalisés et espaces visibles par leurs membres (ADR-0060, docs/AGENTS.md §3).

Un agent restreint, il n'élargit jamais : son périmètre devient un filtre de sources, appliqué après
les clés d'accès de la personne qui pose la question. Partager un agent ne donne aucun droit sur les
documents.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from urag_core.agent_express import NEED_MAX, NEED_MIN
from urag_core.agents import (
    COLORS,
    ICONS,
    TEMPLATES,
    VISIBLE,
    is_admin,
    member_space_ids,
)
from urag_core.audit import record
from urag_core.retrieval import SearchBusy

from ..deps import CAN_ASK, DOC_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["agents"])

Task = Literal[
    "question",
    "discussion",
    "synthese",
    "comparaison",
    "chronologie",
    "extraction",
    "approfondie",
    "contradictions",
    "versions",
]


class Grant(BaseModel):
    principal_type: Literal["user", "group"]
    principal_id: uuid.UUID


class Scope(BaseModel):
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    source_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class AgentIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=300)
    icon: str = "sparkle"
    color: str = "or"
    instructions: str = Field(default="", max_length=4000)
    default_task: Task = "question"
    starters: list[str] = Field(default_factory=list, max_length=4)
    web: bool = False
    model_id: uuid.UUID | None = None
    visibility: Literal["private", "shared", "organization"] = "private"
    template: str | None = Field(default=None, pattern=r"^[a-z][a-z-]{1,31}$")
    scope: Scope = Field(default_factory=Scope)
    grants: list[Grant] = Field(default_factory=list, max_length=200)

    @field_validator("name", "description", "instructions")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("icon")
    @classmethod
    def _icon(cls, v: str) -> str:
        if v not in ICONS:
            raise ValueError("icône inconnue")
        return v

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if v not in COLORS:
            raise ValueError("couleur inconnue")
        return v

    @field_validator("starters")
    @classmethod
    def _starters(cls, v: list[str]) -> list[str]:
        out = [s.strip() for s in v if s and s.strip()]
        if any(len(s) > 200 for s in out):
            raise ValueError("question d'amorce trop longue (200 caractères au plus)")
        return out


def _can_edit(row, user: CurrentUser, admin: bool) -> bool:
    return admin or (row.owner_id is not None and row.owner_id == user.user_id)


def _scope_view(conn, agent_id: uuid.UUID) -> dict:
    rows = conn.execute(
        text("""SELECT s.space_id, sp.name AS space_name, sp.kind::text AS kind, s.source_id, so.name AS source_name
                FROM agent_scopes s
                LEFT JOIN spaces sp ON sp.id = s.space_id
                LEFT JOIN sources so ON so.id = s.source_id
                WHERE s.agent_id = :a ORDER BY sp.name NULLS LAST, so.name"""),
        {"a": agent_id},
    ).all()
    return {
        "spaces": [
            {"id": str(r.space_id), "name": r.space_name, "kind": r.kind} for r in rows if r.space_id is not None
        ],
        "sources": [{"id": str(r.source_id), "name": r.source_name} for r in rows if r.source_id is not None],
    }


def _grants_view(conn, agent_id: uuid.UUID) -> list[dict]:
    rows = conn.execute(
        text("""SELECT g.principal_type::text AS type, g.principal_id,
                       coalesce(u.display_name, gr.name) AS name
                FROM agent_grants g
                LEFT JOIN users u ON g.principal_type = 'user' AND u.id = g.principal_id
                LEFT JOIN groups gr ON g.principal_type = 'group' AND gr.id = g.principal_id
                WHERE g.agent_id = :a ORDER BY name"""),
        {"a": agent_id},
    ).all()
    return [{"principal_type": r.type, "principal_id": str(r.principal_id), "name": r.name} for r in rows]


def _view(conn, row, user: CurrentUser, admin: bool, detail: bool = False) -> dict:
    owner = (
        conn.execute(text("SELECT display_name FROM users WHERE id = :u"), {"u": row.owner_id}).scalar()
        if row.owner_id
        else None
    )
    editable = _can_edit(row, user, admin)
    out = {
        "id": str(row.id),
        "name": row.name,
        "description": row.description,
        "icon": row.icon,
        "color": row.color,
        "default_task": row.default_task,
        "starters": list(row.starters or []),
        "web": row.web,
        "model_id": str(row.model_id) if row.model_id else None,
        "visibility": row.visibility,
        "template": row.template,
        "owner": {"id": str(row.owner_id), "name": owner} if row.owner_id else None,
        "mine": row.owner_id == user.user_id,
        "can_edit": editable,
        "scope": _scope_view(conn, row.id),
        "updated_at": row.updated_at,
    }
    # Les consignes ne sont montrées qu'à qui peut modifier l'agent ou l'utilise (lecture seule).
    if detail or editable:
        out["instructions"] = row.instructions
    if editable:
        out["grants"] = _grants_view(conn, row.id) if row.visibility == "shared" else []
    return out


def _load(conn, agent_id: uuid.UUID, user: CurrentUser):
    row = conn.execute(
        text(f"SELECT a.* FROM agents a WHERE a.id = :a AND {VISIBLE}"), {"a": agent_id, "u": user.user_id}
    ).first()
    if row is None:
        raise problem(404, "agent.not_found", "Agent introuvable")
    return row


def _check(conn, body: AgentIn, user: CurrentUser, admin: bool, previous=None) -> None:
    """Partage réservé à l'administrateur ; périmètre limité à ce que la personne peut désigner."""
    unchanged_share = (
        previous is not None
        and previous.visibility == body.visibility
        and body.visibility != "shared"  # la liste des personnes peut changer : vérifiée ci-dessous
    )
    if body.visibility != "private" and not admin and not unchanged_share:
        raise problem(403, "agent.share_forbidden", "Seul un administrateur peut partager un agent")
    if body.grants and body.visibility != "shared":
        raise problem(422, "agent.bad_grants", "Personnes et groupes : seulement pour un agent partagé")
    if body.visibility == "shared" and not admin:
        current = set()
        if previous is not None:
            current = {
                (g["principal_type"], g["principal_id"]) for g in _grants_view(conn, previous.id)
            }  # un non-administrateur ne peut pas modifier la liste
        if {(g.principal_type, str(g.principal_id)) for g in body.grants} != current:
            raise problem(403, "agent.share_forbidden", "Seul un administrateur peut partager un agent")
    for g in body.grants:
        table = "users" if g.principal_type == "user" else "groups"
        if conn.execute(text(f"SELECT 1 FROM {table} WHERE id = :i"), {"i": g.principal_id}).first() is None:
            raise problem(422, "agent.bad_principal", "Utilisateur ou groupe inconnu")
    spaces = set(body.scope.space_ids)
    sources = set(body.scope.source_ids)
    if user.has(*DOC_ADMIN):
        found = conn.execute(
            text("SELECT id FROM spaces WHERE id = ANY(CAST(:s AS uuid[])) AND kind <> 'personnel'"),
            {"s": [str(x) for x in spaces]},
        ).scalars()
        allowed_spaces = set(found) | (spaces & member_space_ids(conn, user.user_id))
        allowed_sources = set(
            conn.execute(
                text("""SELECT so.id FROM sources so JOIN spaces sp ON sp.id = so.space_id
                        WHERE so.id = ANY(CAST(:s AS uuid[])) AND sp.kind <> 'personnel'"""),
                {"s": [str(x) for x in sources]},
            ).scalars()
        )
    else:
        allowed_spaces = member_space_ids(conn, user.user_id)
        allowed_sources = set(
            conn.execute(
                text("SELECT id FROM sources WHERE space_id = ANY(CAST(:s AS uuid[]))"),
                {"s": [str(x) for x in allowed_spaces]},
            ).scalars()
        )
    if not spaces <= allowed_spaces or not sources <= allowed_sources:
        raise problem(422, "agent.bad_scope", "Espace ou source hors de votre portée")
    if body.model_id is not None:
        ok = conn.execute(
            text("SELECT 1 FROM ai_models WHERE id = :m AND purpose = 'chat'"), {"m": body.model_id}
        ).first()
        if ok is None:
            raise problem(422, "agent.bad_model", "Modèle inconnu")


def _write_children(conn, org_id: uuid.UUID, agent_id: uuid.UUID, body: AgentIn) -> None:
    conn.execute(text("DELETE FROM agent_scopes WHERE agent_id = :a"), {"a": agent_id})
    for sp in dict.fromkeys(body.scope.space_ids):
        conn.execute(
            text("INSERT INTO agent_scopes (org_id, agent_id, space_id) VALUES (:o, :a, :s)"),
            {"o": org_id, "a": agent_id, "s": sp},
        )
    for so in dict.fromkeys(body.scope.source_ids):
        conn.execute(
            text("INSERT INTO agent_scopes (org_id, agent_id, source_id) VALUES (:o, :a, :s)"),
            {"o": org_id, "a": agent_id, "s": so},
        )
    conn.execute(text("DELETE FROM agent_grants WHERE agent_id = :a"), {"a": agent_id})
    if body.visibility == "shared":
        for g in {(g.principal_type, g.principal_id) for g in body.grants}:
            conn.execute(
                text("""INSERT INTO agent_grants (org_id, agent_id, principal_type, principal_id)
                        VALUES (:o, :a, CAST(:t AS principal_kind), :p)"""),
                {"o": org_id, "a": agent_id, "t": g[0], "p": g[1]},
            )


_FIELDS = """name = :name, description = :description, icon = :icon, color = :color,
             instructions = :instructions, default_task = :default_task, starters = CAST(:starters AS text[]),
             web = :web, model_id = :model_id, visibility = CAST(:visibility AS agent_visibility),
             template = :template"""


def _params(body: AgentIn) -> dict:
    return {
        "name": body.name,
        "description": body.description,
        "icon": body.icon,
        "color": body.color,
        "instructions": body.instructions,
        "default_task": body.default_task,
        "starters": body.starters,
        "web": body.web,
        "model_id": body.model_id,
        "visibility": body.visibility,
        "template": body.template,
    }


@router.get("/agents/templates")
def templates(user: CurrentUser = Depends(require(*CAN_ASK))):
    return {
        "items": [
            {
                "key": t.key,
                "name": t.name,
                "icon": t.icon,
                "color": t.color,
                "description": t.description,
                "default_task": t.default_task,
                "instructions": t.instructions,
                "starters": list(t.starters),
            }
            for t in TEMPLATES
        ]
    }


class NeedIn(BaseModel):
    need: str = Field(min_length=NEED_MIN, max_length=NEED_MAX)

    @field_validator("need")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < NEED_MIN:
            raise ValueError("besoin trop court")
        return v


@router.post("/agents/prepare")
def prepare(body: NeedIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Agent proposé à partir d'une phrase (ADR-0104) : une proposition à relire, rien n'est enregistré."""
    try:
        p = state.rag.prepare_agent(user.org_id, user.user_id, body.need)
    except SearchBusy as e:
        raise problem(503, "search.busy", "Beaucoup de recherches en cours. Réessayez dans un instant.") from e
    return {
        "draft": {
            "name": p.name,
            "description": p.description,
            "icon": p.icon,
            "color": p.color,
            "instructions": p.instructions,
            "default_task": p.default_task,
            "template": p.template,
            "starters": [q for q, _ in p.starters],
        },
        "proofs": [{"question": q, "document_id": str(d.document_id), "title": d.title} for q, d in p.starters],
        "missing": p.missing,
        "by_ai": p.by_ai,
    }


@router.get("/agents")
def list_agents(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        admin = is_admin(conn, user.user_id)
        rows = conn.execute(
            text(f"SELECT a.* FROM agents a WHERE {VISIBLE} ORDER BY lower(a.name)"), {"u": user.user_id}
        ).all()
        return {"items": [_view(conn, r, user, admin) for r in rows], "can_share": admin}


@router.get("/agents/{agent_id}")
def get_agent(
    agent_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        return _view(conn, _load(conn, agent_id, user), user, is_admin(conn, user.user_id), detail=True)


@router.post("/agents", status_code=201)
def create_agent(body: AgentIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        admin = is_admin(conn, user.user_id)
        _check(conn, body, user, admin)
        agent_id = conn.execute(
            text("""INSERT INTO agents (org_id, owner_id, name, description, icon, color, instructions, default_task,
                                        starters, web, model_id, visibility, template)
                    VALUES (:o, :u, :name, :description, :icon, :color, :instructions, :default_task,
                            CAST(:starters AS text[]), :web, :model_id, CAST(:visibility AS agent_visibility),
                            :template)
                    RETURNING id"""),
            {"o": user.org_id, "u": user.user_id, **_params(body)},
        ).scalar_one()
        _write_children(conn, user.org_id, agent_id, body)
        record(
            conn,
            user.org_id,
            "agent.create",
            actor=user.user_id,
            target_type="agent",
            target_id=str(agent_id),
            details={
                "visibilite": body.visibility,
                "perimetre": len(body.scope.space_ids) + len(body.scope.source_ids),
                **({"modele": body.template} if body.template else {}),
            },
        )
        row = conn.execute(text("SELECT * FROM agents WHERE id = :a"), {"a": agent_id}).first()
        return _view(conn, row, user, admin, detail=True)


@router.put("/agents/{agent_id}")
def update_agent(
    agent_id: uuid.UUID,
    body: AgentIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        admin = is_admin(conn, user.user_id)
        previous = _load(conn, agent_id, user)
        if not _can_edit(previous, user, admin):
            raise problem(403, "agent.forbidden", "Seuls son auteur et les administrateurs peuvent le modifier")
        _check(conn, body, user, admin, previous)
        if body.visibility == "private" and previous.owner_id is None:
            raise problem(422, "agent.no_owner", "Agent sans auteur : il ne peut pas devenir privé")
        conn.execute(
            text(f"UPDATE agents SET {_FIELDS}, updated_at = now() WHERE id = :a"), {"a": agent_id, **_params(body)}
        )
        _write_children(conn, user.org_id, agent_id, body)
        shared_changed = previous.visibility != body.visibility or body.visibility == "shared"
        record(
            conn,
            user.org_id,
            "agent.share" if shared_changed and body.visibility != "private" else "agent.update",
            actor=user.user_id,
            target_type="agent",
            target_id=str(agent_id),
            details={"visibilite": body.visibility, "partages": len(body.grants)},
        )
        row = conn.execute(text("SELECT * FROM agents WHERE id = :a"), {"a": agent_id}).first()
        return _view(conn, row, user, admin, detail=True)


@router.delete("/agents/{agent_id}", status_code=204)
def delete_agent(
    agent_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        admin = is_admin(conn, user.user_id)
        row = _load(conn, agent_id, user)
        if not _can_edit(row, user, admin):
            raise problem(403, "agent.forbidden", "Seuls son auteur et les administrateurs peuvent le supprimer")
        conn.execute(text("DELETE FROM agents WHERE id = :a"), {"a": agent_id})
        record(conn, user.org_id, "agent.delete", actor=user.user_id, target_type="agent", target_id=str(agent_id))


@router.get("/me/spaces")
def my_spaces(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Espaces dont on est membre ; un administrateur des documents voit aussi les autres espaces
    partagés (jamais les espaces personnels d'autrui)."""
    with state.db.org(user.org_id) as conn:
        member = member_space_ids(conn, user.user_id)
        rows = conn.execute(
            text("""SELECT sp.id, sp.name, sp.kind::text AS kind, sp.description,
                           (SELECT count(*) FROM sources so WHERE so.space_id = sp.id) AS sources
                    FROM spaces sp ORDER BY sp.kind = 'personnel' DESC, lower(sp.name)"""),
        ).all()
        admin = user.has(*DOC_ADMIN)
        return {
            "items": [
                {
                    "id": str(r.id),
                    "name": "Mes documents" if r.kind == "personnel" else r.name,
                    "kind": r.kind,
                    "description": r.description,
                    "sources": r.sources,
                    "member": r.id in member,
                }
                for r in rows
                if r.id in member or (admin and r.kind != "personnel")
            ]
        }
