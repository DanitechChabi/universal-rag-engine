# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA de cet ordinateur (ADR-0094) : modèle exécuté sur le poste par l'application de bureau.

Le moteur appartient au lanceur (``urag_desktop.local_ai``) : il télécharge le modèle, le démarre à la
première question et l'arrête quand il ne sert plus. Ici, seulement ce qui le relie au catalogue de
l'organisation : un fournisseur « local » dont l'adresse est réservée (``.invalid`` ne mène nulle part,
RFC 2606) et remplacée au moment de l'appel par celle du moteur, qui change à chaque démarrage.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Protocol

import httpx
from sqlalchemy import Connection, text

from ..audit import record
from . import ChatMessage, ChatResult, ModelSpec, OpenAICompatibleAdapter, ProviderError

ENDPOINT = "http://ia-locale.invalid/v1"
PROVIDER_NAME = "IA de cet ordinateur"
# Après l'IA en ligne (10) : elle prend le relais sans réseau ou quand le quota du jour est atteint.
PRIORITY = 20


class LocalEngine(Protocol):
    def acquire(self) -> tuple[str, str]:
        """Adresse et clé du moteur, démarré au besoin. Lève ``RuntimeError`` (message lisible) sinon."""
        ...

    def release(self) -> None: ...
    def installed(self) -> bool: ...


_engine: LocalEngine | None = None


def set_engine(engine: LocalEngine | None) -> None:
    global _engine
    _engine = engine


class LocalAdapter:
    def health(self) -> bool:
        return _engine is not None and _engine.installed()

    def available_models(self) -> set[str] | None:
        return None

    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]:
        if _engine is None:
            raise ProviderError("moteur absent", public="L'IA de cet ordinateur n'est pas démarrée.")
        try:
            url, key = _engine.acquire()
        except RuntimeError as e:
            raise ProviderError(str(e), public=str(e)) from e
        try:
            # Transport explicite : le proxy de l'entreprise n'est jamais consulté pour une adresse du poste.
            adapter = OpenAICompatibleAdapter(url, key, transport=httpx.HTTPTransport())
            yield from adapter.chat(model, messages, result)
        finally:
            _engine.release()


def _scope(conn: Connection, org_id: uuid.UUID) -> None:
    conn.execute(text("SELECT set_config('urag.org_id', :o, true)"), {"o": str(org_id)})


def register(conn: Connection, org_id: uuid.UUID, context_window: int = 8192) -> None:
    """Ajoute l'IA de cet ordinateur aux modèles de l'organisation (sans effet si elle y est déjà)."""
    _scope(conn, org_id)
    provider_id = conn.execute(
        text("""INSERT INTO ai_providers (org_id, kind, name, endpoint, locality, enabled)
                VALUES (:o, 'openai_compatible', :n, :e, 'local', true)
                ON CONFLICT (org_id, name) DO UPDATE SET enabled = true, endpoint = EXCLUDED.endpoint
                RETURNING id"""),
        {"o": org_id, "n": PROVIDER_NAME, "e": ENDPOINT},
    ).scalar_one()
    if conn.execute(text("SELECT 1 FROM ai_models WHERE provider_id = :p"), {"p": provider_id}).first():
        conn.execute(
            text("UPDATE ai_models SET enabled = true, available = true, context_window = :c WHERE provider_id = :p"),
            {"p": provider_id, "c": context_window},
        )
        return
    conn.execute(
        text("""INSERT INTO ai_models (org_id, provider_id, name, purpose, priority, enabled, available,
                    temperature, max_output_tokens, context_window, max_concurrency)
                VALUES (:o, :p, :n, 'chat', :r, true, true, 0.1, 800, :c, 1)"""),
        {"o": org_id, "p": provider_id, "n": PROVIDER_NAME, "r": PRIORITY, "c": context_window},
    )
    record(conn, org_id, "ai.local.activated", details={"provider": PROVIDER_NAME})


def unregister(conn: Connection, org_id: uuid.UUID) -> bool:
    _scope(conn, org_id)
    done = conn.execute(
        text("DELETE FROM ai_providers WHERE org_id = :o AND endpoint = :e"), {"o": org_id, "e": ENDPOINT}
    ).rowcount
    if done:
        record(conn, org_id, "ai.local.removed", details={"provider": PROVIDER_NAME})
    return bool(done)
