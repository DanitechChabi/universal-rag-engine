# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Une mise à jour garde tout, change tout le programme, et les documents répondent toujours (ADR-0141, ADR-0142).
Essai fait sous Windows, avec la version que les clients ont aujourd'hui.

    python -I tools/desktop_maj.py vivre RESSOURCES DONNEES PAPIERS
    python -I tools/desktop_maj.py marquer DONNEES
    python -I tools/desktop_maj.py verifier DONNEES RESSOURCES INSTALLATION
    python -I tools/desktop_maj.py relire RESSOURCES DONNEES

``vivre``, avec le programme de la version installée : une personne fait lire un dossier, dépose un papier et cherche.
``marquer`` laisse une trace dans sa base, Ragoria ouvert. ``verifier``, après la mise à jour : la trace est là, la base
a le schéma de la nouvelle version, une copie a été faite avant, et aucun fichier de l'ancienne version ne reste à la
place d'un nouveau. ``relire``, avec le nouveau programme : chaque document est toujours là, aucun n'est en échec, et
ceux que l'ancienne version lisait mal sont maintenant lus en entier.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import psycopg
from urag_desktop import profile

sys.path.insert(0, str(Path(__file__).resolve().parent))  # « python -I » n'y met pas le dossier de ce fichier
from desktop_smoke import App, check, results  # noqa: E402

TRACE = "Écrit avant la mise à jour"


def papiers(folder: Path) -> int:
    """Ce qu'on trouve chez un client. La 0.4.0 lisait mal les deux derniers : des montants à virgule dans un tableau,
    un texte ajouté en suivi des modifications."""
    from docx import Document
    from docx.oxml import parse_xml

    folder.mkdir(parents=True)  # un dossier neuf : ceux d'un autre essai fausseraient le compte
    (folder / "bail.txt").write_text("Contrat de location. Le loyer mensuel est de 85 000 FCFA, payable le 5.", "utf-8")
    (folder / "redevances.csv").write_text("Étal;Redevance\nZinsou;1200,50\nAssou;980,75\n", "utf-8")
    letter = Document()
    letter.add_paragraph("La gratification du stage est de ")._p.append(
        parse_xml(
            '<w:ins xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1" w:author="Zoé" '
            'w:date="2026-12-01T00:00:00Z"><w:r><w:t>45 000 FCFA par mois</w:t></w:r></w:ins>'
        )
    )
    letter.save(str(folder / "convention de stage.docx"))
    return 3


def found(app: App, question: str) -> str:
    hits = app.call("POST", "/search", json={"query": question}).json()
    return json.dumps(hits.get("items") or hits.get("passages") or [], ensure_ascii=False)


def vivre(resources: Path, data: Path, folder: Path) -> None:
    there = papiers(folder)
    app = App(resources, data, [])
    check("session ouverte", app.login() == 303)
    app.call("POST", "/desktop/folders", json={"paths": [str(folder)]})
    receipt = "Reçu de 15 000 FCFA pour la cotisation de mars.".encode()
    app.call("POST", "/me/documents", params={"name": "reçu de mars.txt"}, content=receipt)
    state = app.health(documents=there + 1)
    check("papiers lus par la version en ligne", state["documents"] == there + 1, state)
    check("elle répond", "85 000" in found(app, "Combien coûte le loyer chaque mois ?"))
    check("arrêt propre", app.close())


def relire(resources: Path, data: Path) -> None:
    app = App(resources, data, [])
    check("session ouverte", app.login() == 303)
    for source in app.call("GET", "/sources").json()["items"]:
        app.call("POST", f"/sources/{source['id']}/sync", json={"mode": "full"})
    amount, wage = "Quelle est la redevance de Zinsou ?", "Quelle est la gratification du stage ?"
    better = app.wait(
        "/admin/entretien", lambda _: "1200,50" in found(app, amount) and "45 000" in found(app, wage), 300
    )
    state = app.health(documents=4)
    check("quatre documents, aucun en échec", state["documents"] == 4 and not state["failed"]["count"], better)
    for question, answer in (
        ("Combien coûte le loyer chaque mois ?", "85 000"),
        ("cotisation de mars", "15 000"),
        (amount, "1200,50"),
        (wage, "45 000"),
    ):
        seen = found(app, question)
        check(f"« {question} » : {answer}", answer in seen, seen[:400])
    check("ce qui a changé est annoncé", bool(app.call("GET", "/mises-a-jour").json()["nouveautes"]))
    check("arrêt propre", app.close())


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
        # Un client ne met pas à jour le jour même : sans cela, rien ne lui serait dit de ce qui a changé.
        conn.execute("UPDATE organizations SET created_at = now() - interval '9 days'")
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
    {"vivre": vivre, "marquer": marquer, "verifier": verifier, "relire": relire}[action](*map(Path, paths))
    sys.exit(0 if all(results) else 1)
