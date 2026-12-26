# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Se relever d'une panne (ADR-0095) : arrêts forcés, coupure de courant, index abîmé, base qui ne s'ouvre plus.

Rien n'est simulé : le lanceur tourne dans son propre processus, avec PostgreSQL et Qdrant, et on le tue.
"""

from __future__ import annotations

import errno
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

import httpx
import pytest
from test_desktop import PG_BIN, QDRANT, REPO, needs_binaries
from urag_desktop.doctor import StartupError, day, explain
from urag_desktop.launcher import index_dir
from urag_desktop.maintenance import dump_date, dumps
from urag_desktop.services import EMPTY_BASE, Postgres, local_zone, make_empty_base, process_name, put_aside

SECRET = "s" * 43
RUNNER = """
import signal, sys, threading
from pathlib import Path
from urag_core.embeddings import HashingEncoder
from urag_desktop.doctor import explain
from urag_desktop.launcher import Launcher, Resources, configure_logging
import urag_desktop.maintenance as m
data, pg, qdrant, database, restore = sys.argv[1:6]
configure_logging(Path(data))
m.Maintenance.__init__.__defaults__ = (0.5,)
launcher = Launcher(Path(data), Resources(Path(pg), Path(qdrant), None, Path(database)), "s" * 43,
                    restore=restore == "1", skip_models=True, encoder_override=HashingEncoder(1024))
try:
    launcher.start()
except Exception as e:
    import logging
    logging.getLogger("urag.desktop").exception("démarrage en échec")
    launcher.emit("error", **explain(e, Path(data)))
    launcher.stop()
    sys.exit(1)
sys.stdin.read()
launcher.stop()
"""


class Ragoria:
    """Une exécution de Ragoria, comme la lance la fenêtre."""

    def __init__(self, data: Path, papers: Path, restore: bool = False) -> None:
        self.data = data
        env = dict(os.environ, URAG_LOCAL_FILES_ALLOWED_ROOTS=str(papers), URAG_ONLINE_AI="0")
        self.proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-c", RUNNER, str(data), str(PG_BIN), str(QDRANT), str(REPO / "database"),
             str(int(restore))],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env,
        )  # fmt: skip
        self.events: list[dict] = []
        for line in self.proc.stdout:
            self.events.append(json.loads(line))
            if self.events[-1]["event"] in ("ready", "error"):
                break
        self.last = self.events[-1]
        if self.last["event"] == "ready":
            self.web = httpx.Client(base_url=self.last["url"], trust_env=False, timeout=30)
            code = self.web.post("/api/v1/desktop/handoff", headers={"X-Urag-Desktop-Secret": SECRET}).json()["code"]
            assert self.web.get("/api/v1/desktop/session", params={"code": code}).status_code == 303
            self.web.headers["Authorization"] = f"Bearer {self.web.post('/api/v1/auth/refresh').json()['access_token']}"

    def get(self, path: str) -> dict:
        r = self.web.get(f"/api/v1{path}")
        assert r.status_code == 200, r.text
        return r.json()

    def health(self, **expected) -> dict:
        """Attend que l'état de Ragoria soit celui attendu."""
        deadline = time.monotonic() + 40
        while True:
            state = self.get("/admin/entretien")
            seen = {"documents": state["documents"], "lost": state["index"]["lost"], "pending": state["pending"]}
            if all(seen[k] == v for k, v in expected.items()):
                return state
            assert time.monotonic() < deadline, state
            time.sleep(0.3)

    def pids(self) -> dict[str, int]:
        return {
            "postgres": int((self.data / "pgdata" / "postmaster.pid").read_text().split()[0]),
            "qdrant": int((self.data / "qdrant.pid").read_text().split()[0]),
        }

    def kill(self) -> None:
        self.proc.kill()
        self.proc.wait()

    def close(self) -> None:
        self.proc.stdin.close()
        self.proc.wait(60)


