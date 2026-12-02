"""Test de fumée du mode Desktop (ADR-0033), sur les ressources de l'installateur.

    python -I tools/desktop_smoke.py RESSOURCES DONNEES [--models-from DOSSIER]

Lance le lanceur comme le fait la fenêtre Tauri (secret par variable d'environnement, événements
JSON sur la sortie standard), ouvre la session locale, vérifie l'interface et l'API, puis ferme
l'entrée standard et contrôle l'arrêt propre de PostgreSQL. Sortie 0 si tout est conforme.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path

import httpx


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows : jamais d'erreur d'encodage à l'affichage
        stream.reconfigure(encoding="utf-8", errors="replace")
    resources, data = Path(sys.argv[1]), Path(sys.argv[2])
    extra = sys.argv[3:]
    secret = secrets.token_urlsafe(32)
    python = resources / "python" / ("python.exe" if os.name == "nt" else "bin/python3")
    env = dict(os.environ, URAG_DESKTOP_SECRET=secret, PYTHONUTF8="1")
    proc = subprocess.Popen(  # noqa: S603
        [str(python), "-I", "-m", "urag_desktop", "serve", "--resources", str(resources), "--data", str(data), *extra],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, text=True, encoding="utf-8", errors="replace",
    )  # fmt: skip
    events: list[dict] = []
    ready = threading.Event()

    def read() -> None:
        try:
            _read()
        finally:
            ready.set()  # quoi qu'il arrive, ne jamais laisser le test attendre 30 min

    def _read() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            events.append(event)
            print("événement :", event, flush=True)
            if event.get("event") in ("ready", "error"):
                ready.set()
        events.append({"event": "error", "message": f"lanceur arrêté (code {proc.wait()})"})

    threading.Thread(target=read, daemon=True).start()
    if not ready.wait(1800):
        print("ÉCHEC : le lanceur n'est pas prêt après 30 min")
        proc.kill()
        return 1
    last = next(
        (e for e in events if e.get("event") in ("ready", "error")), {"event": "error", "message": "aucun événement"}
    )
    if last["event"] != "ready":
        print("ÉCHEC :", last)
        proc.kill()
        return 1
    url = last["url"]
    ok = True
    with httpx.Client(base_url=url, trust_env=False, timeout=60) as c:
        checks = []
        checks.append(
            (
                "secret refusé",
                c.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": "x"}).status_code == 403,
            )
        )
        code = c.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": secret}).json()["code"]
        checks.append(("session ouverte", c.get("/api/v1/desktop/session", params={"code": code}).status_code == 303))
        me = c.get("/api/v1/auth/me")
        checks.append(("compte local administrateur", me.status_code == 200 and "org_admin" in me.json()["roles"]))
        page = c.get("/")
        checks.append(("interface servie", page.status_code == 200 and '<div id="root">' in page.text))
        checks.append(
            (
                "espace « Mes documents »",
                any(s["name"] == "Mes documents" for s in c.get("/api/v1/spaces").json()["items"]),
            )
        )
        for name, passed in checks:
            print(("OK   " if passed else "ÉCHEC"), name)
            ok &= passed
    assert proc.stdin is not None
    proc.stdin.close()  # comme la fermeture de la fenêtre
    try:
        proc.wait(120)
    except subprocess.TimeoutExpired:
        print("ÉCHEC : arrêt trop long")
        proc.kill()
        return 1
    stopped = any(e.get("event") == "stopped" for e in events)
    clean = not (data / "pgdata" / "postmaster.pid").exists()
    print(("OK   " if stopped and clean else "ÉCHEC"), "arrêt propre (PostgreSQL arrêté)")
    return 0 if ok and stopped and clean else 1


if __name__ == "__main__":
    sys.exit(main())
