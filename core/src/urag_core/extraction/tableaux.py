# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Tableaux des PDF (ADR-0116) : chaque nombre reste dans sa colonne.

Un PDF ne contient pas de tableau, seulement des mots posés à un endroit de la page. Lue ligne par ligne, une
ligne « Finances 400 12,5 14 » dont une case est vide ne dit plus à quelle colonne appartient le dernier nombre.

Deux étapes, sans PyTorch :

1. ``TableFinder`` : le modèle de mise en page de Docling (« Heron », ONNX, Apache-2.0) dit où sont les tableaux ;
2. ``read_table`` : la grille est relue d'après la position exacte des mots et des filets du PDF. Aucun texte n'est
   deviné par un modèle : les caractères sont ceux du fichier.

Seules les pages dont les mots sont alignés en colonnes passent par le modèle.
"""

from __future__ import annotations

import ctypes
import logging
import re
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import median

log = logging.getLogger("urag.extraction")

MODEL_DIR = "docling-layout-heron-onnx"
MODEL_FILE = "model.onnx"
TABLE_LABEL, CAPTION_LABEL = 8, 0  # config.json du modèle : « table », « caption »
MIN_SCORE = 0.5  # seuil retenu par Docling pour cette classe
SIDE = 640  # côté de l'image attendue par le modèle


@dataclass(frozen=True)
class Box:
    """Rectangle, origine en haut à gauche de la page, en points."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    def union(self, other: Box) -> Box:
        return Box(min(self.x0, other.x0), min(self.y0, other.y0), max(self.x1, other.x1), max(self.y1, other.y1))

    def share_in(self, other: Box) -> float:
        """Part de ce rectangle contenue dans l'autre."""
        w = min(self.x1, other.x1) - max(self.x0, other.x0)
        h = min(self.y1, other.y1) - max(self.y0, other.y0)
        return max(w, 0) * max(h, 0) / max(self.width * self.height, 1e-6)


@dataclass(frozen=True)
class Word:
    text: str
    box: Box
    first: int = -1  # premier et dernier caractère dans le fichier, pour les retirer du texte de la page
    last: int = -1


@dataclass(frozen=True)
class Cell:
    text: str
    row: int
    row_end: int
    col: int
    col_end: int


@dataclass
class Table:
    box: Box
    cells: list[Cell]
    rows: int
    cols: int
    header_rows: int = 0
    words: list[Word] = field(default_factory=list)
    grid: list[list[str]] = field(default_factory=list)
    caption: str | None = None  # « Tableau 3 : … », rappelé en tête de chaque passage tiré du tableau
    edges: list[float] = field(default_factory=list)  # séparations des colonnes
    names: list[str] = field(default_factory=list)  # nom complet de chaque colonne (« 2024 – Dossiers »)
    page: int = 0
    first_page: int = 0  # page où le tableau commence, quand il se poursuit d'une page à l'autre


# --- Mots et filets d'une page -------------------------------------------------------------------


class _View:
    """Du repère du fichier à celui de la page affichée : une page paysage est souvent enregistrée tournée."""

    def __init__(self, page) -> None:
        import pypdfium2.raw as raw

        width, height, fine = page.get_width(), page.get_height(), 100

        def seen(x: float, y: float) -> tuple[float, float]:
            a, b = ctypes.c_int(), ctypes.c_int()
            raw.FPDF_PageToDevice(page, 0, 0, round(width * fine), round(height * fine), 0, x, y, a, b)
            return a.value / fine, b.value / fine

        self.o = seen(0, 0)
        far = 1000
        x, y = seen(far, 0), seen(0, far)
        self.ax, self.ay = (x[0] - self.o[0]) / far, (x[1] - self.o[1]) / far
        self.bx, self.by = (y[0] - self.o[0]) / far, (y[1] - self.o[1]) / far

    def box(self, left: float, bottom: float, right: float, top: float) -> Box:
        xs = [self.o[0] + self.ax * x + self.bx * y for x, y in ((left, bottom), (right, top))]
        ys = [self.o[1] + self.ay * x + self.by * y for x, y in ((left, bottom), (right, top))]
        return Box(min(xs), min(ys), max(xs), max(ys))


