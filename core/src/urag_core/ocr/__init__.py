# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Reconnaissance de texte des pages scannées (ADR-0017).

Deux moteurs derrière la même interface :
- ``TesseractEngine`` (défaut) : paragraphes conservés, meilleur sur les scans du corpus ;
- ``RapidOcrEngine`` : modèles PaddleOCR en ONNX, sans logiciel système (utile en Desktop).

Par défaut, une page que Tesseract lit mal (rien reconnu, ou confiance < 0,60) est relue par
RapidOCR (``LocalRereadEngine``, ADR-0074) : Tesseract ne lit rien sur les vieux scans jaunis.

Chaque page renvoie son texte (paragraphes séparés par une ligne vide) et un score de
confiance entre 0 et 1, enregistré avec la version indexée.
"""

from __future__ import annotations

import os
import re
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

LOW_CONFIDENCE = 0.60  # en dessous : « indexé avec avertissement »
RENDER_DPI = 300
MAX_OCR_THREADS = 4


def ocr_threads() -> int:
    """Pages d'un même PDF lues en parallèle par l'OCR.

    ``URAG_OCR_THREADS`` (1 = une page à la fois, comme avant) ; par défaut, le nombre de cœurs,
    plafonné à 4 : au-delà, la mémoire des images en attente grossit sans gain mesurable.
    """
    value = os.environ.get("URAG_OCR_THREADS", "").strip()
    if value.isdigit() and int(value) > 0:
        return int(value)
    return max(1, min(MAX_OCR_THREADS, available_cpus()))


def available_cpus() -> int:
    """Cœurs réellement utilisables : un hébergeur peut annoncer tous les cœurs de la machine
    tout en limitant le conteneur (ex. 1,25 CPU, fichier cgroup ``cpu.max``)."""
    import math

    cpus = os.process_cpu_count() if hasattr(os, "process_cpu_count") else os.cpu_count()
    cpus = cpus or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            cpus = min(cpus, max(1, math.ceil(int(quota) / int(period))))
    except (OSError, ValueError):
        pass
    return cpus


@dataclass(frozen=True)
class OcrPage:
    text: str
    confidence: float  # 0 à 1 (moteur local)
    read_online: bool = False  # page lue par l'IA de vision en ligne (ADR-0046)


# Un mot et sa place, en parts de l'image : gauche, haut, droite, bas. Les moteurs locaux la donnent avec ``locate``,
# pour surligner la preuve sur une page scannée (ADR-0133).
Place = tuple[str, float, float, float, float]


class OcrEngine(Protocol):
    name: str

    def recognize(self, image) -> OcrPage: ...  # image PIL


def words_in(line: str, left: float, top: float, right: float, bottom: float) -> list[Place]:
    """Les mots d'une ligne dont seule la place entière est connue : chacun selon son nombre de signes."""
    unit = (right - left) / max(len(line), 1)
    return [(m.group(), left + m.start() * unit, top, left + m.end() * unit, bottom) for m in re.finditer(r"\S+", line)]


class OcrUnavailableError(RuntimeError):
    pass


class TesseractEngine:
    def __init__(self, languages: str = "fra+eng") -> None:
        import pytesseract

        if shutil.which("tesseract") is None:
            raise OcrUnavailableError("la commande tesseract n'est pas installée")
        # Pages lues en parallèle (ocr_threads) : un fil de calcul par Tesseract, sinon les
        # processus se disputent les cœurs (recommandation de la documentation de Tesseract).
        if ocr_threads() > 1:
            os.environ.setdefault("OMP_THREAD_LIMIT", "1")
        self._tess = pytesseract
        self.languages = languages
        self.name = f"tesseract/{pytesseract.get_tesseract_version()}/{languages}"

    def recognize(self, image) -> OcrPage:
        return self.locate(image)[0]

    def locate(self, image) -> tuple[OcrPage, list[Place]]:
        data = self._tess.image_to_data(image, lang=self.languages, output_type=self._tess.Output.DICT)
        paragraphs: dict[tuple[int, int], dict[int, list[str]]] = {}
        confidences: list[float] = []
        places: list[Place] = []
        across, down = image.size
        for i, word in enumerate(data["text"]):
            word = (word or "").strip()
            conf = float(data["conf"][i])
            if not word or conf < 0:
                continue
            confidences.append(conf)
            key = (data["block_num"][i], data["par_num"][i])
            paragraphs.setdefault(key, {}).setdefault(data["line_num"][i], []).append(word)
            left, top, wide, high = (data[k][i] for k in ("left", "top", "width", "height"))
            places.append((word, left / across, top / down, (left + wide) / across, (top + high) / down))
        text = "\n\n".join(
            "\n".join(" ".join(words) for _, words in sorted(lines.items())) for _, lines in sorted(paragraphs.items())
        )
        confidence = sum(confidences) / len(confidences) / 100 if confidences else 0.0
        return OcrPage(text, round(confidence, 3)), places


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
        return self.locate(image)[0]

    def locate(self, image) -> tuple[OcrPage, list[Place]]:
        result = self._engine(image)
        texts = list(result.txts or ())
        scores = list(result.scores or ())
        confidence = sum(scores) / len(scores) if scores else 0.0
        boxes = result.boxes if result.boxes is not None else ()
        across, down = image.size
        places: list[Place] = []
        for text, box in zip(texts, boxes, strict=False):  # quatre coins par ligne
            xs, ys = [float(x) / across for x, _ in box], [float(y) / down for _, y in box]
            places += words_in(text, min(xs), min(ys), max(xs), max(ys))
        return OcrPage("\n".join(texts), round(float(confidence), 3)), places


