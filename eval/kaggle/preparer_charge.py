# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Prépare le carnet Kaggle de mesure de charge sur GPU (``mesurer_charge.py``).

Construit, pour chaque question de ``eval/corpus/questions.json``, les messages que le moteur
enverrait au modèle : même consigne (``SYSTEM_PROMPT``), même mise en forme des extraits
(``build_context``), même découpage (``chunk_document``), 6 extraits par question
(``context_passages``). Les extraits sont choisis par recouvrement de mots avec la question
dans les documents attendus (le passage justificatif en tête) : la recherche hybride n'est pas
rejouée, seule compte ici une taille et une forme réalistes des messages.

    uv run python eval/download_corpus.py --dest ~/urag-corpus/files   # ou seulement les documents attendus
    uv run python eval/kaggle/preparer_charge.py --docs ~/urag-corpus/files --out carnet-charge.ipynb

Le carnet produit contient les messages (extraits du corpus public, compressés) : il n'est
**pas** versionné dans Git, comme le corpus lui-même.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import re
import uuid
from pathlib import Path

from urag_core.chunking import chunk_document
from urag_core.citations import build_context
from urag_core.config import Settings
from urag_core.extraction import detect_language, extract
from urag_core.rag import SYSTEM_PROMPT
from urag_core.retrieval import Passage

HERE = Path(__file__).resolve().parent
QUESTIONS = HERE.parent / "corpus" / "questions.json"
SCRIPT = HERE / "mesurer_charge.py"
MOT = re.compile(r"\w{4,}", re.UNICODE)


def mots(texte: str) -> set[str]:
    return {m.lower() for m in MOT.findall(texte)}


def fragments(docs: Path) -> dict[str, list[Passage]]:
    out: dict[str, list[Passage]] = {}
    for pdf in sorted(docs.glob("*.pdf")):
        try:
            doc = extract(pdf)  # sans OCR : les scans sans texte sont ignorés
        except Exception as e:  # noqa: BLE001 - un document illisible n'arrête pas la préparation
            print(f"{pdf.stem} : ignoré ({type(e).__name__})")
            continue
        ps = [
            Passage(
                chunk_id=uuid.uuid4(),
                document_id=uuid.uuid4(),
                version_id=uuid.uuid4(),
                title=pdf.stem,
                source_id=uuid.uuid4(),
                source_name="Corpus public",
                text=c.text,
                page_start=c.page_start,
                page_end=c.page_end,
                section_path=c.section_path,
                source_version=None,
                score=0.0,
            )
            for c in chunk_document(doc)
        ]
        if ps:
            out[pdf.stem] = ps
            print(f"{pdf.stem} : {len(ps)} fragments")
    return out


def choisir(q: dict, tous: dict[str, list[Passage]], n: int) -> list[Passage]:
    """Passage justificatif en tête, puis les fragments les plus proches de la question : d'abord dans
    les documents attendus, ensuite dans tout le corpus (le moteur cherche aussi partout)."""
    source = mots(q.get("passage_source") or "")
    cible = mots(q["question"]) | source

    def rang(p: Passage) -> tuple[bool, int]:
        commun = mots(p.text)
        return (bool(source) and len(source & commun) / len(source) > 0.6, len(cible & commun))

    attendus = sorted((p for d in q["documents_attendus"] for p in tous.get(d, [])), key=rang, reverse=True)
    autres = sorted(
        (p for d, ps in tous.items() if d not in q["documents_attendus"] for p in ps), key=rang, reverse=True
    )
    return (attendus + autres)[:n]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--docs", type=Path, required=True, help="dossier des PDF du corpus public")
    ap.add_argument("--out", type=Path, required=True, help="carnet Kaggle à produire (.ipynb)")
    ap.add_argument("--parallele", type=int, help="réponses simultanées d'Ollama (OLLAMA_NUM_PARALLEL)")
    args = ap.parse_args()

    n = Settings.model_fields["context_passages"].default  # réglage par défaut du produit
    tous = fragments(args.docs)
    prompts = []
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    for q in questions:
        passages = choisir(q, tous, n)
        langue = "anglais" if detect_language(q["question"]) == "en" else "français"
        prompts.append(
            {
                "id": q["id"],
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"EXTRAITS :\n\n{build_context(passages)}\n\nQUESTION : {q['question']}\n\n"
                        f"LANGUE DE LA RÉPONSE : {langue}",
                    },
                ],
            }
        )
    tailles = sorted(len(p["messages"][0]["content"]) + len(p["messages"][1]["content"]) for p in prompts)
    print(
        f"{len(prompts)} questions, {n} extraits chacune ; "
        f"caractères : médiane {tailles[len(tailles) // 2]}, max {tailles[-1]}"
    )

    donnees = base64.b64encode(gzip.compress(json.dumps(prompts, ensure_ascii=False).encode())).decode()
    code = SCRIPT.read_text(encoding="utf-8")
    carnet = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
            "language_info": {"name": "python"},
            "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "id": "lisez-moi",
                "metadata": {},
                "source": [
                    "# Ragoria — mesure de charge sur GPU\n",
                    "\n",
                    "Réglages du carnet (panneau de droite) : **Accelerator = GPU T4 x2**, **Internet = On**. ",
                    "Puis **Run All** (≈ 30 à 40 min). Résultat : onglet *Output*, fichier `charge-gpu.json`.\n",
                    "\n",
                    "Messages construits comme par le moteur, à partir du corpus public de mesure ",
                    "(aucun document client).",
                ],
            },
            {
                "cell_type": "code",
                "id": "donnees",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": [f'PROMPTS_GZ_B64 = "{donnees}"\n'],
            },
            {
                "cell_type": "code",
                "id": "mesure",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": [code],
            },
        ],
    }
    if args.parallele:  # cellule de réglages, avant la mesure
        sortie = f"/kaggle/working/charge-gpu-parallele-{args.parallele}.json"
        reglages = [
            "import os\n",
            f'os.environ["URAG_OLLAMA_PARALLEL"] = "{args.parallele}"\n',
            f'os.environ["URAG_SORTIE"] = "{sortie}"\n',
        ]
        cellule = {"cell_type": "code", "id": "reglages", "metadata": {}, "execution_count": None, "outputs": []}
        carnet["cells"].insert(2, {**cellule, "source": reglages})
    args.out.write_text(json.dumps(carnet, ensure_ascii=False), encoding="utf-8")
    print(f"carnet écrit : {args.out} ({args.out.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
