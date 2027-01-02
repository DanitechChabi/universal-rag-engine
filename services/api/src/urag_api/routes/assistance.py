# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Être aidé par l'équipe Ragoria, depuis l'application (ADR-0136).

Deux gestes séparés, réservés à l'administrateur : partager l'état technique de l'installation (éteint par défaut,
montré en entier avant l'accord, effacé chez l'équipe dès qu'il est retiré), et écrire une demande puis la suivre.
"""

from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import text
from urag_core import assistance
from urag_core.assistance import AssistanceError, Surroundings

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState

NUMBER = r"^R-\d{6}-[A-HJKMNP-Z2-9]{5}$"


def _open(state: AppState = Depends(get_state)) -> None:
    if not state.settings.assistance or state.settings.demo:
        raise problem(
            404, "assistance.off", "L'assistance depuis l'application n'est pas proposée sur cette installation"
        )
    if state.secrets is None:
        raise problem(
            503, "assistance.no_master_key", "Clé maîtresse absente : assistance impossible sur cette installation"
        )


router = APIRouter(prefix="/admin/assistance", tags=["assistance"], dependencies=[Depends(_open)])
Admin = Depends(require(*ORG_ADMIN))


def surroundings(state: AppState, org_id) -> Surroundings:
    try:
        lost: int | None = len(state.ingestion.index_gaps(org_id)[0])
    except Exception:  # noqa: BLE001 - index injoignable : c'est justement ce qu'il faut dire
        lost = None
    desktop = state.settings.mode == "desktop"
    return Surroundings(state.settings.tmp_dir, lost, state.local_ai, None if desktop else state.settings.chat_model)


def _refusal(e: AssistanceError):
    return problem(e.status, f"assistance.{e.field or 'refused'}", e.public)


def _view(state: AppState, user: CurrentUser) -> dict:
    around = surroundings(state, user.org_id)
    with state.db.org(user.org_id) as conn:
        kept = assistance.reading(conn, user.org_id)
        me = conn.execute(text("SELECT display_name, email FROM users WHERE id = :u"), {"u": user.user_id}).one()
        return {
            **{k: kept.get(k) for k in ("accord", "client", "poste", "envoye", "echec", "cause", "message")},
            "a_retirer": bool(kept.get("a_retirer")),
            "apercu": assistance.state(conn, user.org_id, state.secrets, around),
            "demandes": assistance.requests_of(conn, user.org_id),
            "contact": {"nom": me.display_name, "courriel": me.email or ""},
        }


@router.get("")
def show(user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    """Le réglage, et l'état tel qu'il partirait à cet instant : l'écran n'en cache rien."""
    return _view(state, user)


class Choice(BaseModel):
    accord: bool
    client: str = Field(default="", max_length=120)
    poste: str = Field(default="", max_length=60)


@router.put("")
def choose(body: Choice, user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    """Accepter, changer les noms, ou retirer son accord. L'équipe est prévenue aussitôt ; injoignable, elle le sera au
    prochain passage, et l'écran le dit."""
    assistance.decide(
        state.db, state.secrets, user.org_id, body.accord, body.client.strip(), body.poste.strip(), user.user_id,
        state.assistance_transport,
    )  # fmt: skip
    if body.accord:
        _try_to_send(state, user.org_id)
    return _view(state, user)


def _try_to_send(state: AppState, org_id) -> None:
    """Un échec est noté dans le réglage : l'écran en donne la raison, et l'envoi est repris plus tard."""
    with suppress(AssistanceError):
        assistance.send(state.db, state.secrets, org_id, surroundings(state, org_id), state.assistance_transport)


@router.post("/envoyer")
def send_now(user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    with state.db.org(user.org_id) as conn:
        if not assistance.reading(conn, user.org_id)["accord"]:
            raise problem(409, "assistance.no_consent", "Acceptez d'abord de partager l'état de cette installation")
    _try_to_send(state, user.org_id)
    return _view(state, user)


@router.get("/message")
def message(background: BackgroundTasks, user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    """Ce que l'équipe a écrit et que personne n'a encore lu ici : son message, ses réponses aux demandes ouvertes.
    L'état qui date trop repart au passage : si le programme d'arrière-plan s'est arrêté, l'équipe le sait."""
    with state.db.org(user.org_id) as conn:
        kept = assistance.reading(conn, user.org_id)
    sent = kept.get("envoye")
    late = not sent or datetime.now(UTC) - datetime.fromisoformat(sent) > assistance.EVERY + timedelta(hours=1)
    if kept["accord"] and late:
        background.add_task(
            assistance.turn, state.db, state.secrets, user.org_id, lambda: surroundings(state, user.org_id),
            state.assistance_transport,
        )  # fmt: skip
    new = assistance.news(state.db, state.secrets, user.org_id, state.assistance_transport)
    return {**new, "reponses": [{k: x[k] for k in ("numero", "sujet")} for x in new["reponses"]]}


@router.post("/lu", status_code=204)
def read(user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> None:
    assistance.read_message(state.db, state.secrets, user.org_id, state.assistance_transport)


# ------------------------------------------------------------------ écrire à l'équipe


class Request(BaseModel):
    sujet: Literal["installation", "documents", "reponses", "connexion", "licence", "devis", "remboursement", "donnees",
                   "idee", "autre"]  # fmt: skip
    message: str = Field(min_length=1, max_length=3000)
    nom: str = Field(default="", max_length=120)
    courriel: str = Field(default="", max_length=200)
    telephone: str = Field(default="", max_length=40)


@router.post("/demandes", status_code=201)
def write(body: Request, user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    try:
        return assistance.write(
            state.db, state.secrets, user.org_id, body.model_dump(), user.user_id, state.assistance_transport
        )
    except AssistanceError as e:
        raise _refusal(e) from None


def _follow(state: AppState, user: CurrentUser, number: str, step: dict) -> dict:
    try:
        return assistance.follow(state.db, state.secrets, user.org_id, number, step, state.assistance_transport)
    except AssistanceError as e:
        raise _refusal(e) from None


@router.get("/demandes/{number}")
def follow(number: str = Path(pattern=NUMBER), user: CurrentUser = Admin, state: AppState = Depends(get_state)) -> dict:
    return _follow(state, user, number, {})


class Step(BaseModel):
    geste: Literal["ajouter", "avis", "fermer", "effacer"]
    texte: str = Field(default="", max_length=3000)
    satisfait: bool | None = None


@router.post("/demandes/{number}")
def step(
    body: Step, number: str = Path(pattern=NUMBER), user: CurrentUser = Admin, state: AppState = Depends(get_state)
) -> dict:
    return _follow(state, user, number, body.model_dump(exclude_none=True))
