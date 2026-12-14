"""Tableau des résultats du banc OCR (Markdown), pour le résumé de l'exécution."""
import json
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
levels = ["propre", "moyen", "vieux", "tres_abime", "reels"]
print(f"Machine : {d['cpu']} cœurs\n")
print("| Moteur | Cœurs | Mémoire max | " + " | ".join(f"{lv} s/page · CER % · faits" for lv in levels) + " |")
print("|---|---|---|" + "---|" * len(levels))
for r in d["results"]:
    if "error" in r:
        print(f"| {r['engine']} | {r['cpus']} | échec | " + " | ".join("" for _ in levels) + " |")
        continue
    cells = []
    for lv in levels:
        x = r["levels"].get(lv)
        cells.append("—" if not x else f"{x['s_par_page']} · {x['cer_pct'] if x['cer_pct'] is not None else '—'} · {x['faits'] or '—'}")
    print(f"| {r['engine']} | {r['cpus']} | {r['peak_mb']} Mo | " + " | ".join(cells) + " |")
