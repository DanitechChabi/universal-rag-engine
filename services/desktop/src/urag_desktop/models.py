# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Modèles ONNX (encodage, reclassement, tableaux) : téléchargement à révision figée, empreinte SHA-256 vérifiée.

Même manifeste que ``infrastructure/scripts/fetch-models.sh`` (un test vérifie qu'ils concordent).
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

ENCODER_DIR = "bge-m3-onnx"
RERANKER_DIR = "bge-reranker-v2-m3-onnx"
TABLES_DIR = "docling-layout-heron-onnx"


@dataclass(frozen=True)
class ModelFile:
    folder: str
    repo: str
    revision: str
    remote: str
    local: str
    sha256: str
    size: int  # octets, pour la progression

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{self.remote}"


_E = ("bge-m3-onnx", "Xenova/bge-m3", "4de13258303883538bd53b696b452bf8099f0858")
_R = ("bge-reranker-v2-m3-onnx", "onnx-community/bge-reranker-v2-m3-ONNX", "6f5ff65298512715a1e669753bc754d2bc8f367b")
MANIFEST = (
    ModelFile(*_E, "onnx/model_int8.onnx", "model_int8.onnx",
              "a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6", 570_000_000),
    ModelFile(*_E, "tokenizer.json", "tokenizer.json",
              "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790", 17_000_000),
    ModelFile(*_E, "tokenizer_config.json", "tokenizer_config.json",
              "7e4c1cc848840aeccdd763458c18dd525eb0f795c992e00ebe9c28554e7db2d4", 1_000),
    ModelFile(*_E, "config.json", "config.json",
              "734a79bf12d388c1467a4e3ab625f45de7f6906cffcfb93a1eca1787504bed95", 1_000),
    ModelFile(*_R, "onnx/model_int8.onnx", "model_int8.onnx",
              "912fc1215c2dbff6499700534bd8d31253af01573861abbfc43afd1fab6cce5d", 570_000_000),
    ModelFile(*_R, "tokenizer.json", "tokenizer.json",
              "8bf8afbfd11306bd872018c53bfdf2e160a56f8edbcf49933324404791c148d3", 17_000_000),
    ModelFile(*_R, "config.json", "config.json",
              "122e922dcfed6503c8721e6fe1daf090340c3d95ca7f3aa3a72730b321a51cfd", 1_000),
    ModelFile(TABLES_DIR, "docling-project/docling-layout-heron-onnx", "40bde044036bb181c130ddf6c51792187268748f",
              "model.onnx", "model.onnx",
              "59c81a3a2923042d85034ffc487f8f47e4854117e879aef89b2b9f728fb4922a", 171_220_471),
)  # fmt: skip
# Ragoria démarre sans eux : une mise à jour les télécharge en arrière-plan (ADR-0116).
OPTIONAL = frozenset({TABLES_DIR})

Progress = Callable[[int, int, str], None]  # (octets faits, total, fichier)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def missing(dest: Path, manifest: tuple[ModelFile, ...] | None = None) -> list[ModelFile]:
    """Fichiers absents. Un fichier présent n'est revérifié qu'à l'installation (taille contrôlée ici)."""
    out = []
    for m in MANIFEST if manifest is None else manifest:
        target = dest / m.folder / m.local
        stamp = target.with_name(target.name + ".sha256")
        if not (target.is_file() and stamp.is_file() and stamp.read_text().strip() == m.sha256):
            out.append(m)
    return out


def ensure(dest: Path, progress: Progress | None = None, source: Path | None = None,
           client: httpx.Client | None = None, manifest: tuple[ModelFile, ...] | None = None) -> None:  # fmt: skip
    """Installe les fichiers manquants depuis ``source`` (édition hors ligne) ou huggingface.co.

    Téléchargement repris là où il s'est arrêté (fichier ``.part`` et en-tête Range).
    """
    todo = missing(dest, manifest)
    total = sum(m.size for m in todo)
    done = 0
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=120))
    try:
        for m in todo:
            target = dest / m.folder / m.local
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            if source is not None and (source / m.folder / m.local).is_file():
                shutil.copyfile(source / m.folder / m.local, part)
            else:
                _download(client, m, part, lambda n, m=m, base=done: progress and progress(base + n, total, m.local))
            digest = sha256_of(part)
            if digest != m.sha256:
                part.unlink()
                raise ValueError(f"empreinte incorrecte pour {m.folder}/{m.local} : fichier rejeté")
            part.replace(target)
            target.with_name(target.name + ".sha256").write_text(m.sha256)
            done += m.size
            if progress:
                progress(done, total, m.local)
    finally:
        if own:
            client.close()


def _download(client: httpx.Client, m: ModelFile, part: Path, step: Callable[[int], None]) -> None:
    have = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    with client.stream("GET", m.url, headers=headers) as r:
        if r.status_code == 416:  # déjà complet
            return
        r.raise_for_status()
        mode = "ab" if r.status_code == 206 else "wb"
        written = have if mode == "ab" else 0
        with part.open(mode) as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
                written += len(chunk)
                step(min(written, m.size))
