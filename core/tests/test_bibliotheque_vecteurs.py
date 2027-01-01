# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Bibliothèque publique déjà calculée (ADR-0108)."""

import math

import pytest
from urag_core import library, library_vectors
from urag_core.embeddings import HashingEncoder
from urag_core.ingestion import PIPELINE_VERSION


class Counting(HashingEncoder):
    """Encodeur d'essai qui retient ce qu'on lui a vraiment demandé."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.asked: list[str] = []

    def encode(self, texts):
        self.asked += texts
        return super().encode(texts)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    """Fichier livré contenant les deux premiers passages, calculés par le même modèle."""
    library_vectors.load.cache_clear()
    path, texts = (
        tmp_path / "bibliotheque.npz",
        ["Titre\nLe capital minimum est libre.", "Titre\nDélai : trois heures."],
    )
    encoder = HashingEncoder()
    vectors = dict(zip(map(library_vectors.key, texts), encoder.encode(texts), strict=True))
    library_vectors.save(path, encoder, vectors)
    monkeypatch.setattr(library_vectors, "FILE", path)
    yield path, texts
    library_vectors.load.cache_clear()


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True)) / math.hypot(*a) / math.hypot(*b)


def test_un_passage_livre_n_est_pas_recalcule_et_l_ordre_est_garde(prepared):
    _, (one, two) = prepared
    encoder = Counting()
    asked = [two, "Mon contrat de bail", one]
    found = library_vectors.encode(encoder, asked)
    assert encoder.asked == ["Mon contrat de bail"]
    for vector, exact in zip(found, HashingEncoder().encode(asked), strict=True):
        assert cosine(vector, exact) > 0.999


def test_un_texte_modifie_est_recalcule(prepared):
    _, (one, _) = prepared
    encoder = Counting()
    library_vectors.encode(encoder, [one + " "])
    assert encoder.asked == [one + " "]


def test_un_autre_modele_ignore_le_fichier(prepared):
    _, texts = prepared
    encoder = Counting()
    encoder.model_revision = "autre"
    library_vectors.encode(encoder, texts)
    assert encoder.asked == texts


@pytest.mark.parametrize("content", [None, b"", b"PK\x03\x04 abime"])
def test_fichier_absent_ou_abime_tout_est_calcule(prepared, content):
    path, texts = prepared
    path.unlink()
    if content is not None:
        path.write_bytes(content)
    encoder = Counting()
    assert len(library_vectors.encode(encoder, texts)) == 2 and encoder.asked == texts


def test_le_fichier_livre_suit_le_catalogue_et_le_traitement():
    """À relancer : tools/calculer_vecteurs_bibliotheque.py, dès que le catalogue ou l'indexation changent."""
    library_vectors.load.cache_clear()
    shipped = library_vectors.load(library_vectors.FILE)
    assert shipped is not None and shipped.model[0] == "bge-m3-onnx-int8" and shipped.model[2] == 1024
    assert shipped.about["catalogue"] == library.catalogue()["version"]
    assert shipped.about["traitement"] == PIPELINE_VERSION and shipped.about["tableaux"]
    assert len(shipped.rows) > 3000 and library_vectors.FILE.stat().st_size < 5_000_000
