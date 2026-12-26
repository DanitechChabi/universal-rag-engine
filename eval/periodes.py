# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Questions sur plusieurs périodes : effet de la décomposition par période (ADR-0044).

Même mesure que eval/reclassement.py (recherche seule, 6 passages transmis au modèle, passages
suspects écartés), avec et sans décomposition, et une mesure en plus : **tous** les documents
attendus sont-ils transmis ? C'est ce qu'il faut pour comparer deux périodes.

    URAG_DATABASE_URL=... URAG_QDRANT_URL=... URAG_QDRANT_API_KEY=... \\
    URAG_EMBEDDING_BACKEND=onnx URAG_EMBEDDING_MODEL_DIR=... URAG_RERANK_BACKEND=onnx URAG_RERANK_MODEL_DIR=... \\
    python eval/periodes.py --questions eval/corpus/questions.json --org-id ORG --user-id UTILISATEUR \\
        [--documents DOSSIER] > rapport.json

`--documents` : ne garder que les questions dont les documents attendus sont dans ce dossier
(corpus partiel).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reclassement import CONTEXT_PASSAGES, contains, norm  # noqa: E402
from urag_api.state import AppState  # noqa: E402
from urag_core.config import Settings  # noqa: E402
from urag_core.permissions import AccessScope  # noqa: E402
from urag_core.retrieval import Retriever  # noqa: E402
from urag_core.retrieval.periodes import sub_queries  # noqa: E402

# Mêmes faits que Q35 à Q37, en formulations brèves : la comparaison n'est plus portée par les mots
# de la question (« Comparez… », « évolué »), seulement par les périodes.
BREVES = [
    {
        "id": "B35",
        "question": "Taux brut de dégradation des IMF : fin juin 2025 et fin décembre 2025 ?",
        "categorie": "multi_documents_bref",
        "doit_contenir": [["10,9"], ["7,5"]],
        "documents_attendus": ["bceao-042", "bceao-045"],
    },
    {
        "id": "B36",
        "question": "Nombre d'IMF en décembre 2024 et en décembre 2025",
        "categorie": "multi_documents_bref",
        "doit_contenir": [["533"], ["524"]],
        "documents_attendus": ["bceao-040", "bceao-045"],
    },
    {
        "id": "B37",
        "question": "Dépôts des IMF au Bénin : T4 2024 vs T4 2025",
        "categorie": "multi_documents_bref",
        "doit_contenir": [["13,9"], ["15,9"]],
        "documents_attendus": ["bceao-040", "bceao-045"],
    },
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--questions", required=True)
    p.add_argument("--org-id", required=True, type=uuid.UUID)
    p.add_argument("--user-id", required=True, type=uuid.UUID)
    p.add_argument("--documents", type=Path, help="dossier du corpus partiel indexé")
    args = p.parse_args()

    settings = Settings()
    state = AppState.from_settings(settings)
    all_questions = json.loads(Path(args.questions).read_text(encoding="utf-8"))["questions"]
    questions = [q for q in all_questions if q["categorie"] != "sans_reponse"] + BREVES
    if args.documents:
        present = {f.stem for f in args.documents.iterdir()}
        questions = [q for q in questions if set(q["documents_attendus"]) <= present]
    base = state.retriever
    report = {"questions": len(questions), "passages_transmis": CONTEXT_PASSAGES, "variantes": []}
    for name, split in (("sans décomposition", False), ("décomposition par période", True)):
        retriever = Retriever(
            base.vectors,
            base.encoder,
            base.collection,
            settings.late_access_check,
            base.reranker,
            settings.rerank_candidates,
            split_periods=split,
        )
        rows, durations = [], []
        for q in questions:
            with state.db.org(args.org_id) as conn:
                scope = AccessScope.for_user(conn, args.org_id, args.user_id)
                t = time.perf_counter()
                found = retriever.search(
                    conn, scope, q["question"], limit=CONTEXT_PASSAGES * 2, candidates=settings.retrieval_candidates
                )
                durations.append(time.perf_counter() - t)
            passages = [x for x in found if not x.suspicious][:CONTEXT_PASSAGES]
            joined = " ".join(f"{x.context or ''} {x.text}" for x in passages)
            texts = [norm(f"{x.context or ''} {x.text}") for x in found if not x.suspicious]
            # Rang du premier passage portant chaque élément attendu (une période, pour les comparaisons).
            ranks = [
                next((i + 1 for i, t in enumerate(texts) if any(norm(v) in t for v in group)), None)
                for group in q["doit_contenir"]
            ]
            titles = {x.title for x in passages}
            rows.append(
                {
                    "id": q["id"],
                    "categorie": q["categorie"],
                    "decomposee": bool(sub_queries(q["question"])),
                    "reponse_dans_les_passages": contains(joined, q["doit_contenir"]),
                    "tous_les_documents_transmis": set(q["documents_attendus"]) <= titles,
                    "rangs": ranks,
                    "documents_transmis": sorted(titles),
                }
            )
        ok = sum(r["reponse_dans_les_passages"] for r in rows)
        docs = sum(r["tous_les_documents_transmis"] for r in rows)
        out = {
            "variante": name,
            "reponse_dans_les_passages": ok,
            "taux": round(100 * ok / len(rows), 1),
            "tous_les_documents_transmis": docs,
            "duree_recherche_mediane_s": round(statistics.median(durations), 2),
            "questions": rows,
        }
        report["variantes"].append(out)
        multi = [r for r in rows if r["categorie"].startswith("multi_documents")]
        print(
            f"{name:<28} réponse transmise {ok}/{len(rows)} ({out['taux']} %), tous documents {docs}/{len(rows)}, "
            f"multi-documents {sum(r['reponse_dans_les_passages'] for r in multi)}/{len(multi)}, "
            f"médiane {out['duree_recherche_mediane_s']} s",
            file=sys.stderr,
            flush=True,
        )
    json.dump(report, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
