# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » importée de test_phase1
"""Relire sans perdre (ADR-0142). Une nouvelle version de Ragoria lit mieux certains fichiers : ils sont relus tout
seuls, et pas un instant ils ne manquent aux réponses, même si la relecture échoue."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
import urag_core.ingestion as ingestion
from sqlalchemy import text
from urag_connectors_base import TransientError
from urag_core.extraction import FAITHFUL

from tests.integration.test_phase1 import env, search, sync  # noqa: F401

pytestmark = pytest.mark.integration
NAME = "loyers.csv"
QUESTION = "loyer de la boutique Zinsou"


@pytest.fixture
def paper(env, monkeypatch):
    """Un tableau lu par une version d'avant, qui coupait ses montants en deux."""
    path = env["corpus"] / NAME
    path.write_text(f"Locataire;Loyer\nBoutique Zinsou;1200,50\nEssai {uuid.uuid4().hex};980,75\n", "utf-8")

    def read_before(*args, **kw):
        doc = extract(*args, **kw)
        doc.extractor = doc.extractor.removesuffix(FAITHFUL)
        doc.blocks = [replace(b, text=b.text.replace("1200,50", "1200 | 50")) for b in doc.blocks]
        return doc

    extract = ingestion.extract
    with monkeypatch.context() as before:
        before.setattr(ingestion, "extract", read_before)
        sync(env)
    doc = _doc(env)
    assert doc.status == "indexed" and not doc.extractor.endswith(FAITHFUL)
    assert "1200 | 50" in _answer(env)
    yield path
    path.unlink(missing_ok=True)
    sync(env)


def _org(env):
    with env["worker"].db.anonymous() as conn:
        login = env["client"].get("/api/v1/auth/me", headers=env["admin_a"]).json()["login"]
        return uuid.UUID(str(conn.execute(text("SELECT org_id FROM urag_auth_lookup(:l)"), {"l": login}).scalar_one()))


def _doc(env):
    with env["worker"].db.org(_org(env)) as conn:
        return conn.execute(
            text("""SELECT d.id, d.status::text AS status, d.status_detail, d.current_version_id AS version,
                           v.extractor, v.chunk_count
                    FROM documents d LEFT JOIN document_versions v ON v.id = d.current_version_id
                    WHERE d.filename = :f ORDER BY d.created_at DESC LIMIT 1"""),
            {"f": NAME},
        ).one()


def _answer(env) -> str:
    return " ".join(str(i) for i in search(env, "bob", QUESTION) if i["title"] == "loyers")


def _in_index(env, version) -> int:
    service = env["worker"].ingestion
    with env["worker"].db.org(_org(env)) as conn:
        collection = service.profile(conn).collection
    return service.vectors.version_count(collection, _org(env), version)


def _queued(env) -> int:
    """Nombre de documents qu'une lecture complète trouverait encore à reprendre."""
    found = env["worker"].ingestion.sync_source(_org(env), uuid.UUID(env["source"]), "full").queued
    env["worker"].run_until_idle()
    return found


def test_un_fichier_mieux_lu_remplace_sa_lecture(env, paper):
    before = _doc(env)
    sync(env)
    now = _doc(env)
    assert now.status == "indexed" and now.status_detail is None
    assert now.version != before.version and now.extractor.endswith(FAITHFUL)
    assert "1200,50" in _answer(env) and "1200 | 50" not in _answer(env)
    assert _in_index(env, now.version) == now.chunk_count and _in_index(env, before.version) == 0
    assert _queued(env) == 0  # une seule fois
    # Le fichier n'a pas changé : ni nouvelle version à comparer, ni page partagée à refaire.
    seen = env["client"].get(f"/api/v1/documents/{now.id}/versions", headers=env["bob"]).json()
    assert len(seen["items"]) == 1
    from urag_api.routes.sharing import _changed
    from urag_core.permissions import AccessScope

    sent = [{"document": str(now.id), "version": str(before.version)}]
    with env["worker"].db.org(_org(env)) as conn:
        scope = AccessScope.for_user(conn, _org(env), uuid.UUID(env["bob_id"]))
        assert _changed(conn, scope, sent) == []
    paper.write_text("Locataire;Loyer\nBoutique Zinsou;1300,00\n", "utf-8")
    sync(env)
    with env["worker"].db.org(_org(env)) as conn:
        assert _changed(conn, scope, sent) == ["loyers"]


def test_il_repond_pendant_sa_relecture(env, paper, monkeypatch):
    during, extract = [], ingestion.extract

    def read(path, *args, **kw):
        if path.suffix == ".csv":
            during.append((_doc(env).status, "1200 | 50" in _answer(env)))
        return extract(path, *args, **kw)

    monkeypatch.setattr(ingestion, "extract", read)
    sync(env)
    assert during == [("indexed", True)] and "1200,50" in _answer(env)


@pytest.mark.parametrize("trouble", [RuntimeError("lecteur abîmé"), ingestion.ExtractionError("illisible")])
def test_une_relecture_manquee_ne_retire_rien(env, paper, monkeypatch, trouble):
    before = _doc(env)

    def read(*args, **kw):
        raise trouble

    with monkeypatch.context() as broken:
        broken.setattr(ingestion, "extract", read)
        sync(env)
    now = _doc(env)
    assert (now.status, now.version) == ("indexed", before.version) and "1200 | 50" in _answer(env)
    assert _queued(env) == 0  # notée : pas reprise à chaque passage


def test_une_coupure_pendant_la_relecture_ne_retire_rien(env, paper, monkeypatch):
    from urag_connector_local_files import LocalFilesConnector

    def cut(*args, **kw):
        raise TransientError("disque réseau absent")

    with monkeypatch.context() as away:
        away.setattr(LocalFilesConnector, "fetch_content", cut)
        sync(env)
        assert _doc(env).status == "indexed" and "1200 | 50" in _answer(env)
    with env["worker"].db.org(_org(env)) as conn:  # l'essai suivant, sans attendre
        conn.execute(text("UPDATE jobs SET run_after = now() WHERE status = 'queued'"))
    env["worker"].run_until_idle()
    assert "1200,50" in _answer(env)


def test_les_nouveaux_documents_passent_avant_les_relectures(env, paper):
    new = paper.with_name("nouveau.csv")
    new.write_text("Objet;Prix\nChaise;15000\n", "utf-8")
    try:
        org = _org(env)
        env["worker"].ingestion.sync_source(org, uuid.UUID(env["source"]), "full")
        with env["worker"].db.org(org) as conn:
            waiting = conn.execute(
                text("""SELECT d.filename FROM jobs j JOIN documents d ON j.dedup_key = 'ingest:' || d.id
                        WHERE j.status = 'queued' ORDER BY j.priority, j.run_after, j.id""")
            ).scalars()
            assert list(waiting) == ["nouveau.csv", NAME]
    finally:
        new.unlink()
        env["worker"].run_until_idle()


def test_un_document_retire_puis_remis_retrouve_ses_passages(env, paper):
    sync(env)
    away = env["tmp"] / NAME
    paper.rename(away)
    sync(env)
    assert _doc(env).status == "deleted" and _answer(env) == "" and _in_index(env, _doc(env).version) == 0
    away.rename(paper)
    sync(env)
    back = _doc(env)
    assert back.status == "indexed" and "1200,50" in _answer(env)
    assert _in_index(env, back.version) == back.chunk_count
