# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Pendant une lecture, Ragoria passe derrière les autres logiciels et, si quelqu'un se sert de l'ordinateur, n'en garde
que la moitié ; une question lui rend toute la place (ADR-0144)."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from urag_desktop.discretion import (
    DERRIERE,
    EGALITE,
    MOITIE,
    Discretion,
    Egalite,
    Place,
    moitie_des_coeurs,
    quelqu_un,
    regler,
)
from urag_worker import main


def test_derriere_pendant_la_lecture_seulement():
    vu: list[Place] = []
    d = Discretion(vu.append)
    with d.lecture():
        assert vu == [DERRIERE]
        with d.lecture():  # deux lectures à la fois : la première finie ne rend pas la place trop tôt
            pass
        assert vu == [DERRIERE]
    assert vu == [DERRIERE, EGALITE]


def test_une_question_le_remet_a_egalite():
    vu: list[Place] = []
    d = Discretion(vu.append)
    with d.demande():
        assert vu == []  # rien ne se lit : rien à changer
        with d.lecture():
            assert vu == []
    with d.lecture():
        with d.demande(), d.demande():
            assert vu == [DERRIERE, EGALITE]
        assert vu == [DERRIERE, EGALITE, DERRIERE]


def _attendre(condition, secondes: float = 5.0) -> None:
    fin = time.monotonic() + secondes
    while not condition():
        assert time.monotonic() < fin
        time.sleep(0.005)


def test_la_moitie_des_coeurs_tant_que_quelqu_un_s_en_sert(monkeypatch):
    """La personne travaille, part déjeuner, revient : la lecture suit, sans attendre la fin du document."""
    monkeypatch.setattr(Discretion, "RELEVE_S", 0.01)
    vu: list[Place] = []
    la = [True]
    d = Discretion(vu.append, lambda: la[0])
    with d.lecture():
        assert vu == [MOITIE]  # dès la première page
        la[0] = False
        _attendre(lambda: vu[-1] == DERRIERE)
        la[0] = True
        _attendre(lambda: vu[-1] == MOITIE)
        with d.demande():
            assert vu[-1] == EGALITE  # elle attend une réponse : tout l'ordinateur y passe
            time.sleep(0.05)
            assert vu[-1] == EGALITE
        assert vu[-1] == MOITIE
    assert vu == [MOITIE, DERRIERE, MOITIE, EGALITE, MOITIE, EGALITE]


def test_la_presence_n_est_relevee_que_pendant_une_lecture(monkeypatch):
    monkeypatch.setattr(Discretion, "RELEVE_S", 0.01)
    releves = []
    d = Discretion(lambda _: None, lambda: releves.append(1) or False)
    time.sleep(0.05)
    assert releves == []
    with d.lecture():
        _attendre(lambda: len(releves) > 3)
    time.sleep(0.05)
    faits = len(releves)
    time.sleep(0.05)
    assert len(releves) == faits
    with d.lecture():  # la lecture suivante réveille la veille
        _attendre(lambda: len(releves) > faits + 2)


def test_une_presence_illisible_laisse_lire():
    vu: list[Place] = []

    def panne() -> bool:
        raise OSError("fonction absente de ce Windows")

    d = Discretion(vu.append, panne)
    for _ in range(2):
        with d.lecture():
            assert vu[-1] == DERRIERE
    assert vu[-1] == EGALITE


@pytest.mark.parametrize(
    ("tous", "attendu"),
    [
        (0b1, 0b1),  # un seul processeur : rien à partager
        (0b11, 0b10),
        (0b1111, 0b1100),  # deux cœurs, quatre fils : un cœur entier reste libre
        (0xFF, 0xF0),
        (0b111111, 0b111000),
        (0b10110000, 0b10000000),  # des processeurs que l'ordinateur garde pour lui
    ],
)
def test_la_moitie_laisse_des_coeurs_entiers(tous, attendu):
    assert moitie_des_coeurs(tous) == attendu


def test_une_lecture_en_echec_rend_la_place():
    vu: list[Place] = []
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
    masque = ctypes.c_size_t
    kernel.GetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.POINTER(masque), ctypes.POINTER(masque))

    def place() -> tuple[int, int, int]:
        ici, tous, nous = masque(), masque(), kernel.GetCurrentProcess()
        assert kernel.GetProcessAffinityMask(nous, ctypes.byref(ici), ctypes.byref(tous))
        return kernel.GetPriorityClass(nous), ici.value, tous.value

    priorite, tous, _ = place()
    assert priorite == EGALITE.priorite
    for servi, coeurs in ((False, tous), (True, moitie_des_coeurs(tous))):
        with Discretion(regler, lambda servi=servi: servi).lecture():
            assert place()[:2] == (DERRIERE.priorite, coeurs)
        assert place()[:2] == (EGALITE.priorite, tous)
    assert quelqu_un() in (True, False)


def test_des_fils_qui_se_croisent_finissent_a_egalite():
    vu: list[Place] = []
    d = Discretion(vu.append)

    def travail():
        for _ in range(200):
            with d.lecture(), d.demande():
                pass

    fils = [threading.Thread(target=travail) for _ in range(6)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert not vu or vu[-1] == EGALITE
