# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Workflows (ADR-0062, docs/WORKFLOWS.md) : tâches, validation humaine, circuits à étapes, actions suggérées.

Rien ne s'exécute sans une personne : les suggestions du modèle ne sont que du texte, contrôlé ici, qui
préremplit un formulaire. Les transitions d'un circuit verrouillent le circuit (``FOR UPDATE``) pour que
deux décisions simultanées ne fassent pas sauter une étape.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.engine import Connection

PRIORITIES = ("basse", "normale", "haute")
KINDS = ("tache", "validation")
DECISIONS = ("approuve", "corrections", "refuse")
OPEN = ("a_faire", "en_cours")
CLOSED = ("terminee", "annulee")
MAX_STEPS = 8
MAX_SUGGESTIONS = 4


class WorkflowError(Exception):
    """Transition refusée ; ``code`` est repris tel quel par l'API."""

    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Step:
    kind: str
    title: str
    assignee_id: uuid.UUID | None = None
    description: str = ""
    due_date: date | None = None


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    description: str
    steps: tuple[tuple[str, str], ...]  # (genre, titre)


TEMPLATES: tuple[Template, ...] = (
    Template(
        "relecture",
        "Relecture puis approbation",
        "Une personne relit et corrige, une autre approuve.",
        (("tache", "Relire et corriger"), ("validation", "Approuver")),
    ),
    Template(
        "demande",
        "Traitement d'une demande",
        "Analyser la demande, la traiter, faire valider la réponse.",
        (("tache", "Analyser la demande"), ("tache", "Traiter la demande"), ("validation", "Valider la réponse")),
    ),
    Template(
        "procedure",
        "Mise à jour d'une procédure",
        "Rédiger la nouvelle version, la faire vérifier, la faire approuver, la diffuser.",
        (
            ("tache", "Rédiger la nouvelle version"),
            ("validation", "Vérifier le contenu"),
            ("validation", "Approuver la publication"),
            ("tache", "Diffuser aux équipes"),
        ),
    ),
)
TEMPLATE_KEYS = {t.key: t for t in TEMPLATES}

# Visibilité d'une tâche ``t`` pour la personne ``:u`` (``:admin`` : administrateur de l'organisation).
TASK_VISIBLE = """(:admin OR t.created_by = :u OR t.assignee_id = :u OR (t.workflow_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM tasks p JOIN workflows w ON w.id = p.workflow_id
    WHERE p.workflow_id = t.workflow_id AND (p.assignee_id = :u OR w.created_by = :u))))"""
WORKFLOW_VISIBLE = """(:admin OR w.created_by = :u OR EXISTS (
    SELECT 1 FROM tasks p WHERE p.workflow_id = w.id AND p.assignee_id = :u))"""

# Personnes à qui l'on peut confier une tâche : comptes actifs pouvant poser des questions.
ASSIGNABLE = """SELECT u.id, u.display_name FROM users u
    WHERE u.status = 'active' AND EXISTS (SELECT 1 FROM user_roles r WHERE r.user_id = u.id
        AND r.role::text IN ('user', 'doc_admin', 'org_admin'))"""


def assignable(conn: Connection, user_id: uuid.UUID) -> bool:
    return conn.execute(text(f"SELECT 1 FROM ({ASSIGNABLE}) a WHERE a.id = :u"), {"u": user_id}).first() is not None


def log_event(
    conn: Connection,
    org_id: uuid.UUID,
    actor: uuid.UUID | None,
    kind: str,
    *,
    task_id: uuid.UUID | None = None,
    workflow_id: uuid.UUID | None = None,
    body: str = "",
    data: dict | None = None,
) -> None:
    import json

    conn.execute(
        text("""INSERT INTO task_events (org_id, task_id, workflow_id, actor_id, kind, body, data)
                VALUES (:o, :t, :w, :a, :k, :b, CAST(:d AS jsonb))"""),
        {
            "o": org_id,
            "t": task_id,
            "w": workflow_id,
            "a": actor,
            "k": kind,
            "b": body[:2000],
            "d": json.dumps(data or {}, ensure_ascii=False),
        },
    )


