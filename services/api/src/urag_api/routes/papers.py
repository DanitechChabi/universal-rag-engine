# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Mes papiers » (ADR-0090) : relevé d'un papier et échéances à ne pas rater.

Tout est relu dans le texte indexé, avec les droits du moment : rien n'est enregistré à part, donc rien à
resynchroniser ni à oublier de supprimer. Un rappel est une tâche ordinaire (ADR-0062) qui porte la date et le
document : c'est elle qui dit si l'échéance est suivie ou réglée.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import text
from urag_core.audit import record
from urag_core.papiers import Deadline, alert_level, amounts, deadlines, letter_date, warning_signs
from urag_core.permissions import AccessScope, late_check
from urag_core.versions import visible_document

from ..deps import CAN_ASK, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["mes papiers"])

MAX_PASSAGES = 120  # un papier : les premières dizaines de pages suffisent
MAX_PAPERS = 200
SHORT_PAPER = 12  # passages : une facture ou une convocation, pas un contrat de cent pages
RECENT_DAYS = 60  # une échéance dépassée depuis plus longtemps n'est plus montrée
# Passages qui peuvent contenir une échéance : évite de relire tout le texte de tous les papiers.
_MAYBE = (
    r"avant le|au plus tard|jusqu|d[ée]lai|sous [0-9]|sous (huit|quinz)|date (limite|butoir|d.expir|d.[ée]ch)|"
    r"[ée]ch[ée]ance|expir|validit|valable|payable|pr[ée]avis|rendez-vous|convo|audience|prend(ra)? fin|"
    r"before|deadline|due|until|within"
)


def _text(conn, scope: AccessScope, document_id: uuid.UUID) -> str:
    rows = conn.execute(
        text("""SELECT text FROM searchable_chunks
                WHERE document_id = :d AND urag_doc_visible(access_keys, deny_keys, CAST(:keys AS text[]))
                ORDER BY ordinal LIMIT :n"""),
        {"d": document_id, "keys": list(scope.keys), "n": MAX_PASSAGES},
    ).scalars()
    return "\n\n".join(rows)


def _visible(conn, state: AppState, user: CurrentUser, document_id: uuid.UUID):
    scope = AccessScope.for_user(conn, user.org_id, user.user_id)
    doc = visible_document(conn, scope, document_id, None)
    if doc is not None and state.settings.late_access_check and not late_check(conn, scope, [doc.id]):
        doc = None
    if doc is None:
        raise problem(404, "document.not_found", "Document introuvable")
    return scope, doc


def _followed(conn, user: CurrentUser, documents: list[uuid.UUID]) -> dict[tuple[str, date], tuple[str, str]]:
    """(document, date) → (tâche, état) des rappels de cette personne sur ces papiers."""
    rows = conn.execute(
        text("""SELECT id, document_id, due_date, status::text AS status FROM tasks
                WHERE document_id = ANY(CAST(:d AS uuid[])) AND due_date IS NOT NULL AND status <> 'annulee'
                  AND (assignee_id = :u OR created_by = :u)
                ORDER BY status = 'terminee' DESC, created_at"""),
        {"d": [str(d) for d in documents], "u": user.user_id},
    )
    return {(str(r.document_id), r.due_date): (str(r.id), r.status) for r in rows}


def _item(d: Deadline, today: date, followed: dict, document_id) -> dict:
    task = followed.get((str(document_id), d.date)) if d.date else None
    return {
        "genre": d.kind,
        "date": d.date,
        "jours_restants": (d.date - today).days if d.date else None,
        "delai_jours": d.days,
        "estimee": d.estimated,
        "phrase": d.phrase,
        "rappel": {"id": task[0], "regle": task[1] == "terminee"} if task else None,
    }


