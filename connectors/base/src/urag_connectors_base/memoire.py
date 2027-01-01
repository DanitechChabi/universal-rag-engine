# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Textes déjà lus pendant le parcours d'une source, gardés un moment en mémoire vive (ADR-0120).

Notion et Slack ne donnent pas un « fichier » : le texte d'un document est composé pendant le parcours de tout
l'espace. L'indexation rouvre le connecteur pour chaque document ; sans cette mémoire, elle reparcourrait tout
l'espace à chaque fois (chez Slack, à une page par minute, des jours pour quelques centaines de fils).

Rien n'est écrit sur le disque. Un texte n'est rendu que si sa version est **exactement** celle demandée, et
seulement à une source qui a la même configuration et les mêmes identifiants.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import zlib
from collections.abc import Mapping
from typing import Any

KEEP_S = 2 * 3600
MAX_BYTES = 64 * 1024 * 1024  # textes compressés, toutes sources confondues
VOLATILE = {"access_token", "expires_at", "refresh_token"}  # renouvelés en cours de route : pas une autre source

_scans: dict[str, tuple[float, int, dict[str, tuple[str, bytes]]]] = {}
_lock = threading.Lock()


def version_of(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def key_of(kind: str, config: Mapping[str, Any], secrets: Mapping[str, Any]) -> str | None:
    """Clé d'une source. ``None`` si rien de secret ne la distingue d'une autre : rien n'est alors gardé."""
    stable = {k: v for k, v in secrets.items() if k not in VOLATILE}
    if secrets.get("relais"):  # compte relié en un clic : le jeton d'accès est seul à désigner l'espace
        stable["access_token"] = secrets.get("access_token")
    if not any(v for k, v in stable.items() if k != "relais"):
        return None
    return hashlib.sha256(json.dumps([kind, dict(config), stable], sort_keys=True, default=str).encode()).hexdigest()


def keep(key: str | None, texts: Mapping[str, str]) -> None:
    """Remplace ce qui était gardé pour cette source ; les parcours les plus anciens cèdent la place."""
    if key is None:
        return
    packed = {i: (version_of(t), zlib.compress(t.encode(), 6)) for i, t in texts.items()}
    size = sum(len(data) for _, data in packed.values())
    now = time.monotonic()
    with _lock:
        _scans.pop(key, None)
        for old in [k for k, (at, _, _) in _scans.items() if now - at > KEEP_S]:
            del _scans[old]
        while _scans and size + sum(s for _, s, _ in _scans.values()) > MAX_BYTES:
            del _scans[min(_scans, key=lambda k: _scans[k][0])]
        _scans[key] = (now, size, packed)


def recall(key: str | None, external_id: str, version: str | None) -> str | None:
    if key is None or version is None:
        return None
    with _lock:
        kept = _scans.get(key)
        if kept is None or time.monotonic() - kept[0] > KEEP_S:
            return None
        found = kept[2].get(external_id)
    return zlib.decompress(found[1]).decode() if found is not None and found[0] == version else None


def forget() -> None:
    with _lock:
        _scans.clear()


__all__ = ["forget", "keep", "key_of", "recall", "version_of"]
