# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Qdrant : index HNSW par organisation (multi-locataire) et migration des collections existantes."""

from __future__ import annotations

import uuid

import pytest
from qdrant_client import models as qm
from urag_core.storage import VectorStore
from urag_core.storage.vectors import TENANT_HNSW, VectorPoint

from tests.integration.conftest import QDRANT_KEY, QDRANT_URL, _reachable

pytestmark = pytest.mark.skipif(_reachable() is not None, reason=str(_reachable()))


@pytest.fixture
def store():
    s = VectorStore(QDRANT_URL, QDRANT_KEY)
    name = f"test_hnsw_{uuid.uuid4().hex[:8]}"
    yield s, name
    s.client.delete_collection(name)


def test_collection_neuve_indexee_par_organisation(store):
    s, name = store
    s.ensure_collection(name, 8)
    hnsw = s.client.get_collection(name).config.hnsw_config
    assert hnsw.m == 0, "pas de graphe global : il fausse les recherches filtrées sur une organisation"
    assert hnsw.payload_m == TENANT_HNSW.payload_m


def test_collection_existante_migree(store):
    s, name = store
    s.client.create_collection(name, vectors_config=qm.VectorParams(size=8, distance=qm.Distance.COSINE))
    assert s.client.get_collection(name).config.hnsw_config.m == 16  # réglage par défaut de Qdrant
    s.ensure_collection(name, 8)
    hnsw = s.client.get_collection(name).config.hnsw_config
    assert (hnsw.m, hnsw.payload_m) == (0, TENANT_HNSW.payload_m)


def test_recherche_limitee_a_l_organisation(store):
    s, name = store
    s.ensure_collection(name, 8)
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    same = [1.0, 0, 0, 0, 0, 0, 0, 0]
    for org in (org_a, org_b):
        s.upsert(
            name,
            org,
            [VectorPoint(uuid.uuid4(), same, {"org_id": str(org), "access_keys": ["g:tous"]})],
        )
    hits = s.search(name, org_a, same, ["g:tous"], 10)
    assert len(hits) == 1 and hits[0].payload["org_id"] == str(org_a)
    assert s.search(name, org_a, same, [], 10) == []  # sans clé d'accès : rien


def test_refus_explicite_exclut_le_point(store):
    s, name = store
    s.ensure_collection(name, 8)
    org = uuid.uuid4()
    same = [1.0, 0, 0, 0, 0, 0, 0, 0]
    point = uuid.uuid4()
    s.upsert(
        name,
        org,
        [
            VectorPoint(
                point,
                same,
                {"org_id": str(org), "access_keys": ["xg:juridique"], "deny_keys": ["xu:bruno"], "document_id": "d1"},
            )
        ],
    )
    assert len(s.search(name, org, same, ["xg:juridique", "xu:alice"], 10)) == 1
    assert s.search(name, org, same, ["xg:juridique", "xu:bruno"], 10) == []  # le refus l'emporte
    s.set_access_keys(name, org, "d1", ["xg:juridique"], [])
    assert len(s.search(name, org, same, ["xg:juridique", "xu:bruno"], 10)) == 1


def test_gros_document_envoye_par_lots(store, monkeypatch):
    """Phase 7 : un document de plus de mille fragments ne part plus en une seule requête."""
    s, name = store
    s.ensure_collection(name, 8)
    calls: list[int] = []
    original = s.client.upsert

    def counted(**kw):
        calls.append(len(kw["points"]))
        return original(**kw)

    monkeypatch.setattr(s.client, "upsert", counted)
    org = uuid.uuid4()
    points = [VectorPoint(uuid.uuid4(), [0.1] * 8, {"org_id": str(org), "access_keys": ["g:tous"]}) for _ in range(600)]
    s.upsert(name, org, points)
    assert calls == [256, 256, 88]
    assert s.client.count(name, exact=True).count == 600