def page_words(page, textpage) -> list[Word]:
    """Mots de la page avec leur place exacte (pypdfium2). L'ordre est celui du fichier."""
    import pypdfium2.raw as raw

    view = _View(page)
    count = raw.FPDFText_CountChars(textpage)
    box = raw.FS_RECTF()
    words: list[Word] = []
    text, area, first, last = "", None, 0, 0

    def close() -> None:
        nonlocal text, area
        if text and area is not None:
            words.append(Word(text, area, first, last))
        text, area = "", None

    for i in range(count):
        code = raw.FPDFText_GetUnicode(textpage, i)
        char = chr(code) if code else ""
        if not char or char.isspace() or code in (0xFFFE, 0xFFFF, 0x02) or code < 32:
            close()
            continue
        if not raw.FPDFText_GetLooseCharBox(textpage, i, ctypes.byref(box)):
            continue
        here = view.box(box.left, box.bottom, box.right, box.top)
        if area is not None:
            size = max(area.height, here.height, 1.0)
            # Même mot : à la suite, sur la même ligne.
            if here.x0 - area.x1 > 0.18 * size or here.x0 < area.x1 - 0.6 * size or abs(here.yc - area.yc) > 0.4 * size:
                close()
        first = i if area is None else first
        area, last = here if area is None else area.union(here), i
        text += char
    close()
    return words


def page_rules(page) -> tuple[list[Box], list[Box]]:
    """Filets horizontaux et verticaux tracés dans la page (traits et rectangles très fins, bords de cadres)."""
    import pypdfium2.raw as raw

    view = _View(page)
    horizontal: list[Box] = []
    vertical: list[Box] = []
    try:
        objects = list(page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=4))
    except Exception:  # noqa: BLE001 - dessin illisible : le tableau se lit aussi sans ses filets
        return [], []
    if len(objects) > 6000:  # carte ou plan : rien à en tirer pour un tableau
        return [], []
    frames: list[Box] = []
    for obj in objects:
        try:
            left, bottom, right, top = obj.get_bounds()
        except Exception as error:  # noqa: BLE001
            log.debug("tracé illisible : %s", error)
            continue
        b = view.box(left, bottom, right, top)
        if b.height <= 3 and b.width >= 8:
            horizontal.append(b)
        elif b.width <= 3 and b.height >= 6:
            vertical.append(b)
        elif b.width >= 8 and b.height >= 6:
            frames.append(b)
    for b in frames if len(frames) <= 1500 else []:  # cadre ou fond de case : ses quatre bords
        if any(
            o.x0 < b.x0 - 2
            and o.x1 > b.x1 + 2
            and o.y0 <= b.y0 + 1
            and o.y1 >= b.y1 - 1
            and o.height > 1.5 * b.height
            and o.width < 1.4 * b.width
            for o in frames
        ):  # fond d'une ligne de texte, en retrait dans sa case
            continue
        horizontal += [Box(b.x0, b.y0, b.x1, b.y0), Box(b.x0, b.y1, b.x1, b.y1)]
        vertical += [Box(b.x0, b.y0, b.x0, b.y1), Box(b.x1, b.y0, b.x1, b.y1)]
    return horizontal, vertical


# --- Lignes, segments, colonnes --------------------------------------------------------------------


@dataclass
class Line:
    words: list[Word]
    box: Box
    yc: float


def lines_of(words: Sequence[Word]) -> list[Line]:
    """Mots regroupés par ligne de lecture, de haut en bas puis de gauche à droite."""
    lines: list[Line] = []
    for w in sorted(words, key=lambda w: (w.box.yc, w.box.x0)):
        best = None
        for line in reversed(lines[-6:]):
            if abs(line.yc - w.box.yc) < 0.3 * max(min(line.box.height, w.box.height), 4):
                best = line
                break
        if best is None:
            lines.append(Line([w], w.box, w.box.yc))
        else:
            best.words.append(w)
            best.box = best.box.union(w.box)
            best.yc += (w.box.yc - best.yc) / len(best.words)
    for line in lines:
        line.words.sort(key=lambda w: w.box.x0)
    lines.sort(key=lambda line: line.yc)
    return lines


def _size(words: Sequence[Word]) -> float:
    return median(w.box.height for w in words) if words else 10.0


BULLETS = frozenset("•●▪■○◦‣-–—*✓✔")


def segments(line: Line, gap: float, edges: Sequence[float] = (), edge_gap: float = 0.0) -> list[Word]:
    """Mots voisins d'une ligne réunis tant que l'espace qui les sépare reste celui d'une phrase. Un blanc un peu
    large (``edge_gap``) sépare aussi deux mots placés de part et d'autre d'une limite de colonne."""
    out: list[Word] = []
    last = ""
    for w in line.words:
        near = gap if not out or out[-1].text not in BULLETS else 4 * gap + 6
        apart = w.box.x0 - out[-1].box.x1 > edge_gap or (_is_number(w.text) and _is_number(last)) if out else False
        if out and edge_gap and apart and out[-1].text not in BULLETS:
            left, right = out[-1].box.x1 - 1, w.box.x0 + 1
            if any(left <= e <= right for e in edges):
                near = 0
        if out and w.box.x0 - out[-1].box.x1 <= near:
            out[-1] = Word(f"{out[-1].text} {w.text}", out[-1].box.union(w.box))
        else:
            out.append(w)
        last = w.text
    return out


