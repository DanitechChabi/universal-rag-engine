# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Relecture locale des pages mal lues (ADR-0074) : Tesseract d'abord, RapidOCR seulement au besoin."""

import threading
import time

from PIL import Image
from urag_core import ocr as ocr_module
from urag_core.ocr import LocalRereadEngine, OcrPage, build_engine


class Fixed:
    def __init__(self, text: str, confidence: float, name: str = "principal") -> None:
        self.text = text
        self.confidence = confidence
        self.name = name
        self.calls = 0

    def recognize(self, image) -> OcrPage:
        self.calls += 1
        return OcrPage(self.text, self.confidence)


def _page():
    return Image.new("RGB", (200, 100), "white")


def test_page_bien_lue_ne_charge_pas_le_second_moteur():
    made = []
    engine = LocalRereadEngine(Fixed("texte", 0.9), lambda: made.append(1) or Fixed("autre", 0.99), "rapidocr")
    page = engine.recognize(_page())
    assert page.text == "texte" and made == [] and engine.reread == 0
    assert engine.name == "principal+relecture-rapidocr"


def test_page_vide_relue_et_remplacee():
    second = Fixed("Loi n° 2025-19", 0.4)
    engine = LocalRereadEngine(Fixed("  ", 0.0), lambda: second, "rapidocr")
    page = engine.recognize(_page())
    # page vide : la relecture est gardée, même avec une confiance faible
    assert page.text == "Loi n° 2025-19" and engine.reread == 1 and engine.replaced == 1


def test_confiance_faible_garde_la_meilleure_lecture():
    engine = LocalRereadEngine(Fixed("tcxte flou", 0.45), lambda: Fixed("texte net", 0.92), "rapidocr")
    assert engine.recognize(_page()).text == "texte net"
    engine = LocalRereadEngine(Fixed("texte moyen", 0.55), lambda: Fixed("pire", 0.30), "rapidocr")
    page = engine.recognize(_page())
    assert page.text == "texte moyen" and engine.reread == 1 and engine.replaced == 0
    engine = LocalRereadEngine(Fixed("texte moyen", 0.55), lambda: Fixed("   ", 0.99), "rapidocr")
    assert engine.recognize(_page()).text == "texte moyen"


def test_second_moteur_charge_une_seule_fois():
    made = []

    def make():
        made.append(1)
        return Fixed("relu", 0.9)

    engine = LocalRereadEngine(Fixed("", 0.0), make, "rapidocr")
    for _ in range(3):
        engine.recognize(_page())
    assert made == [1] and engine.reread == 3


def test_second_moteur_indisponible_garde_le_texte_principal():
    made = []

    def boom():
        made.append(1)
        raise RuntimeError("modèle introuvable")

    engine = LocalRereadEngine(Fixed("peu lisible", 0.2), boom, "rapidocr")
    assert engine.recognize(_page()).text == "peu lisible"
    assert engine.recognize(_page()).text == "peu lisible"
    assert made == [1] and engine.reread == 0  # pas de nouvel essai à chaque page


def test_une_seule_relecture_a_la_fois():
    """Pages lues en parallèle : le second moteur (≈0,8 Go) ne lit jamais deux pages en même temps."""
    active = []
    peak = []

    class Slow:
        name = "lent"

        def recognize(self, image):
            active.append(1)
            peak.append(len(active))
            time.sleep(0.05)
            active.pop()
            return OcrPage("relu", 0.9)

    engine = LocalRereadEngine(Fixed("", 0.0), Slow, "rapidocr")
    threads = [threading.Thread(target=engine.recognize, args=(_page(),)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert max(peak) == 1 and engine.reread == 4


def test_build_engine_relecture_par_defaut_et_desactivable(monkeypatch):
    class FakeTesseract(Fixed):
        def __init__(self) -> None:
            super().__init__("texte", 0.9, "tesseract/5/fra+eng")

    monkeypatch.setattr(ocr_module, "TesseractEngine", FakeTesseract)
    monkeypatch.delenv("URAG_OCR_RELECTURE", raising=False)
    engine = build_engine("tesseract")
    assert isinstance(engine, LocalRereadEngine) and engine.name == "tesseract/5/fra+eng+relecture-rapidocr"
    monkeypatch.setenv("URAG_OCR_RELECTURE", "0")
    assert isinstance(build_engine(None), FakeTesseract)
    assert build_engine("none") is None
