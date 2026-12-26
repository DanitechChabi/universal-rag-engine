# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Indexation plus rapide : même résultat qu'avant, en moins de temps.

- OCR des pages d'un PDF en parallèle : texte, ordre et avertissements identiques à la lecture
  page par page ;
- encodeur ONNX : lots regroupés par longueur, chaque vecteur reste celui de son texte.
"""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw
from urag_core.embeddings import OnnxEncoder
from urag_core.extraction import extract_pdf
from urag_core.ocr import OcrPage, ocr_threads


class PageOcr:
    """Faux moteur : renvoie le numéro de page dessiné (gris propre à chaque page), avec une attente."""

    name = "faux-ocr"

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay
        self.threads: set[str] = set()

    def recognize(self, image) -> OcrPage:
        self.threads.add(threading.current_thread().name)
        time.sleep(self.delay)
        shade = image.convert("L").getpixel((5, 5))
        page = (255 - shade) // 10
        if page == 3:  # page « mal lue »
            return OcrPage(f"Page {page} texte peu lisible du document scanné", 0.4)
        if page == 5:  # page vide
            return OcrPage("", 0.9)
        return OcrPage(f"Page {page} : paragraphe reconnu par le moteur de reconnaissance.", 0.95)


@pytest.fixture
def scan_pdf(tmp_path):
    pages = []
    for n in range(1, 9):
        im = Image.new("L", (300, 400), 255 - 10 * n)
        ImageDraw.Draw(im).rectangle((50, 50, 60, 60), fill=0)
        pages.append(im)
    path = tmp_path / "scan.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=72)
    return path


def test_ocr_parallele_meme_resultat_que_page_par_page(scan_pdf, monkeypatch):
    monkeypatch.setenv("URAG_OCR_THREADS", "1")
    seul = extract_pdf(scan_pdf, PageOcr())
    monkeypatch.setenv("URAG_OCR_THREADS", "4")
    moteur = PageOcr(delay=0.02)
    parallele = extract_pdf(scan_pdf, moteur)
    assert len(moteur.threads) > 1  # vraiment lu à plusieurs
    assert [(b.text, b.page) for b in parallele.blocks] == [(b.text, b.page) for b in seul.blocks]
    assert [b.page for b in parallele.blocks] == sorted(b.page for b in parallele.blocks)
    assert parallele.pages_without_text == seul.pages_without_text == [5]
    assert parallele.warnings == seul.warnings
    assert any("qualité OCR insuffisante page(s) 3" in w for w in parallele.warnings)
    assert parallele.ocr_min_confidence == seul.ocr_min_confidence == 0.4


def test_ocr_parallele_plus_rapide(scan_pdf, monkeypatch):
    monkeypatch.setenv("URAG_OCR_THREADS", "1")
    t = time.perf_counter()
    extract_pdf(scan_pdf, PageOcr(delay=0.1))
    seul = time.perf_counter() - t
    monkeypatch.setenv("URAG_OCR_THREADS", "4")
    t = time.perf_counter()
    extract_pdf(scan_pdf, PageOcr(delay=0.1))
    assert time.perf_counter() - t < seul / 2


def test_reglage_des_fils(monkeypatch):
    monkeypatch.setenv("URAG_OCR_THREADS", "3")
    assert ocr_threads() == 3
    monkeypatch.setenv("URAG_OCR_THREADS", "")
    assert 1 <= ocr_threads() <= 4


class _Enc:
    def __init__(self, ids):
        self.ids = ids
        self.attention_mask = [1 if i else 0 for i in ids]


class FakeTokenizer:
    def encode_batch(self, texts):
        width = max(len(t) for t in texts)
        return [_Enc([ord(c) for c in t] + [0] * (width - len(t))) for t in texts]


class FakeSession:
    def __init__(self):
        self.widths: list[int] = []

    def run(self, _outputs, feed):
        ids = feed["input_ids"]
        self.widths.append(ids.shape[1])
        mask = feed["attention_mask"]
        # « CLS » dépendant du seul texte (ignorant le remplissage) : somme et longueur réelles
        out = np.zeros((ids.shape[0], ids.shape[1], 3))
        out[:, 0, 0] = (ids * mask).sum(axis=1)
        out[:, 0, 1] = mask.sum(axis=1)
        out[:, 0, 2] = 1.0
        return [out]


def _encoder(batch_size=2):
    enc = object.__new__(OnnxEncoder)
    enc._tokenizer = FakeTokenizer()
    enc._session = FakeSession()
    enc._inputs = {"input_ids", "attention_mask"}
    enc._lock = threading.Lock()
    enc.batch_size = batch_size
    return enc


def test_encodeur_garde_l_ordre_des_textes():
    textes = ["passage long " * 5, "titre", "moyen passage", "x", "passage long bis " * 4]
    enc = _encoder()
    ensemble = enc.encode(textes)
    un_par_un = [_encoder().encode([t])[0] for t in textes]
    assert np.allclose(ensemble, un_par_un)


def test_encodeur_regroupe_par_longueur():
    textes = ["a" * 100, "b", "c" * 100, "d"]
    enc = _encoder()
    enc.encode(textes)
    assert sorted(enc._session.widths) == [1, 100]  # avant : deux lots de 100


def test_quota_cpu_du_conteneur_respecte(monkeypatch, tmp_path):
    import urag_core.ocr as ocr

    fichier = tmp_path / "cpu.max"
    fichier.write_text("125000 100000\n")  # 1,25 CPU
    vrai_path = ocr.Path
    monkeypatch.setattr(ocr, "Path", lambda p: fichier if p == "/sys/fs/cgroup/cpu.max" else vrai_path(p))
    monkeypatch.setattr(ocr.os, "process_cpu_count", lambda: 16, raising=False)
    monkeypatch.setenv("URAG_OCR_THREADS", "")
    assert ocr.available_cpus() == 2
    assert ocr_threads() == 2
    fichier.write_text("max 100000\n")
    assert ocr.available_cpus() == 16
    assert ocr_threads() == 4
