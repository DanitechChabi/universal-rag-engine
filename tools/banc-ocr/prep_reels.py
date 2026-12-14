"""Vrais scans du corpus public (lois du Bénin) : pages rendues à 300 ppp comme dans Ragoria.

    python prep_reels.py CORPUS_PDF_DIR questions.json PAGES
"""
import json
import sys
from pathlib import Path

import pypdfium2 as pdfium

src, questions, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
(out / "reels").mkdir(parents=True, exist_ok=True)
facts_path = out / "faits.json"
facts = json.loads(facts_path.read_text(encoding="utf-8")) if facts_path.exists() else {}
qs = json.loads(questions.read_text(encoding="utf-8"))["questions"]
n = 0
for pdf in sorted(src.glob("*.pdf")):
    doc = pdfium.PdfDocument(str(pdf))
    for i in range(min(len(doc), 4)):
        img = doc[i].render(scale=300 / 72).to_pil().convert("L")
        stem = f"{pdf.stem}-p{i + 1}"
        img.save(out / "reels" / f"{stem}.png", dpi=(300, 300))
        n += 1
        for q in qs:
            if pdf.stem in q["documents_attendus"] and q.get("page") == i + 1:
                facts.setdefault(f"reels/{stem}", []).extend(q["doit_contenir"])
facts_path.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
print(n, "pages réelles")
