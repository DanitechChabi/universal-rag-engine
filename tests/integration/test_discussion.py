# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Mode « Discussion » (ADR-0058) : conversation libre et suivie avec l'assistant, documents proposés au
modèle seulement s'ils sont visibles de l'utilisateur, renvois [n] vérifiés, code rendu intact, mode
« Question » inchangé (strict), traçage."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec
from urag_core.citations import INSUFFICIENT
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
PAGE = 'Voici une page :\n```html\n<style>body { color: navy; }</style>\n<a href="https://x.exemple">lien</a>\n```'


class Interlocuteur:
    """Modèle factice : répond selon ce qu'il reçoit, et garde les derniers messages pour vérification."""

    def __init__(self) -> None:
        self.last: list = []

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.last = messages
        self.requester = result.requester
        result.tokens_in, result.tokens_out = 50, 20
        last = messages[-1].content
        if "QUESTION :" in last:  # mode « Question » : documents seulement, ici insuffisants
            yield INSUFFICIENT
        elif "MESSAGE :" in last and "loyer" in last.lower():
            yield "Selon le bail, le loyer est de 450 000 FCFA [1]. Une source inventée [9]."
        elif "page css" in last.lower():
            yield PAGE
        elif any("page css" in m.content.lower() for m in messages[1:-1]):
            yield "Bien sûr : changez la couleur dans la règle body."
        else:
            yield "Bonjour ! Je suis là pour discuter."


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("discussion")
    corpus = tmp / "corpus"
    corpus.mkdir()
    (corpus / "bail.txt").write_text("Bail commercial. Le loyer mensuel est fixé à 450 000 FCFA.", encoding="utf-8")
    model = Interlocuteur()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"disc-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Baux"}).json()["id"]
    grant = [{"principal_type": "user", "principal_id": str(ids["user_id"])}]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grant).status_code == 200
    source = client.post(
        "/api/v1/sources",
        headers=h,
        json={"kind": "local_files", "name": "Baux", "space_id": space, "config": {"roots": [str(corpus)]},
              "inherit_space_access": True},
    ).json()["id"]  # fmt: skip
    assert client.post(f"/api/v1/sources/{source}/sync", headers=h).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    other = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users",
        headers=h,
        json={"login": other, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return {"client": client, "h": h, "bob": login(client, other, PASSWORD), "model": model, "db": database,
            "org": ids["org_id"]}  # fmt: skip


def _say(env, message: str, headers=None, conversation: str | None = None, task: str | None = "discussion"):
    r = env["client"].post(
        "/api/v1/chat",
        headers=headers or env["h"],
        json={"question": message, **({"task": task} if task else {}),
              **({"conversation_id": conversation} if conversation else {})},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    return dict(sse_events(r.text))


def test_discussion(env):
    model = env["model"]

    # 1. Demande générale : réponse libre, code conservé tel quel (affiché comme texte par l'interface).
    d = _say(env, "crée moi une page css")
    assert d["meta"]["discussion"] is True and d["done"]["discussion"] is True
    assert d["done"]["insufficient"] is False
    assert "<style>body { color: navy; }</style>" in d["done"]["answer"]
    assert "https://x.exemple" in d["done"]["answer"]  # dans un bloc de code : laissé intact
    assert d["citations"]["items"] == []
    conv = d["meta"]["conversation_id"]
    # Quotas de la passerelle (ADR-0059) : empreinte de la personne (jamais son identifiant), rôle admin.
    awa = model.requester
    assert awa.admin is True and len(awa.person) == 32 and str(env["org"]) not in awa.person

    # 2. Conversation suivie : le modèle reçoit les échanges précédents.
    d = _say(env, "et en bleu plus clair ?", conversation=conv)
    assert d["done"]["answer"] == "Bien sûr : changez la couleur dans la règle body."
    roles = [m.role for m in model.last]
    assert roles[0] == "system" and roles.count("user") == 2 and "assistant" in roles

    # 3. Les documents concernés sont proposés et cités ; un renvoi inexistant est retiré.
    d = _say(env, "rappelle-moi le loyer du bail commercial")
    assert d["done"]["answer"] == "Selon le bail, le loyer est de 450 000 FCFA [1]. Une source inventée."
    assert d["done"]["removed_citations"] == 1
    [cite] = d["citations"]["items"]
    assert cite["title"] and cite["inferred"] is False

    # 4. Droits : Bob ne voit pas le bail, aucun extrait ne lui est transmis.
    d = _say(env, "rappelle-moi le loyer du bail commercial", headers=env["bob"])
    assert "EXTRAITS" not in model.last[-1].content
    assert d["citations"]["items"] == []
    assert model.requester.admin is False and model.requester.person != awa.person

    # 5. Le mode « Question » reste strict : rien hors des documents.
    d = _say(env, "crée moi une page css", task=None)
    assert d["done"]["insufficient"] is True and "discussion" not in d["done"]

    # 6. Traçage : nombre d'extraits, jamais de contenu des réponses.
    with create_engine(env["db"]["admin_url"]).connect() as c:
        rows = (
            c.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = 'ai.discussion' ORDER BY id"),
                {"o": env["org"]},
            )
            .scalars()
            .all()
        )
    assert len(rows) == 4 and rows[2]["extraits"] >= 1 and rows[3]["extraits"] == 0
    assert all("navy" not in str(r) for r in rows)
