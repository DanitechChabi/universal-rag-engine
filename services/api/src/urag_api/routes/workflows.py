# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Workflows : tâches, affectation, validation humaine, circuits, actions suggérées (ADR-0062, docs/WORKFLOWS.md §4).

Le lien vers un document n'est montré qu'à qui peut le lire (droits revérifiés à chaque lecture) ; la
conversation d'origine reste privée. Les suggestions du modèle préremplissent un formulaire : rien n'est
créé sans une personne.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from urag_core.agents import is_admin
from urag_core.audit import record
from urag_core.permissions import AccessScope, late_check
from urag_core.versions import visible_document
from urag_core.workflows import (
    ASSIGNABLE,
    MAX_STEPS,
    TASK_VISIBLE,
    TEMPLATES,
    WORKFLOW_VISIBLE,
    Step,
    WorkflowError,
    assignable,
    cancel_workflow,
    create_workflow,
    decide,
    log_event,
    set_status,
)

from ..deps import CAN_ASK, CurrentUser, get_state, problem, require
from ..state import AppState
from .chat import conversation_view

router = APIRouter(tags=["workflows"])

Priority = Literal["basse", "normale", "haute"]


def _strip(v: str) -> str:
    return v.strip()


class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    kind: Literal["tache", "validation"] = "tache"
    priority: Priority = "normale"
    due_date: date | None = None
    assignee_id: uuid.UUID
    document_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    origin: Literal["manuelle", "suggestion"] = "manuelle"

    _s = field_validator("title", "description")(_strip)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: Priority | None = None
    due_date: date | None = None
    clear_due_date: bool = False
    assignee_id: uuid.UUID | None = None


class StatusIn(BaseModel):
    status: Literal["a_faire", "en_cours", "terminee", "annulee"]


