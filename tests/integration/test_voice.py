# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Conversation vocale (ADR-0036) : dictée par l'IA en ligne d'Archivexa, contre une fausse passerelle
(vrai serveur HTTP local). Politique d'IA, plafond, formats, traçage sans contenu."""

from __future__ import annotations

import re
import socket
import threading
import time
import uuid

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ModelRouter, ModelSpec, online
from urag_core.embeddings import HashingEncoder

from tests.integration.conftest import login, make_state
from tests.integration.test_phase1 import ScriptedAdapter

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
TOKEN = "essai.jeton-de-test.signature"
AUDIO = b"\x1a\x45\xdf\xa3" + b"voix-de-test" * 50  # en-tête WebM + contenu


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.reply: tuple[int, dict] = (200, {"text": "  Quel est le montant du loyer ?  "})
        self.app = FastAPI()

        @self.app.post("/v1/audio/transcriptions")
        async def transcriptions(request: Request):
            body = await request.body()  # multipart lu brut : pas de dépendance d'analyse côté test
            self.calls.append(
                {
                    "auth": request.headers.get("authorization"),
                    "type": request.headers.get("content-type", ""),
                    "body": body,
                }
            )
            status, payload = self.reply
            return JSONResponse(payload, status)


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


def _org(database, client, name):
    slug = f"{name}-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], name, slug, f"adm.{slug}", PASSWORD, "Adm", False)
    return ids["org_id"], login(client, f"adm.{slug}", PASSWORD)


@pytest.fixture(scope="module")
def env(database, tmp_path_factory, gateway):
    router = ModelRouter({"fake": ScriptedAdapter()}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp_path_factory.mktemp("voice"), HashingEncoder(256), router)
    client = TestClient(create_app(state))
    org, headers = _org(database, client, "voix")
    with create_engine(database["admin_url"]).begin() as conn:
        online.provision(conn, state.secrets, org, TOKEN, gateway.url)
    state.routers.invalidate(org)
    return {"state": state, "client": client, "org": org, "h": headers, "db": database}


def _post(client, headers, data=AUDIO, ctype="audio/webm;codecs=opus", lang="fr"):
    return client.post(f"/api/v1/transcribe?language={lang}", content=data, headers={**headers, "content-type": ctype})


def test_dictee_par_la_passerelle_et_tracee_sans_contenu(env, gateway):
    c, h = env["client"], env["h"]
    status = c.get("/api/v1/transcribe", headers=h).json()
    assert status == {"available": True, "engine": "online", "reason": None}

    gateway.calls.clear()
    r = _post(c, h)
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "Quel est le montant du loyer ?", "engine": "online"}
    call = gateway.calls[-1]
    assert call["auth"] == f"Bearer {TOKEN}"  # jeton d'essai Archivexa, déchiffré pour l'appel seulement
    assert call["type"].startswith("multipart/form-data")
    assert AUDIO in call["body"]
    assert re.search(rb'name="language"\r\n\r\nfr\r\n', call["body"])
    assert b'filename="voix.webm"' in call["body"]

    with create_engine(env["db"]["admin_url"]).connect() as conn:
        row = conn.execute(
            text("""SELECT details::text FROM audit_log WHERE org_id = :o AND action = 'ai.external_transcription'
                    ORDER BY id DESC LIMIT 1"""),
            {"o": env["org"]},
        ).scalar_one()
    assert "loyer" not in row  # ni le texte ni le son dans le journal
    assert f'"bytes": {len(AUDIO)}' in row


def test_formats_et_tailles_controles(env, gateway):
    c, h = env["client"], env["h"]
    n = len(gateway.calls)
    assert _post(c, h, ctype="application/pdf").status_code == 415
    assert _post(c, h, data=b"").status_code == 400
    assert _post(c, h, data=b"\0" * (4 * 1024 * 1024 + 1)).status_code == 413
    assert _post(c, h, lang="fr;x").status_code == 422
    assert len(gateway.calls) == n  # rien n'est parti
    anonymous = c.post("/api/v1/transcribe", content=AUDIO, headers={"content-type": "audio/webm"})
    assert anonymous.status_code in (401, 403)


def test_refus_de_la_passerelle_message_transmis(env, gateway):
    gateway.reply = (429, {"error": {"message": "Quota du jour atteint (60 dictées). La dictée revient demain."}})
    try:
        r = _post(env["client"], env["h"])
    finally:
        gateway.reply = (200, {"text": "ok"})
    assert r.status_code == 502
    assert r.json()["code"] == "voice.provider" and "60 dictées" in r.json()["title"]


def test_politique_locale_ou_sans_ia_en_ligne_aucun_envoi(env, gateway, database):
    c, h = env["client"], env["h"]
    n = len(gateway.calls)
    with create_engine(database["admin_url"]).begin() as conn:
        conn.execute(
            text("""UPDATE ai_policies SET mode = 'local_only', allow_external_questions = false,
                    allow_external_documents = false, allow_fallback_to_external = false WHERE org_id = :o"""),
            {"o": env["org"]},
        )
    try:
        status = c.get("/api/v1/transcribe", headers=h).json()
        assert status["available"] is False and "politique" in status["reason"]
        r = _post(c, h)
        assert r.status_code == 503 and "politique" in r.json()["title"]
    finally:
        with create_engine(database["admin_url"]).begin() as conn:
            conn.execute(
                text("""UPDATE ai_policies SET mode = 'cloud_allowed', allow_external_questions = true,
                    allow_external_documents = true WHERE org_id = :o"""),
                {"o": env["org"]},
            )
    _, other = _org(database, c, "sans-ia")  # espace sans IA en ligne
    status = c.get("/api/v1/transcribe", headers=other).json()
    assert status["available"] is False and "pas activée" in status["reason"]
    assert _post(c, other).status_code == 503
    assert len(gateway.calls) == n