def looks_tabular(words: Sequence[Word]) -> bool:
    """La page a-t-elle des mots rangés en colonnes ? Tri rapide, avant d'employer le modèle : un même couloir blanc
    traverse au moins trois lignes proches. Les blancs d'un texte justifié, eux, ne se superposent pas ; ceux d'un
    texte imprimé sur deux colonnes ont une ligne pleine de chaque côté."""
    if len(words) < 6:
        return False
    size = _size(words)
    full = 0.28 * (max(w.box.x1 for w in words) - min(w.box.x0 for w in words))
    corridors: list[tuple[float, float, int, int]] = []  # début, fin, lignes traversées, lignes manquées depuis
    lines = lines_of(words)
    spaces = sorted(b.box.x0 - a.box.x1 for line in lines for a, b in zip(line.words, line.words[1:], strict=False))
    # Blanc de colonne : nettement plus large que les espaces ordinaires de cette page.
    wide = min(max(2 * spaces[len(spaces) // 4], 0.8 * size), 1.5 * size) if spaces else size
    for line in lines:
        segs = segments(line, wide)
        gaps = [
            (a.box.x1, b.box.x0) for a, b in zip(segs, segs[1:], strict=False) if min(a.box.width, b.box.width) < full
        ]
        if not gaps:
            corridors = [(a, b, n, missed + 1) for a, b, n, missed in corridors if missed < 3]
            continue
        following = []
        for a, b, n, missed in corridors:
            common = max(((max(a, x0), min(b, x1)) for x0, x1 in gaps), key=lambda g: g[1] - g[0])
            if common[1] - common[0] >= 0.6 * size:
                if n >= 2:
                    return True
                following.append((*common, n + 1, 0))
            elif missed < 2:
                following.append((a, b, n, missed + 1))
        corridors = following + [(a, b, 1, 0) for a, b in gaps]
    return False


def _column_edges(lines: Sequence[Line], region: Box, size: float, vertical: Sequence[Box]) -> list[float]:
    """Abscisses qui séparent les colonnes : bandes verticales que presque aucune ligne ne traverse."""
    split = [segments(line, 0.45 * size) for line in lines]
    drawn_all = _drawn_columns(vertical, region, size)
    if drawn_all:
        return _useful_edges(drawn_all, split)
    rich = [s for s in split if len(s) >= 2]
    # Les lignes de chiffres montrent les colonnes mieux que les titres, qui en enjambent souvent plusieurs.
    figures = [s for s in rich if sum(_is_number(w.text) for w in s[1:]) >= 2]
    widest = max((len(s) for s in figures), default=0)
    figures = [s for s in figures if len(s) >= 0.6 * widest]
    if len(figures) >= 3:
        rich = figures
    elif len(rich) < 2:
        rich = split
    step = 0.5
    n = int(region.width / step) + 2

    def crossed(of: Sequence[Sequence[Word]]) -> list[int]:
        cover = [0] * n
        for segs in of:
            for s in segs:
                a = max(0, int((s.box.x0 - region.x0) / step))
                b = min(n - 1, int((s.box.x1 - region.x0) / step))
                for i in range(a, b + 1):
                    cover[i] += 1
        return cover

    cover, everyone = crossed(rich), crossed([line.words for line in lines])
    # Une ligne de titre peut enjamber plusieurs colonnes : quelques traversées sont admises.
    allowed = 0 if len(rich) < 6 else max(1, int(0.08 * len(rich)))
    runs: list[tuple[int, int]] = []
    start = None
    for i in range(n):
        if cover[i] <= allowed:
            start = i if start is None else start
        elif start is not None:
            runs.append((start, i - 1))
            start = None
    tall = sorted(
        r.xc
        for r in vertical
        if min(r.y1, region.y1) - max(r.y0, region.y0) >= 0.5 * region.height
        and region.x0 + size < r.xc < region.x1 - size
    )
    edges = []
    for a, b in runs:
        if a == 0 or (b - a + 1) * step < 0.35 * size:
            continue
        drawn = [x for x in tall if region.x0 + a * step - 1 <= x <= region.x0 + b * step + 1]
        if drawn:  # un filet vertical est tracé dans ce blanc : la limite exacte
            edges.append(drawn[len(drawn) // 2])
            continue
        # Au milieu du blanc le plus large que laissent aussi les titres.
        low = min(everyone[a : b + 1])
        best, first = (a, a), None
        for i in range(a, b + 2):
            if i <= b and everyone[i] == low:
                first = i if first is None else first
            elif first is not None:
                best, first = max(best, (first, i - 1), key=lambda r: r[1] - r[0]), None
        edges.append(region.x0 + (best[0] + best[1]) / 2 * step)
    # Filets verticaux hors de ces blancs : séparations certaines, sauf si le texte les traverse.
    for x in tall:
        if all(abs(x - e) > size for e in edges):
            through = sum(any(s.box.x0 < x - 1 and s.box.x1 > x + 1 for s in segs) for segs in split)
            inside = any(region.x0 + a * step - 1 <= x <= region.x0 + b * step + 1 for a, b in runs if a)
            if not inside and through <= max(1, 0.1 * len(split)):
                edges.append(x)
    edges.sort()
    return _useful_edges(edges, split)


def _useful_edges(edges: list[float], split: Sequence[Sequence[Word]]) -> list[float]:
    """Retire les séparations qui n'isolent aucune colonne : une colonne contient au moins une case en entier.
    De ses deux limites, celle que le plus de textes traversent disparaît."""

    def through(edge: float) -> int:
        return sum(s.box.x0 < edge - 1 and s.box.x1 > edge + 1 for segs in split for s in segs)

    edges = list(edges)
    while edges:
        counts = [0] * (len(edges) + 1)
        for segs in split:
            for s in segs:
                first, last = sum(s.box.x0 + 1 > e for e in edges), sum(s.box.x1 - 1 > e for e in edges)
                if first == last:
                    counts[first] += 1
        weak = next((c for c, k in enumerate(counts) if k == 0), None)
        if weak is None:
            break
        sides = [k for k in (weak - 1, weak) if 0 <= k < len(edges)]
        edges.pop(max(sides, key=lambda k: through(edges[k])))
    return edges


@dataclass
class _Row:
    cells: dict[tuple[int, int], Word]  # (première colonne, dernière colonne) -> texte
    box: Box


def _row(line: Line, edges: list[float], size: float) -> _Row:
    """Range les mots d'une ligne dans les colonnes ; un titre qui en enjambe plusieurs garde toute sa largeur."""
    cells: dict[tuple[int, int], Word] = {}
    for seg in segments(line, 0.45 * size, edges, 0.33 * size):
        first = sum(seg.box.x0 + 0.3 * size > e for e in edges)
        last = sum(seg.box.x1 - 0.3 * size > e for e in edges)
        key = (first, max(first, last))
        hit = next((k for k in cells if _overlap(k, key)), None)
        if hit is None:
            cells[key] = seg
        else:
            old = cells.pop(hit)
            cells[(min(hit[0], key[0]), max(hit[1], key[1]))] = Word(f"{old.text} {seg.text}", old.box.union(seg.box))
    return _Row(cells, line.box)


_NUMBER = re.compile(r"^[\s\d.,%()+\-–—−/*:$€£<>=~]*\d[\s\d.,%()+\-–—−/*:$€£<>=~a-zA-Z]{0,4}$")


def _is_number(text: str) -> bool:
    return bool(_NUMBER.match(text.strip()))


def _through(spans: Iterable[tuple[float, float, float]], start: float, end: float, share: float) -> list[float]:
    """Places des filets qui traversent presque tout le tableau, même dessinés case par case.
    ``spans`` : (place du filet, début, fin)."""
    levels: list[list[tuple[float, float, float]]] = []
    for span in sorted(spans):
        if levels and span[0] - levels[-1][-1][0] < 2:
            levels[-1].append(span)
        else:
            levels.append([span])
    out = []
    for level in levels:
        covered, reach = 0.0, start
        for _, a, b in sorted(level, key=lambda s: s[1]):
            a, b = max(a, reach), min(b, end)
            if b > a:
                covered, reach = covered + b - a, b
        if covered > share * (end - start):
            out.append(sum(s[0] for s in level) / len(level))
    return out


def _full_rules(rules: Sequence[Box], region: Box) -> list[float]:
    """Hauteurs des filets horizontaux qui traversent le tableau."""
    near = ((r.yc, r.x0, r.x1) for r in rules if region.y0 - 3 < r.yc < region.y1 + 3)
    return _through(near, region.x0, region.x1, 0.6)


def _drawn_columns(rules: Sequence[Box], region: Box, size: float) -> list[float]:
    """Séparations d'un tableau dont toutes les colonnes sont tracées, bords compris ; sinon rien."""
    near = [(r.xc, r.y0, r.y1) for r in rules if region.x0 - 2 * size < r.xc < region.x1 + 2 * size]
    sides = _through(near, region.y0, region.y1, 0.8)
    if not sides or sides[0] > region.x0 + 1 or sides[-1] < region.x1 - 1:
        return []
    # Un titre commun à deux colonnes interrompt le filet qui les sépare : la moitié de la hauteur suffit.
    return [x for x in _through(near, region.y0, region.y1, 0.5) if region.x0 + 1 < x < region.x1 - 1]


def _merge_rows(rows: list[_Row], levels: Sequence[float], squared: bool) -> list[_Row]:
    """Réunit les lignes d'une même case (texte sur plusieurs lignes)."""
    if len(rows) < 2:
        return rows

    def ruled(a: _Row, b: _Row) -> bool:
        return any(a.box.yc < y < b.box.yc for y in levels)

    between = [ruled(a, b) for a, b in zip(rows, rows[1:], strict=False)]
    # Tableau quadrillé : un filet sépare les lignes de cases, il fait donc foi.
    boxed = sum(between) >= (2 if squared else 3) and (squared or sum(between) >= 0.3 * len(between))
    gaps = [b.box.y0 - a.box.y1 for a, b in zip(rows, rows[1:], strict=False)]
    out = [rows[0]]
    for i, row in enumerate(rows[1:]):
        if between[i]:
            out.append(row)
            continue
        above = out[-1]
        numbers = {k[0] for k, w in row.cells.items() if _is_number(w.text)}
        stacked = numbers & {k[0] for k, w in above.cells.items() if _is_number(w.text.split(" ")[-1])}
        if (
            stacked and stacked != {0} and (not squared or len(stacked) >= 2 or _same_shape(above, row))
        ):  # un nombre sous un nombre : une autre ligne
            out.append(row)
        elif boxed or _continues(above, row, gaps[i], gaps):
            for key, word in row.cells.items():
                hit = next((k for k in above.cells if _overlap(k, key)), None)
                if hit is None:
                    above.cells[key] = word
                else:
                    old = above.cells.pop(hit)
                    merged = Word(f"{old.text} {word.text}", old.box.union(word.box))
                    above.cells[(min(hit[0], key[0]), max(hit[1], key[1]))] = merged
            above.box = above.box.union(row.box)
        else:
            out.append(row)
    return out


def _same_shape(above: _Row, row: _Row) -> bool:
    """Les deux lignes remplissent les mêmes colonnes : deux lignes de données, même sans filet entre elles."""
    return len(row.cells) >= 2 and {k[0] for k in row.cells} >= {k[0] for k in above.cells}


def _continues(above: _Row, row: _Row, gap: float, gaps: Sequence[float]) -> bool:
    """La ligne est-elle la suite du texte du dessus ? Oui si elle ne remplit que des cases déjà commencées, sans
    nouveau nombre, et si elle est plus serrée que les autres lignes du tableau."""
    if not row.cells or any(_is_number(w.text) for w in row.cells.values()):
        return False
    above_cols = {c for k in above.cells for c in range(k[0], k[1] + 1)}
    cols = {c for k in row.cells for c in range(k[0], k[1] + 1)}
    if not cols <= above_cols or len(cols) >= len(above_cols):
        return False
    wide = sorted(gaps)[int(0.75 * (len(gaps) - 1))]
    if 0 in cols:
        # Première colonne sur deux lignes : la suite commence en minuscule, ou reste collée quand le reste respire.
        first = next(w for k, w in row.cells.items() if k[0] == 0)
        return len(row.cells) == 1 and (first.text[:1].islower() or gap < wide - 1.5)
    return gap <= wide + 0.5


def _header_rows(rows: list[_Row], cols: int) -> int:
    """Lignes d'en-tête : celles du haut, sans nombre à droite de la première colonne, quand la suite en a."""

    def numeric(row: _Row) -> bool:
        side = [w.text for k, w in row.cells.items() if k[0] > 0]
        # Une année seule (« 2024 ») est un titre de colonne, pas une donnée.
        return any(_is_number(t) and not re.fullmatch(r"(19|20)\d\d([-/–](19|20)?\d\d)?\*?", t.strip()) for t in side)

    first = next((i for i, r in enumerate(rows) if numeric(r)), None)
    if first is None:
        return 1 if len(rows) > 1 else 0
    # Une ligne qui n'a que son premier texte est un intertitre du corps, pas un en-tête.
    while first > 1 and all(k == (0, 0) for k in rows[first - 1].cells):
        first -= 1
    return min(first, 8)


def _overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return not (a[1] < b[0] or a[0] > b[1])


def _one_to_one(above: _Row, row: _Row) -> bool:
    """Chaque titre en suit un seul : ce n'est pas un titre commun au-dessus de plusieurs colonnes."""
    return all(sum(_overlap(a, b) for b in row.cells) <= 1 for a in above.cells) and all(
        sum(_overlap(a, b) for a in above.cells) <= 1 for b in row.cells
    )


def _spread(above: _Row, row: _Row) -> None:
    """Les sous-titres se répètent (« Dossiers, Mètres, Dossiers, Mètres ») : chaque titre du dessus couvre son
    groupe, même s'il est écrit au-dessus d'une seule colonne."""
    titles = sorted(k for k in above.cells if k[0] > 0)
    below = sorted(row.cells)
    size, left = divmod(len([k for k in below if k[0] > 0]), max(len(titles), 1))
    if len(titles) < 2 or size < 2 or left:
        return
    below = below[-size * len(titles) :]
    groups = [below[i : i + size] for i in range(0, len(below), size)]
    names = [[row.cells[k].text.casefold() for k in g] for g in groups]
    if any(n != names[0] for n in names) or len(set(names[0])) < size:
        return
    wide = [(g[0][0], g[-1][1]) for g in groups]
    if all(w[0] <= k[0] and k[1] <= w[1] for k, w in zip(titles, wide, strict=True)):
        words = [above.cells.pop(k) for k in titles]
        above.cells.update(zip(wide, words, strict=True))


def _join_header(rows: list[_Row], count: int, levels: Sequence[float]) -> tuple[list[_Row], int]:
    """Un titre de colonne écrit sur plusieurs lignes n'en fait qu'une ; un titre commun à plusieurs colonnes garde
    son propre niveau."""
    head: list[_Row] = []
    for row in rows[:count]:
        above = head[-1] if head else None
        if above is not None:
            _spread(above, row)
        if above is not None and _one_to_one(above, row) and not any(above.box.yc < y < row.box.yc for y in levels):
            for key, word in row.cells.items():
                hit = next((k for k in above.cells if _overlap(k, key)), None)
                old = above.cells.pop(hit) if hit else None
                wide = (min(hit[0], key[0]), max(hit[1], key[1])) if hit else key
                above.cells[wide] = Word(f"{old.text} {word.text}", old.box.union(word.box)) if old else word
            above.box = above.box.union(row.box)
        else:
            head.append(row)
    return head + rows[count:], len(head)


def _signs(texts: Iterable[str]) -> int:
    return sum(not c.isspace() for t in texts for c in t)


def read_table(
    words: Sequence[Word], region: Box, horizontal: Sequence[Box] = (), vertical: Sequence[Box] = ()
) -> Table | None:
    """Relit la grille d'un tableau d'après la place des mots contenus dans ``region``."""
    inside = [w for w in words if w.box.share_in(region) > 0.5]
    if len(inside) < 4:
        return None
    box = inside[0].box
    for w in inside[1:]:
        box = box.union(w.box)
    size = _size(inside)
    lines = lines_of(inside)
    edges = _column_edges(lines, box, size, vertical)
    if not edges or len(lines) < 2:
        return None
    cols = len(edges) + 1
    levels = _full_rules(horizontal, box)
    # Quadrillage : des filets verticaux sur toute la hauteur, tracés d'un trait ou case par case.
    drawn = sum(
        min(r.y1, box.y1) - max(r.y0, box.y0)
        for r in vertical
        if box.x0 < r.xc < box.x1 and r.y1 > box.y0 and r.y0 < box.y1
    )
    squared = drawn > 0.8 * box.height * max(len(edges) - 1, 1)
    rows = _merge_rows([_row(line, edges, size) for line in lines], levels, squared)
    rows, header = _join_header(rows, _header_rows(rows, cols), levels)
    if len(rows) < 2:
        return None
    cells = [
        Cell(" ".join(w.text.split()), r, r, k[0], k[1])
        for r, row in enumerate(rows)
        for k, w in sorted(row.cells.items())
    ]
    table = Table(box, cells, len(rows), cols, header, inside, edges=edges)
    if sum(len(row.cells) >= 2 for row in rows) < 2 or _signs(c.text for c in cells) != _signs(w.text for w in inside):
        return None  # ce n'est pas un tableau, ou un caractère manquerait : la page se lit comme avant
    table.grid = [["" for _ in range(cols)] for _ in rows]
    for c in cells:
        table.grid[c.row][c.col] = c.text
    return table


# --- Texte donné à la recherche et à l'IA --------------------------------------------------------


def _clean(text: str) -> str:
    return text.replace("|", "/").strip()


def _column_names(table: Table) -> list[str]:
    """Nom complet de chaque colonne, titres communs compris (« 2024 – Dossiers »)."""
    names = ["" for _ in range(table.cols)]
    for r in range(table.header_rows):
        for c in (c for c in table.cells if c.row == r):
            for col in range(c.col, c.col_end + 1):
                part = _clean(c.text)
                if part and part not in names[col].split(" – "):
                    names[col] = f"{names[col]} – {part}" if names[col] else part
    return names


def table_text(table: Table) -> str:
    """Tableau en lignes « a | b | c », comme ceux des fichiers Word et Excel : la première porte le nom de chaque
    colonne, et une case vide reste à sa place."""
    rows = [" | ".join(table.names)] if any(table.names) else []
    rows += [" | ".join(_clean(t) for t in table.grid[r]) for r in range(table.header_rows, table.rows)]
    return "\n".join(row.rstrip() for row in rows)


def follow(previous: Table | None, tables: Sequence[Table], number: int) -> Table | None:
    """Tableau qui se poursuit d'une page à l'autre : la suite reprend les noms de colonnes du début, et sa légende
    dit d'où ils viennent. Il faut les mêmes colonnes, au même endroit, et aucun texte d'en-tête propre.
    Rend le dernier tableau de la page, pour la page suivante."""
    for n, table in enumerate(tables):
        table.page = table.first_page = number
        table.names = _column_names(table)
        if n or previous is None or previous.page != number - 1 or not any(previous.names):
            continue
        same = _same_columns(table, previous)
        if not same:
            continue
        if table.names == previous.names:  # en-tête déjà répété par le document
            table.first_page = previous.first_page
        elif table.header_rows <= 1 and not _own_header(table, previous):
            table.header_rows, table.names, table.first_page = 0, previous.names, previous.first_page
            table.caption = f"Suite du tableau commencé page {previous.first_page}" + (
                f" : {previous.caption}" if previous.caption and not previous.caption.startswith("Suite") else ""
            )
    return tables[-1] if tables else None


def _same_columns(table: Table, previous: Table) -> bool:
    """Mêmes colonnes au même endroit : les séparations du début rangent aussi les mots de la suite."""
    if table.cols != previous.cols:
        return False
    moved = 0
    for a, b in zip(table.edges, previous.edges, strict=True):
        low, high = min(a, b), max(a, b)
        moved += sum(low < w.box.xc < high or w.box.x0 + 2 < b < w.box.x1 - 2 for w in table.words)
    return moved <= 0.05 * len(table.words)


def _own_header(table: Table, previous: Table) -> bool:
    """La première ligne ressemble-t-elle à un en-tête plutôt qu'à une ligne de données ? Une ligne de données a un
    nombre là où les lignes du dessus en ont, ou des cases vides."""
    first = [t for t in table.grid[0]] if table.grid else []
    if table.header_rows == 0 or not all(first):
        return False
    return not any(_is_number(re.sub(r"[A-Za-zÀ-ÿ]", "", t) or "x") for t in first)


# --- Où sont les tableaux ---------------------------------------------------------------------------


class TableFinder:
    """Modèle de mise en page de Docling, chargé à la première page qui en a besoin."""

    def __init__(self, model_dir: Path, threads: int = 0) -> None:
        self.path = Path(model_dir) / MODEL_FILE
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        self._threads = threads
        self._session = None
        self._lock = threading.Lock()

    def _load(self):
        import onnxruntime as ort

        options = ort.SessionOptions()
        if self._threads:
            options.intra_op_num_threads = self._threads
        options.enable_cpu_mem_arena = False  # la mémoire de calcul est rendue après chaque page
        return ort.InferenceSession(str(self.path), options, providers=["CPUExecutionProvider"])

    def release(self) -> None:
        """Rend la mémoire du modèle (environ 400 Mo) entre deux documents : le recharger prend une demi-seconde."""
        with self._lock:
            self._session = None

    def find(self, page) -> tuple[list[Box], list[Box]]:
        """Zones de tableau de la page, sans recouvrement, et zones de légende."""
        import numpy as np

        width, height = page.get_width(), page.get_height()
        scale = min(2.0, max(0.5, SIDE / max(min(width, height), 1)))
        image = page.render(scale=scale).to_pil().convert("RGB").resize((SIDE, SIDE), 2)
        pixels = np.asarray(image, dtype=np.uint8).transpose(2, 0, 1)[None]
        with self._lock:
            if self._session is None:
                self._session = self._load()
            labels, boxes, scores = self._session.run(
                None, {"images": pixels, "orig_target_sizes": np.array([[SIDE, SIDE]], dtype=np.int64)}
            )[:3]
        fx, fy = width / SIDE, height / SIDE
        found: dict[int, list[Box]] = {TABLE_LABEL: [], CAPTION_LABEL: []}
        for score, label, box in sorted(
            zip(scores[0].tolist(), labels[0].tolist(), boxes[0].tolist(), strict=True), key=lambda f: -f[0]
        ):
            if score < MIN_SCORE:
                break
            b = Box(box[0] * fx, box[1] * fy, box[2] * fx, box[3] * fy)
            kept = found.get(int(label))
            if kept is not None and all(b.share_in(k) < 0.5 and k.share_in(b) < 0.5 for k in kept):
                kept.append(b)
        return sorted(found[TABLE_LABEL], key=lambda b: b.y0), found[CAPTION_LABEL]


class TableReader:
    """Lecture des tableaux d'une installation : active dès que le modèle est sur le disque, sans redémarrage."""

    def __init__(self, model_dir: Path | None, enabled: bool = True, threads: int = 0) -> None:
        self.model_dir = model_dir
        self.enabled = enabled
        self._threads = threads
        self._finder: TableFinder | None = None

    def finder(self) -> TableFinder | None:
        if not self.enabled or self.model_dir is None:
            return None
        if self._finder is None and (self.model_dir / MODEL_FILE).is_file():
            self._finder = TableFinder(self.model_dir, self._threads)
        return self._finder


def _squared(horizontal: Sequence[Box], vertical: Sequence[Box], words: Sequence[Word], height: float) -> bool:
    """Un quadrillage est tracé au milieu du texte : deux filets verticaux assez hauts, avec du texte de part et
    d'autre, et deux filets en travers. Le cadre décoratif d'une page, lui, reste autour du texte."""
    columns = {round(v.xc / 6): v for v in vertical if v.height > 0.06 * height}
    if len({round(h.yc / 6) for h in horizontal if h.width > 60}) < 2 or len(columns) < 2:
        return False

    def splits(v: Box) -> bool:
        beside = [w.box.xc < v.xc for w in words if v.y0 < w.box.yc < v.y1]
        return 3 <= sum(beside) <= len(beside) - 3

    return sum(splits(v) for v in columns.values()) >= 2


def _caption(table: Table, captions: Sequence[Box], words: Sequence[Word]) -> str | None:
    """Légende la plus proche, juste au-dessus ou juste en dessous du tableau."""
    box, best = table.box, None
    for c in captions:
        gap = max(box.y0 - c.y1, c.y0 - box.y1)
        if -6 <= gap <= 30 and min(c.x1, box.x1) > max(c.x0, box.x0) and (best is None or gap < best[0]):
            best = (gap, c)
    if best is None:
        return None
    held = {w.first for w in table.words}
    inside = [w for w in words if w.first not in held and w.box.share_in(best[1]) > 0.5]
    text = " ".join(w.text for line in lines_of(inside) for w in line.words)
    return text[:300] or None


def page_tables(page, textpage, finder: TableFinder) -> list[Table]:
    """Tableaux d'une page. Liste vide si rien n'est aligné : la page se lit alors comme avant."""
    words = page_words(page, textpage)
    rules = None
    if not looks_tabular(words):
        rules = page_rules(page)
        if not _squared(*rules, words, page.get_height()):
            return []
    regions, captions = finder.find(page)
    if not regions:
        return []
    horizontal, vertical = rules or page_rules(page)
    tables: list[Table] = []
    held: set[int] = set()
    for region in regions:
        free = [w for w in words if w.first not in held]  # un mot n'appartient qu'à un tableau
        table = read_table(free, _padded(region), horizontal, vertical)
        if table is not None:
            table.caption = _caption(table, captions, words)
            tables.append(table)
            held.update(w.first for w in table.words)
    return tables


def _padded(box: Box) -> Box:
    return replace(box, x0=box.x0 - 2, y0=box.y0 - 1, x1=box.x1 + 2, y1=box.y1 + 1)


def split_page(textpage, tables: Sequence[Table]) -> list[str | Table]:
    """Texte de la page dans l'ordre du fichier, chaque tableau à la place de son premier mot. Seuls les mots
    repris dans un tableau quittent le texte : rien n'est perdu, rien n'est répété."""
    import pypdfium2.raw as raw

    owner: dict[int, int] = {}
    for n, table in enumerate(tables):
        for w in table.words:
            owner.update(dict.fromkeys(range(w.first, w.last + 1), n))
    parts: list[str | Table] = []
    text: list[str] = []
    placed: set[int] = set()
    skipping = False
    for i in range(raw.FPDFText_CountChars(textpage)):
        char = chr(raw.FPDFText_GetUnicode(textpage, i) or 0)
        n = owner.get(i)
        if n is not None:
            if n not in placed:
                placed.add(n)
                parts += ["".join(text), tables[n]]
                text = []
            skipping = True
        elif not char.isspace():
            if skipping:  # le texte qui suit un tableau commence un nouveau paragraphe
                text.append("\n\n")
            skipping = False
            text.append(char)
        elif not skipping:
            text.append(char)
    parts.append("".join(text))
    return [p for p in parts if not isinstance(p, str) or p.strip()]
