# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Calcule d'avance les vecteurs de la bibliothèque publique (ADR-0108).

    .venv/bin/python tools/calculer_vecteurs_bibliotheque.py <dossier des documents> <dossier des modèles> [passes]

À relancer quand le catalogue, l'extraction ou le découpage changent, avec les modèles livrés aux installations
(``bge-m3-onnx`` et ``docling-layout-heron-onnx``, téléchargés par ``infrastructure/scripts/fetch-models.sh``). Un
vecteur déjà présent dans le fichier est repris : seuls les nouveaux passages sont calculés. Les documents scannés sont
lus par Tesseract (serveur) puis par RapidOCR (poste) : le texte reconnu diffère. Les autres sont lus sans puis avec
leurs tableaux (ADR-0116) : une installation sans ce modèle garde le bénéfice du fichier.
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
from urag_core.extraction.tableaux import MODEL_DIR, TableFinder
from urag_core.ingestion import PIPELINE_VERSION
from urag_core.injection import suspicious_reason
from urag_core.ocr import build_engine

_encoder: OnnxEncoder | None = None


def _start(model: str) -> None:
    global _encoder
    _encoder = OnnxEncoder(model, threads=1)


def _encode(texts: list[str]) -> list[list[float]]:
    return _encoder.encode(texts)


def _read(job: tuple[str, str, str | None]) -> tuple[str, str, bool, list[str]]:
    """Mêmes étapes que l'indexation : extraction, contexte écarté s'il est suspect, découpage, texte encodé."""
    path, engine, tables = Path(job[0]), job[1], job[2]
    extracted = extract(path, build_engine(engine), None, TableFinder(Path(tables)) if tables else None)
    if extracted.context and suspicious_reason(extracted.context):
        extracted.context = None
    texts = [d.embedding_text(path.stem, extracted.context) for d in chunk_document(extracted, ChunkingProfile())]
    return path.name, engine, extracted.ocr_engine is not None, texts


def main() -> int:
    folder, models = Path(sys.argv[1]), Path(sys.argv[2])
    model, tables = str(models / "bge-m3-onnx"), str(models / MODEL_DIR)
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
        scanned: list[str] = []
        for reader, with_tables in (("tesseract", None), ("rapidocr", None), ("tesseract", tables)):
            chosen = scanned if reader == "rapidocr" else [p for p in paths if p not in scanned]
            for name, engine, ocr, found in pool.imap_unordered(_read, [(p, reader, with_tables) for p in chosen]):
                if ocr and engine == "tesseract":
                    scanned.append(str(folder / name))
                how = f"{engine}{', scanné' if ocr else ''}{', tableaux' if with_tables else ''}"
                print(f"{name} [{how}] : {len(found)} passages", flush=True)
                texts.update({library_vectors.key(t): t for t in found})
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
    made_for = {"catalogue": library.catalogue()["version"], "traitement": PIPELINE_VERSION, "tableaux": True}
    library_vectors.save(library_vectors.FILE, encoder, vectors, made_for)
    size = library_vectors.FILE.stat().st_size / 1e6
    print(f"{library_vectors.FILE.name} : {len(vectors)} vecteurs, {size:.1f} Mo, {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
