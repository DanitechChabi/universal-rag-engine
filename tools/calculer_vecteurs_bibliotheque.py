"""Calcule d'avance les vecteurs de la bibliothèque publique (ADR-0108).

    .venv/bin/python tools/calculer_vecteurs_bibliotheque.py <dossier des documents> <dossier du modèle> [passes]

À relancer quand le catalogue, l'extraction ou le découpage changent, avec le modèle livré aux installations
(``bge-m3-onnx``). Un vecteur déjà présent dans le fichier est repris : seuls les nouveaux passages sont calculés. Les
documents scannés sont lus par Tesseract (serveur) puis par RapidOCR (poste) : le texte reconnu diffère.
``passes`` : nombre de processus de calcul (tous les cœurs par défaut).
"""

from __future__ import annotations

import hashlib
import multiprocessing
import os
import sys
import time
from pathlib import Path

from urag_core import library, library_vectors
from urag_core.chunking import ChunkingProfile, chunk_document
from urag_core.embeddings import OnnxEncoder
from urag_core.extraction import extract
from urag_core.ingestion import PIPELINE_VERSION
from urag_core.injection import suspicious_reason
from urag_core.ocr import build_engine

_encoder: OnnxEncoder | None = None


def _start(model: str) -> None:
    global _encoder
    _encoder = OnnxEncoder(model, threads=1)


def _encode(texts: list[str]) -> list[list[float]]:
    return _encoder.encode(texts)


def _read(job: tuple[str, str | None]) -> tuple[str, str | None, bool, list[str]]:
    """Mêmes étapes que l'indexation : extraction, contexte écarté s'il est suspect, découpage, texte encodé."""
    path, engine = Path(job[0]), job[1]
    extracted = extract(path, build_engine(engine), None)
    if extracted.context and suspicious_reason(extracted.context):
        extracted.context = None
    texts = [d.embedding_text(path.stem, extracted.context) for d in chunk_document(extracted, ChunkingProfile())]
    return path.name, engine, extracted.ocr_engine is not None, texts


def main() -> int:
    folder, model = Path(sys.argv[1]), sys.argv[2]
    passes = int(sys.argv[3]) if len(sys.argv) > 3 else os.cpu_count() or 1
    paths = []
    for name, d in library.by_name().items():
        path = folder / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != d["sha256"]:
            sys.exit(f"empreinte différente du catalogue : {name}")
        paths.append(str(path))
    start = time.monotonic()
    texts: dict[bytes, str] = {}
    with multiprocessing.get_context("spawn").Pool(passes) as pool:
        scanned = []
        for reader in ("tesseract", "rapidocr"):
            jobs = [(p, reader) for p in (paths if reader == "tesseract" else scanned)]
            for name, engine, ocr, found in pool.imap_unordered(_read, jobs):
                if ocr and engine == "tesseract":
                    scanned.append(str(folder / name))
                new = {library_vectors.key(t): t for t in found}
                print(f"{name} [{engine}{', scanné' if ocr else ''}] : {len(found)} passages", flush=True)
                texts.update(new)
    encoder = OnnxEncoder(model, threads=1)
    before = library_vectors.load(library_vectors.FILE)
    same = before is not None and before.model == (encoder.model_name, encoder.model_revision, encoder.dimension)
    vectors = {k: v for k, t in texts.items() if same and (v := before.get(t)) is not None}
    todo = sorted((k for k in texts if k not in vectors), key=lambda k: len(texts[k]))
    print(f"{len(texts)} passages, {len(vectors)} déjà calculés, {len(todo)} à calculer", flush=True)
    lots = [todo[i : i + 8] for i in range(0, len(todo), 8)]
    with multiprocessing.get_context("spawn").Pool(passes, _start, (model,)) as pool:
        for n, found in enumerate(pool.imap(_encode, [[texts[k] for k in lot] for lot in lots]), start=1):
            vectors.update(zip(lots[n - 1], found, strict=True))
            if n % 50 == 0:
                print(f"  {n * 8} / {len(todo)} en {time.monotonic() - start:.0f} s", flush=True)
    made_for = {"catalogue": library.catalogue()["version"], "traitement": PIPELINE_VERSION}
    library_vectors.save(library_vectors.FILE, encoder, vectors, made_for)
    size = library_vectors.FILE.stat().st_size / 1e6
    print(f"{library_vectors.FILE.name} : {len(vectors)} vecteurs, {size:.1f} Mo, {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
