# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Gardien de l'application de bureau (ADR-0122) : l'index ou la base arrêtés en cours d'usage repartent seuls."""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from urag_desktop.launcher import Launcher
from urag_desktop.services import Qdrant, free_port, kill_process


class _Fake:
    """Base ou index de démonstration : note les relances et l'adresse demandée."""

    def __init__(self) -> None:
        self.port, self.up, self.started, self.stopped = 5000, True, [], 0

    running = property(lambda self: self.up)

    def answers(self) -> bool:
        return self.up

    def release(self, _password: str) -> None:
        pass

    def start(self, port: int = 0) -> None:
        self.started.append(port)
        self.up = self.revives

    def stop(self) -> None:
        self.stopped += 1

    revives = True


@pytest.fixture
def watched(tmp_path):
    launcher = Launcher(tmp_path, SimpleNamespace(pg_bin=tmp_path), "secret")
    launcher.WATCH_S = 0.01
    launcher.pg, launcher.qdrant = _Fake(), _Fake()
    thread = threading.Thread(target=launcher._watch, args=(SimpleNamespace(pg_superuser_password="x"),), daemon=True)
    yield launcher, thread
    launcher.stopping.set()
    thread.join(5)
    assert not thread.is_alive()


def _until(ready, seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.01)
    return False


def test_relances_a_la_meme_adresse(watched):
    launcher, thread = watched
    thread.start()
    launcher.qdrant.up = False
    assert _until(lambda: launcher.qdrant.up)
    launcher.pg.up = False
    assert _until(lambda: launcher.pg.up)
    assert launcher.qdrant.started == [5000] and launcher.pg.started == [5000]


def test_jamais_sans_fin(watched):
    launcher, thread = watched
    launcher.qdrant.up = launcher.qdrant.revives = False
    thread.start()
    assert _until(lambda: len(launcher.qdrant.started) == launcher.RESCUES)
    time.sleep(0.2)
    assert len(launcher.qdrant.started) == launcher.RESCUES


def test_rien_ne_reste_en_marche_apres_la_fermeture(watched):
    launcher, thread = watched

    def closing(port: int = 0) -> None:
        launcher.stopping.set()  # Ragoria se ferme pendant la relance

    launcher.qdrant.up, launcher.qdrant.start = False, closing
    thread.start()
    thread.join(5)
    assert launcher.qdrant.stopped == 1 and launcher.pg.stopped == 1


def test_vrai_index_tue_puis_relance(tmp_path):
    exe = os.environ.get("URAG_QDRANT_EXE") or shutil.which("qdrant")
    if not exe:
        pytest.skip("qdrant absent")
    index = Qdrant(Path(exe), tmp_path / "q", "cle-d-essai", tmp_path / "q.log")
    index.start()
    try:
        port = index.port
        kill_process(index.proc.pid)
        index.proc.wait(10)
        assert not index.running
        index.start(port=port)
        assert index.running and index.port == port and port != free_port()
    finally:
        index.stop()
