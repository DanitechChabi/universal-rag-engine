# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Manuscrit lu par l'IA de vision en ligne (ADR-0046), contre une fausse passerelle (vrai serveur HTTP
local) : désactivé par défaut, accord par source, politique d'IA respectée, repli sur le texte local,
traçage sans contenu, avertissement « à vérifier » avec le passage."""

# ruff: noqa: F811 - fixture « gateway » partagée
from __future__ import annotations

import base64
import socket
import threading
import time
import uuid

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ModelRouter, ModelSpec, online
from urag_core.embeddings import HashingEncoder
from urag_core.ocr import OcrPage
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state
from tests.integration.test_phase1 import ScriptedAdapter

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
TOKEN = "essai.jeton-de-test.signature"
LU = "Reçu de M. Adjovi pour la parcelle Baobab : vingt-cinq mille francs, réglés le 3 mars."


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.reply: tuple[int, dict] = (200, {"text": LU})
        self.app = FastAPI()

        @self.app.post("/v1/vision/transcription")
        async def vision(request: Request):
            body = await request.json()
            self.calls.append({"auth": request.headers.get("authorization"), **body})
            status, payload = self.reply
            return JSONResponse(payload, status)


class ManuscritMalLu:
    """Moteur local qui lit mal le manuscrit (confiance faible)."""

    name = "ocr-de-test"

    def recognize(self, image) -> OcrPage:
        return OcrPage("Re§u d. M. Adj..i p..r l. parc.lle B..bab : v.ngt-c.nq m.lle", 0.31)


@pytest.fixture(scope="module")
def gateway():
    fake = FakeGateway()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(fake.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    fake.url = f"http://127.0.0.1:{port}/v1"
    yield fake
    server.should_exit = True


@pytest.fixture(scope="module")
def env(database, tmp_path_factory, gateway):
    tmp = tmp_path_factory.mktemp("manuscrit")
    corpus = tmp / "corpus"
    corpus.mkdir()
    Image.new("RGB", (600, 300), "white").save(corpus / "recu_manuscrit.png")
    router = ModelRouter({"fake": ScriptedAdapter()}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    state.ingestion.ocr = ManuscritMalLu()
    client = TestClient(create_app(state))
    slug = f"manuscrit-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Notaires", slug, f"adm.{slug}", PASSWORD, "Adm", False)
    org, h = ids["org_id"], login(client, f"adm.{slug}", PASSWORD)
    with create_engine(database["admin_url"]).begin() as conn:
        online.provision(conn, state.secrets, org, TOKEN, gateway.url)
    state.routers.invalidate(org)
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Actes"}).json()["id"]
    grant = [{"principal_type": "user", "principal_id": str(ids["user_id"])}]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grant).status_code == 200
    source = client.post(
        "/api/v1/sources",
        headers=h,
        json={
            "kind": "local_files",
            "name": "Scans",
            "space_id": space,
            "config": {"roots": [str(corpus)]},
            "inherit_space_access": True,
        },
    ).json()["id"]
    return {"state": state, "client": client, "corpus": corpus, "h": h, "org": org, "source": source, "db": database,
            "worker": Worker(state.db, state.ingestion)}  # fmt: skip


def _sync(env):
    r = env["client"].post(f"/api/v1/sources/{env['source']}/sync", headers=env["h"])
    assert r.status_code == 202, r.text
    env["worker"].run_until_idle()


def _version(env):
    with create_engine(env["db"]["admin_url"]).connect() as c:
        return c.execute(
            text("""SELECT v.ocr_engine, v.warnings, (SELECT string_agg(text, ' ') FROM chunks WHERE version_id = v.id)
                    FROM documents d JOIN document_versions v ON v.id = d.current_version_id
                    WHERE d.source_id = :s"""),
            {"s": env["source"]},
        ).one()


def _audit(env):
    with create_engine(env["db"]["admin_url"]).connect() as c:
        return (
            c.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = 'ai.external_ocr' ORDER BY id"),
                {"o": env["org"]},
            )
            .scalars()
            .all()
        )


def test_manuscrit_par_ia_en_ligne(env, gateway):
    c, h, source = env["client"], env["h"], env["source"]

    # 1. Désactivé par défaut : la page mal lue reste locale, « à vérifier », rien n'est envoyé.
    _sync(env)
    engine, warnings, body = _version(env)
    assert engine == "ocr-de-test" and "Adj..i" in body
    assert any("qualité OCR insuffisante" in w for w in warnings)
    assert gateway.calls == [] and _audit(env) == []
    detail = c.get(f"/api/v1/sources/{source}", headers=h).json()["handwriting"]
    assert detail == {"enabled": False, "available": True, "reason": None}

    # 2. Politique d'IA sans envoi externe des documents : activation refusée.
    assert c.put("/api/v1/admin/ai/policy", headers=h, json={"mode": "local_only"}).status_code == 204
    r = c.put(f"/api/v1/sources/{source}/handwriting", headers=h, json={"enabled": True})
    assert r.status_code == 422 and r.json()["code"] == "source.handwriting_unavailable"
    r = c.put(
        "/api/v1/admin/ai/policy",
        headers=h,
        json={"mode": "cloud_allowed", "allow_external_questions": True, "allow_external_documents": True},
    )
    assert r.status_code == 204, r.text

    # 3. Accord pour cette source : la page est relue par l'IA de vision (synchronisation relancée).
    r = c.put(f"/api/v1/sources/{source}/handwriting", headers=h, json={"enabled": True})
    assert r.status_code == 200 and r.json()["job_id"]
    env["worker"].run_until_idle()
    assert len(gateway.calls) == 1
    call = gateway.calls[0]
    assert call["auth"] == f"Bearer {TOKEN}" and call["type"] == "image/png"
    assert base64.b64decode(call["image"])[:8] == b"\x89PNG\r\n\x1a\n"
    engine, warnings, body = _version(env)
    assert engine == "ocr-de-test+vision" and LU in body
    assert any("manuscrit lu par IA en ligne" in w for w in warnings)
    # Traçage sans contenu : nombre de pages seulement.
    assert _audit(env) == [{"pages_lues": 1, "pages_en_echec": 0, "moteur": "IA en ligne Archivexa"}]

    # 4. Le passage porte l'avertissement « à vérifier » dans la recherche.
    items = c.post("/api/v1/search", headers=h, json={"query": "reçu Adjovi parcelle Baobab"}).json()["items"]
    assert items and "écriture manuscrite lue par IA en ligne" in (items[0].get("warning") or "")

    # 5. Modifier les autres paramètres de la source garde l'accord.
    r = c.put(f"/api/v1/sources/{source}", headers=h, json={"config": {"roots": [str(env["corpus"])]}})
    assert r.status_code == 200, r.text
    with create_engine(env["db"]["admin_url"]).connect() as conn:
        cfg = conn.execute(text("SELECT config FROM sources WHERE id = :s"), {"s": source}).scalar_one()
    assert cfg["handwriting_online"] is True

    # 6. Accord retiré : plus aucun envoi.
    assert c.put(f"/api/v1/sources/{source}/handwriting", headers=h, json={"enabled": False}).status_code == 200
    _sync(env)
    assert len(gateway.calls) == 1
