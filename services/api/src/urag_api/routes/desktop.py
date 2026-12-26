# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mode Desktop : session locale (ADR-0033) et lien avec l'ordinateur de la personne (ADR-0095).

La fenêtre Tauri détient le secret de démarrage. Elle demande un code à usage unique (60 s)
puis ouvre ``/desktop/session?code=…`` dans la fenêtre, qui pose les cookies habituels.
Ces routes ne sont enregistrées que si l'API tourne en mode Desktop avec un secret.

« Ouvrir avec Ragoria » : la fenêtre annonce les fichiers choisis dans Windows, avec le secret ; la page ne
lit que ceux-là, par un numéro. Elle ne peut jamais demander un chemin de son choix.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_connector_local_files import SEPARATOR
from urag_core.audit import record

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from .admin import SourceIn, create_source, sync_source
from .auth import _client_ip, _open_session, _set_cookies
from .papers import my_deadlines

router = APIRouter(prefix="/desktop", tags=["desktop"])
CODE_TTL_S = 60
_codes: dict[str, float] = {}  # code → échéance (un seul processus d'API en Desktop)
_lock = threading.Lock()


def _check_secret(state: AppState, given: str | None) -> None:
    expected = state.settings.desktop_secret
    if expected is None or not given or not hmac.compare_digest(given.encode(), expected.get_secret_value().encode()):
        raise problem(403, "desktop.forbidden", "Secret de démarrage invalide")


@router.post("/handoff")
def handoff(
    x_urag_desktop_secret: str | None = Header(default=None), state: AppState = Depends(get_state)
) -> dict[str, str | int]:
    _check_secret(state, x_urag_desktop_secret)
    code = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _lock:
        for k in [k for k, exp in _codes.items() if exp < now]:
            del _codes[k]
        _codes[code] = now + CODE_TTL_S
    return {"code": code, "expires_in": CODE_TTL_S}


@router.get("/session")
def session(code: str, request: Request, state: AppState = Depends(get_state)) -> RedirectResponse:
    with _lock:
        expiry = _codes.pop(code, None)  # usage unique, même en cas d'échec ensuite
    if expiry is None or expiry < time.monotonic():
        raise problem(403, "desktop.code_invalid", "Code d'ouverture de session invalide ou expiré")
    with state.db.anonymous() as conn:
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": state.settings.desktop_login}).first()
    if account is None or account.status != "active":
        raise problem(409, "desktop.no_account", "Compte local introuvable ou désactivé")
    with state.db.org(account.org_id) as conn:
        conn.execute(text("UPDATE users SET last_login_at = now() WHERE id = :u"), {"u": account.user_id})
        access, refresh, _ = _open_session(conn, state, account.org_id, account.user_id, uuid.uuid4(), request)
        record(conn, account.org_id, "auth.login", actor=account.user_id, ip=_client_ip(request),
               details={"methode": "desktop"})  # fmt: skip
    response = RedirectResponse("/", status_code=303)
    _set_cookies(response, state, access, refresh)
    return response


# ------------------------------------------------------------------ « Ouvrir avec Ragoria »

OPENED_MAX = 50
_opened: OrderedDict[str, Path] = OrderedDict()  # numéro → fichier ou dossier choisi dans Windows


class Paths(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=OPENED_MAX)


def _existing(raw: str) -> Path | None:
    """Chemin complet d'un fichier ou d'un dossier qui existe ; ``None`` sinon (argument mal formé, clé USB retirée)."""
    path = Path(raw)
    try:
        return path if path.is_absolute() and (path.is_file() or path.is_dir()) else None
    except (OSError, ValueError):
        return None


@router.post("/opened")
def announce(
    body: Paths, x_urag_desktop_secret: str | None = Header(default=None), state: AppState = Depends(get_state)
) -> dict[str, int]:
    _check_secret(state, x_urag_desktop_secret)
    with _lock:
        for path in filter(None, map(_existing, body.paths)):
            if path not in _opened.values():
                _opened[secrets.token_urlsafe(16)] = path
        while len(_opened) > OPENED_MAX:
            _opened.popitem(last=False)
        return {"count": len(_opened)}


