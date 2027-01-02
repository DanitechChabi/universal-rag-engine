# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une seule version pour tout Ragoria : l'installateur, sa fenêtre, et ce que l'application dit d'elle-même à
l'assistance (ADR-0136). Une version oubliée quelque part enverrait l'équipe sur une fausse piste."""

from __future__ import annotations

import json
import re
from pathlib import Path

from urag_core import __version__

DESKTOP = Path(__file__).resolve().parents[1] / "apps" / "desktop"


def test_la_meme_version_partout():
    found = {
        "tauri.conf.json": json.loads((DESKTOP / "src-tauri" / "tauri.conf.json").read_text("utf-8"))["version"],
        "package.json": json.loads((DESKTOP / "package.json").read_text("utf-8"))["version"],
        "Cargo.toml": re.search(
            r'^version = "([^"]+)"', (DESKTOP / "src-tauri" / "Cargo.toml").read_text("utf-8"), re.MULTILINE
        )[1],
        "urag_core": __version__,
    }
    assert len(set(found.values())) == 1, found
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
