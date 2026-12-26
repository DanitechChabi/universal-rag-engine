# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux moteur de l'IA de cet ordinateur (ADR-0094), dans un vrai processus séparé : les mêmes échanges que le
vrai (adresse, clé, flux, arrêt), sans modèle à télécharger. Lancé par ``serveur_de_test.py``."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


class Engine:
    def generate(self, messages, limit, temperature, emit) -> dict:
        from tests.e2e.serveur_de_test import DemoAdapter

        if "Facture d'eau" in messages[-1]["content"]:
            pieces = [w + " " for w in ["Il", "faut", "payer", "12", "500", "FCFA", "avant", "le", "14", "mars."]]
        else:
            asked = [SimpleNamespace(**m) for m in messages]
            pieces = DemoAdapter(0).chat(None, asked, SimpleNamespace(finish_reason=None, tokens_in=0, tokens_out=0))
        n = 0
        for n, piece in enumerate(pieces, start=1):  # noqa: B007
            time.sleep(0.08)
            if emit(piece) is False:
                break
        return {"prompt_tokens": 1, "completion_tokens": n, "finish_reason": "stop"}


def main() -> None:
    from urag_desktop.local_ai_server import make_server

    server = make_server(Engine(), os.environ["URAG_LOCAL_AI_KEY"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(json.dumps({"port": server.server_address[1]}), flush=True)
    sys.stdin.buffer.read()
    os._exit(0)


if __name__ == "__main__":
    main()
