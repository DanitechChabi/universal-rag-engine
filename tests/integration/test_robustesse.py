# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Robustesse du moteur (ADR-0120) : coupures, tâches longues, document qui fait planter la lecture, droits et
version qui changent ensemble, organisations servies à tour de rôle."""

from __future__ import annotations

import json
import time
import uuid

import pytest
from qdrant_client import models as qm
from sqlalchemy import text as sql
from sqlalchemy.exc import OperationalError
from urag_core.jobs import ask_sync, enqueue, requeue_stale, take

from tests.integration.test_phase3 import env, log, sync  # noqa: F401 - pile simulée, propre à ce module

pytestmark = pytest.mark.integration


def _db(env):  # noqa: F811
    return env["worker"].db


@pytest.fixture(scope="module")
def ready(env):  # noqa: F811
    sync(env)
    return {**env, "org_id": uuid.UUID(str(env["org"]["org_id"]))}


def _doc(ready, external_id):
    with _db(ready).org(ready["org_id"]) as conn:
        return conn.execute(
            sql("SELECT id, status::text AS status, status_detail, access_keys FROM documents WHERE external_id = :x"),
            {"x": external_id},
        ).one()


def _index_keys(ready, document_id) -> list[set[str]]:
    ingestion = ready["worker"].ingestion
    with _db(ready).org(ready["org_id"]) as conn:
        collection = ingestion.profile(conn).collection
    points, _ = ingestion.vectors.client.scroll(
        collection,
        scroll_filter=qm.Filter(
            must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=str(document_id)))]
        ),
        with_payload=True,
        limit=50,
    )
    return [set(p.payload["access_keys"]) for p in points]


def test_droits_et_version_changes_ensemble_atteignent_l_index(ready):
    """Une GED crée une nouvelle version quand on change les droits : même contenu, autres droits."""
    d = next(d for d in ready["vault"]["documents"] if d["id"] == "102")
    before = _doc(ready, "102")
    d["acl"], d["version"] = [{"group": "7"}], 2
    log(ready, "upsert", "102")
    sync(ready)
    after = _doc(ready, "102")
    assert set(after.access_keys) != set(before.access_keys) and after.status == "indexed"
    keys = _index_keys(ready, after.id)
    assert keys and all(k == set(after.access_keys) for k in keys)


def test_coupure_pendant_la_lecture_reessayee(ready):
    ready["vault"]["documents"].append(
        {"id": "201", "title": "coupure", "filename": "coupure.txt", "text": "Lu au second essai.",
         "acl": [{"group": "7"}]}
    )  # fmt: skip
    ready["vault"]["transient_errors"] = ["201"]
    log(ready, "upsert", "201")
    sync(ready)
    doc = _doc(ready, "201")
    assert doc.status == "pending" and "nouvel essai" in doc.status_detail
    with _db(ready).org(ready["org_id"]) as conn:
        job = conn.execute(sql("SELECT status::text AS s, run_after > now() AS later FROM jobs WHERE dedup_key = :d"),
                           {"d": f"ingest:{doc.id}"}).one()  # fmt: skip
        assert job.s == "queued" and job.later
        conn.execute(sql("UPDATE jobs SET run_after = now() WHERE dedup_key = :d"), {"d": f"ingest:{doc.id}"})
    ready["vault"]["transient_errors"] = []
    ready["path"].write_text(json.dumps(ready["vault"]), encoding="utf-8")
    ready["worker"].run_until_idle()
    assert _doc(ready, "201").status == "indexed"


def test_coupure_qui_dure_le_document_finit_en_echec(ready):
    """Un document jamais lu le dit ; un document déjà lu et inchangé, lui, continue de répondre (ADR-0142)."""
    ready["vault"]["documents"].append(
        {"id": "202", "title": "longue", "filename": "longue.txt", "text": "Jamais lu.", "acl": [{"group": "7"}]}
    )
    ready["vault"]["transient_errors"] = ["101", "202"]
    log(ready, "upsert", "202")
    sync(ready)
    new, known = _doc(ready, "202"), _doc(ready, "101")
    with _db(ready).org(ready["org_id"]) as conn:
        enqueue(conn, ready["org_id"], "ingest_document", {"document_id": str(known.id)}, max_attempts=1)
        conn.execute(
            sql("UPDATE jobs SET run_after = now(), max_attempts = attempts + 1 WHERE dedup_key = :d"),
            {"d": f"ingest:{new.id}"},
        )
    ready["worker"].run_until_idle()
    assert _doc(ready, "202").status == "failed" and _doc(ready, "101").status == "indexed"
    ready["vault"]["transient_errors"] = []
    ready["path"].write_text(json.dumps(ready["vault"]), encoding="utf-8")
    ready["worker"].ingestion.sync_source(ready["org_id"], uuid.UUID(ready["source"]), "full")  # contrôle quotidien
    ready["worker"].run_until_idle()
    assert _doc(ready, "202").status == "indexed"


def test_document_qui_fait_planter_le_worker_n_est_pas_repris_sans_fin(ready):
    doc = _doc(ready, "103")
    org = ready["org_id"]
    with _db(ready).org(org) as conn:
        enqueue(conn, org, "ingest_document", {"document_id": str(doc.id)}, priority=1, max_attempts=2)
        conn.execute(sql("UPDATE documents SET status = 'processing' WHERE id = :i"), {"i": doc.id})
    for expected in ("queued", "failed"):
        with _db(ready).org(org) as conn:
            job = take(conn, "worker-qui-plante")
            conn.execute(sql("UPDATE jobs SET heartbeat_at = now() - interval '1 hour' WHERE id = :i"), {"i": job.id})
            requeue_stale(conn, 600)
            state = conn.execute(sql("SELECT status::text FROM jobs WHERE id = :i"), {"i": job.id}).scalar_one()
            assert state == expected
    after = _doc(ready, "103")
    assert after.status == "failed" and "interrompue" in after.status_detail


def test_tache_longue_reste_vivante(ready, monkeypatch):
    """Une synchronisation de plus de dix minutes ne doit pas être reprise par un autre worker."""
    worker, org = ready["worker"], ready["org_id"]
    seen = {}

    def slow(job):
        with worker.db.org(org) as conn:
            conn.execute(sql("UPDATE jobs SET heartbeat_at = now() - interval '1 hour' WHERE id = :i"), {"i": job.id})
        time.sleep(0.5)
        with worker.db.org(org) as conn:
            seen["stale"] = requeue_stale(conn, 600)

    monkeypatch.setattr(worker, "BEAT_EVERY_S", 0.1)
    monkeypatch.setattr(worker, "handle", slow)
    with worker.db.org(org) as conn:
        enqueue(conn, org, "sync_source", {"source_id": ready["source"]}, dedup_key="essai-long")
    worker.run_until_idle()
    assert seen == {"stale": 0}


def test_le_worker_rend_la_main_meme_avec_une_longue_file(ready, monkeypatch):
    worker, org = ready["worker"], ready["org_id"]
    monkeypatch.setattr(worker, "handle", lambda job: time.sleep(0.05))
    with worker.db.org(org) as conn:
        for i in range(20):
            enqueue(conn, org, "sync_source", {"source_id": ready["source"]}, dedup_key=f"file-{i}")
    done = worker.run_once(max_seconds=0.2)
    assert 1 <= done < 20
    worker.run_until_idle()


def test_le_worker_survit_a_une_base_qui_redemarre(ready, monkeypatch):
    worker, calls = ready["worker"], []

    def run_once(max_seconds=None):
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("SELECT 1", {}, Exception("connexion coupée"))
        worker.stop()
        return 0

    monkeypatch.setattr(worker, "run_once", run_once)
    monkeypatch.setattr(worker, "RETRY_S", 0.0)
    monkeypatch.setattr(worker, "_stop", False)
    worker.run_forever(idle_sleep=0)
    assert len(calls) == 2
    monkeypatch.setattr(worker, "_stop", False)


def test_fichier_illisible_le_document_le_dit(ready, monkeypatch):
    """Panne inattendue du lecteur : après le dernier essai, le document n'est plus « en cours »."""
    doc, worker, org = _doc(ready, "103"), ready["worker"], ready["org_id"]
    with worker.db.org(org) as conn:
        conn.execute(sql("UPDATE documents SET status = 'processing' WHERE id = :i"), {"i": doc.id})
        enqueue(conn, org, "ingest_document", {"document_id": str(doc.id)}, priority=1, max_attempts=1)
    monkeypatch.setattr(worker.ingestion, "ingest_document", lambda *_: 1 / 0)
    worker.run_until_idle()
    after = _doc(ready, "103")
    assert after.status == "failed" and "abîmé" in after.status_detail


def test_reglages_changes_pendant_la_lecture(ready, monkeypatch):
    """Droits de l'espace retirés pendant une longue lecture : elle est refaite aussitôt, pas le lendemain."""
    worker, org = ready["worker"], ready["org_id"]
    with worker.db.org(org) as conn:
        source = conn.execute(sql("SELECT source_id FROM documents WHERE external_id = '103'")).scalar_one()
    real, calls = type(worker.ingestion)._sync_full, []

    def during(self, *args, **kwargs):
        calls.append(1)
        report = real(self, *args, **kwargs)
        if len(calls) == 1:
            with worker.db.org(org) as conn:
                conn.execute(
                    sql("UPDATE sources SET inherit_space_access = NOT inherit_space_access WHERE id = :s"),
                    {"s": source},
                )
                assert ask_sync(conn, org, source) is None  # confondue avec la lecture en cours
        return report

    monkeypatch.setattr(type(worker.ingestion), "_sync_full", during)
    with worker.db.org(org) as conn:
        ask_sync(conn, org, source)
    worker.run_until_idle()
    assert len(calls) == 2