class DecisionIn(BaseModel):
    decision: Literal["approuve", "corrections", "refuse"]
    comment: str = Field(default="", max_length=2000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    _s = field_validator("body")(_strip)


class StepIn(BaseModel):
    kind: Literal["tache", "validation"] = "tache"
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    assignee_id: uuid.UUID
    due_date: date | None = None

    _s = field_validator("title", "description")(_strip)


class WorkflowIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    template: str | None = Field(default=None, pattern=r"^[a-z][a-z-]{1,31}$")
    document_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    steps: list[StepIn] = Field(min_length=2, max_length=MAX_STEPS)

    _s = field_validator("title", "description")(_strip)


class CancelIn(BaseModel):
    reason: str = Field(default="", max_length=2000)


def _fail(exc: WorkflowError):
    return problem(exc.status, exc.code, exc.message)


class _Ctx:
    """Contexte d'une requête : droits, administrateur, cache des documents visibles et des noms."""

    def __init__(self, conn, user: CurrentUser, state: AppState) -> None:
        self.conn = conn
        self.user = user
        self.state = state
        self.admin = is_admin(conn, user.user_id)
        self._scope: AccessScope | None = None
        self._docs: dict[uuid.UUID, dict | None] = {}
        self._names: dict[uuid.UUID, str] = {}

    @property
    def params(self) -> dict:
        return {"u": self.user.user_id, "admin": self.admin}

    def scope(self) -> AccessScope:
        if self._scope is None:
            self._scope = AccessScope.for_user(self.conn, self.user.org_id, self.user.user_id)
        return self._scope

    def documents(self, ids: set[uuid.UUID]) -> None:
        """Titres des documents lisibles par la personne ; contrôle tardif groupé quand il est actif."""
        todo = [i for i in ids if i not in self._docs]
        visible = {}
        for doc_id in todo:
            doc = visible_document(self.conn, self.scope(), doc_id, None)
            if doc is not None:
                visible[doc.id] = doc.title
        allowed = set(visible)
        if allowed and self.state.settings.late_access_check:
            allowed = late_check(self.conn, self.scope(), list(allowed))
        for doc_id in todo:
            self._docs[doc_id] = {"id": str(doc_id), "title": visible[doc_id]} if doc_id in allowed else None

    def document(self, doc_id: uuid.UUID | None) -> dict | None:
        if doc_id is None:
            return None
        self.documents({doc_id})
        return self._docs[doc_id] or {"id": None, "title": None, "hidden": True}

    def name(self, user_id: uuid.UUID | None) -> dict | None:
        if user_id is None:
            return None
        if user_id not in self._names:
            self._names[user_id] = (
                self.conn.execute(text("SELECT display_name FROM users WHERE id = :u"), {"u": user_id}).scalar()
                or "Compte supprimé"
            )
        return {"id": str(user_id), "name": self._names[user_id]}

    def my_message(self, message_id: uuid.UUID | None) -> uuid.UUID | None:
        """Conversation d'origine, seulement si elle appartient à la personne."""
        if message_id is None:
            return None
        return self.conn.execute(
            text("""SELECT c.id FROM messages m JOIN conversations c ON c.id = m.conversation_id
                    WHERE m.id = :m AND c.user_id = :u AND c.deleted_at IS NULL"""),
            {"m": message_id, "u": self.user.user_id},
        ).scalar_one_or_none()


def _task_view(ctx: _Ctx, t, workflow=None) -> dict:
    me = ctx.user.user_id
    editor = ctx.admin or (t.created_by is not None and t.created_by == me)
    open_ = t.status in ("a_faire", "en_cours")
    conversation = ctx.my_message(t.message_id)
    wf_open = workflow is None or workflow.status == "en_cours"
    return {
        "id": str(t.id),
        "title": t.title,
        "description": t.description,
        "kind": t.kind,
        "status": t.status,
        "priority": t.priority,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "overdue": bool(t.due_date and open_ and t.due_date < date.today()),
        "origin": t.origin,
        "decision": t.decision,
        "decided_at": t.decided_at,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
        "completed_at": t.completed_at,
        "created_by": ctx.name(t.created_by),
        "assignee": ctx.name(t.assignee_id),
        "assigned_to_me": t.assignee_id == me,
        "unseen": t.assignee_id == me and not t.assignee_seen and open_,
        "document": ctx.document(t.document_id),
        "conversation_id": str(conversation) if conversation else None,
        "workflow": (
            {"id": str(workflow.id), "title": workflow.title, "status": workflow.status, "position": t.position}
            if workflow is not None
            else None
        ),
        "can": {
            "edit": editor and t.status != "annulee" and wf_open,
            "status": (editor or t.assignee_id == me) and t.status != "bloquee" and wf_open,
            "decide": t.kind == "validation" and t.assignee_id == me and open_ and wf_open,
            "delete": editor and t.workflow_id is None,
            "comment": True,
        },
    }


def _load_task(ctx: _Ctx, task_id: uuid.UUID):
    row = ctx.conn.execute(
        text(f"SELECT t.* FROM tasks t WHERE t.id = :t AND {TASK_VISIBLE}"), {"t": task_id, **ctx.params}
    ).first()
    if row is None:
        raise problem(404, "task.not_found", "Tâche introuvable")
    return row


def _workflow_row(ctx: _Ctx, workflow_id: uuid.UUID | None):
    if workflow_id is None:
        return None
    return ctx.conn.execute(text("SELECT * FROM workflows WHERE id = :w"), {"w": workflow_id}).first()


def _events(ctx: _Ctx, *, task_id: uuid.UUID | None = None, workflow_id: uuid.UUID | None = None) -> list[dict]:
    rows = ctx.conn.execute(
        text("""SELECT e.id, e.task_id, e.kind, e.body, e.data, e.created_at, e.actor_id, t.title AS task_title
                FROM task_events e LEFT JOIN tasks t ON t.id = e.task_id
                WHERE (CAST(:t AS uuid) IS NOT NULL AND e.task_id = :t)
                   OR (CAST(:w AS uuid) IS NOT NULL AND e.workflow_id = :w)
                ORDER BY e.id LIMIT 300"""),
        {"t": task_id, "w": workflow_id},
    ).all()
    return [
        {
            "id": r.id,
            "task_id": str(r.task_id) if r.task_id else None,
            "task_title": r.task_title,
            "kind": r.kind,
            "body": r.body,
            "data": r.data,
            "created_at": r.created_at,
            "actor": ctx.name(r.actor_id),
        }
        for r in rows
    ]


def _check_links(ctx: _Ctx, document_id: uuid.UUID | None, message_id: uuid.UUID | None) -> None:
    if document_id is not None:
        ctx.documents({document_id})
        if ctx._docs[document_id] is None:
            raise problem(422, "task.bad_document", "Document introuvable")
    if message_id is not None and ctx.my_message(message_id) is None:
        raise problem(422, "task.bad_message", "Réponse introuvable")


def _check_assignee(ctx: _Ctx, assignee_id: uuid.UUID) -> None:
    if not assignable(ctx.conn, assignee_id):
        raise problem(422, "task.bad_assignee", "Cette personne ne peut pas recevoir de tâche")


def _workflow_view(ctx: _Ctx, wf, detail: bool = False) -> dict:
    steps = ctx.conn.execute(text("SELECT * FROM tasks WHERE workflow_id = :w ORDER BY position"), {"w": wf.id}).all()
    me = ctx.user.user_id
    current = next((s for s in steps if s.status in ("a_faire", "en_cours")), None)
    out = {
        "id": str(wf.id),
        "title": wf.title,
        "description": wf.description,
        "template": wf.template,
        "status": wf.status,
        "created_by": ctx.name(wf.created_by),
        "created_at": wf.created_at,
        "updated_at": wf.updated_at,
        "completed_at": wf.completed_at,
        "document": ctx.document(wf.document_id),
        "current_position": current.position if current else None,
        "steps": [_task_view(ctx, s, wf) for s in steps],
        "can_cancel": wf.status == "en_cours" and (ctx.admin or (wf.created_by is not None and wf.created_by == me)),
    }
    if detail:
        conversation = ctx.my_message(wf.message_id)
        out["conversation_id"] = str(conversation) if conversation else None
        out["events"] = _events(ctx, workflow_id=wf.id)
    return out


# ----------------------------------------------------------------------------------------- lectures


@router.get("/tasks/people")
def people(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Personnes à qui confier une tâche : nom affiché seulement."""
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(text(f"{ASSIGNABLE} ORDER BY lower(u.display_name)")).all()
        return {"items": [{"id": str(r.id), "name": r.display_name, "me": r.id == user.user_id} for r in rows]}


@router.get("/tasks/templates")
def templates(user: CurrentUser = Depends(require(*CAN_ASK))):
    return {
        "items": [
            {
                "key": t.key,
                "name": t.name,
                "description": t.description,
                "steps": [{"kind": k, "title": title} for k, title in t.steps],
            }
            for t in TEMPLATES
        ]
    }


@router.get("/tasks/summary")
def summary(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Pastille du menu : tâches ouvertes qui m'attendent, dont celles pas encore vues."""
    with state.db.org(user.org_id) as conn:
        r = conn.execute(
            text("""SELECT count(*) AS open, count(*) FILTER (WHERE NOT assignee_seen) AS unseen,
                           count(*) FILTER (WHERE due_date < current_date) AS overdue
                    FROM tasks WHERE assignee_id = :u AND status IN ('a_faire', 'en_cours')"""),
            {"u": user.user_id},
        ).first()
        return {"open": r.open, "unseen": r.unseen, "overdue": r.overdue}


@router.get("/tasks")
def list_tasks(
    view: Literal["moi", "confiees", "circuits", "toutes"] = "moi",
    state_filter: Literal["ouvertes", "closes", "toutes"] = Query("ouvertes", alias="etat"),
    message_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        if view == "circuits":
            closed = {"ouvertes": "w.status = 'en_cours'", "closes": "w.status <> 'en_cours'", "toutes": "true"}
            rows = conn.execute(
                text(f"""SELECT w.* FROM workflows w WHERE {WORKFLOW_VISIBLE} AND {closed[state_filter]}
                         ORDER BY w.status = 'en_cours' DESC, w.updated_at DESC LIMIT 200"""),
                ctx.params,
            ).all()
            return {"items": [_workflow_view(ctx, w) for w in rows], "admin": ctx.admin}
        where = {
            "moi": "t.assignee_id = :u AND t.status <> 'bloquee'",
            "confiees": "t.created_by = :u AND (t.assignee_id IS DISTINCT FROM :u OR t.workflow_id IS NULL)",
            "toutes": "true" if ctx.admin else "false",
        }[view]
        if message_id is not None:
            # Tâches nées de cette réponse, et chaque circuit né d'elle (par sa première étape).
            where = """(t.message_id = :m OR (t.position = 1 AND EXISTS (
                SELECT 1 FROM workflows w WHERE w.id = t.workflow_id AND w.message_id = :m)))"""
        status = {
            "ouvertes": "t.status IN ('a_faire', 'en_cours', 'bloquee')",
            "closes": "t.status IN ('terminee', 'annulee')",
            "toutes": "true",
        }[state_filter if message_id is None else "toutes"]
        rows = conn.execute(
            text(f"""SELECT t.* FROM tasks t WHERE {TASK_VISIBLE} AND {where} AND {status}
                     ORDER BY t.status IN ('terminee', 'annulee'), t.due_date NULLS LAST,
                              t.priority = 'haute' DESC, t.updated_at DESC LIMIT 300"""),
            {**ctx.params, "m": message_id},
        ).all()
        ctx.documents({r.document_id for r in rows if r.document_id})
        workflows = {}
        for r in rows:
            if r.workflow_id and r.workflow_id not in workflows:
                workflows[r.workflow_id] = _workflow_row(ctx, r.workflow_id)
        return {
            "items": [_task_view(ctx, r, workflows.get(r.workflow_id)) for r in rows],
            "admin": ctx.admin,
        }


@router.get("/tasks/{task_id}")
def get_task(task_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        if row.assignee_id == user.user_id and not row.assignee_seen and row.status != "bloquee":
            conn.execute(text("UPDATE tasks SET assignee_seen = true WHERE id = :t"), {"t": task_id})
        wf = _workflow_row(ctx, row.workflow_id)
        out = _task_view(ctx, row, wf)
        out["unseen"] = False
        out["events"] = _events(ctx, task_id=task_id)
        if wf is not None:
            out["workflow"]["steps"] = [
                {
                    "id": str(s.id),
                    "position": s.position,
                    "title": s.title,
                    "kind": s.kind,
                    "status": s.status,
                    "decision": s.decision,
                    "assignee": ctx.name(s.assignee_id),
                }
                for s in conn.execute(
                    text("SELECT * FROM tasks WHERE workflow_id = :w ORDER BY position"), {"w": wf.id}
                ).all()
            ]
        return out


# ----------------------------------------------------------------------------------------- tâches


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        _check_assignee(ctx, body.assignee_id)
        _check_links(ctx, body.document_id, body.message_id)
        task_id = conn.execute(
            text("""INSERT INTO tasks (org_id, kind, title, description, priority, due_date, origin, created_by,
                                       assignee_id, assignee_seen, document_id, message_id)
                    VALUES (:o, CAST(:k AS task_kind), :t, :d, :p, :due, :origin, :u, :a, :seen, :doc, :m)
                    RETURNING id"""),
            {
                "o": user.org_id,
                "k": body.kind,
                "t": body.title,
                "d": body.description,
                "p": body.priority,
                "due": body.due_date,
                "origin": body.origin,
                "u": user.user_id,
                "a": body.assignee_id,
                "seen": body.assignee_id == user.user_id,
                "doc": body.document_id,
                "m": body.message_id,
            },
        ).scalar_one()
        log_event(conn, user.org_id, user.user_id, "creation", task_id=task_id, data={"genre": body.kind})
        record(
            conn,
            user.org_id,
            "task.create",
            actor=user.user_id,
            target_type="task",
            target_id=str(task_id),
            details={
                "genre": body.kind,
                "origine": body.origin,
                "affectee_a_soi": body.assignee_id == user.user_id,
                "document": body.document_id is not None,
            },
        )
        return _task_view(ctx, _load_task(ctx, task_id))


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: uuid.UUID,
    body: TaskPatch,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        view = _task_view(ctx, row, _workflow_row(ctx, row.workflow_id))
        if not view["can"]["edit"]:
            raise problem(403, "task.forbidden", "Seuls son auteur et les administrateurs peuvent la modifier")
        changes: dict = {}
        if body.title is not None and body.title.strip() != row.title:
            changes["title"] = body.title.strip()
        if body.description is not None and body.description.strip() != row.description:
            changes["description"] = body.description.strip()
        if body.priority is not None and body.priority != row.priority:
            changes["priority"] = body.priority
        if body.clear_due_date and row.due_date is not None:
            changes["due_date"] = None
        elif body.due_date is not None and body.due_date != row.due_date:
            changes["due_date"] = body.due_date
        reassigned = body.assignee_id is not None and body.assignee_id != row.assignee_id
        if reassigned:
            _check_assignee(ctx, body.assignee_id)
            changes["assignee_id"] = body.assignee_id
        if not changes:
            return view
        sets = ", ".join(f"{k} = :{k}" for k in changes)
        extra = ", assignee_seen = false" if reassigned and body.assignee_id != user.user_id else ""
        conn.execute(
            text(f"UPDATE tasks SET {sets}{extra}, updated_at = now() WHERE id = :t"), {"t": task_id, **changes}
        )
        if reassigned:
            log_event(
                conn,
                user.org_id,
                user.user_id,
                "affectation",
                task_id=task_id,
                workflow_id=row.workflow_id,
                data={"a": str(body.assignee_id)},
            )
        if "due_date" in changes:
            due = changes["due_date"]
            log_event(
                conn,
                user.org_id,
                user.user_id,
                "echeance",
                task_id=task_id,
                workflow_id=row.workflow_id,
                data={"echeance": due.isoformat() if due else None},
            )
        other = sorted(set(changes) - {"assignee_id", "due_date"})
        if other:
            log_event(
                conn,
                user.org_id,
                user.user_id,
                "modification",
                task_id=task_id,
                workflow_id=row.workflow_id,
                data={"champs": other},
            )
        record(
            conn,
            user.org_id,
            "task.assign" if reassigned else "task.update",
            actor=user.user_id,
            target_type="task",
            target_id=str(task_id),
            details={"champs": sorted(changes)},
        )
        return _task_view(ctx, _load_task(ctx, task_id), _workflow_row(ctx, row.workflow_id))


@router.post("/tasks/{task_id}/status")
def change_status(
    task_id: uuid.UUID,
    body: StatusIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        editor = ctx.admin or row.created_by == user.user_id
        if not editor and row.assignee_id != user.user_id:
            raise problem(403, "task.forbidden", "Seules la personne affectée et l'auteur changent son état")
        try:
            wf_status = set_status(conn, user.org_id, task_id, body.status, user.user_id)
        except WorkflowError as exc:
            raise _fail(exc) from None
        record(
            conn,
            user.org_id,
            "task.status",
            actor=user.user_id,
            target_type="task",
            target_id=str(task_id),
            details={"avant": row.status, "etat": body.status, **({"circuit": wf_status} if wf_status else {})},
        )
        return _task_view(ctx, _load_task(ctx, task_id), _workflow_row(ctx, row.workflow_id))


@router.post("/tasks/{task_id}/decision")
def task_decision(
    task_id: uuid.UUID,
    body: DecisionIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        try:
            wf_status = decide(conn, user.org_id, task_id, body.decision, body.comment, user.user_id)
        except WorkflowError as exc:
            raise _fail(exc) from None
        record(
            conn,
            user.org_id,
            "task.decision",
            actor=user.user_id,
            target_type="task",
            target_id=str(task_id),
            details={"decision": body.decision, **({"circuit": wf_status} if wf_status else {})},
        )
        return _task_view(ctx, _load_task(ctx, task_id), _workflow_row(ctx, row.workflow_id))


@router.post("/tasks/{task_id}/comments", status_code=201)
def comment(
    task_id: uuid.UUID,
    body: CommentIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    if not body.body:
        raise problem(422, "task.empty_comment", "Commentaire vide")
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        log_event(
            conn, user.org_id, user.user_id, "commentaire", task_id=task_id, workflow_id=row.workflow_id, body=body.body
        )
        record(conn, user.org_id, "task.comment", actor=user.user_id, target_type="task", target_id=str(task_id))
        return {"events": _events(ctx, task_id=task_id)}


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(
    task_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        row = _load_task(ctx, task_id)
        if row.workflow_id is not None:
            raise problem(409, "task.in_workflow", "Une étape de circuit ne se supprime pas : annulez le circuit")
        if not (ctx.admin or row.created_by == user.user_id):
            raise problem(403, "task.forbidden", "Seuls son auteur et les administrateurs peuvent la supprimer")
        conn.execute(text("DELETE FROM tasks WHERE id = :t"), {"t": task_id})
        record(conn, user.org_id, "task.delete", actor=user.user_id, target_type="task", target_id=str(task_id))


# ----------------------------------------------------------------------------------------- circuits


@router.post("/workflows", status_code=201)
def new_workflow(
    body: WorkflowIn, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        for s in body.steps:
            _check_assignee(ctx, s.assignee_id)
        _check_links(ctx, body.document_id, body.message_id)
        try:
            workflow_id = create_workflow(
                conn,
                user.org_id,
                user.user_id,
                body.title,
                [Step(s.kind, s.title, s.assignee_id, s.description, s.due_date) for s in body.steps],
                description=body.description,
                template=body.template,
                document_id=body.document_id,
                message_id=body.message_id,
            )
        except WorkflowError as exc:
            raise _fail(exc) from None
        # La première étape confiée à soi-même est déjà « vue ».
        conn.execute(
            text("UPDATE tasks SET assignee_seen = true WHERE workflow_id = :w AND assignee_id = :u"),
            {"w": workflow_id, "u": user.user_id},
        )
        record(
            conn,
            user.org_id,
            "workflow.create",
            actor=user.user_id,
            target_type="workflow",
            target_id=str(workflow_id),
            details={
                "etapes": len(body.steps),
                "validations": sum(1 for s in body.steps if s.kind == "validation"),
                **({"modele": body.template} if body.template else {}),
            },
        )
        wf = _workflow_row(ctx, workflow_id)
        return _workflow_view(ctx, wf, detail=True)


def _load_workflow(ctx: _Ctx, workflow_id: uuid.UUID):
    row = ctx.conn.execute(
        text(f"SELECT w.* FROM workflows w WHERE w.id = :w AND {WORKFLOW_VISIBLE}"), {"w": workflow_id, **ctx.params}
    ).first()
    if row is None:
        raise problem(404, "workflow.not_found", "Circuit introuvable")
    return row


@router.get("/workflows/{workflow_id}")
def get_workflow(
    workflow_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        return _workflow_view(ctx, _load_workflow(ctx, workflow_id), detail=True)


@router.post("/workflows/{workflow_id}/cancel")
def cancel(
    workflow_id: uuid.UUID,
    body: CancelIn,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        ctx = _Ctx(conn, user, state)
        wf = _load_workflow(ctx, workflow_id)
        if not (ctx.admin or wf.created_by == user.user_id):
            raise problem(403, "workflow.forbidden", "Seuls son auteur et les administrateurs peuvent l'annuler")
        try:
            cancel_workflow(conn, user.org_id, workflow_id, user.user_id, body.reason)
        except WorkflowError as exc:
            raise _fail(exc) from None
        record(
            conn, user.org_id, "workflow.cancel", actor=user.user_id, target_type="workflow", target_id=str(workflow_id)
        )
        return _workflow_view(ctx, _workflow_row(ctx, workflow_id), detail=True)


# ----------------------------------------------------------------------------------------- suggestions


@router.post("/messages/{message_id}/actions")
def suggest(
    message_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)
):
    """Actions suggérées sous une réponse : propositions à valider, jamais exécutées.

    Une réponse masquée (document cité devenu inaccessible) ne sert pas de base à des suggestions."""
    with state.db.org(user.org_id) as conn:
        conversation = conn.execute(
            text("""SELECT c.id FROM messages m JOIN conversations c ON c.id = m.conversation_id
                    WHERE m.id = :m AND m.role = 'assistant' AND c.user_id = :u AND c.deleted_at IS NULL"""),
            {"m": message_id, "u": user.user_id},
        ).scalar_one_or_none()
    if conversation is None:
        raise problem(404, "message.not_found", "Réponse introuvable")
    view = conversation_view(state, user, conversation)
    if any(m["id"] == str(message_id) and m["masked"] for m in view["messages"]):
        raise problem(409, "message.masked", "Cette réponse cite un document qui ne vous est plus accessible")
    result = state.rag.suggest_actions(user.org_id, user.user_id, message_id)
    if result is None:
        raise problem(404, "message.not_found", "Réponse introuvable")
    return result