def _already_read(conn, paths: list[Path]) -> dict[Path, str]:
    """Fichiers qui se trouvent dans un dossier que Ragoria lit déjà : on interroge ce document-là, sans doublon."""
    names = {
        f"{root.as_posix()}{SEPARATOR}{path.resolve().relative_to(root).as_posix()}": path
        for root in _covered(conn) for path in paths if path.resolve().is_relative_to(root)
    }  # fmt: skip
    if not names:
        return {}
    rows = conn.execute(
        text("""SELECT d.id, d.external_id FROM documents d JOIN sources s ON s.id = d.source_id
                WHERE s.kind = 'local_files' AND d.external_id = ANY(:names) AND d.deleted_at IS NULL
                  AND NOT d.excluded AND d.status IN ('indexed', 'indexed_with_warning')"""),
        {"names": list(names)},
    ).all()
    return {names[r.external_id]: str(r.id) for r in rows}


@router.get("/opened")
def opened(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> dict:
    with _lock:
        items = [(key, path) for key, path in _opened.items() if _existing(str(path))]
    with state.db.org(user.org_id) as conn:
        read = _already_read(conn, [path for _, path in items if path.is_file()])
    files = [
        {"id": key, "name": path.name, "size": path.stat().st_size, "document_id": read.get(path)}
        for key, path in items if path.is_file()
    ]  # fmt: skip
    folders = [
        {"id": key, "name": path.name or str(path), "path": str(path),
         "count": state.poste.survey(path)["count"] if state.poste else None}
        for key, path in items if path.is_dir()
    ]  # fmt: skip
    return {"files": files, "folders": folders}


@router.get("/opened/{key}")
def opened_file(key: str, user: CurrentUser = Depends(require(*ORG_ADMIN))) -> FileResponse:
    with _lock:
        path = _opened.get(key)
    if path is None or not path.is_file():
        raise problem(404, "desktop.not_opened", "Ce fichier n'est plus disponible")
    return FileResponse(path, filename=path.name, headers={"Cache-Control": "no-store"})


@router.delete("/opened", status_code=204)
def forget(user: CurrentUser = Depends(require(*ORG_ADMIN))) -> None:
    with _lock:
        _opened.clear()


# ------------------------------------------------------------------ « Où sont vos papiers ? »


def _covered(conn) -> list[Path]:
    rows = conn.execute(text("SELECT config FROM sources WHERE kind = 'local_files'")).scalars()
    return [Path(str(r)).expanduser().resolve() for config in rows for r in (config or {}).get("roots") or []]


@router.get("/folders")
def folders(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)) -> dict:
    """Dossiers habituels de cet ordinateur où Ragoria a trouvé des papiers, et ce qu'ils contiennent."""
    if state.poste is None:
        return {"items": []}
    with state.db.org(user.org_id) as conn:
        covered = _covered(conn)
    items = state.poste.folders()
    for item in items:
        item["added"] = any(Path(item["path"]).resolve().is_relative_to(c) for c in covered)
    return {"items": items}


