# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Photothèque livrée avec Ragoria (ADR-0111) : des photos libres (CC0) choisies une à une, prêtes pour un site.

Un site sans images reste une feuille de texte. Ragoria apporte donc les siennes : elles marchent sans Internet, sans
clé et sans compte, et personne ne reconnaît un visage dessus. Chaque photo est décrite en français et en anglais ;
elle se choisit par le sens (« salon de coiffure » trouve les tresses), avec le même modèle que la recherche.

Fichiers produits par ``tools/preparer_phototheque.py`` à partir du catalogue.
"""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .. import library_vectors
from ..embeddings import Encoder

log = logging.getLogger("urag.phototheque")

FOLDER = Path(__file__).parent
VECTORS = FOLDER / "vecteurs.npz"
WORD_WEIGHT = 0.25  # un mot du métier retrouvé tel quel l'emporte sur une ressemblance de sens
GAP = 0.2  # au-delà de cet écart avec la meilleure, une photo n'a plus de rapport avec le sujet
_WORD = re.compile(r"[a-z0-9]{3,}")


@dataclass(frozen=True)
class Photo:
    id: str
    alt: str
    alt_en: str
    words: str  # métiers et sujets, en français puis en anglais
    width: int
    height: int
    tint: str
    focus: str  # point à garder au recadrage, comme « object-position »
    author: str
    page: str
    licence: str
    neutral: bool = False  # convient à presque tout : complète un sujet que la photothèque illustre mal

    @property
    def described(self) -> str:
        return f"{self.alt}. {self.words}"

    @property
    def path(self) -> Path:
        return FOLDER / f"{self.id}.webp"

    @property
    def wide(self) -> bool:
        """Assez grande et assez large pour occuper le haut d'une page."""
        return self.width >= 1200 and self.width >= 1.3 * self.height

    def data(self) -> dict:
        return {
            "id": self.id, "alt": self.alt, "largeur": self.width, "hauteur": self.height, "teinte": self.tint,
            "cadre": self.focus, "auteur": self.author, "page": self.page, "licence": self.licence,
        }  # fmt: skip


@lru_cache(maxsize=1)
def catalogue() -> dict[str, Photo]:
    raw = json.loads((FOLDER / "catalogue.json").read_text("utf-8"))
    return {
        p["id"]: Photo(
            p["id"], p["alt"], p["alt_en"], p["mots"], p.get("largeur", 0), p.get("hauteur", 0),
            p.get("teinte", "rgb(128, 128, 128)"), p.get("cadre", "50% 50%"), p["auteur"], p["page"], p["licence"],
            p.get("neutre", False),
        )
        for p in raw["photos"]
    }  # fmt: skip


def _stems(text: str) -> set[str]:
    flat = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    # « boulangère », « boulangerie », « boulanger » se rejoignent ; « café » et « carte » restent distincts.
    return {w[:6] for w in _WORD.findall(flat.replace("œ", "oe")) if w not in _EMPTY}


_EMPTY = set(
    re.findall(
        r"\w+",
        "les des une sur avec dans pour par qui que est son ses leur aux pas plus nous vous mon notre votre the and "
        "for with our your cette ces tout tous toute toutes faire fait site web page crée creer image images photo "
        "photos artisan artisanal artisanale artisanales artisanaux "
        "cabinet salon atelier agence creation creations creatif creatifs tableau bord mesure domicile table "
        "vue dessus "
        "entreprise maison service services qualite clients client vente produits produit",
    )
)


@lru_cache(maxsize=1)
def _used() -> Counter[str]:
    """Nombre de photos décrites par chaque mot."""
    return Counter(w for p in catalogue().values() for w in _stems(p.described))


def search(
    subject: str, limit: int, encoder: Encoder | None = None, without: Collection[str] = (), wide: bool = False
) -> list[Photo]:
    """Photos qui illustrent ce sujet, les plus proches d'abord, puis des photos neutres (plantes, matières, bureau
    clair) quand le sujet n'en a pas assez : jamais une photo sans rapport pour faire nombre.

    Les vecteurs livrés servent quand le modèle de l'installation est celui qui les a calculés ; sinon les mots
    suffisent à un choix honnête."""
    photos = [p for p in catalogue().values() if p.id not in without and (p.wide or not wide)]
    # Le métier, écrit en premier, compte double ; un mot que beaucoup de photos portent pèse peu.
    trade, used = _stems(re.split(r"[.;\n]", subject, maxsplit=1)[0]), _used()
    weights = {w: (1 + (w in trade)) / math.sqrt(used[w]) for w in _stems(subject) if used[w]}
    scores = {p.id: WORD_WEIGHT * min(3.0, sum(weights.get(w, 0.0) for w in _stems(p.described))) / 3 for p in photos}
    for name, likeness in _near(subject, encoder).items():
        if name in scores:
            scores[name] += likeness
    ranked = sorted(photos, key=lambda p: -scores[p.id])  # tri stable : l'ordre du catalogue départage
    best = scores[ranked[0].id] if ranked else 0.0
    near = [p for p in ranked if scores[p.id] > 0 and scores[p.id] >= best - GAP][:limit]
    return (near + [p for p in ranked if p.neutral and p not in near])[:limit]


def _near(subject: str, encoder: Encoder | None) -> dict[str, float]:
    prepared = library_vectors.load(VECTORS)
    if encoder is None or prepared is None or not prepared.fits(encoder):
        return {}
    import numpy as np

    try:
        asked = np.asarray(encoder.encode([subject[:1200]])[0], dtype=np.float32)
    except Exception:  # le choix par les mots suffit : un site ne s'arrête pas pour une photo
        log.warning("photothèque : recherche par le sens indisponible", exc_info=True)
        return {}
    out = {}
    for p in catalogue().values():
        vector = prepared.get(p.described)
        if vector is not None:
            v = np.asarray(vector, dtype=np.float32)
            out[p.id] = float(asked @ v / (np.linalg.norm(asked) * np.linalg.norm(v) or 1))
    return out
