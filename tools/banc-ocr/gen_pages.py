"""Fabrique les pages de test : texte connu rendu à 300 ppp, puis abîmé à quatre niveaux.

    python gen_pages.py SORTIE passages.json

Sortie : SORTIE/<niveau>/pNN.png et SORTIE/verite/pNN.txt (texte exact de la page).
"""

from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from textes import PAGES, page_corpus  # noqa: E402

DPI = 300
W, H = 2480, 3508  # A4 à 300 ppp
MARGIN = 240
FONT = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
FONT_PX = 46  # 11 points à 300 ppp
LINE = 60


def wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    out: list[str] = []
    for raw in text.split("\n"):
        if not raw.strip():
            out.append("")
            continue
        words, cur = raw.split(" "), ""
        for w in words:
            test = (cur + " " + w) if cur else w
            if font.getlength(test) <= width:
                cur = test
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


def render(text: str) -> tuple[list[Image.Image], list[str]]:
    font = ImageFont.truetype(FONT, FONT_PX)
    lines = wrap(text, font, W - 2 * MARGIN)
    per_page = (H - 2 * MARGIN) // LINE
    images, truths = [], []
    for start in range(0, len(lines), per_page):
        chunk = lines[start : start + per_page]
        img = Image.new("L", (W, H), 255)
        d = ImageDraw.Draw(img)
        for i, line in enumerate(chunk):
            d.text((MARGIN, MARGIN + i * LINE), line, font=font, fill=20)
        images.append(img)
        truths.append("\n".join(chunk))
    return images, truths


def jpeg(img: Image.Image, q: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=q)
    return Image.open(io.BytesIO(buf.getvalue())).convert("L")


def resample(img: Image.Image, dpi: int) -> Image.Image:
    small = img.resize((W * dpi // DPI, H * dpi // DPI), Image.BILINEAR)
    return small.resize((W, H), Image.BILINEAR)


def noise(img: Image.Image, sigma: float, rng: np.random.Generator) -> Image.Image:
    a = np.asarray(img, dtype=np.float32)
    a = a + rng.normal(0, sigma, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def old_paper(img: Image.Image, rng: np.random.Generator, ink: int, paper: int, blot_amp: float = 18, fade_amp: float = 70) -> Image.Image:
    """Encre pâlie, papier jauni et taché (variations lentes), pointillés de poussière."""
    a = np.asarray(img, dtype=np.float32) / 255.0  # 0 = encre, 1 = papier
    blot = rng.normal(0, 1, (H // 64 + 1, W // 64 + 1)).astype(np.float32)
    blot = np.asarray(Image.fromarray(blot).resize((W, H), Image.BICUBIC))
    fade = np.asarray(Image.fromarray(rng.uniform(0, 1, (H // 128 + 1, W // 128 + 1)).astype(np.float32)).resize((W, H), Image.BICUBIC))
    ink_level = ink + fade_amp * np.clip(fade, 0, 1)  # encre plus ou moins effacée
    paper_level = paper + blot_amp * blot
    out = ink_level + (paper_level - ink_level) * a
    dust = rng.uniform(0, 1, out.shape) < 0.002
    out[dust] = 40
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def degrade(img: Image.Image, level: str, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    if level == "propre":
        return img
    if level == "moyen":
        x = img.rotate(0.6, resample=Image.BICUBIC, fillcolor=255)
        x = x.filter(ImageFilter.GaussianBlur(0.7))
        x = noise(x, 10, rng)
        return jpeg(x, 55)
    if level == "vieux":
        x = resample(img, 150)  # photocopie : perte de finesse
        x = x.rotate(-1.4, resample=Image.BICUBIC, fillcolor=255)
        x = x.filter(ImageFilter.GaussianBlur(1.1))
        x = old_paper(x, rng, ink=70, paper=200)
        x = noise(x, 14, rng)
        return jpeg(x, 35)
    if level == "tres_abime":  # photocopie de photocopie, télécopie
        x = resample(img, 120)
        x = x.rotate(2.2, resample=Image.BICUBIC, fillcolor=255)
        x = x.filter(ImageFilter.GaussianBlur(1.0))
        x = old_paper(x, rng, ink=60, paper=215, blot_amp=8, fade_amp=50)
        x = noise(x, 10, rng)
        x = x.point(lambda v: 30 if v < 145 else 220)  # seuillage de la télécopie
        x = noise(x, 8, rng)
        return jpeg(x, 30)
    raise ValueError(level)


LEVELS = ("propre", "moyen", "vieux", "tres_abime")


def main() -> None:
    out = Path(sys.argv[1])
    passages = [p["p"] for p in json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))]
    texts = list(PAGES) + [page_corpus(passages)]
    pages: list[tuple[Image.Image, str]] = []
    for t in texts:
        imgs, truths = render(t)
        pages.extend(zip(imgs, truths))
    (out / "verite").mkdir(parents=True, exist_ok=True)
    for n, (img, truth) in enumerate(pages, 1):
        (out / "verite" / f"p{n:02d}.txt").write_text(truth, encoding="utf-8")
        for lv in LEVELS:
            (out / lv).mkdir(exist_ok=True)
            degrade(img, lv, seed=1000 + n).save(out / lv / f"p{n:02d}.png", dpi=(DPI, DPI))
    # Faits attendus (champ doit_contenir du corpus) présents sur chaque page.
    data = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    facts: dict[str, list[list[str]]] = {}
    for n, (_, truth) in enumerate(pages, 1):
        flat = " ".join(truth.split())
        for q in data:
            if " ".join(q["p"].split())[:60] in flat and all(any(a in flat for a in alts) for alts in q["c"]):
                facts.setdefault(f"p{n:02d}", []).extend(q["c"])
    (out / "faits.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(pages), "pages x", len(LEVELS), "niveaux,", sum(map(len, facts.values())), "faits")


if __name__ == "__main__":
    main()
