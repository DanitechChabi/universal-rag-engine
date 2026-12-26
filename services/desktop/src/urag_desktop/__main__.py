# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""``python -m urag_desktop serve`` : démarre les services et attend la fermeture de l'entrée standard.

Le secret de démarrage est lu dans la variable ``URAG_DESKTOP_SECRET`` (jamais en argument :
il serait visible dans la liste des processus).
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
from pathlib import Path

from .doctor import explain
from .launcher import Launcher, Resources, configure_logging, default_data_dir


def _watch_stdin(launcher: Launcher, done: threading.Event) -> None:
    try:
        while sys.stdin.readline():
            pass  # aucune commande : seule la fermeture compte
    except (OSError, ValueError):
        pass
    done.set()


def chemin_simple(texte: str) -> Path:
    """Retire le préfixe Windows « \\\\?\\ » (chemin étendu) : PostgreSQL ne le comprend pas
    (initdb ne retrouve plus postgres.exe à côté de lui)."""
    if texte.startswith("\\\\?\\UNC\\"):
        texte = "\\\\" + texte[8:]
    elif texte.startswith("\\\\?\\"):
        texte = texte[4:]
    return Path(texte)


def serve(args) -> int:
    for stream in (sys.stdout, sys.stderr):  # -I ignore PYTHONUTF8 : sortie forcée en UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    data = chemin_simple(args.data) if args.data else default_data_dir()
    configure_logging(data)
    secret = os.environ.pop("URAG_DESKTOP_SECRET", "")
    if len(secret) < 32:
        print('{"event": "error", "message": "secret de d\\u00e9marrage absent ou trop court"}', flush=True)
        return 2
    launcher = Launcher(data, Resources.locate(chemin_simple(args.resources) if args.resources else None), secret,
                        models_from=chemin_simple(args.models_from) if args.models_from else None,
                        restore=args.restore)  # fmt: skip
    done = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: done.set())
    try:
        launcher.start()
    except Exception as e:  # noqa: BLE001 - signalé à la fenêtre, puis arrêt propre
        import logging

        logging.getLogger("urag.desktop").exception("démarrage en échec")
        launcher.emit("error", **explain(e, data))
        launcher.stop()
        return 1
    threading.Thread(target=_watch_stdin, args=(launcher, done), daemon=True).start()
    while not done.wait(1):
        if launcher.server is not None and launcher.threads and not launcher.threads[0].is_alive():
            launcher.emit("error", message="Ragoria s'est arrêté de façon inattendue.")
            break
    launcher.stop()
    return 0


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="urag-desktop")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("serve", help="démarrer les services du mode Desktop")
    s.add_argument("--data", help="dossier des données (défaut : %%LOCALAPPDATA%%\\app.ragoria.desktop)")
    s.add_argument("--resources", help="dossier des ressources de l'installateur (pgsql, qdrant, web, database)")
    s.add_argument(
        "--models-from",
        default=os.environ.get("URAG_DESKTOP_MODELS_FROM"),
        help="copie locale des modèles (édition hors ligne ; ou URAG_DESKTOP_MODELS_FROM)",
    )
    s.add_argument("--restore", action="store_true", help="repartir de la dernière sauvegarde de la base")
    s.set_defaults(func=serve)
    args = p.parse_args(argv)
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
