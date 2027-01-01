# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Dossier de la bibliothèque publique (ADR-0106), rempli par Ragoria seul : fichiers publiés par Archivexa, empreinte
vérifiée. Fixé par l'installation ; lisible même s'il se trouve parmi les données de Ragoria."""

from __future__ import annotations

import os
from pathlib import Path

LIBRARY_ENV = "URAG_LIBRARY_DIR"


def library_dir() -> Path | None:
    raw = os.environ.get(LIBRARY_ENV, "").strip()
    return Path(raw).expanduser().resolve() if raw else None
