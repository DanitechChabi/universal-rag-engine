# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Prépare la photothèque livrée avec Ragoria (ADR-0111).

    .venv/bin/python tools/preparer_phototheque.py <dossier des originaux> <dossier du modèle>

Le catalogue (``core/src/urag_core/phototheque/catalogue.json``) décrit chaque photo : ce qu'on y voit, ses mots-clés,
son auteur, sa page d'origine et sa licence. L'outil lit ``<dossier>/<id>.jpg``, en fait une image WebP de 1440 pixels
au plus, sans aucune métadonnée, note sa taille et sa couleur dominante, puis calcule les vecteurs de recherche avec
le modèle livré (``bge-m3-onnx``). Une photo sans licence CC0 est refusée.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageOps
from urag_core import library_vectors, phototheque
from urag_core.embeddings import OnnxEncoder

SIDE = 1440
QUALITIES = (66, 58, 50, 42)  # un feuillage ou un tissu pèse trois fois plus qu'un bureau : il descend d'un cran
HEAVY = 140_000  # octets


def tint(image: Image.Image) -> str:
    """Couleur moyenne, posée sous la photo le temps qu'elle s'affiche."""
    r, g, b = image.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
    return f"rgb({r}, {g}, {b})"


def main() -> int:
    originals, model = Path(sys.argv[1]), sys.argv[2]
    folder = phototheque.FOLDER
    catalogue = json.loads((folder / "catalogue.json").read_text("utf-8"))
    total = 0
    for p in catalogue["photos"]:
        if p["licence"] != "CC0":
            sys.exit(f"licence refusée : {p['id']} ({p['licence']})")
        source = originals / f"{p['id']}.jpg"
        target = folder / f"{p['id']}.webp"
        if source.exists():
            with Image.open(source) as raw:
                image = ImageOps.exif_transpose(raw).convert("RGB")
            image.thumbnail((SIDE, SIDE), Image.LANCZOS)
            for quality in QUALITIES:
                image.save(target, "WEBP", quality=quality, method=6)
                if target.stat().st_size <= HEAVY:
                    break
            p.update(largeur=image.width, hauteur=image.height, teinte=tint(image))
        elif not target.exists():
            sys.exit(f"original manquant : {source}")
        total += target.stat().st_size
    known = {f"{p['id']}.webp" for p in catalogue["photos"]}
    for extra in folder.glob("*.webp"):
        if extra.name not in known:
            sys.exit(f"photo hors catalogue : {extra.name}")
    (folder / "catalogue.json").write_text(json.dumps(catalogue, ensure_ascii=False, indent=1) + "\n", "utf-8")
    phototheque.catalogue.cache_clear()
    encoder = OnnxEncoder(model)
    texts = [p.described for p in phototheque.catalogue().values()]
    vectors = {library_vectors.key(t): v for t, v in zip(texts, encoder.encode(texts), strict=True)}
    library_vectors.save(phototheque.VECTORS, encoder, vectors)
    print(f"{len(known)} photos, {total / 1e6:.1f} Mo ; vecteurs {phototheque.VECTORS.stat().st_size / 1000:.0f} ko")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
