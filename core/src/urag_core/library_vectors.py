# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Bibliothèque publique déjà calculée (ADR-0108) : ses passages n'attendent pas le processeur.

Encoder les vingt et un documents occupe longtemps un petit serveur ou un PC modeste. Leurs vecteurs sont donc
livrés avec Ragoria, rangés par empreinte du texte encodé. Un passage reconnu reprend son vecteur ; tout autre
passage est calculé sur place, comme avant. Le texte doit être identique, et le modèle le même (nom, révision,
dimension).

Fichier produit par ``tools/calculer_vecteurs_bibliotheque.py`` : chaque composante tient sur un octet, soit
environ un kilo-octet par passage.
"""

from __future__ import annotations

import hashlib
import json
import logging
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .embeddings import Encoder

log = logging.getLogger("urag.library")

FILE = Path(__file__).with_name("bibliotheque.npz")


def key(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()[:16]


@dataclass(frozen=True)
class Prepared:
    about: dict
    model: tuple[str, str, int]
    rows: dict[bytes, int]
    scales: object  # numpy (n,) float32
    values: object  # numpy (n, dimension) int8

    def fits(self, encoder: Encoder) -> bool:
        return self.model == (encoder.model_name, encoder.model_revision, encoder.dimension)

    def get(self, text: str) -> list[float] | None:
        row = self.rows.get(key(text))
        return None if row is None else (self.values[row] * float(self.scales[row])).astype(float).tolist()


def save(path: Path, encoder: Encoder, vectors: dict[bytes, Sequence[float]], made_for: dict | None = None) -> None:
    """``made_for`` : catalogue et traitement pour lesquels le fichier a été calculé (contrôlés par les essais)."""
    import numpy as np

    keys = sorted(vectors)
    full = np.array([vectors[k] for k in keys], dtype=np.float32)
    scales = np.abs(full).max(axis=1) / 127
    values = np.round(full / scales[:, None]).astype(np.int8)
    about = {"model": encoder.model_name, "revision": encoder.model_revision, "dimension": encoder.dimension}
    about.update(made_for or {})
    np.savez(
        path,
        about=np.frombuffer(json.dumps(about).encode(), dtype=np.uint8),
        keys=np.frombuffer(b"".join(keys), dtype=np.uint8).reshape(len(keys), 16),
        scales=scales.astype(np.float32),
        values=values,
    )


@lru_cache(maxsize=2)  # la bibliothèque et la photothèque
def load(path: Path) -> Prepared | None:
    import numpy as np

    try:
        with np.load(path, allow_pickle=False) as f:
            about = json.loads(f["about"].tobytes())
            keys, scales, values = f["keys"], f["scales"], f["values"]
    except (
        OSError,
        EOFError,
        KeyError,
        ValueError,
        zipfile.BadZipFile,
    ) as e:  # absent ou abîmé : tout est calculé sur place
        log.info("bibliothèque : vecteurs livrés indisponibles (%s)", type(e).__name__)
        return None
    if values.shape != (len(keys), about["dimension"]) or scales.shape != (len(keys),):
        return None
    return Prepared(
        about,
        (about["model"], about["revision"], about["dimension"]),
        {k.tobytes(): i for i, k in enumerate(keys)},
        scales,
        values,
    )


def ready(encoder: Encoder, texts: Sequence[str]) -> list[list[float]] | None:
    """Vecteurs de textes tous livrés avec Ragoria ; ``None`` s'il en reste un seul à calculer."""
    prepared = load(FILE)
    if prepared is None or not prepared.fits(encoder):
        return None
    vectors = [prepared.get(t) for t in texts]
    return None if None in vectors else vectors


def encode(encoder: Encoder, texts: Sequence[str]) -> list[list[float]]:
    """Vecteurs dans l'ordre des textes : repris quand le passage est livré, calculés sinon."""
    prepared = load(FILE)
    if prepared is None or not prepared.fits(encoder):
        return encoder.encode(texts)
    vectors = [prepared.get(t) for t in texts]
    missing = [i for i, v in enumerate(vectors) if v is None]
    if missing:
        for i, vector in zip(missing, encoder.encode([texts[i] for i in missing]), strict=True):
            vectors[i] = vector
    if len(missing) < len(texts):
        log.info(
            "bibliothèque : %s passage(s) déjà calculé(s), %s calculé(s) ici", len(texts) - len(missing), len(missing)
        )
    return vectors
