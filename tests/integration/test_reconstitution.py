# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Reconstitution signalée du texte mal reconnu (ADR-0046) : consigne selon le réglage de l'organisation,
valeurs jamais devinées, réglage réservé à l'administrateur."""

# ruff: noqa: F811 - fixture « env » réutilisée depuis le module de la phase 1
from __future__ import annotations

import pytest
from urag_core.rag import RECONSTRUCTION_RULE, REWRITE_PROMPT

from tests.integration.conftest import sse_events
from tests.integration.test_phase1 import env, sync  # noqa: F401

pytestmark = pytest.mark.integration

GENERE = "Le loyer doit être ⟦versé au⟧ bailleur, soit ⟦450 000⟧ FCFA par mois [1]."


def _ask(env, seen):
    adapter = env["adapter"]
    original = adapter.chat

    def scripted(model, messages, result):
        result.finish_reason = "STOP"
        if messages[0].content == REWRITE_PROMPT:
            yield messages[-1].content.rsplit("QUESTION", 1)[-1].strip(" :\n")
            return
        seen.append(messages[0].content)
        yield GENERE

    adapter.chat = scripted
    try:
        question = {"question": "Quel est le loyer du bail ?"}
        events = sse_events(env["client"].post("/api/v1/chat", headers=env["bob"], json=question).text)
    finally:
        adapter.chat = original
    return next(d for n, d in events if n == "done")["answer"]


def _set(env, headers, value: bool):
    c = env["client"]
    current = c.get("/api/v1/admin/settings", headers=env["admin_a"]).json()
    body = {"log_question_text": current["log_question_text"], "context_passages": current["context_passages"]}
    return c.put("/api/v1/admin/settings", headers=headers, json={**body, "reconstruction": value})


def test_reconstitution_signalee(env):
    c = env["client"]
    sync(env)
    # Activée par défaut ; la consigne est transmise au modèle.
    assert c.get("/api/v1/admin/settings", headers=env["admin_a"]).json()["reconstruction"] is True
    seen: list[str] = []
    answer = _ask(env, seen)
    assert RECONSTRUCTION_RULE in seen[-1]
    assert "⟦versé au⟧" in answer  # mots reconstitués : gardés, marqués
    assert "450 000" not in answer and "⟦illisible⟧" in answer  # montant jamais deviné

    # Réglage réservé à l'administrateur de l'organisation.
    assert _set(env, env["bob"], False).status_code == 403
    assert _set(env, env["admin_a"], False).status_code == 204
    assert c.get("/api/v1/admin/settings", headers=env["admin_a"]).json()["reconstruction"] is False
    answer = _ask(env, seen)
    assert RECONSTRUCTION_RULE not in seen[-1]
    assert "⟦" not in answer and "versé au" not in answer  # rien de reconstitué n'apparaît

    assert _set(env, env["admin_a"], True).status_code == 204
