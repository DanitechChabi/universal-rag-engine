# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Dictée : voix → texte pour la conversation vocale (ADR-0036).

La voix est une *question* : elle ne part vers l'IA en ligne d'Archivexa que si la politique d'IA de
l'organisation autorise l'envoi externe des questions et que le plafond de consommation n'est pas
atteint. Le son n'est ni stocké ni journalisé ; chaque transcription externe est tracée sans contenu.
Le texte obtenu revient à l'interface, qui l'envoie ensuite comme une question tapée (/chat) : mêmes
droits, mêmes sources, même journal.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Query, Request
from starlette.concurrency import run_in_threadpool
from urag_core.ai import DataKind, ProviderError, online
from urag_core.audit import record
from urag_core.rag import load_policy
from urag_core.usage import external_allowed

from ..deps import CAN_ASK, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(tags=["recherche"])

MAX_BYTES = 4 * 1024 * 1024  # ≈ 60 s de voix compressée ; limite de la passerelle (ADR-0036)
AUDIO_TYPE = re.compile(r"^audio/(webm|ogg|wav|x-wav|wave|mpeg|mp4|m4a|x-m4a|flac)(;.*)?$", re.I)


def _engine(state: AppState, user: CurrentUser):
    """Moteur de dictée disponible pour cet utilisateur, ou l'explication de son absence."""
    with state.db.org(user.org_id) as conn:
        policy = load_policy(conn, user.org_id)
        allowed = external_allowed(conn, user.org_id, user.user_id)
    found = online.online_adapter(state.routers.get(user.org_id))
    if found is None:
        return None, "La dictée utilise l'IA en ligne d'Archivexa, qui n'est pas activée dans cet espace."
    if not policy.allows_external({DataKind.QUESTION}):
        return None, "La politique d'IA de l'organisation n'autorise pas l'envoi des questions à un service externe."
    if not allowed:
        return None, "Plafond de consommation externe atteint : la dictée revient à la prochaine période."
    return found, None


@router.get("/transcribe")
def voice_status(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """La dictée est-elle possible maintenant ? (affichage du bouton de conversation vocale)"""
    found, reason = _engine(state, user)
    return {"available": found is not None, "engine": "online" if found else None, "reason": reason}


@router.post("/transcribe")
async def transcribe(
    request: Request,
    language: str = Query(default="fr", pattern=r"^[a-z]{2}$"),
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    content_type = request.headers.get("content-type", "")
    if not AUDIO_TYPE.match(content_type):
        raise problem(415, "voice.format", "Format audio non pris en charge")
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise problem(413, "voice.too_long", "Enregistrement trop long (60 secondes au plus)")
    # Lecture par morceaux : sans Content-Length (envoi fragmenté), on s'arrête dès la limite dépassée au lieu
    # de garder en mémoire tout ce que le client envoie.
    received = bytearray()
    async for piece in request.stream():
        received += piece
        if len(received) > MAX_BYTES:
            raise problem(413, "voice.too_long", "Enregistrement trop long (60 secondes au plus)")
    audio = bytes(received)
    if not audio:
        raise problem(400, "voice.empty", "Enregistrement vide")
    if len(audio) > MAX_BYTES:
        raise problem(413, "voice.too_long", "Enregistrement trop long (60 secondes au plus)")

    def work() -> dict:
        found, reason = _engine(state, user)
        if found is None:
            raise problem(503, "voice.unavailable", reason)
        model, adapter = found
        try:
            text_ = adapter.transcribe(audio, content_type.split(";")[0], language, model.name)
        except ProviderError as e:
            raise problem(
                502, "voice.provider", getattr(e, "public", None) or "La transcription n'a pas abouti. Réessayez."
            ) from e
        with state.db.org(user.org_id) as conn:  # appel externe : tracé, sans aucun contenu
            record(
                conn,
                user.org_id,
                "ai.external_transcription",
                actor=user.user_id,
                details={"provider": model.name, "bytes": len(audio), "chars": len(text_)},
            )
        return {"text": text_, "engine": "online"}

    return await run_in_threadpool(work)