@router.get("/documents/{document_id}/papier")
def paper(document_id: uuid.UUID, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Relevé d'un papier, établi sans IA : échéances, sommes et signes d'arnaque, avec leurs phrases."""
    with state.db.org(user.org_id) as conn:
        scope, doc = _visible(conn, state, user, document_id)
        content = _text(conn, scope, document_id)
        signs = warning_signs(content)
        today = date.today()
        followed = _followed(conn, user, [document_id])
        return {
            "document_id": str(document_id),
            "title": doc.title,
            "date_du_papier": letter_date(content),
            "lisible": len(content.strip()) >= 40,
            "echeances": [_item(d, today, followed, document_id) for d in deadlines(content)],
            "sommes": [{"texte": a.text, "phrase": a.phrase} for a in amounts(content)],
            "vigilance": {
                "niveau": alert_level(signs),
                "signes": [{"code": s.code, "phrase": s.phrase, "net": s.strong} for s in signs],
            },
        }


@router.get("/me/echeances")
def my_deadlines(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Échéances trouvées dans ses propres papiers (« Mes documents »), de la plus proche à la plus lointaine.

    Seulement ses dépôts : les dates des documents de l'organisation ne sont pas les siennes. Dans l'application
    de bureau, tout est à la même personne : ses dossiers comptent aussi, pour les papiers courts (une facture,
    une convocation ; pas un livre ni un contrat de cent pages, dont les dates ne sont pas des échéances)."""
    with state.db.org(user.org_id) as conn:
        scope = AccessScope.for_user(conn, user.org_id, user.user_id)
        rows = conn.execute(
            text("""SELECT c.document_id, c.title, string_agg(c.text, E'\n\n' ORDER BY c.ordinal) AS content
                    FROM searchable_chunks c JOIN sources s ON s.id = c.source_id
                    WHERE ((s.kind = 'user_upload' AND s.config->>'owner_user_id' = :u)
                           OR (:mine AND s.kind = 'local_files' AND c.document_id IN (
                               SELECT v.document_id FROM document_versions v
                               WHERE v.superseded_at IS NULL AND v.chunk_count <= :short)))
                      AND urag_doc_visible(c.access_keys, c.deny_keys, CAST(:keys AS text[]))
                      AND (c.ordinal = 0 OR c.text ~* :maybe)
                    GROUP BY c.document_id, c.title ORDER BY max(c.source_modified_at) DESC NULLS LAST LIMIT :n"""),
            {
                "u": str(user.user_id),
                "keys": list(scope.keys),
                "maybe": _MAYBE,
                "n": MAX_PAPERS,
                "mine": state.settings.mode == "desktop",
                "short": SHORT_PAPER,
            },
        ).all()
        today = date.today()
        followed = _followed(conn, user, [r.document_id for r in rows])
        items = []
        for r in rows:
            recent = [d for d in deadlines(r.content) if d.date and d.date >= today - timedelta(days=RECENT_DAYS)]
            if not recent:
                continue
            # Une arnaque presse toujours : on ne rappelle jamais d'y répondre sans dire qu'elle en a l'air.
            doubt = alert_level(warning_signs(_text(conn, scope, r.document_id))) == "attention"
            for d in recent:
                item = _item(d, today, followed, r.document_id)
                items.append({**item, "document_id": str(r.document_id), "title": r.title, "douteux": doubt})
    items.sort(key=lambda i: (i["date"], i["title"]))
    return {"items": items, "papiers": len(rows)}


# ----------------------------------------------------------------------------------------- agenda (.ics)


def _ics_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lignes de 75 octets au plus (RFC 5545 §3.1), sans jamais couper un caractère accentué."""
    out, current, size = [], "", 0
    for c in line:
        n = len(c.encode())
        if size + n > (75 if not out else 74):
            out.append(current)
            current, size = "", 0
        current += c
        size += n
    return "\r\n ".join([*out, current])


def agenda(uid: str, title: str, when: date, note: str, now: datetime) -> str:
    """Évènement d'une journée, avec un rappel trois jours avant et un la veille (RFC 5545)."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Archivexa//Ragoria//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{now.astimezone(UTC):%Y%m%dT%H%M%SZ}",
        f"DTSTART;VALUE=DATE:{when:%Y%m%d}",
        f"DTEND;VALUE=DATE:{when + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_ics_text(title)}",
        f"DESCRIPTION:{_ics_text(note)}",
        "TRANSP:TRANSPARENT",
    ]
    for trigger in ("-P3D", "-P1D"):
        lines += [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_ics_text(title)}",
            f"TRIGGER:{trigger}",
            "END:VALARM",
        ]
    return "\r\n".join(_fold(x) for x in [*lines, "END:VEVENT", "END:VCALENDAR"]) + "\r\n"


KIND_TITLES = {
    "paiement": "À payer",
    "reponse": "À répondre",
    "rendez_vous": "Rendez-vous",
    "expiration": "Expire",
    "resiliation": "Préavis",
    "autre": "À ne pas rater",
}


@router.get("/documents/{document_id}/papier/agenda.ics")
def paper_agenda(
    document_id: uuid.UUID,
    jour: date = Query(description="Date de l'échéance, telle que le relevé la donne"),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """L'échéance pour l'agenda du téléphone. La date doit venir du papier : rien d'autre n'est exporté."""
    with state.db.org(user.org_id) as conn:
        scope, doc = _visible(conn, state, user, document_id)
        found = next((d for d in deadlines(_text(conn, scope, document_id)) if d.date == jour), None)
        if found is None:
            raise problem(404, "papier.date", "Cette date n'est pas une échéance de ce document")
        record(
            conn, user.org_id, "paper.calendar", actor=user.user_id, target_type="document", target_id=str(document_id)
        )
    title = f"{KIND_TITLES[found.kind]} : {doc.title}"
    note = found.phrase + ("\n(date estimée à partir du délai écrit)" if found.estimated else "")
    uid = f"{uuid.uuid5(document_id, jour.isoformat())}@ragoria"
    return Response(
        agenda(uid, title, jour, note, datetime.now(UTC)),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="echeance-{jour.isoformat()}.ics"',
                 "Cache-Control": "no-store"},
    )  # fmt: skip
