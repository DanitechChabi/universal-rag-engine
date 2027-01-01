# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Essai réel de l'IA de cet ordinateur (ADR-0094) : vrai téléchargement, vrai moteur, vraie question.

    uv run --with openvino-genai==2026.5.1.0 python tools/essai_ia_locale.py DOSSIER [legere|precise]

Rejoue ce que fait l'application Windows quand on touche « Installer » : téléchargement vérifié (repris
s'il a été interrompu), question d'essai, vitesse mesurée, mise au repos, réveil, retrait de la mémoire.
Le dossier est gardé : relancer l'essai ne retélécharge rien. Sortie 0 si tout est conforme.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx
from urag_desktop import local_ai


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not local_ai.engine_available():
        print("ÉCHEC : moteur OpenVINO GenAI absent de cet environnement")
        return 1
    folder = Path(sys.argv[1]) / "ia-locale"
    wanted = sys.argv[2] if len(sys.argv) > 2 else local_ai.CHOICES[0].id
    activated: list[str | None] = []
    ai = local_ai.LocalAI(folder, on_change=lambda c: activated.append(c.id if c else None), idle_s=8)
    memory = ai.status()["memory"] / local_ai.GO
    print(f"mémoire de l'ordinateur : {memory:.1f} Go ; conseillé : {ai.status()['recommended']}")
    try:
        ai.install(wanted)
        seen = None
        while (s := ai.status())["state"] not in ("ready", "error"):
            if (now := (s["state"], int(s["pct"] or 0) // 10)) != seen:
                seen = now
                print(s["state"], f"{s['pct'] or 0:.0f} %", flush=True)
            time.sleep(0.5)
        if s["state"] == "error":
            print("ÉCHEC :", s["message"])
            return 1
        print(f"OK    question d'essai réussie, {s['speed']} mots par seconde ; activé : {activated}")

        deadline = time.monotonic() + 60
        while ai.status()["running"] and time.monotonic() < deadline:
            time.sleep(0.5)
        rested = not ai.status()["running"]
        print("OK   " if rested else "ÉCHEC", "mise au repos après un temps sans question")

        start = time.monotonic()
        url, key = ai.acquire()
        try:
            r = httpx.get(f"{url}/models", headers={"authorization": f"Bearer {key}"}, trust_env=False)
            closed = httpx.get(f"{url}/models", trust_env=False).status_code == 401
        finally:
            ai.release()
        awake = r.status_code == 200
        print("OK   " if awake else "ÉCHEC", f"réveil en {time.monotonic() - start:.1f} s")
        print("OK   " if closed else "ÉCHEC", "refusé sans la clé du poste")
        return 0 if rested and awake and closed else 1
    finally:
        ai.close()


if __name__ == "__main__":
    sys.exit(main())
