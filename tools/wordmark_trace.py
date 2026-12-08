"""Génère apps/web/public/wordmark-trace-*.svg depuis wordmark*.svg : « Ragoria » écrit à la craie,
trait après trait, en boucle.

    python3 tools/wordmark_trace.py <source.svg> <cible.svg>
"""

import re
import sys
from pathlib import Path

CYCLE = 6.0  # secondes
DRAW_END, HOLD_END, FADE_END = 0.55, 0.84, 0.94  # fractions du cycle
GAP_LETTRE = 0.25  # pause entre deux lettres, en « traits »


def pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    svg = src.read_text(encoding="utf-8")
    # Ordre des traits, avec la lettre de chacun.
    traits = [
        int(m.group(1))
        for m in re.finditer(r'<g class="l l(\d)"[^>]*>(.*?)</g>', svg)
        for _ in re.finditer(r"<path ", m.group(2))
    ]
    # Fenêtres de tracé : chaque trait a un poids de 1, plus une pause entre lettres.
    t, fenetres, prec = 0.0, [], None
    for lettre in traits:
        if prec is not None and lettre != prec:
            t += GAP_LETTRE
        fenetres.append((t, t + 1))
        t += 1
        prec = lettre
    total = t
    css = [".t{stroke-dasharray:1 1.01;stroke-dashoffset:1}"]
    for i, (a, b) in enumerate(fenetres):
        s, e = a / total * DRAW_END, b / total * DRAW_END
        css.append(
            f"@keyframes k{i}{{0%,{pct(s)}{{stroke-dashoffset:1}}{pct(e)},100%{{stroke-dashoffset:0}}}}"
            f".t{i}{{animation:k{i} {CYCLE}s linear infinite}}"
        )
    css.append(
        f"@keyframes fondu{{0%,{pct(HOLD_END)}{{opacity:1}}{pct(FADE_END)},100%{{opacity:0}}}}"
        f".mot{{animation:fondu {CYCLE}s ease-in-out infinite}}"
    )
    css.append(
        "@media (prefers-reduced-motion:reduce){.t,.mot{animation:none!important;stroke-dashoffset:0;opacity:1}}"
    )
    compteur = iter(range(len(traits)))
    svg = re.sub(r'<path class=""', lambda _: f'<path class="t t{next(compteur)}"', svg)
    svg = svg.replace("</defs>", f"</defs><style>{''.join(css)}</style>", 1)
    svg = svg.replace('filter="url(#chalk)">', 'filter="url(#chalk)" class="mot">', 1)
    dst.write_text(svg, encoding="utf-8")
    print(dst, len(traits), "traits")


if __name__ == "__main__":
    main()
