# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une mise à jour garde tout, et change tout le programme (ADR-0141). Essai fait sous Windows, avec la version que les
clients ont aujourd'hui.

    python -I tools/desktop_maj.py marquer DONNEES
    python -I tools/desktop_maj.py verifier DONNEES RESSOURCES INSTALLATION

``marquer`` laisse une trace dans la base de la version installée, Ragoria ouvert. ``verifier``, après la mise à jour :
la trace est là, la base a le schéma de la nouvelle version, une copie a été faite avant, et aucun fichier de l'ancienne
version ne reste à la place d'un nouveau.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import psycopg
from urag_desktop import profile

TRACE = "Écrit avant la mise à jour"


def base(data: Path) -> psycopg.Connection:
    """La base du Ragoria ouvert : son port est écrit dans son dossier, son mot de passe dans le profil."""
    port = int((data / "pgdata" / "postmaster.pid").read_text("utf-8", "replace").splitlines()[3])
    secrets = profile.load(data / "profile.json")
    assert secrets is not None
    return psycopg.connect(
        host="127.0.0.1", port=port, dbname="urag", user="postgres", password=secrets.pg_superuser_password
    )


def marquer(data: Path) -> None:
    with base(data) as conn:
        conn.execute(
            "INSERT INTO conversations (org_id, user_id, title) SELECT org_id, id, %s FROM users LIMIT 1", (TRACE,)
        )
        print("version de la base :", conn.execute("SELECT version_num FROM alembic_version").fetchone()[0])


def dernier_schema(resources: Path) -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config()
    cfg.set_main_option("script_location", str(resources / "database" / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head() or ""


def empreinte(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pareil(source: Path, target: Path) -> bool:
    if not target.is_file() or target.stat().st_size != source.stat().st_size:
        return False
    return source.stat().st_size > 20_000_000 or empreinte(target) == empreinte(source)


def differents(resources: Path, installed: Path) -> list[str]:
    """Fichiers livrés avec la nouvelle version, absents ou autres là où elle est installée."""
    names = (f.relative_to(resources) for f in resources.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    return [str(name) for name in names if not pareil(resources / name, installed / name)]


def verifier(data: Path, resources: Path, installed: Path) -> None:
    wrong = []
    with base(data) as conn:
        kept = conn.execute("SELECT count(*) FROM conversations WHERE title = %s", (TRACE,)).fetchone()[0]
        organisations = conn.execute("SELECT count(*) FROM organizations").fetchone()[0]
        schema = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    head = dernier_schema(resources)
    copies = list((data / "backups").glob("*.dump"))
    others = differents(resources, installed)
    for passed, what in (
        (kept == 1 and organisations == 1, f"ce qui était écrit est toujours là ({kept}, {organisations} espace)"),
        (schema == head, f"la base a le schéma de la nouvelle version ({schema}, attendu {head})"),
        (bool(copies), f"une copie de la base a été faite avant ({len(copies)})"),
        (not others, f"tous les fichiers sont ceux de la nouvelle version ({len(others)} autres : {others[:8]})"),
    ):
        print("OK   " if passed else "ÉCHEC", what, flush=True)
        if not passed:
            wrong.append(what)
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    action, *paths = sys.argv[1:]
    {"marquer": marquer, "verifier": verifier}[action](*map(Path, paths))
