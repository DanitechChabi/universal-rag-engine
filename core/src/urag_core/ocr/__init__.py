"""Reconnaissance de texte des pages scannées (ADR-0017).

Deux moteurs derrière la même interface :
- ``TesseractEngine`` (défaut) : paragraphes conservés, meilleur sur les scans du corpus ;
- ``RapidOcrEngine`` : modèles PaddleOCR en ONNX, sans logiciel système (utile en Desktop).

Chaque page renvoie son texte (paragraphes séparés par une ligne vide) et un score de
confiance entre 0 et 1, enregistré avec la version indexée.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Protocol

LOW_CONFIDENCE = 0.60  # en dessous : « indexé avec avertissement »
RENDER_DPI = 300


@dataclass(frozen=True)
class OcrPage:
    text: str
    confidence: float  # 0 à 1 (moteur local)
    read_online: bool = False  # page lue par l'IA de vision en ligne (ADR-0046)


class OcrEngine(Protocol):
    name: str

    def recognize(self, image) -> OcrPage: ...  # image PIL


class OcrUnavailableError(RuntimeError):
    pass


class TesseractEngine:
    def __init__(self, languages: str = "fra+eng") -> None:
        import pytesseract

        if shutil.which("tesseract") is None:
            raise OcrUnavailableError("la commande tesseract n'est pas installée")
        self._tess = pytesseract
        self.languages = languages
        self.name = f"tesseract/{pytesseract.get_tesseract_version()}/{languages}"

    def recognize(self, image) -> OcrPage:
        data = self._tess.image_to_data(image, lang=self.languages, output_type=self._tess.Output.DICT)
        paragraphs: dict[tuple[int, int], dict[int, list[str]]] = {}
        confidences: list[float] = []
        for i, word in enumerate(data["text"]):
            word = (word or "").strip()
            conf = float(data["conf"][i])
            if not word or conf < 0:
                continue
            confidences.append(conf)
            key = (data["block_num"][i], data["par_num"][i])
            paragraphs.setdefault(key, {}).setdefault(data["line_num"][i], []).append(word)
        text = "\n\n".join(
            "\n".join(" ".join(words) for _, words in sorted(lines.items())) for _, lines in sorted(paragraphs.items())
        )
        confidence = sum(confidences) / len(confidences) / 100 if confidences else 0.0
        return OcrPage(text, round(confidence, 3))


class RapidOcrEngine:
    def __init__(self) -> None:
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

        self._engine = RapidOCR(
            params={
                "Rec.lang_type": LangRec.LATIN,
                "Rec.ocr_version": OCRVersion.PPOCRV5,
                "Rec.model_type": ModelType.MOBILE,
            }
        )
        self.name = "rapidocr/PP-OCRv5-latin-mobile"

    def recognize(self, image) -> OcrPage:
        result = self._engine(image)
        texts = list(result.txts or ())
        scores = list(result.scores or ())
        confidence = sum(scores) / len(scores) if scores else 0.0
        return OcrPage("\n".join(texts), round(float(confidence), 3))


VISION_MAX_SIDE = 2000  # pixels : lisible pour le manuscrit, sous la limite de taille de la passerelle


class OnlineVisionEngine:
    """Manuscrit (ADR-0046) : le moteur local d'abord ; une page qu'il lit mal (confiance < 0,60) est
    envoyée à l'IA de vision en ligne. En cas d'échec (quota, réseau), le texte local est gardé et la
    page reste « à vérifier ». ``sent`` / ``failed`` : nombre de pages, pour l'audit."""

    def __init__(self, base: OcrEngine, reader) -> None:
        self.base = base
        self.reader = reader  # (png: bytes) -> str
        self.name = f"{base.name}+vision"
        self.sent = 0
        self.failed = 0

    def recognize(self, image) -> OcrPage:
        import io

        local = self.base.recognize(image)
        if local.confidence >= LOW_CONFIDENCE:
            return local
        page = image.copy()
        page.thumbnail((VISION_MAX_SIDE, VISION_MAX_SIDE))
        buffer = io.BytesIO()
        page.convert("L").save(buffer, format="PNG", optimize=True)
        try:
            text = self.reader(buffer.getvalue())
        except Exception:  # noqa: BLE001 - quota, réseau, refus : repli sur le texte local
            self.failed += 1
            return local
        self.sent += 1
        if not text.strip():
            return local
        return OcrPage(text, local.confidence, read_online=True)


def build_engine(name: str | None) -> OcrEngine | None:
    """``tesseract`` (défaut), ``rapidocr`` ou ``none``. Repli sur RapidOCR si Tesseract est absent."""
    name = (name or "tesseract").lower()
    if name == "none":
        return None
    if name == "rapidocr":
        return RapidOcrEngine()
    try:
        return TesseractEngine()
    except OcrUnavailableError:
        return RapidOcrEngine()