@needs_binaries
def test_aucune_panne_ne_perd_rien(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("initdb refuse de tourner en root (lancer en utilisateur normal)")
    data, papers = tmp_path / "donnees de Zoé", tmp_path / "papiers"
    papers.mkdir()
    for i, what in enumerate(("la facture d'eau", "le contrat de location", "la convocation à la mairie")):
        (papers / f"papier-{i}.txt").write_text(f"Voici {what}, à conserver dans le dossier de la maison.", "utf-8")

    # 1. Ragoria est tué net : la base et l'index restent seuls en marche. Le lancement suivant les reprend.
    r = Ragoria(data, papers)
    assert r.last["event"] == "ready", (r.events, (data / "logs" / "backend.log").read_text("utf-8")[-3000:])
    done = r.web.post("/api/v1/desktop/folders", json={"paths": [str(papers)]})
    assert done.status_code == 201 and len(done.json()["added"]) == 1, done.text
    assert r.web.post("/api/v1/desktop/folders", json={"paths": [str(papers)]}).json()["already"] == [str(papers)]
    r.health(documents=3, lost=0, pending=0)
    before = r.pids()
    r.kill()
    assert process_name(before["postgres"]) == "postgres" and process_name(before["qdrant"]) == "qdrant"

    r = Ragoria(data, papers)
    assert r.last["event"] == "ready"
    assert r.pids().keys() == before.keys() and not set(r.pids().values()) & set(before.values())
    assert process_name(before["postgres"]) == "" and process_name(before["qdrant"]) == ""
    r.health(documents=3, lost=0)

    # 2. Coupure de courant : tout s'arrête d'un coup, au même instant.
    pids = r.pids()
    r.kill()
    for pid in pids.values():
        os.kill(pid, signal.SIGKILL)
    time.sleep(1)
    r = Ragoria(data, papers)
    assert r.last["event"] == "ready"
    r.health(documents=3, lost=0)

    # 3. Des passages manquent à l'index : Ragoria le voit, et le répare sur demande.
    from qdrant_client import QdrantClient
    from urag_desktop import profile

    qdrant_port = int((data / "qdrant.pid").read_text().split()[1])
    key = profile.load(data / "profile.json").qdrant_api_key
    index = QdrantClient(url=f"http://127.0.0.1:{qdrant_port}", api_key=key,
                         https=False, trust_env=False)  # fmt: skip
    name = index.get_collections().collections[0].name
    some = index.scroll(name, limit=1)[0][0].id
    index.delete(name, points_selector=[some], wait=True)
    index.close()
    assert r.health(documents=3, lost=1)["index"] == {"available": True, "lost": 1, "restoring": 0}
    assert r.web.post("/api/v1/admin/entretien").json() == {"restored": 1, "retried": 0, "removed": 0}
    r.health(documents=3, lost=0, pending=0)

    # 4. Sauvegarde demandée à l'écran : faite dans la seconde, et vraiment sur le disque.
    assert r.web.post("/api/v1/admin/backup").status_code == 202
    deadline = time.monotonic() + 30
    while (last := r.get("/admin/backups")["items"][0])["status"] in ("requested", "running"):
        assert time.monotonic() < deadline, last
        time.sleep(0.3)
    assert last["status"] == "succeeded" and last["size_bytes"] > 1000
    assert r.get("/admin/entretien")["last_backup"] is not None
    r.close()
    assert dumps(data / "backups")

    # 5. Les fichiers de l'index sont illisibles : mis de côté, index refait à partir du texte déjà lu.
    for f in (data / "qdrant" / "storage").rglob("*.json"):
        f.write_bytes(b"\0" * 40)
    r = Ragoria(data, papers)
    assert r.last["event"] == "ready", r.events
    assert any("remet la recherche en état" in e.get("message", "") for e in r.events)
    r.health(documents=3, lost=0, pending=0)
    assert list(data.glob("qdrant-abime-*"))
    r.close()

    # 6. La base ne s'ouvre plus : l'écran le dit et propose la sauvegarde ; elle est remise en un geste.
    (data / "pgdata" / "global" / "pg_control").write_bytes(b"\0" * 8192)
    r = Ragoria(data, papers)
    today = day(dump_date(dumps(data / "backups")[-1]).astimezone())
    assert r.last["event"] == "error" and r.last["action"] == "restore"
    assert r.last["label"] == f"Remettre la sauvegarde du {today}"
    r.proc.wait(60)
    dumps(data / "backups")[-1].with_name("urag-29991231-235959.dump").write_bytes(b"pas une sauvegarde")
    r = Ragoria(data, papers, restore=True)  # la plus récente est abîmée : la précédente est utilisée
    assert r.last["event"] == "ready", r.events
    r.health(documents=3, lost=0, pending=0)
    assert list(data.glob("pgdata-abimee-*")) and not (data / "pgdata.restauration").exists()
    assert r.web.post("/api/v1/admin/backup").status_code == 202  # aucune ancienne demande ne bloque
    r.close()
    assert not (data / "pgdata" / "postmaster.pid").exists() and not (data / "qdrant.pid").exists()


@needs_binaries
def test_jamais_arreter_le_serveur_d_un_autre(tmp_path):
    """Le numéro laissé par notre base a été repris par un autre programme : on n'y touche pas."""
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])  # noqa: S603
    try:
        pg = Postgres(PG_BIN, tmp_path / "pgdata", tmp_path / "pg.log")
        pg.data.mkdir()
        (pg.data / "postmaster.pid").write_text(f"{other.pid}\n{pg.data}\n1766\n1\n\n127.0.0.1\n")
        assert pg.release("x") == "cleared" and not (pg.data / "postmaster.pid").exists()
        assert other.poll() is None
        (pg.data / "postmaster.pid").write_text("999999999\n")  # plus rien : PostgreSQL décide lui-même
        assert pg.release("x") is None and (pg.data / "postmaster.pid").exists()
    finally:
        other.kill()


