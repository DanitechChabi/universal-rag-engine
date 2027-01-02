# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les questions auxquelles un papier répond, sur le site aussi (ADR-0148) : les règles de l'application, écrites une seule
fois (``core/src/urag_core/premieres_questions.py``), sont copiées dans ``site/votre.js``, où le navigateur les applique au
document du visiteur sans rien envoyer. Un essai refuse une copie qui n'est plus à jour.

    uv run python tools/site/premieres.py            # écrit
    uv run python tools/site/premieres.py --verifier
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from urag_core import premieres_questions as pq

VOTRE = Path(__file__).resolve().parents[2] / "site" / "votre.js"
DEBUT, FIN = "  /* règles:début */", "  /* règles:fin */"
# Ce qui revient dans presque chaque règle est écrit une fois, sous un nom.
NOMS = {
    "{duree}": pq._flat(pq.DURATION),
    "{montant}": pq._flat(pq.AMOUNT),
    "{date}": pq._flat(pq.DATE),
    "{taux}": pq._flat(pq.PERCENT),
    "{heure}": pq._flat(pq.HOUR),
}


def pour_js(motif) -> str:
    """Le même motif pour un navigateur : seuls les noms des groupes s'y écrivent autrement."""
    ecrit = motif.pattern
    for nom, valeur in NOMS.items():
        ecrit = ecrit.replace(valeur, nom)
    return ecrit.replace("(?P<", "(?<")


def regles() -> dict:
    return {
        "noms": NOMS,
        "sortes": [[pour_js(motif), *mots] for motif, *mots in pq._KINDS],
        "autre": pq._OTHER,
        "disent": pq._TELLS,
        "regles": [
            [x.family, "" if x.subject == x.asks else x.subject, x.asks, [pour_js(w) for w in x.when], int(x.long),
             pour_js(x.only) if x.only else ""]
            for x in (*pq._RULES, pq._SIGNED)
        ],
        "tableaux": [[famille, question, [pour_js(w) for w in mots]] for famille, question, mots in pq._TABLES],
        "titre": pour_js(pq._HEAD),
        "ordinaire": pour_js(pq._PLAIN),
        "loin": pour_js(pq._LATER),
        "feminins": sorted(pq._SHE),
        "accents": {sans: avec for sans, avec in pq._SPELT.items() if sans != avec},
    }  # fmt: skip


def texte() -> str:
    """Le fichier, avec les règles du jour entre ses deux repères."""
    code = VOTRE.read_text("utf-8")
    avant, reste = code.split(DEBUT, 1)
    _, apres = reste.split(FIN, 1)
    donnees = json.dumps(regles(), ensure_ascii=False, separators=(",", ":"))
    return f"{avant}{DEBUT}\n  var REGLES = {donnees};\n{FIN}{apres}"


def main() -> int:
    nouveau = texte()
    if nouveau == VOTRE.read_text("utf-8"):
        print("Règles à jour.")
        return 0
    if "--verifier" in sys.argv:
        print("site/votre.js n'a plus les règles de l'application : uv run python tools/site/premieres.py")
        return 1
    VOTRE.write_text(nouveau, "utf-8")
    print("écrit : votre.js. Puis : node tools/site/pages.mjs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
