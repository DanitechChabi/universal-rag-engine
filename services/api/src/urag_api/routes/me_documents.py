"""« Mes documents » : dépôt de documents par l'utilisateur, dans un espace qui n'est qu'à lui (ADR-0038).

Fermé par défaut à deux niveaux : l'installation fixe le dossier de dépôt (``URAG_UPLOADS_DIR``),
l'administrateur de l'organisation ouvre la fonction et fixe le plafond par personne.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import unicodedata
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_connector_local_files import UPLOAD_EXTENSIONS, uploads_dir, user_upload_root
from urag_core import whatsapp
from urag_core.audit import record
from urag_core.jobs import enqueue

from ..deps import CAN_ASK, ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["mes documents"])

SETTING = "user_uploads"
DEFAULTS = {"enabled": False, "max_documents": 5, "max_size_mb": 20}
DESKTOP_DEFAULTS = {"enabled": True, "max_documents": 100, "max_size_mb": 50}
MAX_DOCUMENTS, MAX_SIZE_MB = 100, 50
ARCHIVE_FACTOR = 4
_INTERDITS = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')


# ------------------------------------------------------------------ réglages


def _settings(conn, org_id, state: AppState) -> dict:
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": SETTING}
    ).scalar_one_or_none()
    # Application de bureau : l'ordinateur est celui de la personne, rien n'en sort ; ouvert sans réglage.
    out = dict(DESKTOP_DEFAULTS if state.settings.mode == "desktop" else DEFAULTS)
    if isinstance(value, dict):
        out.update({k: value[k] for k in DEFAULTS if k in value})
    out["available"] = uploads_dir() is not None  # dossier de dépôt fixé par l'installation
    return out


class UploadSettingsIn(BaseModel):
    enabled: bool
    max_documents: int = Field(default=5, ge=1, le=MAX_DOCUMENTS)
    max_size_mb: int = Field(default=20, ge=1, le=MAX_SIZE_MB)


@router.get("/admin/settings/uploads")
def get_upload_settings(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        return _settings(conn, user.org_id, state)


@router.put("/admin/settings/uploads", status_code=204)
def set_upload_settings(
    body: UploadSettingsIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)
):
    if body.enabled and uploads_dir() is None:
        raise problem(422, "uploads.unavailable", "Dépôt non configuré par l'installation (URAG_UPLOADS_DIR)")
    value = body.model_dump()
    with state.db.org(user.org_id) as conn:
        conn.execute(
            text("""INSERT INTO settings (org_id, key, value, updated_by) VALUES (:o, :k, CAST(:v AS jsonb), :u)
                    ON CONFLICT (org_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now(),
                    updated_by = EXCLUDED.updated_by"""),
            {"o": user.org_id, "k": SETTING, "v": json.dumps(value), "u": user.user_id},
        )
        record(conn, user.org_id, "settings.uploads", actor=user.user_id, details=value)
    return Response(status_code=204)


# ------------------------------------------------------------------ outils


def clean_name(raw: str, extra: tuple[str, ...] = ()) -> str:
    """Nom de fichier sûr : sans chemin ni caractère de contrôle, extension autorisée, 120 caractères."""
    name = unicodedata.normalize("NFC", raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"\s+", " ", _INTERDITS.sub("", name)).strip().strip(".")
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext not in UPLOAD_EXTENSIONS + extra:
        raise problem(
            422,
            "uploads.type",
            f"Format non accepté. Formats acceptés : {', '.join(e[1:].upper() for e in UPLOAD_EXTENSIONS)}",
        )
    stem = stem.strip()[: 120 - len(ext)].strip()
    if not stem:
        raise problem(422, "uploads.name", "Nom de fichier invalide")
    return stem + ext


def _files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(
        p
        for p in root.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in UPLOAD_EXTENSIONS
    )


def personal_space(conn, org_id: uuid.UUID, name: str) -> uuid.UUID:
    """Espace personnel (« Mes documents », Drive personnel) : réutilisé s'il existe déjà sous ce nom et
    qu'il est personnel. Un espace ordinaire qui porterait ce nom n'est jamais converti (ses droits et ses
    sources resteraient sinon rattachés à une personne) : un nom distinct est alors choisi."""
    for attempt in range(5):
        candidate = name if attempt == 0 else f"{name} · {secrets.token_hex(2)}"
        row = conn.execute(text("SELECT id, kind::text AS kind FROM spaces WHERE name = :n"), {"n": candidate}).first()
        if row is not None and row.kind == "personnel":
            return row.id
        if row is None:
            return conn.execute(
                text("""INSERT INTO spaces (org_id, name, kind) VALUES (:o, :n, 'personnel') RETURNING id"""),
                {"o": org_id, "n": candidate},
            ).scalar_one()
    raise problem(409, "space.name_taken", "Impossible de créer l'espace personnel")


def _mine(conn, user_id):
    return conn.execute(
        text("""SELECT id, space_id FROM sources
                WHERE kind = 'user_upload' AND config->>'owner_user_id' = :u"""),
        {"u": str(user_id)},
    ).first()


def _ensure_source(conn, user: CurrentUser) -> uuid.UUID:
    mine = _mine(conn, user.user_id)
    if mine is not None:
        return mine.id
    name = conn.execute(text("SELECT display_name FROM users WHERE id = :u"), {"u": user.user_id}).scalar_one()
    space = personal_space(conn, user.org_id, f"Mes documents · {name} · {str(user.user_id)[:8]}")
    # Espace réservé à la personne : aucune autre autorisation.
    conn.execute(text("DELETE FROM space_grants WHERE space_id = :sp"), {"sp": space})
    conn.execute(
        text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                VALUES (:o, :sp, 'user', :u)"""),
        {"o": user.org_id, "sp": space, "u": user.user_id},
    )
    return conn.execute(
        text("""INSERT INTO sources (org_id, space_id, kind, name, config, inherit_space_access)
                VALUES (:o, :sp, 'user_upload', :n, CAST(:c AS jsonb), true) RETURNING id"""),
        {
            "o": user.org_id,
            "sp": space,
            "n": f"Mes documents de {name}",
            "c": json.dumps({"org_id": str(user.org_id), "owner_user_id": str(user.user_id)}),
        },
    ).scalar_one()


