# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le modèle de l'installation suit le réglage du serveur (URAG_CHAT_MAX_CONCURRENCY, repris de
URAG_OLLAMA_NUM_PARALLEL par infrastructure/compose.yml ; docs/reports/CHARGE-GPU.md)."""

from datetime import timedelta

import pytest
from pydantic import ValidationError
from urag_api.state import AppState
from urag_core.config import Settings
from urag_core.security import TokenService


def _state(settings: Settings) -> AppState:
    return AppState(settings, None, None, TokenService(b"k" * 32, timedelta(minutes=5), timedelta(hours=1)))


def test_deux_reponses_simultanees_par_defaut():
    assert _state(Settings()).router.models[0].max_concurrency == 2


def test_reglage_du_serveur(monkeypatch):
    monkeypatch.setenv("URAG_CHAT_MAX_CONCURRENCY", "4")
    model = _state(Settings()).router.models[0]
    assert (model.id, model.max_concurrency) == ("local-default", 4)


@pytest.mark.parametrize("bad", ["0", "65", "deux"])
def test_reglage_invalide_refuse(monkeypatch, bad):
    monkeypatch.setenv("URAG_CHAT_MAX_CONCURRENCY", bad)
    with pytest.raises(ValidationError):
        Settings()
