# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA de cet ordinateur et choix de l'IA en mots simples (ADR-0094).

- ``/admin/ai/local`` : état, installation, arrêt et retrait du modèle du poste. Le moteur appartient au
  lanceur de l'application de bureau ; sur un serveur, la réponse dit simplement qu'il n'existe pas.
- ``/admin/ai/account`` : utiliser son propre compte chez un fournisseur d'IA : la clé est essayée, les
  modèles sont ceux que le fournisseur annonce, et rien n'est enregistré sans une vraie réponse.
  ``usage: "code"`` (ADR-0100) : le compte sert à écrire du code et des sites, et seulement à cela.
- ``/admin/ai/choice`` : trois façons d'obtenir des réponses, au lieu des réglages détaillés. Chaque choix
  écrit la politique et l'ordre des modèles correspondants, visibles ensuite dans les réglages avancés.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from urag_core.ai import ChatMessage, ChatResult, DataKind, ModelSpec, ProviderError
from urag_core.ai.catalog import CODE_MODEL_KEY, advised, build_adapter, code_model, writers
from urag_core.ai.local import ENDPOINT, PRIORITY
from urag_core.audit import record
from urag_core.rag import load_policy

from ..deps import ORG_ADMIN, CurrentUser, get_state, problem, require
from ..state import AppState
from .ai_admin import CODE_ACCOUNT, _store_key, drop_code_accounts, write_setting

router = APIRouter(prefix="/admin/ai", tags=["intelligence artificielle"])
FIRST = 1  # avant tous les autres modèles
ACCOUNT_PRIORITY = 5  # son propre compte passe avant l'IA en ligne fournie (10)
CODE_PRIORITY = 900  # compte réservé au code : après tous les autres
# Place d'un appel chez chaque fournisseur, pour du code long. L'offre gratuite de Groq limite chaque appel à
# environ 8 000 jetons : l'écriture se fait alors en plusieurs parties.
CODE_WINDOWS = {"groq": 8000, "openrouter": 32_000}


def _engine(state: AppState):
    if state.local_ai is None:
        raise problem(404, "ai.local_unavailable", "Disponible dans l'application Ragoria pour Windows")
    return state.local_ai


class InstallIn(BaseModel):
    model: str


