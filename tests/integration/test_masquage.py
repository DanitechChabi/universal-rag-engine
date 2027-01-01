# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Masquage des données personnelles, de la question à la conversation relue (ADR-0117). Personnes fictives."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ModelRouter, ModelSpec, online
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events
from tests.integration.test_phase1 import ScriptedAdapter
from tests.integration.test_recherche_web import FakeGateway, gateway  # noqa: F401

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
TOKEN = "essai.jeton-de-test.signature"
BAIL = (
    "Contrat de bail. Le bailleur est M. Koffi DOSSOU, téléphone 01 97 12 34 56. "
    "Le preneur est la société Baobab Conseil. Le loyer mensuel est de 450 000 FCFA."
)


@pytest.fixture(scope="module")
def env(database, tmp_path_factory, gateway: FakeGateway):  # noqa: F811
    tmp = tmp_path_factory.mktemp("masquage")
    corpus = tmp / "corpus"
    corpus.mkdir()
    (corpus / "bail.txt").write_text(BAIL, encoding="utf-8")
    local = ModelRouter({"fake": ScriptedAdapter()}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), local)
    client = TestClient(create_app(state))
    slug = f"masque-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Sènami Kpossou", False)
    org, h = ids["org_id"], login(client, f"adm.{slug}", PASSWORD)
    with create_engine(database["admin_url"]).begin() as conn:
        online.provision(conn, state.secrets, org, TOKEN, gateway.url)
    state.routers.invalidate(org)
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Baux"}).json()["id"]
    grant = [{"principal_type": "user", "principal_id": str(ids["user_id"])}]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grant).status_code == 200
    source = {"kind": "local_files", "name": "Baux", "space_id": space, "config": {"roots": [str(corpus)]},
              "inherit_space_access": True}  # fmt: skip
    created = client.post("/api/v1/sources", headers=h, json=source).json()["id"]
    assert client.post(f"/api/v1/sources/{created}/sync", headers=h).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    return {"client": client, "h": h, "org": org, "url": database["admin_url"]}


def _ask(env, question: str) -> dict:
    r = env["client"].post("/api/v1/chat", headers=env["h"], json={"question": question})
    assert r.status_code == 200, r.text
    return dict(sse_events(r.text))


def test_l_ia_en_ligne_ne_voit_ni_le_nom_ni_le_telephone(env, gateway) -> None:  # noqa: F811
    c, h = env["client"], env["h"]
    assert c.get("/api/v1/admin/ai", headers=h).json()["masking"] == {"enabled": True, "terms": []}
    gateway.document_answer = (
        "Le bailleur est PERSONNE_1, joignable au TELEPHONE_1 [1]. Le loyer est de 450 000 FCFA [1]."
    )
    d = _ask(env, "Qui est le bailleur et quel est son téléphone ?")

    prompt = gateway.prompts[-1]
    assert "DOSSOU" not in prompt and "97 12 34 56" not in prompt
    assert "M. PERSONNE_1, téléphone TELEPHONE_1" in prompt and "450 000 FCFA" in prompt
    # La personne lit les vraies valeurs, citées, et sait ce qui a été caché.
    assert d["done"]["answer"].startswith("Le bailleur est Koffi DOSSOU, joignable au 01 97 12 34 56 [1].")
    assert d["done"]["insufficient"] is False and d["citations"]["items"][0]["title"].startswith("bail")
    assert d["done"]["masque_ia"]["nombre"] == {"personne": 1, "telephone": 1}
    assert {"nature": "personne", "valeur": "Koffi DOSSOU", "repere": "PERSONNE_1"} in d["done"]["masque_ia"]["donnees"]

    # Relue plus tard : des nombres, jamais les valeurs à côté de leurs repères.
    view = c.get(f"/api/v1/conversations/{d['meta']['conversation_id']}", headers=h).json()
    assert view["messages"][-1]["ai_masking"] == {"personne": 1, "telephone": 1}
    with create_engine(env["url"]).connect() as conn:
        details = conn.execute(
            text("SELECT details FROM audit_log WHERE org_id = :o AND action = 'ai.external_call' ORDER BY id"),
            {"o": env["org"]},
        ).scalars().all()  # fmt: skip
    assert details[-1]["masquees"] == {"personne": 1, "telephone": 1} and "DOSSOU" not in str(details)


def test_mots_de_l_organisation_essai_et_reglage(env, gateway) -> None:  # noqa: F811
    c, h = env["client"], env["h"]
    r = c.put("/api/v1/admin/ai/masking", headers=h, json={"enabled": True, "terms": [" Baobab  Conseil ", ""]})
    assert r.status_code == 204, r.text
    assert c.get("/api/v1/admin/ai", headers=h).json()["masking"]["terms"] == ["Baobab Conseil"]
    # L'essai de l'administrateur : même règles, annuaire compris, et rien n'est envoyé.
    before = len(gateway.prompts)
    tried = c.post("/api/v1/admin/ai/masking/preview", headers=h, json={"text": "Kpossou Sènami suit Baobab Conseil."})
    assert tried.json()["text"] == "PERSONNE_1 suit CONFIDENTIEL_1." and len(gateway.prompts) == before
    # Effet immédiat sur la question suivante.
    gateway.document_answer = "Le preneur est CONFIDENTIEL_1 [1]."
    d = _ask(env, "Quel est le preneur du bail ?")
    assert "Baobab" not in gateway.prompts[-1] and "Baobab Conseil" in d["done"]["answer"]

    # Désactivé par l'administrateur : le texte part tel quel, sans mention sous la réponse.
    assert c.put("/api/v1/admin/ai/masking", headers=h, json={"enabled": False, "terms": []}).status_code == 204
    gateway.document_answer = "Le bailleur est Koffi DOSSOU [1]."
    d = _ask(env, "Quel est le nom du bailleur ?")
    assert "Koffi DOSSOU" in gateway.prompts[-1] and "masque_ia" not in d["done"]
    assert c.put("/api/v1/admin/ai/masking", headers=h, json={"enabled": True, "terms": ["x" * 81]}).status_code == 422


def test_reserve_a_l_administrateur(env) -> None:
    anonymous = TestClient(env["client"].app)
    assert anonymous.post("/api/v1/admin/ai/masking/preview", json={"text": "x"}).status_code == 401
