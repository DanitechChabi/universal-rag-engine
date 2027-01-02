# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixtures importées
"""Sur batterie (ADR-0151) : ce qui est court se lit, ce qui est long attend le courant, et l'écran le dit."""

from __future__ import annotations

import pytest
import urag_core.ingestion as ingestion
from urag_core.jobs import DEEP
from urag_desktop.courant import Courant, Releve

from tests.integration.test_mes_documents import _send, _user
from tests.integration.test_phase1 import env, search  # noqa: F401
from tests.integration.test_premier_jour import (  # noqa: F401
    _ask_sync,
    _at_once,
    _doc,
    _in_index,
    _indexing,
    _job,
    _kept,
    scan,
    scanner,
)

pytestmark = pytest.mark.integration
PLUGGED, ON_BATTERY = Releve(True, 80), Releve(False, 63)


@pytest.fixture
def power(env, monkeypatch):
    """Le câble : on le débranche et on le rebranche."""
    cable = [PLUGGED]
    courant = Courant(lambda: cable[0])
    monkeypatch.setattr(env["state"], "courant", courant)
    monkeypatch.setattr(env["worker"], "saving", courant.a_garder)
    return cable


def _with(worker, env):
    worker.saving = env["state"].courant.a_garder
    return worker


def test_les_mots_d_abord_le_reste_attend_le_courant(env, power, scanner):
    (env["corpus"] / "a_note.txt").write_text("La clé du hangar de Sèmè est chez le gardien.", "utf-8")
    scan(env["corpus"] / "registre.pdf", 4)
    scan(env["corpus"] / "recu.pdf", 2)
    worker, engine = scanner()
    _with(worker, env)
    power[0] = ON_BATTERY
    _ask_sync(env)
    worker.run_until_idle()
    note, long_scan, short = _doc(env, "a_note.txt"), _doc(env, "registre.pdf"), _doc(env, "recu.pdf")
    # Les documents courts répondent déjà, par leurs mots ; le long scan n'est même pas commencé.
    assert (
        note.status == short.status == "indexed" and search(env, "bob", "clé du hangar de Sèmè")[0]["title"] == "a_note"
    )
    assert sorted(engine.read) == [1, 2] and _in_index(env, note.version) == 0
    job = _job(env, long_scan.id)
    assert (job.status, job.priority, job.attempts) == ("queued", DEEP, 0) and _kept(env, "registre.pdf") == 0
    # L'écran n'annonce rien en cours : il dit ce qui attend, et pourquoi.
    now = _indexing(env)
    assert now["battery"] == {"charge": 63, "low": False, "waiting": 3}
    assert (now["active"], now["queued"], now["refining"]) == (False, 0, 0)
    assert _indexing(env, "carol")["battery"] is None  # elle ne voit pas ces documents : rien à lui dire
    assert worker.run_once() == 0  # il attend sans tourner à vide

    power[0] = PLUGGED
    assert _indexing(env)["battery"] is None and _indexing(env)["queued"] == 1
    worker.run_until_idle()
    done = _doc(env, "registre.pdf")
    assert done.status == "indexed" and _in_index(env, note.version) == note.chunks
    assert _in_index(env, done.version) == done.chunks


def test_le_courant_coupe_pendant_un_long_scan(env, power, scanner):
    scan(env["corpus"] / "cadastre.pdf", 6)

    def unplug():
        power[0] = ON_BATTERY

    worker, engine = scanner({3: unplug})
    _with(worker, env)
    _ask_sync(env)
    worker.run_until_idle()  # seul dans la file, il est parti en rang ordinaire
    job = _job(env, _doc(env, "cadastre.pdf").id)
    assert (job.status, job.priority, job.attempts) == ("queued", DEEP, 0)
    assert engine.read == [1, 2, 3] and _kept(env, "cadastre.pdf") == 3
    assert _indexing(env)["battery"]["waiting"] == 1
    power[0] = PLUGGED
    worker.run_until_idle()
    assert engine.read == [1, 2, 3, 4, 5, 6]  # reprise à la page suivante, rien de relu
    assert _doc(env, "cadastre.pdf").status == "indexed"


def test_le_courant_coupe_pendant_l_etude_du_sens(env, power, monkeypatch):
    monkeypatch.setattr(ingestion, "SLICE", 2)
    parts = [f"Article {n}. Le locataire du lot {n} entretient sa toiture. " + "Il paie. " * 90 for n in range(1, 9)]
    (env["corpus"] / "bail_type.txt").write_text("\n\n".join(parts), "utf-8")
    encoder, sizes = env["worker"].ingestion.encoder, []
    real = type(encoder).encode

    def encode(self, texts):
        sizes.append(len(texts))
        if len(sizes) == 2:
            power[0] = ON_BATTERY
        return real(self, texts)

    monkeypatch.setattr(type(encoder), "encode", encode)
    _ask_sync(env)
    env["worker"].run_until_idle()
    doc = _doc(env, "bail_type.txt")
    assert doc.chunks >= 6 and _in_index(env, doc.version) == 4  # les deux tranches calculées sont gardées
    power[0] = PLUGGED
    env["worker"].run_until_idle()
    assert _in_index(env, doc.version) == doc.chunks and sum(sizes) == doc.chunks


def test_ce_que_la_personne_vient_d_ajouter_n_attend_pas(env, power, monkeypatch, tmp_path):
    c = env["client"]
    _, fifa = _user(env, "Fifa")
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    settings = {"enabled": True, "max_documents": 3, "max_size_mb": 1}
    assert c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"], json=settings).status_code == 204
    power[0] = Releve(False, 9)  # même la réserve entamée : elle attend ce document-là
    assert _send(env, fifa, "Mon devis.txt", b"Devis de la toiture : 85 000 FCFA.").status_code == 201
    env["worker"].run_until_idle()
    mine = _doc(env, "Mon devis.txt")
    assert mine.status == "indexed" and _in_index(env, mine.version) == mine.chunks


def test_etudier_quand_meme(env, power):
    (env["corpus"] / "note.txt").write_text("Le puits de Ouinhi a été curé en mars.", "utf-8")
    power[0] = ON_BATTERY
    _ask_sync(env)
    env["worker"].run_until_idle()
    note, c = _doc(env, "note.txt"), env["client"]
    assert _in_index(env, note.version) == 0 and _indexing(env)["battery"]["waiting"] == 1
    assert c.post("/api/v1/indexing/battery", headers=env["bob"]).status_code == 403
    now = c.post("/api/v1/indexing/battery", headers=env["admin_a"])
    assert now.status_code == 200 and now.json()["battery"] is None and now.json()["refining"] == 1
    env["worker"].run_until_idle()
    assert _in_index(env, note.version) == note.chunks
    env["state"].courant = None  # un serveur : rien à garder, rien à décider
    assert c.post("/api/v1/indexing/battery", headers=env["admin_a"]).status_code == 404
    assert _indexing(env)["battery"] is None