def _sync(conn, org_id, source_id) -> None:
    payload = {"source_id": str(source_id), "mode": "full"}
    # Si une synchronisation tourne déjà, elle peut avoir lu le dossier avant ce changement : une
    # seconde est mise en attente derrière elle.
    if enqueue(conn, org_id, "sync_source", payload, dedup_key=f"sync:{source_id}", priority=20) is None:
        enqueue(conn, org_id, "sync_source", payload, dedup_key=f"sync:{source_id}:suite", priority=20)


def _lock(conn, user_id) -> None:
    """Un seul changement à la fois par personne (plafond respecté malgré des envois simultanés)."""
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"user_upload:{user_id}"})


def _open_settings(state: AppState, user: CurrentUser) -> dict:
    with state.db.org(user.org_id) as conn:
        s = _settings(conn, user.org_id, state)
    if not s["available"] or not s["enabled"]:
        raise problem(403, "uploads.disabled", "« Mes documents » n'est pas ouvert dans votre organisation")
    return s


# ------------------------------------------------------------------ routes


@router.get("/me/documents")
def list_my_documents(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        s = _settings(conn, user.org_id, state)
        mine = _mine(conn, user.user_id)
        known = {}
        # Renommage assisté de ses propres dépôts (ADR-0040) : règle par défaut de l'organisation.
        rule = conn.execute(text("SELECT name FROM naming_rules WHERE is_default")).scalar_one_or_none()
        if mine is not None:
            for r in conn.execute(
                text("""SELECT id, filename, status::text AS status, status_detail FROM documents
                        WHERE source_id = :s AND deleted_at IS NULL"""),
                {"s": mine.id},
            ):
                known[r.filename] = r
    items = []
    if s["available"]:
        for p in _files(user_upload_root(user.org_id, user.user_id)):
            doc = known.get(p.name)
            items.append(
                {
                    "name": p.name,
                    "size_bytes": p.stat().st_size,
                    "status": doc.status if doc else "pending",
                    "detail": doc.status_detail if doc else None,
                    "document_id": str(doc.id) if doc else None,
                }
            )
    return {
        "enabled": bool(s["available"] and s["enabled"]),
        "max_documents": s["max_documents"],
        "max_size_mb": s["max_size_mb"],
        "formats": [e[1:] for e in UPLOAD_EXTENSIONS],
        "used": len(items),
        "items": items,
        "source_id": str(mine.id) if mine is not None else None,
        "naming_rule": rule,
    }


@router.post("/me/documents", status_code=201)
async def upload_my_document(
    request: Request,
    name: str = Query(min_length=1, max_length=300),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Contenu brut du fichier dans le corps ; nom dans ``name``.

    Une discussion WhatsApp exportée (texte ou archive ZIP) est reconnue : elle devient un document lisible,
    accompagné des fichiers échangés (ADR-0093). Aucune autre archive n'est acceptée."""
    filename = clean_name(name, extra=(".zip",))
    archive = filename.endswith(".zip")
    s = await asyncio.to_thread(_open_settings, state, user)
    # L'archive porte surtout des photos, laissées de côté : elle peut dépasser la taille d'un document.
    max_mb = s["max_size_mb"] * (ARCHIVE_FACTOR if archive else 1)
    limit = max_mb * 1024 * 1024
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise problem(413, "uploads.too_large", f"Fichier trop volumineux : {max_mb} Mo au plus")
    root = user_upload_root(user.org_id, user.user_id)
    await asyncio.to_thread(root.mkdir, parents=True, exist_ok=True)
    if len(_files(root)) >= s["max_documents"]:  # refus rapide, revérifié sous verrou
        raise problem(409, "uploads.quota", f"Vous avez atteint le maximum de {s['max_documents']} documents")
    tmp = root / f".envoi-{secrets.token_hex(8)}.part"
    size = 0
    try:
        with tmp.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise problem(413, "uploads.too_large", f"Fichier trop volumineux : {max_mb} Mo au plus")
                out.write(chunk)
        if size == 0:
            raise problem(422, "uploads.empty", "Fichier vide")
        chat = await asyncio.to_thread(_whatsapp, tmp, filename, s)
        if chat is not None:
            return await asyncio.to_thread(_commit_chat, state, user, s, root, chat)
        if archive:
            raise problem(
                422,
                "uploads.archive",
                "Archive non reconnue : seule une discussion WhatsApp exportée est acceptée. "
                "Pour d'autres fichiers, décompressez l'archive et envoyez-les un par un.",
            )
        return await asyncio.to_thread(_commit, state, user, s, tmp, filename, size)
    finally:
        tmp.unlink(missing_ok=True)


def _whatsapp(tmp: Path, filename: str, s: dict) -> whatsapp.Chat | None:
    if not filename.endswith((".zip", ".txt")):
        return None
    return whatsapp.read_export(tmp, filename, max_files=s["max_documents"], max_file=s["max_size_mb"] * 1024 * 1024)


def _write(root: Path, name: str, data: bytes) -> None:
    tmp = root / f".envoi-{secrets.token_hex(8)}.part"
    try:
        tmp.write_bytes(data)
        os.replace(tmp, root / name)
    finally:
        tmp.unlink(missing_ok=True)


def _commit_chat(state: AppState, user: CurrentUser, s: dict, root: Path, chat: whatsapp.Chat) -> dict:
    """Discussion et fichiers échangés. Un nouvel export de la même discussion remplace le précédent : elle
    n'existe jamais en double, et les réponses suivent la version la plus récente."""
    name = clean_name(chat.title.replace("/", "-") + ".md")
    body = chat.markdown.encode()
    kept: list[str] = []
    skipped = 0
    with state.db.org(user.org_id) as conn:
        _lock(conn, user.user_id)
        present = {p.name for p in _files(root)}
        updated = name in present
        if not updated and len(present) >= s["max_documents"]:
            raise problem(409, "uploads.quota", f"Vous avez atteint le maximum de {s['max_documents']} documents")
        source_id = _ensure_source(conn, user)
        _write(root, name, body)
        present.add(name)
        for f in chat.attachments:
            target = clean_name(f.name)
            if target not in present and len(present) >= s["max_documents"]:
                skipped += 1
                continue
            _write(root, target, f.data)
            present.add(target)
            kept.append(target)
        _sync(conn, user.org_id, source_id)
        record(conn, user.org_id, "upload.whatsapp", actor=user.user_id, target_type="source",
               target_id=str(source_id), details={"nom": name, "fichiers": len(kept), "remplace": updated})  # fmt: skip
    return {
        "name": name,
        "size_bytes": len(body),
        "status": "pending",
        "chat": {
            "title": chat.title,
            "messages": chat.messages,
            "people": chat.people[:30],
            "first": chat.first.date().isoformat(),
            "last": chat.last.date().isoformat(),
            "files": kept,
            "files_over_quota": skipped,
            "left_out": chat.left_out,
            "updated": updated,
        },
    }


def _commit(state: AppState, user: CurrentUser, s: dict, tmp: Path, filename: str, size: int) -> dict:
    root = tmp.parent
    with state.db.org(user.org_id) as conn:
        _lock(conn, user.user_id)
        if len(_files(root)) >= s["max_documents"]:
            raise problem(409, "uploads.quota", f"Vous avez atteint le maximum de {s['max_documents']} documents")
        dest = root / filename
        if dest.exists():
            raise problem(409, "uploads.exists", "Un document porte déjà ce nom : supprimez-le d'abord")
        source_id = _ensure_source(conn, user)
        os.replace(tmp, dest)
        _sync(conn, user.org_id, source_id)
        record(
            conn,
            user.org_id,
            "upload.add",
            actor=user.user_id,
            target_type="source",
            target_id=str(source_id),
            details={"nom": filename, "taille": size},
        )
    return {"name": filename, "size_bytes": size, "status": "pending"}


@router.delete("/me/documents/{name}", status_code=204)
def delete_my_document(name: str, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Toujours permis, même fonction fermée : chacun peut retirer ce qu'il a déposé."""
    if uploads_dir() is None:
        raise problem(404, "uploads.not_found", "Document introuvable")
    filename = clean_name(name)
    root = user_upload_root(user.org_id, user.user_id)
    with state.db.org(user.org_id) as conn:
        _lock(conn, user.user_id)
        path = root / filename
        if not path.is_file():
            raise problem(404, "uploads.not_found", "Document introuvable")
        path.unlink()
        mine = _mine(conn, user.user_id)
        if mine is not None:
            _sync(conn, user.org_id, mine.id)
        record(
            conn,
            user.org_id,
            "upload.delete",
            actor=user.user_id,
            target_type="source",
            target_id=str(mine.id) if mine else None,
            details={"nom": filename},
        )
    return Response(status_code=204)
