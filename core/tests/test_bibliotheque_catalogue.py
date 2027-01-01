# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le catalogue livré (ADR-0106) : chaque document dit d'où il vient et sous quelle licence, chaque question sa page."""

import re

from urag_core.library import catalogue


def test_catalogue_complet_et_coherent():
    c = catalogue()
    docs, themes = c["documents"], {t["id"] for t in c["themes"]}
    assert 20 <= len(docs) <= 25 and len({d["fichier"] for d in docs}) == len(docs)
    assert {d["theme"] for d in docs} == themes  # aucun thème vide, aucun document sans thème
    # Dépôt figé sur une version précise : le contenu ne peut pas changer sans une nouvelle version de Ragoria.
    assert re.fullmatch(
        r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/bibliotheque/documents/", c["depot"]
    )
    for d in docs:
        assert re.fullmatch(r"[0-9a-f]{64}", d["sha256"]) and 0 < d["octets"] < 20_000_000, d["fichier"]
        assert d["editeur"] and d["licence"] and d["source"].startswith("https://"), d["fichier"]
        assert "/" not in d["fichier"] and "\\" not in d["fichier"] and not d["fichier"].startswith("."), d["fichier"]
        assert len(d["questions"]) == 2, d["fichier"]
        for q in d["questions"]:
            kind, number = q["lieu"].split(" ", 1)
            assert kind in ("page", "feuille"), q  # un classeur se cite par sa feuille
            assert kind == "feuille" or 1 <= int(number) <= d["pages"], q
            assert q["texte"].endswith("?") and len(q["texte"]) < 120, q