def create_workflow(
    conn: Connection,
    org_id: uuid.UUID,
    actor: uuid.UUID,
    title: str,
    steps: list[Step],
    *,
    description: str = "",
    template: str | None = None,
    document_id: uuid.UUID | None = None,
    message_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Crée le circuit et ses étapes : la première est ouverte, les suivantes attendent."""
    if not 2 <= len(steps) <= MAX_STEPS:
        raise WorkflowError("workflow.bad_steps", f"Un circuit compte de 2 à {MAX_STEPS} étapes", 422)
    if template is not None and template not in TEMPLATE_KEYS:
        raise WorkflowError("workflow.bad_template", "Modèle de circuit inconnu", 422)
    workflow_id = conn.execute(
        text("""INSERT INTO workflows (org_id, title, description, template, created_by, document_id, message_id)
                VALUES (:o, :t, :d, :tp, :a, :doc, :m) RETURNING id"""),
        {
            "o": org_id,
            "t": title,
            "d": description,
            "tp": template,
            "a": actor,
            "doc": document_id,
            "m": message_id,
        },
    ).scalar_one()
    for i, step in enumerate(steps, start=1):
        conn.execute(
            text("""INSERT INTO tasks (org_id, workflow_id, position, kind, title, description, status, due_date,
                                       origin, created_by, assignee_id, document_id)
                    VALUES (:o, :w, :p, CAST(:k AS task_kind), :t, :d, CAST(:s AS task_status), :due, 'circuit',
                            :a, :as, :doc)"""),
            {
                "o": org_id,
                "w": workflow_id,
                "p": i,
                "k": step.kind,
                "t": step.title,
                "d": step.description,
                "s": "a_faire" if i == 1 else "bloquee",
                "due": step.due_date,
                "a": actor,
                "as": step.assignee_id,
                "doc": document_id,
            },
        )
    log_event(conn, org_id, actor, "creation", workflow_id=workflow_id, data={"etapes": len(steps)})
    return workflow_id


def _lock_workflow(conn: Connection, workflow_id: uuid.UUID):
    return conn.execute(text("SELECT * FROM workflows WHERE id = :w FOR UPDATE"), {"w": workflow_id}).first()


def _task(conn: Connection, task_id: uuid.UUID):
    return conn.execute(text("SELECT * FROM tasks WHERE id = :t FOR UPDATE"), {"t": task_id}).first()


def _open_step(conn: Connection, org_id: uuid.UUID, workflow_id: uuid.UUID, position: int, actor) -> uuid.UUID | None:
    """Ouvre l'étape ``position`` (ou termine le circuit s'il n'y en a plus)."""
    nxt = conn.execute(
        text("SELECT id FROM tasks WHERE workflow_id = :w AND position = :p"), {"w": workflow_id, "p": position}
    ).scalar_one_or_none()
    if nxt is None:
        conn.execute(
            text("""UPDATE workflows SET status = 'termine', completed_at = now(), updated_at = now()
                    WHERE id = :w"""),
            {"w": workflow_id},
        )
        log_event(conn, org_id, actor, "circuit", workflow_id=workflow_id, data={"etat": "termine"})
        return None
    conn.execute(
        text("""UPDATE tasks SET status = 'a_faire', completed_at = NULL, assignee_seen = false, updated_at = now()
                WHERE id = :t"""),
        {"t": nxt},
    )
    log_event(conn, org_id, actor, "statut", task_id=nxt, workflow_id=workflow_id, data={"etat": "a_faire"})
    return nxt


def set_status(conn: Connection, org_id: uuid.UUID, task_id: uuid.UUID, status: str, actor: uuid.UUID) -> str:
    """Change l'état d'une tâche de travail ; dans un circuit, « terminée » ouvre l'étape suivante.

    Retourne l'état du circuit (ou ``""`` hors circuit)."""
    task = _task(conn, task_id)
    if task is None:
        raise WorkflowError("task.not_found", "Tâche introuvable", 404)
    wf = _lock_workflow(conn, task.workflow_id) if task.workflow_id else None
    task = _task(conn, task_id)  # relue sous le verrou du circuit
    if status not in OPEN + CLOSED:
        raise WorkflowError("task.bad_status", "État inconnu", 422)
    if task.status == status:
        return wf.status if wf else ""
    if task.status == "bloquee":
        raise WorkflowError("task.blocked", "Cette étape attend la fin de la précédente")
    if wf is not None and wf.status != "en_cours":
        raise WorkflowError("workflow.closed", "Ce circuit est clos")
    if task.kind == "validation" and status == "terminee":
        raise WorkflowError("task.decision_required", "Une validation se clôt par une décision", 422)
    if task.kind == "validation" and task.decision is not None and task.status in CLOSED:
        raise WorkflowError("task.decided", "Cette validation a déjà reçu une décision")
    if wf is not None and (status == "annulee" or task.status in CLOSED):
        raise WorkflowError("task.in_workflow", "Dans un circuit, annulez le circuit ou demandez des corrections")
    closing = status in CLOSED
    conn.execute(
        text(f"""UPDATE tasks SET status = CAST(:s AS task_status), updated_at = now(),
                    completed_at = {"now()" if closing else "NULL"} WHERE id = :t"""),
        {"s": status, "t": task_id},
    )
    log_event(
        conn,
        org_id,
        actor,
        "statut",
        task_id=task_id,
        workflow_id=task.workflow_id,
        data={"avant": task.status, "etat": status},
    )
    if wf is not None and status == "terminee":
        _open_step(conn, org_id, wf.id, task.position + 1, actor)
        return conn.execute(text("SELECT status::text FROM workflows WHERE id = :w"), {"w": wf.id}).scalar_one()
    return wf.status if wf else ""


def decide(
    conn: Connection, org_id: uuid.UUID, task_id: uuid.UUID, decision: str, comment: str, actor: uuid.UUID
) -> str:
    """Décision d'une validation par la personne affectée. Retourne l'état du circuit (``""`` hors circuit)."""
    task = _task(conn, task_id)
    if task is None:
        raise WorkflowError("task.not_found", "Tâche introuvable", 404)
    wf = _lock_workflow(conn, task.workflow_id) if task.workflow_id else None
    task = _task(conn, task_id)
    comment = comment.strip()
    if task.kind != "validation":
        raise WorkflowError("task.not_validation", "Cette tâche n'attend pas de décision", 422)
    if task.assignee_id != actor:
        raise WorkflowError("task.not_validator", "Seule la personne désignée peut décider", 403)
    if task.status not in OPEN:
        raise WorkflowError("task.not_open", "Cette validation n'attend pas de décision")
    if wf is not None and wf.status != "en_cours":
        raise WorkflowError("workflow.closed", "Ce circuit est clos")
    if decision not in DECISIONS:
        raise WorkflowError("task.bad_decision", "Décision inconnue", 422)
    if decision != "approuve" and not comment:
        raise WorkflowError("task.comment_required", "Expliquez votre décision en quelques mots", 422)
    if decision == "corrections" and wf is not None and task.position == 1:
        raise WorkflowError("task.no_previous", "Aucune étape précédente à reprendre", 422)
    reopen = decision == "corrections" and wf is not None
    conn.execute(
        text(f"""UPDATE tasks SET decision = :d, decided_at = now(), updated_at = now(),
                    status = CAST(:s AS task_status), completed_at = {"NULL" if reopen else "now()"}
                 WHERE id = :t"""),
        {"d": decision, "s": "bloquee" if reopen else "terminee", "t": task_id},
    )
    log_event(
        conn,
        org_id,
        actor,
        "decision",
        task_id=task_id,
        workflow_id=task.workflow_id,
        body=comment,
        data={"decision": decision},
    )
    if wf is None:
        return ""
    if decision == "approuve":
        _open_step(conn, org_id, wf.id, task.position + 1, actor)
    elif decision == "corrections":
        prev = conn.execute(
            text("SELECT id, kind::text AS kind FROM tasks WHERE workflow_id = :w AND position = :p"),
            {"w": wf.id, "p": task.position - 1},
        ).first()
        conn.execute(
            text("""UPDATE tasks SET status = 'a_faire', completed_at = NULL, decision = NULL, decided_at = NULL,
                        assignee_seen = false, updated_at = now() WHERE id = :t"""),
            {"t": prev.id},
        )
        log_event(
            conn,
            org_id,
            actor,
            "statut",
            task_id=prev.id,
            workflow_id=wf.id,
            body=comment,
            data={"etat": "a_faire", "corrections": True},
        )
    else:
        _close_remaining(conn, wf.id)
        conn.execute(
            text("""UPDATE workflows SET status = 'refuse', completed_at = now(), updated_at = now()
                    WHERE id = :w"""),
            {"w": wf.id},
        )
        log_event(conn, org_id, actor, "circuit", workflow_id=wf.id, body=comment, data={"etat": "refuse"})
    conn.execute(text("UPDATE workflows SET updated_at = now() WHERE id = :w"), {"w": wf.id})
    return conn.execute(text("SELECT status::text FROM workflows WHERE id = :w"), {"w": wf.id}).scalar_one()


def _close_remaining(conn: Connection, workflow_id: uuid.UUID) -> None:
    conn.execute(
        text("""UPDATE tasks SET status = 'annulee', completed_at = now(), updated_at = now()
                WHERE workflow_id = :w AND status IN ('bloquee', 'a_faire', 'en_cours')"""),
        {"w": workflow_id},
    )


def cancel_workflow(conn: Connection, org_id: uuid.UUID, workflow_id: uuid.UUID, actor: uuid.UUID, reason: str) -> None:
    wf = _lock_workflow(conn, workflow_id)
    if wf is None:
        raise WorkflowError("workflow.not_found", "Circuit introuvable", 404)
    if wf.status != "en_cours":
        raise WorkflowError("workflow.closed", "Ce circuit est déjà clos")
    _close_remaining(conn, workflow_id)
    conn.execute(
        text("UPDATE workflows SET status = 'annule', completed_at = now(), updated_at = now() WHERE id = :w"),
        {"w": workflow_id},
    )
    log_event(conn, org_id, actor, "circuit", workflow_id=workflow_id, body=reason.strip(), data={"etat": "annule"})


# --------------------------------------------------------------------------------------------------
# Actions suggérées (texte du modèle → propositions contrôlées ; jamais exécutées sans une personne)
# --------------------------------------------------------------------------------------------------

SUGGEST_PROMPT = """Tu aides une équipe à passer d'une réponse documentaire à des actions concrètes.
À partir de la QUESTION et de la RÉPONSE, propose au plus 4 actions utiles, une par ligne, au format exact :
TYPE | titre | échéance | priorité | détail
- TYPE : TACHE (un travail à faire), VALIDATION (une décision à demander à quelqu'un),
  CIRCUIT-RELECTURE (relecture puis approbation), CIRCUIT-DEMANDE (traitement d'une demande en plusieurs
  étapes) ou CIRCUIT-PROCEDURE (mise à jour d'une procédure).
- titre : une action à l'infinitif, 80 caractères au plus (« Renouveler le contrat de maintenance »).
- échéance : AAAA-MM-JJ seulement si la RÉPONSE donne cette date ; sinon -.
- priorité : haute, normale ou basse.
- détail : une phrase qui reprend ce que dit la réponse, sans rien inventer.
N'invente aucune date, aucun nom, aucune obligation absente de la réponse. Si aucune action n'est utile,
écris seulement AUCUNE. N'écris rien d'autre que ces lignes."""

_TYPES = {
    "tache": ("tache", None),
    "validation": ("validation", None),
    "circuit-relecture": ("circuit", "relecture"),
    "circuit-demande": ("circuit", "demande"),
    "circuit-procedure": ("circuit", "procedure"),
}
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s*")
_MONTHS = (
    "janvier",
    "fevrier",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "aout",
    "septembre",
    "octobre",
    "novembre",
    "decembre",
)


def _date_in_text(d: date, folded: str) -> bool:
    """La date figure-t-elle dans la réponse (ISO, JJ/MM/AAAA, « 31 mars 2027 », « 1er mars 2027 ») ?"""
    day = "1er" if d.day == 1 else str(d.day)
    forms = (
        d.isoformat(),
        f"{d.day:02d}/{d.month:02d}/{d.year}",
        f"{d.day}/{d.month}/{d.year}",
        f"{d.day:02d}.{d.month:02d}.{d.year}",
        f"{day} {_MONTHS[d.month - 1]} {d.year}",
        f"{d.day} {_MONTHS[d.month - 1]} {d.year}",
        f"{d.day:02d} {_MONTHS[d.month - 1]} {d.year}",
    )
    return any(f in folded for f in forms)


def parse_suggestions(reply: str, answer: str, today: date) -> list[dict]:
    """Propositions lues dans la sortie du modèle, contrôlées champ par champ.

    Échéance gardée seulement si c'est une vraie date, ni passée ni à plus de trois ans, et si elle
    figure dans la réponse ; lignes contenant une consigne adressée à une IA écartées ; doublons retirés.
    """
    from .injection import _fold, suspicious_reason

    folded_answer = re.sub(r"\s+", " ", _fold(answer))
    out: list[dict] = []
    seen: set[str] = set()
    for raw in reply.splitlines():
        line = _BULLET.sub("", raw).strip().strip("`")
        parts = [p.strip().strip("«»\"' ") for p in line.split("|")]
        if len(parts) < 2:
            continue
        kind = _TYPES.get(_fold(parts[0]).replace(" ", "-"))
        title = re.sub(r"\s+", " ", parts[1])
        if kind is None or not 3 <= len(title) <= 200:
            continue
        detail = re.sub(r"\s+", " ", parts[4]) if len(parts) > 4 else ""
        if suspicious_reason(title) or (detail and suspicious_reason(detail)):
            continue
        key = _fold(title).strip(" .")
        if key in seen:
            continue
        seen.add(key)
        due: date | None = None
        if len(parts) > 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[2]):
            try:
                candidate = date.fromisoformat(parts[2])
            except ValueError:
                candidate = None
            if (
                candidate is not None
                and today <= candidate <= today + timedelta(days=3 * 366)
                and _date_in_text(candidate, folded_answer)
            ):
                due = candidate
        priority = _fold(parts[3]) if len(parts) > 3 else "normale"
        out.append(
            {
                "kind": kind[0],
                "template": kind[1],
                "title": title[:200],
                "due_date": due.isoformat() if due else None,
                "priority": priority if priority in PRIORITIES else "normale",
                "detail": detail[:500],
            }
        )
        if len(out) == MAX_SUGGESTIONS:
            break
    return out
