# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Passages en double (ADR-0083), de bout en bout : un même texte indexé dans deux documents n'occupe
qu'une place parmi les extraits ; la citation indique l'autre document, seulement au lecteur qui y a
accès, et l'historique relit ce titre avec les droits du moment."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"

CLAUSE = (
    "Contrat de prestation Delta. Le délai de préavis est fixé à trois mois pour toute résiliation, "
    "sauf accord écrit des deux parties signé avant la date de fin du contrat."
)


class Temoin:
    def __init__(self) -> None:
        self.calls: list[list] = []

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.calls.append(messages)
        result.tokens_in, result.tokens_out = 40, 10
        yield "Le préavis est de trois mois [1]."


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("doublons")
    model = Temoin()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"doublons-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    name = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users", headers=h,
        json={"login": name, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    bob = {"id": r.json()["id"], "h": login(client, name, PASSWORD)}
    awa = str(ids["user_id"])

    def space(label: str, files: dict[str, str], members: list[str]) -> str:
        corpus = tmp / label
        corpus.mkdir()
        for fname, content in files.items():
            (corpus / fname).write_text(content, encoding="utf-8")
        sid = client.post("/api/v1/spaces", headers=h, json={"name": label, "kind": "equipe"}).json()["id"]
        grants = [{"principal_type": "user", "principal_id": m} for m in members]
        assert client.put(f"/api/v1/spaces/{sid}/grants", headers=h, json=grants).status_code == 200
        src = client.post(
            "/api/v1/sources", headers=h,
            json={"kind": "local_files", "name": label, "space_id": sid, "config": {"roots": [str(corpus)]},
                  "inherit_space_access": True},
        ).json()["id"]  # fmt: skip
        assert client.post(f"/api/v1/sources/{src}/sync", headers=h).status_code == 202
        return sid

    space(
        "Contrats",
        {
            "contrat-delta.txt": CLAUSE,
            "note-tarifs.txt": "Note tarifaire Delta. Le tarif horaire de l'assistance est de 85 euros hors taxes.",
        },
        [awa, bob["id"]],
    )
    archives = space("Archives", {"copie-contrat-delta.txt": CLAUSE.replace(". ", ".\n")}, [awa])
    Worker(state.db, state.ingestion).run_until_idle()

    admin = create_engine(database["admin_url"])

    def doc(filename: str) -> str:
        with admin.connect() as c:
            return str(
                c.execute(
                    text("SELECT id FROM documents WHERE org_id = :o AND filename = :f"),
                    {"o": ids["org_id"], "f": filename},
                ).scalar_one()
            )

    return {"client": client, "h": h, "bob": bob, "awa": awa, "model": model, "doc": doc, "archives": archives}


def _ask(env, headers):
    question = {"question": "Quel est le délai de préavis du contrat Delta ?"}
    r = env["client"].post("/api/v1/chat", headers=headers, json=question)
    assert r.status_code == 200, r.text
    events = sse_events(r.text)
    cites = next(d for e, d in events if e == "citations")["items"]
    meta = next(d for e, d in events if e == "meta")
    return cites, meta


def test_un_seul_extrait_et_autre_document_signale(env):
    original, copie = env["doc"]("contrat-delta.txt"), env["doc"]("copie-contrat-delta.txt")
    cites, meta = _ask(env, env["h"])
    first = cites[0]
    kept, twin = (original, copie) if first["document_id"] == original else (copie, original)
    assert first["document_id"] == kept
    assert [x["document_id"] for x in first["also_in"]] == [twin]
    assert first["also_in"][0]["title"]
    # Le modèle n'a reçu le passage qu'une fois, avec la mention de l'autre document.
    prompt = "\n".join(m.content for m in env["model"].calls[-1])
    assert prompt.count("trois mois pour toute") == 1
    assert "même passage aussi dans :" in prompt

    # Historique : même indication, titre relu avec les droits.
    conv = env["client"].get(f"/api/v1/conversations/{meta['conversation_id']}", headers=env["h"]).json()
    hist = [c for m in conv["messages"] for c in (m.get("citations") or []) if c["rank"] == 1]
    assert [x["document_id"] for x in hist[0]["also_in"]] == [twin]

    # Accès aux archives retiré : la copie disparaît de « aussi dans », la citation reste.
    assert env["client"].put(f"/api/v1/spaces/{env['archives']}/grants", headers=env["h"], json=[]).status_code == 200
    conv = env["client"].get(f"/api/v1/conversations/{meta['conversation_id']}", headers=env["h"]).json()
    hist = [c for m in conv["messages"] for c in (m.get("citations") or []) if c["rank"] == 1]
    if twin == copie:
        assert hist[0]["also_in"] == []
    # Remise en état pour les autres tests.
    grants = [{"principal_type": "user", "principal_id": env["awa"]}]
    assert (
        env["client"].put(f"/api/v1/spaces/{env['archives']}/grants", headers=env["h"], json=grants).status_code == 200
    )


def test_lecteur_sans_acces_a_la_copie(env):
    cites, _ = _ask(env, env["bob"]["h"])
    assert cites[0]["document_id"] == env["doc"]("contrat-delta.txt")
    assert cites[0]["also_in"] == []  # la copie des archives lui est invisible : jamais nommée