class LocalRereadEngine:
    """Relecture locale (ADR-0074) : le moteur principal d'abord ; une page qu'il lit mal (rien reconnu,
    ou confiance < 0,60) est relue par un second moteur local, sans rien envoyer hors de la machine.

    Le second moteur n'est chargé qu'à la première page à relire (RapidOCR : environ 0,8 Go de mémoire)
    et ne lit qu'une page à la fois, même quand les pages sont lues en parallèle : sur un serveur de
    4 Go, deux lectures RapidOCR simultanées ne tiendraient pas à côté de l'indexation.
    ``reread`` / ``replaced`` : pages relues, et pages dont la relecture a été gardée."""

    def __init__(self, primary: OcrEngine, make_second, second_name: str) -> None:
        self.primary = primary
        self._make_second = make_second  # () -> OcrEngine, appelé une seule fois
        self._second: OcrEngine | None = None
        self._second_broken = False
        self.name = f"{primary.name}+relecture-{second_name}"
        self.reread = 0
        self.replaced = 0
        self._lock = threading.Lock()  # un seul second moteur, une page à la fois

    def recognize(self, image) -> OcrPage:
        first = self.primary.recognize(image)
        empty = not first.text.strip()
        if not empty and first.confidence >= LOW_CONFIDENCE:
            return first
        with self._lock:
            if self._second_broken:
                return first
            try:
                if self._second is None:
                    self._second = self._make_second()
                second = self._second.recognize(image)
            except Exception:  # noqa: BLE001 - modèle absent ou illisible : le texte du moteur principal reste
                self._second_broken = True
                return first
            self.reread += 1
            if not second.text.strip():
                return first
            if empty or second.confidence > first.confidence:
                self.replaced += 1
                return second
        return first

    def locate(self, image) -> tuple[OcrPage, list[Place]]:
        """Même choix que ``recognize`` : la place des mots du texte qui a été gardé."""
        first, places = self.primary.locate(image)
        empty = not first.text.strip()
        if not empty and first.confidence >= LOW_CONFIDENCE:
            return first, places
        try:
            second, again = self._make_second().locate(image)
        except Exception:  # noqa: BLE001 - modèle absent ou illisible : le texte du moteur principal reste
            return first, places
        better = second.text.strip() and (empty or second.confidence > first.confidence)
        return (second, again) if better else (first, places)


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
        self._lock = threading.Lock()  # pages lues en parallèle : compteurs protégés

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
            with self._lock:
                self.failed += 1
            return local
        with self._lock:
            self.sent += 1
        if not text.strip():
            return local
        return OcrPage(text, local.confidence, read_online=True)


def reread_enabled() -> bool:
    """``URAG_OCR_RELECTURE=0`` coupe la relecture par RapidOCR des pages mal lues (ADR-0074)."""
    return os.environ.get("URAG_OCR_RELECTURE", "1").strip().lower() not in {"0", "non", "false", "no", "off"}


def build_engine(name: str | None) -> OcrEngine | None:
    """``tesseract`` (défaut), ``rapidocr`` ou ``none``. Repli sur RapidOCR si Tesseract est absent.

    Avec Tesseract, les pages mal lues sont relues par RapidOCR, sauf ``URAG_OCR_RELECTURE=0``."""
    name = (name or "tesseract").lower()
    if name == "none":
        return None
    if name == "rapidocr":
        return RapidOcrEngine()
    try:
        tesseract = TesseractEngine()
    except OcrUnavailableError:
        return RapidOcrEngine()
    if not reread_enabled():
        return tesseract
    return LocalRereadEngine(tesseract, RapidOcrEngine, "rapidocr")