@router.get("/local")
def status(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    return {"available": False} if state.local_ai is None else {"available": True, **state.local_ai.status()}


@router.post("/local", status_code=202)
def install(body: InstallIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    engine = _engine(state)
    try:
        engine.install(body.model)
    except ValueError as e:
        raise problem(422, "ai.local_unknown_model", "Modèle inconnu") from e
    except RuntimeError as e:
        raise problem(409, "ai.local_busy", "Une installation est déjà en cours") from e
    with state.db.org(user.org_id) as conn:
        record(conn, user.org_id, "ai.local.install", actor=user.user_id, details={"model": body.model})
    return engine.status()


@router.post("/local/cancel", status_code=202)
def cancel(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    _engine(state).cancel()
    return _engine(state).status()


@router.delete("/local", status_code=204)
def remove(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    _engine(state).remove()


# ------------------------------------------------------------------ choix en mots simples

Choice = Literal["online", "computer"]


def current_choice(conn) -> str:
    """« computer » : rien ne sort et un modèle local répond ; « online » : une IA en ligne répond d'abord ;
    « custom » : tout autre réglage (il vient des réglages avancés et n'est jamais écrasé sans demande)."""
    mode = conn.execute(text("SELECT mode::text FROM ai_policies")).scalar()
    first = conn.execute(
        text("""SELECT p.locality::text FROM ai_models m JOIN ai_providers p ON p.id = m.provider_id
                WHERE m.purpose = 'chat' AND m.enabled AND p.enabled AND m.available
                ORDER BY m.priority, m.name LIMIT 1""")
    ).scalar()
    if mode in (None, "local_only"):
        return "computer"
    return "online" if first == "external" else "custom"


@router.get("/choice")
def get_choice(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Le choix en cours et, dans l'ordre, les IA qui peuvent répondre maintenant."""
    with state.db.org(user.org_id) as conn:
        choice = current_choice(conn)
        code_id, reserved = code_model(conn, user.org_id)
        rows = conn.execute(
            text("""SELECT m.id, m.name, p.name AS provider, p.kind::text AS kind, p.locality::text AS locality,
                           p.endpoint = :e AS this_computer
                    FROM ai_models m JOIN ai_providers p ON p.id = m.provider_id
                    WHERE m.purpose = 'chat' AND m.enabled AND p.enabled AND m.available
                    ORDER BY m.priority, m.name"""),
            {"e": ENDPOINT},
        ).all()
    # L'IA réservée au code ne répond pas aux questions : elle a sa propre carte.
    models = [
        {k: v for k, v in r._mapping.items() if k != "id"} | {"this_computer": bool(r.this_computer)}
        for r in rows
        if not (reserved and str(r.id) == code_id)
    ]
    return {
        "choice": choice,
        "models": models,
        "account": next(
            (
                {"provider": m["provider"], "model": m["name"]}
                for m in models
                if m["provider"].startswith("Mon compte ")
            ),
            None,
        ),
    }


def _write_choice(conn, user: CurrentUser, online: bool) -> None:
    conn.execute(
        text("""INSERT INTO ai_policies (org_id, mode, allow_external_questions, allow_external_documents,
                    allow_fallback_to_external, notify_user_on_external, updated_at)
                VALUES (:o, CAST(:m AS ai_policy_mode), :on, :on, false, true, now())
                ON CONFLICT (org_id) DO UPDATE SET mode = EXCLUDED.mode,
                    allow_external_questions = EXCLUDED.allow_external_questions,
                    allow_external_documents = EXCLUDED.allow_external_documents,
                    allow_fallback_to_external = EXCLUDED.allow_fallback_to_external, updated_at = now()"""),
        {"o": user.org_id, "m": "cloud_allowed" if online else "local_only", "on": online},
    )
    # L'IA du poste passe devant ou derrière ; les autres modèles gardent leur ordre.
    conn.execute(
        text("""UPDATE ai_models m SET priority = :r FROM ai_providers p
                WHERE p.id = m.provider_id AND p.endpoint = :e"""),
        {"r": PRIORITY if online else FIRST, "e": ENDPOINT},
    )


class ChoiceIn(BaseModel):
    choice: Choice


@router.put("/choice", status_code=204)
def set_choice(body: ChoiceIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    online = body.choice == "online"
    with state.db.org(user.org_id) as conn:
        kinds = set(
            conn.execute(
                text("""SELECT p.locality::text FROM ai_models m JOIN ai_providers p ON p.id = m.provider_id
                        WHERE m.purpose = 'chat' AND m.enabled AND p.enabled AND m.available""")
            ).scalars()
        )
        if online and "external" not in kinds:
            raise problem(409, "ai.choice_no_online", "Aucune IA en ligne n'est disponible pour l'instant")
        if not online and "local" not in kinds:
            raise problem(409, "ai.choice_no_local", "Installez d'abord l'IA de cet ordinateur")
        _write_choice(conn, user, online)
        record(conn, user.org_id, "ai.choice", actor=user.user_id, details={"choice": body.choice})
    state.routers.invalidate(user.org_id)


# ------------------------------------------------------------------ son propre compte d'IA

ACCOUNTS = {
    "mistral": "Mistral",
    "gemini": "Gemini",
    "openai": "OpenAI",
    "anthropic": "Claude",
    "groq": "Groq",
    "openrouter": "OpenRouter",
}
CODE_POLICY = (
    "Les questions de votre organisation ne sortent pas. Choisissez d'abord « En ligne » pour relier un compte d'IA."
)
REFUSED = "Clé refusée, ou service injoignable. Vérifiez que la clé est copiée en entier."


class AccountIn(BaseModel):
    kind: Literal["mistral", "gemini", "openai", "anthropic", "groq", "openrouter"]
    api_key: str = Field(min_length=8, max_length=500)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    usage: Literal["code"] | None = None

    @field_validator("api_key")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = v.strip()
        if not v.isascii() or any(c.isspace() for c in v):
            raise ValueError("clé incomplète ou mal copiée")
        return v


@router.post("/account")
def account(body: AccountIn, user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Sans ``model`` : essaie la clé et renvoie les modèles qu'elle ouvre (rien n'est enregistré).
    Avec ``model`` : lui demande une réponse d'un mot, puis l'enregistre et le place en premier ; avec
    ``usage: "code"``, il n'écrit que du code et ne change ni la politique ni l'ordre des autres modèles."""
    code = body.usage == "code"
    if code:
        with state.db.org(user.org_id) as conn:
            if not load_policy(conn, user.org_id).allows_external({DataKind.QUESTION}):
                raise problem(409, "ai.code_policy", CODE_POLICY)
    adapter = build_adapter(body.kind, None, body.api_key)
    # OpenRouter publie sa liste sans clé : la clé est vérifiée à part.
    names = adapter.available_models() if adapter.health() else None
    usable = writers(names or set())
    if not usable:
        raise problem(422, "ai.account_refused", REFUSED)
    if body.model is None:
        return {"models": usable, "advised": advised(body.kind, usable, body.usage)}
    if body.model not in usable:
        raise problem(422, "ai.account_unknown_model", "Ce modèle n'est pas ouvert à cette clé")
    spec = ModelSpec(id="essai", name=body.model, provider=body.kind, locality="external", max_output_tokens=400)
    try:
        said = "".join(adapter.chat(spec, [ChatMessage("user", "Réponds seulement : oui")], ChatResult()))
    except ProviderError as e:
        raise problem(422, "ai.account_no_answer", f"Ce modèle n'a pas répondu : {str(e)[:200]}") from e
    if not said.strip():
        raise problem(422, "ai.account_no_answer", "Ce modèle n'a pas répondu. Choisissez-en un autre.")
    name = f"Mon compte {ACCOUNTS[body.kind]}" + (CODE_ACCOUNT if code else "")
    with state.db.org(user.org_id) as conn:
        if code:
            drop_code_accounts(conn, user)  # une seule IA pour le code à la fois
        old = conn.execute(text("SELECT id, secret_id FROM ai_providers WHERE name = :n"), {"n": name}).first()
        if old is not None:  # clé ou modèle remplacé
            conn.execute(text("DELETE FROM ai_providers WHERE id = :i"), {"i": old.id})
            conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": old.secret_id})
        provider_id = uuid.uuid4()
        conn.execute(
            text("""INSERT INTO ai_providers (id, org_id, kind, name, locality, enabled)
                    VALUES (:i, :o, CAST(:k AS provider_kind), :n, 'external', true)"""),
            {"i": provider_id, "o": user.org_id, "k": body.kind, "n": name},
        )
        secret_id = _store_key(conn, state, user.org_id, provider_id, body.api_key)
        conn.execute(text("UPDATE ai_providers SET secret_id = :s WHERE id = :i"), {"s": secret_id, "i": provider_id})
        model_id = conn.execute(
            text("""INSERT INTO ai_models (org_id, provider_id, name, purpose, priority, enabled, available,
                        last_checked_at, temperature, max_output_tokens, context_window, max_concurrency)
                    VALUES (:o, :p, :n, 'chat', :r, true, true, now(), 0.1, 1500, :w, 4) RETURNING id"""),
            {
                "o": user.org_id,
                "p": provider_id,
                "n": body.model,
                "r": CODE_PRIORITY if code else ACCOUNT_PRIORITY,
                "w": CODE_WINDOWS.get(body.kind, 120_000) if code else 32_000,
            },
        ).scalar_one()
        if code:
            write_setting(conn, user, CODE_MODEL_KEY, {"id": str(model_id), "reserve": True})
        else:
            _write_choice(conn, user, online=True)
        record(
            conn, user.org_id, "ai.code_account" if code else "ai.account", actor=user.user_id,
            target_type="ai_provider", target_id=str(provider_id),
            details={"kind": body.kind, "model": body.model},
        )  # fmt: skip
    state.routers.invalidate(user.org_id)
    return {"saved": True, "model": body.model}


@router.delete("/account", status_code=204)
def remove_account(user: CurrentUser = Depends(require(*ORG_ADMIN)), state: AppState = Depends(get_state)):
    """Retire le ou les comptes personnels ; la clé enregistrée est effacée."""
    with state.db.org(user.org_id) as conn:
        rows = conn.execute(
            text("SELECT id, secret_id FROM ai_providers WHERE name = ANY(:n)"),
            {"n": [f"Mon compte {x}" for x in ACCOUNTS.values()]},
        ).all()
        for row in rows:
            conn.execute(text("DELETE FROM ai_providers WHERE id = :i"), {"i": row.id})
            conn.execute(text("DELETE FROM secrets WHERE id = :s"), {"s": row.secret_id})
            record(conn, user.org_id, "ai.account.removed", actor=user.user_id, target_id=str(row.id))
    state.routers.invalidate(user.org_id)
