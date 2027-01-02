# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Pendant une lecture, Ragoria passe derrière les autres logiciels ; une question le remet à égalité (ADR-0144)."""

from __future__ import annotations

import asyncio
import os
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from urag_desktop.discretion import DERRIERE, EGALITE, Discretion, Egalite, regler
from urag_worker import main


def test_derriere_pendant_la_lecture_seulement():
    vu: list[int] = []
    d = Discretion(vu.append)
    with d.lecture():
        assert vu == [DERRIERE]
        with d.lecture():  # deux lectures à la fois : la première finie ne rend pas la place trop tôt
            pass
        assert vu == [DERRIERE]
    assert vu == [DERRIERE, EGALITE]


def test_une_question_le_remet_a_egalite():
    vu: list[int] = []
    d = Discretion(vu.append)
    with d.demande():
        assert vu == []  # rien ne se lit : rien à changer
        with d.lecture():
            assert vu == []
    with d.lecture():
        with d.demande(), d.demande():
            assert vu == [DERRIERE, EGALITE]
        assert vu == [DERRIERE, EGALITE, DERRIERE]


def test_une_lecture_en_echec_rend_la_place():
    vu: list[int] = []
    d = Discretion(vu.append)
    with pytest.raises(OSError), d.lecture():
        raise OSError("fichier abîmé")
    assert vu == [DERRIERE, EGALITE]


@pytest.mark.parametrize(
    ("methode", "chemin", "attendu"),
    [
        ("POST", "/api/v1/chat", EGALITE),
        ("GET", "/api/v1/documents/1/page", EGALITE),
        ("GET", "/api/v1/notifications", DERRIERE),  # relève de l'écran : la personne est peut-être ailleurs
    ],
)
def test_les_demandes_de_la_personne(methode, chemin, attendu):
    classes, pendant = [EGALITE], []
    d = Discretion(classes.append)

    async def api(scope, receive, send):
        await asyncio.sleep(0)  # réponse écrite en plusieurs fois
        pendant.append(classes[-1])

    async def jouer():
        with d.lecture():
            await Egalite(api, d)({"type": "http", "method": methode, "path": chemin}, None, None)
            assert classes[-1] == DERRIERE

    asyncio.run(jouer())
    assert pendant == [attendu]
    assert classes[-1] == EGALITE


def test_l_api_demarre_et_s_arrete_au_travers():
    passes = []

    async def api(scope, receive, send):
        passes.append(scope["type"])

    asyncio.run(Egalite(api, Discretion(lambda _: None))({"type": "lifespan"}, None, None))
    assert passes == ["lifespan"]


@pytest.mark.parametrize("panne", [False, True])
def test_chaque_tache_est_entouree(monkeypatch, panne):
    """Le vrai preneur de tâches, sa base remplacée : la place est rendue, que la lecture réussisse ou non."""
    vu: list[object] = []
    w = main.Worker.__new__(main.Worker)
    w.around = Discretion(vu.append).lecture

    @contextmanager
    def rien(*_):
        yield None

    def lire(_job):
        vu.append("lit")
        if panne:
            raise ValueError("fichier abîmé")

    monkeypatch.setattr(main, "complete", lambda *_: None)
    monkeypatch.setattr(main, "fail", lambda *_: None)
    w.db, w._alive, w.handle = SimpleNamespace(org=rien), rien, lire
    w._say_trouble = w._give_up = lambda *_: None
    w._run(SimpleNamespace(org_id=1, id=2, kind="ingest_document", payload={}))
    assert vu == [DERRIERE, "lit", EGALITE]


@pytest.mark.skipif(os.name != "nt", reason="priorités de Windows")
def test_vraie_priorite_sous_windows():
    import ctypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetPriorityClass.argtypes = (ctypes.c_void_p,)
    d = Discretion(regler)
    with d.lecture():
        assert kernel.GetPriorityClass(kernel.GetCurrentProcess()) == DERRIERE
    assert kernel.GetPriorityClass(kernel.GetCurrentProcess()) == EGALITE


def test_des_fils_qui_se_croisent_finissent_a_egalite():
    vu: list[int] = []
    d = Discretion(vu.append)

    def travail():
        for _ in range(200):
            with d.lecture(), d.demande():
                pass

    fils = [threading.Thread(target=travail) for _ in range(6)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert not vu or vu[-1] == EGALITE