@router.post("/folders", status_code=201)
def add_folders(
    body: Paths, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
) -> dict:
    """Lit ces dossiers : une source chacun, dans l'espace du poste. Les fichiers ne sont ni déplacés, ni modifiés."""
    added, already = [], []
    with state.db.org(user.org_id) as conn:
        space = conn.execute(
            text("""SELECT s.id FROM spaces s JOIN space_grants g ON g.space_id = s.id
                    WHERE s.kind <> 'personnel' AND g.principal_type = 'user' AND g.principal_id = :u
                    ORDER BY s.created_at LIMIT 1"""),
            {"u": user.user_id},
        ).scalar()  # fmt: skip
        covered = _covered(conn)
    if space is None:
        raise problem(409, "desktop.no_space", "Aucun espace n'est prêt à recevoir ces dossiers")
    for raw in body.paths:
        path = _existing(raw)
        if path is None or not path.is_dir():
            raise problem(404, "desktop.folder_missing", f"Dossier introuvable : {raw}")
        if any(path.resolve().is_relative_to(c) for c in covered):
            already.append(str(path))
            continue
        name = path.name or f"Disque {path.drive or path}"
        source = SourceIn(kind="local_files", name=name[:200], space_id=space, config={"roots": [str(path)]},
                          inherit_space_access=True)  # fmt: skip
        source_id = uuid.UUID(create_source(source, user, state)["id"])
        sync_source(source_id, None, user, state)
        covered.append(path.resolve())
        added.append(str(source_id))
    return {"added": added, "already": already}


# ------------------------------------------------------------------ rappels du matin


def reminder(items: list[dict]) -> dict[str, str] | None:
    """Une seule notification, le jour même, la veille ou trois jours avant. Jamais pour un papier douteux :
    une arnaque presse toujours, ce n'est pas à Ragoria de presser avec elle."""
    due = [
        i for i in items
        if i["jours_restants"] in (0, 1, 3) and not i["douteux"] and not (i["rappel"] or {}).get("regle")
    ]  # fmt: skip
    if not due:
        return None
    when = {0: "Aujourd'hui", 1: "Demain", 3: "Dans 3 jours"}
    first = due[0]
    others = len(due) - 1
    more = "" if not others else ", et une autre échéance proche" if others == 1 else f", et {others} autres échéances"
    body = first["title"] + more
    return {"title": f"{when[first['jours_restants']]} : {TODO[first['genre']]}", "body": body}


MORNING = 8


def _now() -> datetime:
    return datetime.now()  # heure de cet ordinateur, celle de la personne


TODO = {
    "paiement": "une somme à payer",
    "reponse": "une réponse à envoyer",
    "rendez_vous": "un rendez-vous",
    "expiration": "un document qui expire",
    "resiliation": "un préavis à donner",
    "autre": "une date à ne pas rater",
    "tache": "une tâche à finir",
}


@router.get("/reminder")
def morning(
    x_urag_desktop_secret: str | None = Header(default=None), state: AppState = Depends(get_state)
) -> dict[str, str | None]:
    """Rappel du jour, demandé par la fenêtre, qui n'a pas de session. Avant 8 h, rien : personne ne veut être
    réveillé par une facture."""
    _check_secret(state, x_urag_desktop_secret)
    if _now().hour < MORNING:
        return {"day": None, "title": None, "body": None}
    with state.db.anonymous() as conn:
        account = conn.execute(text("SELECT * FROM urag_auth_lookup(:l)"), {"l": state.settings.desktop_login}).first()
    if account is None or account.status != "active":
        return {"title": None, "body": None}
    user = CurrentUser(account.user_id, account.org_id, uuid.UUID(int=0), frozenset({"user"}))
    items = my_deadlines(user, state)["items"]
    with state.db.org(user.org_id) as conn:
        tasks = conn.execute(
            text("""SELECT title, due_date - current_date AS days FROM tasks
                    WHERE assignee_id = :u AND status NOT IN ('terminee', 'annulee')
                      AND due_date - current_date IN (0, 1, 3)
                      AND (document_id IS NULL OR NOT document_id::text = ANY(:seen))"""),
            {"u": user.user_id, "seen": [i["document_id"] for i in items]},
        ).all()
    items += [
        {"title": t.title, "jours_restants": t.days, "genre": "tache", "douteux": False, "rappel": None} for t in tasks
    ]
    found = reminder(sorted(items, key=lambda i: i["jours_restants"]))
    return {"day": _now().date().isoformat(), **(found or {"title": None, "body": None})}
