# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""L'essai du site, « avec un document à vous », pose les questions de l'application (ADR-0150) : mêmes règles,
recopiées dans ``site/votre.js``. Ses essais à lui, sur les mêmes phrases : ``site/tests/votre.test.mjs``."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "site").is_dir():  # un client hébergé n'a pas le site
    pytest.skip("le site n'est pas dans ce dossier", allow_module_level=True)


def test_le_site_a_les_regles_de_l_application():
    spec = importlib.util.spec_from_file_location("premieres", ROOT / "tools" / "site" / "premieres.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    same = tool.texte() == tool.VOTRE.read_text("utf-8")
    assert same, "uv run python tools/site/premieres.py, puis node tools/site/pages.mjs"
