# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Lecture du manuscrit par l'IA de vision en ligne (ADR-0046) : moteur enveloppe et avertissements."""

from PIL import Image
from urag_core.extraction import passage_warning
from urag_core.ocr import OcrPage, OnlineVisionEngine


class Local:
    name = "local"

    def __init__(self, confidence: float) -> None:
        self.confidence = confidence

    def recognize(self, image) -> OcrPage:
        return OcrPage("texte local", self.confidence)


def _page(size=(4000, 3000)):
    return Image.new("RGB", size, "white")


def test_page_bien_lue_reste_locale():
    calls = []
    engine = OnlineVisionEngine(Local(0.9), lambda png: calls.append(png) or "lu")
    page = engine.recognize(_page())
    assert page.text == "texte local" and not page.read_online
    assert calls == [] and engine.sent == 0 and engine.name == "local+vision"


def test_page_mal_lue_envoyee_en_png_reduit():
    sent = []
    engine = OnlineVisionEngine(Local(0.3), lambda png: sent.append(png) or "Reçu manuscrit")
    page = engine.recognize(_page())
    assert page.text == "Reçu manuscrit" and page.read_online and page.confidence == 0.3
    assert engine.sent == 1 and engine.failed == 0
    import io

    image = Image.open(io.BytesIO(sent[0]))
    assert image.format == "PNG" and image.mode == "L" and max(image.size) <= 2000


def test_echec_ou_texte_vide_garde_le_texte_local():
    def boom(png):
        raise RuntimeError("quota")

    engine = OnlineVisionEngine(Local(0.3), boom)
    page = engine.recognize(_page((100, 100)))
    assert page.text == "texte local" and not page.read_online and engine.failed == 1
    engine = OnlineVisionEngine(Local(0.3), lambda png: "   ")
    page = engine.recognize(_page((100, 100)))
    assert page.text == "texte local" and not page.read_online and engine.sent == 1


def test_avertissement_du_passage():
    warnings = ["manuscrit lu par IA en ligne page(s) 2, 3"]
    assert passage_warning(warnings, 2, 2) == (
        "écriture manuscrite lue par IA en ligne (page 2) : à vérifier dans l'original"
    )
    assert passage_warning(warnings, 1, 1) is None
    # image seule : page 1
    assert "page 1" in passage_warning(["manuscrit lu par IA en ligne page(s) 1"], None, None)
