"""Banc OCR : Tesseract (comme Ragoria), RapidOCR et OCRia-nano (LiteParse), même machine.

    python bench_ocr.py run --pages PAGES --engines tesseract,rapidocr,ocria --cpus 1,2 --out res.json

Pour chaque moteur et chaque nombre de cœurs, un processus séparé est lancé avec ``taskset``
(cœurs limités) et ``/usr/bin/time -v`` (mémoire maximale). Il lit toutes les pages de tous
les niveaux d'abîmage. Qualité : taux d'erreur de caractères (CER) et de mots (WER) contre le
texte exact de chaque page, et faits attendus retrouvés.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LEVELS = ("propre", "moyen", "vieux", "tres_abime")


# ---------------------------------------------------------------- moteurs (processus « worker »)
def tesseract_engine(threads: int):
    os.environ["OMP_THREAD_LIMIT"] = "1"  # comme Ragoria quand les pages sont lues en parallèle

    def read_many(paths: list[Path]) -> list[str]:
        def one(p: Path) -> str:
            r = subprocess.run(["tesseract", str(p), "stdout", "-l", "fra+eng"], capture_output=True, text=True, check=True)
            return r.stdout

        with ThreadPoolExecutor(threads) as ex:
            return list(ex.map(one, paths))

    version = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    return read_many, version


def flatten_background(path: Path, out: Path) -> None:
    """Pré-traitement simple : fond estimé par un flou large puis retiré (papier jauni, taches),
    contraste étiré. Quelques millisecondes par page, sans modèle."""
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    img = Image.open(path).convert("L")
    bg = img.resize((img.width // 8, img.height // 8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(6))
    bg = bg.resize(img.size, Image.BILINEAR)
    a = np.asarray(img, np.float32) / np.maximum(np.asarray(bg, np.float32), 1) * 255
    ImageOps.autocontrast(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), cutoff=1).save(out)


def tesseract_pre_engine(threads: int):
    base, version = tesseract_engine(threads)
    tmp = Path(tempfile.mkdtemp())

    def read_many(paths: list[Path]) -> list[str]:
        cleaned = []
        for p in paths:
            q = tmp / f"{p.parent.name}-{p.name}"
            flatten_background(p, q)
            cleaned.append(q)
        return base(cleaned)

    return read_many, version + " + fond retiré"


def rapidocr_engine(threads: int):
    from rapidocr import RapidOCR

    params = {
        "EngineConfig.onnxruntime.intra_op_num_threads": threads,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    }
    try:  # configuration de Ragoria (PP-OCRv5 latin mobile), si les modèles se téléchargent
        from rapidocr import LangRec, ModelType, OCRVersion

        eng = RapidOCR(params={**params, "Rec.lang_type": LangRec.LATIN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE})
        if hasattr(eng, "_load_rec_model"):
            eng._load_rec_model()  # modèles chargés (et téléchargés) à la demande : on force ici
        name = "rapidocr/PP-OCRv5-latin-mobile"
    except Exception as e:  # noqa: BLE001
        print(f"RapidOCR configuration Ragoria indisponible ({e}), modèles livrés", file=sys.stderr)
        eng = RapidOCR(params=params)
        name = "rapidocr/PP-OCRv6-small (livrés)"

    def read_many(paths: list[Path]) -> list[str]:
        out = []
        for p in paths:
            res = eng(str(p))
            out.append("\n".join(res.txts or ()))
        return out

    return read_many, name


def ocria_engine(threads: int):
    from PIL import Image
    from liteparse import LiteParse

    parser = LiteParse(ocr_backend="ocria-nano", num_workers=threads, dpi=300, quiet=True, output_format="text")
    try:
        parser.warm_up()
    except Exception:  # noqa: BLE001
        pass

    def read_many(paths: list[Path]) -> list[str]:
        # Un PDF de toutes les pages du niveau (images à 300 ppp), comme un scan reçu par Ragoria.
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "scan.pdf"
            imgs = [Image.open(p).convert("L") for p in paths]
            imgs[0].save(pdf, save_all=True, append_images=imgs[1:], resolution=300)
            result = parser.parse(str(pdf))
        pages = sorted(result.pages, key=lambda pg: pg.page_num)
        return [pg.text for pg in pages]

    import liteparse

    return read_many, f"liteparse/{getattr(liteparse, '__version__', '?')}/ocria-nano"


ENGINES = {"tesseract": tesseract_engine, "tesseract_pre": tesseract_pre_engine, "rapidocr": rapidocr_engine, "ocria": ocria_engine}


def worker(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    read_many, name = ENGINES[args.engine](args.threads)
    load = time.perf_counter() - t0
    out: dict = {"engine": name, "load_s": round(load, 2), "levels": {}}
    pages_dir = Path(args.pages)
    groups = [(lv, sorted((pages_dir / lv).glob("*.png"))) for lv in LEVELS if (pages_dir / lv).is_dir()]
    if (pages_dir / "reels").is_dir():
        groups.append(("reels", sorted((pages_dir / "reels").glob("*.png"))))
    # Échauffement (première exécution plus lente) : une page, non comptée.
    read_many(groups[0][1][:1])
    for lv, paths in groups:
        t = time.perf_counter()
        texts = read_many(paths)
        dt = time.perf_counter() - t
        out["levels"][lv] = {"seconds": round(dt, 2), "pages": len(paths), "texts": {p.stem: tx for p, tx in zip(paths, texts)}}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- qualité
def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = s.replace("’", "'").replace("‘", "'").replace("«", '"').replace("»", '"').replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("…", "...")
    s = re.sub(r"\.{4,}", " ", s)  # points de conduite des tableaux
    s = re.sub(r"_{3,}", " ", s)
    return " ".join(s.split())


def scores(ref: str, hyp: str) -> tuple[float, float]:
    from rapidfuzz.distance import Levenshtein

    r, h = norm(ref), norm(hyp)
    cer = Levenshtein.distance(r, h) / max(1, len(r))
    rw, hw = r.split(), h.split()
    wer = Levenshtein.distance(rw, hw) / max(1, len(rw))
    return cer, wer


def facts_missed(text: str, facts: list[list[str]]) -> list[str]:
    t = norm(text).lower()
    return [alts[0] for alts in facts if not any(norm(a).lower() in t for a in alts)]


def run_measured(cmd: list[str]):
    """Lance la commande et relève la mémoire totale maximale (processus et ses enfants,
    ex. les Tesseract lancés en parallèle), échantillonnée toutes les 50 ms."""
    import psutil

    with tempfile.TemporaryFile("w+") as err:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err, text=True)
        ps = psutil.Process(p.pid)
        peak = 0
        while p.poll() is None:
            try:
                procs = [ps, *ps.children(recursive=True)]
                peak = max(peak, sum(x.memory_info().rss for x in procs if x.is_running()))
            except psutil.Error:
                pass
            time.sleep(0.05)
        err.seek(0)
        stderr = err.read()
    return subprocess.CompletedProcess(cmd, p.returncode, "", stderr), peak / 1024 / 1024


def run(args: argparse.Namespace) -> None:
    pages = Path(args.pages)
    truth = {p.stem: p.read_text(encoding="utf-8") for p in sorted((pages / "verite").glob("*.txt"))}
    facts = json.loads((pages / "faits.json").read_text(encoding="utf-8")) if (pages / "faits.json").exists() else {}
    results = []
    for engine in args.engines.split(","):
        for n in [int(x) for x in args.cpus.split(",")]:
            if n > (os.cpu_count() or 1):
                continue
            cores = ",".join(str(i) for i in range(n))
            raw = Path(tempfile.mkstemp(suffix=".json")[1])
            cmd = ["taskset", "-c", cores, sys.executable, "-I", __file__, "worker",
                   "--engine", engine, "--threads", str(n), "--pages", str(pages), "--out", str(raw)]
            proc, peak_mb = run_measured(cmd)
            if proc.returncode != 0:
                print(f"ÉCHEC {engine} {n} cœur(s) :\n{proc.stderr[-3000:]}", flush=True)
                results.append({"engine": engine, "cpus": n, "error": proc.stderr[-1500:]})
                continue
            data = json.loads(raw.read_text(encoding="utf-8"))
            row = {"engine": data["engine"], "key": engine, "cpus": n, "load_s": data["load_s"], "peak_mb": round(peak_mb or 0), "levels": {}}
            for lv, d in data["levels"].items():
                cers, wers, found, total, missed = [], [], 0, 0, []
                for stem, tx in d["texts"].items():
                    if stem in truth and lv != "reels":
                        c, w = scores(truth[stem], tx)
                        cers.append(c)
                        wers.append(w)
                    key = f"{lv}/{stem}" if lv == "reels" else stem
                    if key in facts:
                        m = facts_missed(tx, facts[key])
                        missed += [f"{key}: {x}" for x in m]
                        found += len(facts[key]) - len(m)
                        total += len(facts[key])
                row["levels"][lv] = {
                    "s_par_page": round(d["seconds"] / d["pages"], 2),
                    "pages_par_s": round(d["pages"] / d["seconds"], 2),
                    "cer_pct": round(100 * sum(cers) / len(cers), 1) if cers else None,
                    "wer_pct": round(100 * sum(wers) / len(wers), 1) if wers else None,
                    "faits": f"{found}/{total}" if total else None,
                    "faits_manques": missed,
                }
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if args.keep_texts:
                Path(args.keep_texts).mkdir(parents=True, exist_ok=True)
                (Path(args.keep_texts) / f"{engine}-{n}.json").write_text(raw.read_text(encoding="utf-8"), encoding="utf-8")
    Path(args.out).write_text(json.dumps({"cpu": os.cpu_count(), "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--engine", required=True)
    w.add_argument("--threads", type=int, required=True)
    w.add_argument("--pages", required=True)
    w.add_argument("--out", required=True)
    r = sub.add_parser("run")
    r.add_argument("--pages", required=True)
    r.add_argument("--engines", default="tesseract,rapidocr,ocria")
    r.add_argument("--cpus", default="1,2")
    r.add_argument("--out", required=True)
    r.add_argument("--keep-texts")
    a = p.parse_args()
    worker(a) if a.cmd == "worker" else run(a)


if __name__ == "__main__":
    main()