@needs_binaries
def test_base_du_store_sans_initdb_ni_pg_ctl(tmp_path):
    """Dans un paquet du Store, cmd.exe ne peut pas ouvrir nos programmes : base livrée, serveur lancé directement."""
    if os.geteuid() == 0:
        pytest.skip("initdb refuse de tourner en root (lancer en utilisateur normal)")
    livre = tmp_path / "pgsql" / "bin"
    livre.mkdir(parents=True)
    for name in ("postgres", "pg_ctl", "pg_isready"):  # pas d'initdb : la preuve qu'il ne sert plus
        (livre / name).write_text(f'#!/bin/sh\nexec "{PG_BIN / name}" "$@"\n')
        (livre / name).chmod(0o755)
    make_empty_base(PG_BIN, livre.parent / EMPTY_BASE)
    pg = Postgres(livre, tmp_path / "pgdata", tmp_path / "pg.log")
    assert not pg.direct  # hors du Store, rien ne change
    pg.direct = True
    pg.init("secret d'essai")
    pg.start()
    try:
        assert pg._is_ours(pg.data / "postmaster.pid", "secret d'essai")
        assert not pg._is_ours(pg.data / "postmaster.pid", "autre", patience=2)
        assert "secret" not in pg.log_file.read_text("utf-8")
        double = Postgres(livre, pg.data, tmp_path / "double.log")
        double.direct = True
        with pytest.raises(RuntimeError, match="postgres a échoué"):  # dit tout de suite, sans attendre la fin du délai
            double.start(timeout=20)
    finally:
        pg.stop()
    assert not (pg.data / "postmaster.pid").exists()


@needs_binaries
@pytest.mark.parametrize(("heures", "attendu"), [(1, "01:00"), (0, "00:00"), (-3.5, "-03:30"), (5.75, "05:45")])
def test_heure_de_l_ordinateur_comprise_par_postgresql(tmp_path, monkeypatch, heures, attendu):
    if os.geteuid() == 0:
        pytest.skip("initdb refuse de tourner en root (lancer en utilisateur normal)")
    import psycopg

    zone = local_zone(datetime(2026, 12, 26, tzinfo=timezone(timedelta(hours=heures))))
    monkeypatch.setattr("urag_desktop.services.local_zone", lambda: zone)
    pg = Postgres(PG_BIN, tmp_path / "pgdata", tmp_path / "pg.log")
    pg.init("x")
    pg.direct = True
    pg.start()
    try:
        with psycopg.connect(host="127.0.0.1", port=pg.port, user="postgres", password="x", dbname="postgres") as c:
            lu = c.execute("SELECT (now() AT TIME ZONE current_setting('timezone')) - (now() AT TIME ZONE 'UTC')")
            assert lu.fetchone()[0] == timedelta(hours=heures), attendu
    finally:
        pg.stop()


def test_chemins_de_l_index_sous_la_limite_de_windows(monkeypatch):
    """170 caractères mesurés sous le dossier de stockage (Qdrant 1.15.4), pour 260 permis par Windows."""
    base = f"C:\\Users\\{'x' * 20}\\AppData\\Local"  # 20 caractères : le plus long nom de compte de Windows
    monkeypatch.setenv("LOCALAPPDATA", base)
    paquet = PureWindowsPath(base) / "Packages/Archivexa.Ragoria_815srw57vmw3w/LocalState/Ragoria"
    assert len(str(paquet / "qdrant/storage")) + 170 > 259  # le défaut constaté
    court = PureWindowsPath(str(index_dir(Path("donnees"), store=True)).replace("/", "\\")) / "storage"
    assert len(str(court)) + 170 < 259
    assert index_dir(Path("donnees"), store=False) == Path("donnees/qdrant")


def test_un_seul_dossier_mis_de_cote(tmp_path):
    folder = tmp_path / "qdrant"
    for old in ("qdrant-abime-20200101-000000", "qdrant-abime-20210101-000000", "qdrant-autre"):
        (tmp_path / old).mkdir()
    folder.mkdir()
    kept = put_aside(folder, "abime")
    assert {p.name for p in tmp_path.iterdir()} == {kept.name, "qdrant-autre"}


def test_messages_lisibles(tmp_path):
    def said(e: BaseException) -> str:
        return str(explain(e, tmp_path)["message"])

    try:
        try:
            raise OSError(errno.ENOSPC, "No space left on device")
        except OSError as e:
            raise RuntimeError("initdb a échoué (1)") from e
    except RuntimeError as e:
        assert said(e).startswith("Le disque est plein.")
    assert "antivirus" in said(FileNotFoundError("binaire Qdrant introuvable : C:\\x"))
    assert "prend trop de temps" in said(TimeoutError("Qdrant ne répond pas"))
    refus = "Execution of PostgreSQL by a user with administrative permissions is not permitted."
    assert "administrateur" in said(RuntimeError(f"postgres a échoué (1) : {refus}"))
    assert "initdb" not in said(RuntimeError("initdb a échoué (1) : FATAL"))
    assert explain(StartupError("Expliqué", "restore", "Remettre"), tmp_path) == {
        "message": "Expliqué", "action": "restore", "label": "Remettre",
    }  # fmt: skip
    assert day(datetime(2026, 12, 1, tzinfo=UTC)) == "1er décembre"
