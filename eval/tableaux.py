# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mesure de la lecture des tableaux PDF (ADR-0116) sur un jeu public avec corrigé.

Jeu : ICDAR 2013 Table Competition, version corrigée en 2023 (documents officiels européens et américains),
https://huggingface.co/datasets/bsmock/ICDAR-2013-Table-Competition-Corrected (CDLA-Permissive-2.0).
Il n'est pas livré avec Ragoria.

    python eval/tableaux.py DOSSIER_DU_JEU [--model DOSSIER_DU_MODELE] [--reference ref.json] [--detail]

Mesure de la compétition : chaque paire de cases voisines (à droite, en dessous) est comparée à celle du corrigé.
Les cases vides ne comptent pas. ``--reference`` compare une autre lecture, enregistrée au même format.
"""

from __future__ import annotations

import argparse
import json
import time
import xml.etree.ElementTree as ET  # noqa: S405 - corrigé du jeu d'essai, fichiers locaux
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from urag_core.extraction.tableaux import Box, TableFinder, _squared, looks_tabular, page_rules, page_words, read_table


@dataclass
class Truth:
    page: int
    box: Box
    cells: list[tuple[int, int, int, int, str]]  # ligne, ligne de fin, colonne, colonne de fin, texte


def norm(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def truths(path: Path, pdf) -> list[Truth]:
    out = []
    for table in ET.parse(path).getroot().iter("table"):  # noqa: S314
        for region in table.iter("region"):
            page = int(region.get("page") or 1)
            cells, boxes = [], []
            dr, dc = int(region.get("row-increment") or 0), int(region.get("col-increment") or 0)
            for c in region.iter("cell"):
                r, k = int(c.get("start-row")) + dr, int(c.get("start-col")) + dc
                cells.append(
                    (r, int(c.get("end-row") or c.get("start-row")) + dr, k,
                     int(c.get("end-col") or c.get("start-col")) + dc, c.findtext("content") or "")
                )  # fmt: skip
                b = c.find("bounding-box")
                if b is not None:
                    x0, x1, y0, y1 = (float(b.get(n)) for n in ("x1", "x2", "y1", "y2"))
                    h = pdf[page - 1].get_height()
                    boxes.append((min(x0, x1), h - max(y0, y1), max(x0, x1), h - min(y0, y1)))
            if boxes:
                a = list(zip(*boxes, strict=True))
                out.append(Truth(page, Box(min(a[0]), min(a[1]), max(a[2]), max(a[3])), cells))
    return out


def relations(cells) -> Counter:
    """Paires de voisines non vides, comme dans la mesure de la compétition."""
    filled = [c for c in cells if norm(c[4])]
    at = {(r, k): c for c in filled for r in range(c[0], c[1] + 1) for k in range(c[2], c[3] + 1)}
    rows = max((c[1] for c in filled), default=0)
    cols = max((c[3] for c in filled), default=0)
    pairs = set()
    for c in filled:
        for r in range(c[0], c[1] + 1):
            other = next((at[(r, k)] for k in range(c[3] + 1, cols + 1) if (r, k) in at), None)
            if other:
                pairs.add((c, other, "droite"))
        for k in range(c[2], c[3] + 1):
            other = next((at[(r, k)] for r in range(c[1] + 1, rows + 1) if (r, k) in at), None)
            if other:
                pairs.add((c, other, "dessous"))
    return Counter((norm(a[4]), norm(b[4]), way) for a, b, way in pairs)


def score(found: list[Counter], expected: list[Counter]) -> tuple[int, int, int]:
    f, e = sum(found, Counter()), sum(expected, Counter())
    return sum((f & e).values()), sum(f.values()), sum(e.values())


def main() -> None:
    import pypdfium2 as pdfium

    p = argparse.ArgumentParser()
    p.add_argument("dataset", type=Path)
    p.add_argument("--model", type=Path, help="absent : structure seule, zone donnée par le corrigé")
    p.add_argument("--reference", type=Path)
    p.add_argument("--detail", action="store_true")
    p.add_argument("--only", default="")
    a = p.parse_args()
    finder = TableFinder(a.model) if a.model else None
    reference = json.loads(a.reference.read_text()) if a.reference else {}
    totals: dict[tuple[str, str], list[int]] = {}
    spent = {"modèle": 0.0, "grille": 0.0, "mots": 0.0}
    pages = tabular = missed = 0
    done = set()
    worst = []
    for xml in sorted(a.dataset.glob("*/*-str.xml")):
        pdf_path = xml.with_name(xml.name.replace("-str.xml", ".pdf"))
        if not pdf_path.is_file() or pdf_path in done or a.only not in str(pdf_path):
            continue
        done.add(pdf_path)
        group = "concours" if "competition" in pdf_path.parent.name else "réglage"
        pdf = pdfium.PdfDocument(str(pdf_path))
        truth = truths(xml, pdf)
        exp = [relations(t.cells) for t in truth]
        guided, full = [], []
        for i in range(len(pdf)):
            pages += 1
            page = pdf[i]
            t0 = time.perf_counter()
            textpage = page.get_textpage()
            words = page_words(page, textpage)
            candidate = looks_tabular(words) or _squared(*page_rules(page), words, page.get_height())
            t1 = time.perf_counter()
            spent["mots"] += t1 - t0
            here = [t for t in truth if t.page == i + 1]
            if here and not candidate:
                missed += 1
            tabular += candidate
            rules = page_rules(page) if candidate or here else ([], [])
            for t in here:  # structure seule : zone donnée par le corrigé
                table = read_table(words, Box(t.box.x0 - 2, t.box.y0 - 2, t.box.x1 + 2, t.box.y1 + 2), *rules)
                if table:
                    guided.append(relations([(c.row, c.row_end, c.col, c.col_end, c.text) for c in table.cells]))
            if candidate and finder:
                t2 = time.perf_counter()
                regions = finder.find(page)[0]
                t3 = time.perf_counter()
                spent["modèle"] += t3 - t2
                for b in regions:
                    table = read_table(words, Box(b.x0 - 2, b.y0 - 1, b.x1 + 2, b.y1 + 1), *rules)
                    if table:
                        full.append(relations([(c.row, c.row_end, c.col, c.col_end, c.text) for c in table.cells]))
                spent["grille"] += time.perf_counter() - t3
        results = {"zone donnée": guided} | ({"de bout en bout": full} if finder else {})
        if a.reference:
            if group != "concours" or pdf_path.name not in reference:  # noms en double dans les deux moitiés
                continue
            results["référence"] = [
                relations([(c["r0"], c["r1"], c["c0"], c["c1"], c["t"]) for c in t["cells"]])
                for t in reference[pdf_path.name]
            ]
        for name, found in results.items():
            ok, f, e = score(found, exp)
            for g in (group, "tous"):
                t = totals.setdefault((name, g), [0, 0, 0])
                t[0], t[1], t[2] = t[0] + ok, t[1] + f, t[2] + e
        g = score(guided, exp)
        worst.append((2 * g[0] / max(g[1] + g[2], 1), pdf_path.name, g))
    print(f"{len(done)} PDF, {pages} pages, {tabular} passées par le modèle, {missed} page(s) à tableau écartée(s)")
    print(
        "temps moyen par page (ms) :",
        {k: round(1000 * v / max(tabular if k != "mots" else pages, 1)) for k, v in spent.items()},
    )
    for (name, g), (ok, f, e) in totals.items():
        print(
            f"{name:16} {g:9} précision {ok / max(f, 1):.3f}  rappel {ok / max(e, 1):.3f}"
            f"  F1 {2 * ok / max(f + e, 1):.3f}  ({ok} justes, {f} lues, {e} attendues)"
        )
    if a.detail:
        for s, n, g in sorted(worst)[:25]:
            print(f"  {s:.2f} {n} {g}")


if __name__ == "__main__":
    main()
