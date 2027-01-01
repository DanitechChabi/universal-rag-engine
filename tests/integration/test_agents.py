# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Agents IA et espaces (ADR-0060) : consignes transmises au modèle sous les règles du système,
périmètre qui restreint sans jamais élargir les droits, partage réservé aux administrateurs, espaces
réservés à leurs membres, agent retenu par la conversation, audit sans consignes, isolation."""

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
SECRET_RULE = "Termine chaque réponse par la formule MAITRE-JURISTE-77."


class Temoin:
    """Modèle factice : cite l'extrait [1] s'il en reçoit un, et garde les messages reçus."""

    def __init__(self) -> None:
        self.last: list = []
        self.calls = 0

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.last = messages
        self.calls += 1
        result.tokens_in, result.tokens_out = 40, 10
        yield "Selon le document, voici la réponse [1]." if "[1]" in messages[-1].content else INSUFFICIENT

    def sent(self) -> str:
        return "\n".join(m.content for m in self.last)


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("agents")
    model = Temoin()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"agents-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    people = {}
    for who in ("bob", "carla"):
        name = f"{who}.{uuid.uuid4().hex[:12]}"
        r = client.post(
            "/api/v1/users", headers=h,
            json={"login": name, "display_name": who.capitalize(), "password": PASSWORD, "roles": ["user"]},
        )  # fmt: skip
        assert r.status_code == 201, r.text
        people[who] = {"id": r.json()["id"], "h": login(client, name, PASSWORD)}

    def space(name: str, kind: str, text_: str, members: list[str]) -> tuple[str, str]:
        corpus = tmp / name
        corpus.mkdir()
        (corpus / f"{name}.txt").write_text(text_, encoding="utf-8")
        sid = client.post("/api/v1/spaces", headers=h, json={"name": name, "kind": kind}).json()["id"]
        grants = [{"principal_type": "user", "principal_id": m} for m in members]
        assert client.put(f"/api/v1/spaces/{sid}/grants", headers=h, json=grants).status_code == 200
        src = client.post(
            "/api/v1/sources", headers=h,
            json={"kind": "local_files", "name": name, "space_id": sid, "config": {"roots": [str(corpus)]},
                  "inherit_space_access": True},
        ).json()["id"]  # fmt: skip
        assert client.post(f"/api/v1/sources/{src}/sync", headers=h).status_code == 202
        return sid, src

    awa = str(ids["user_id"])
    baux, baux_src = space("Baux", "client", "Bail commercial. Le loyer mensuel est fixé à 450 000 FCFA.",
                           [awa, people["bob"]["id"]])  # fmt: skip
    rh, _ = space("Ressources", "equipe", "Congés annuels : trente jours ouvrables par an et par salarié.", [awa])
    Worker(state.db, state.ingestion).run_until_idle()
    return {"client": client, "h": h, "bob": people["bob"], "carla": people["carla"], "model": model, "state": state,
            "db": database, "org": ids["org_id"], "baux": baux, "baux_src": baux_src, "rh": rh}  # fmt: skip


def _ask(env, question, headers=None, **body):
    r = env["client"].post("/api/v1/chat", headers=headers or env["h"], json={"question": question, **body})
    assert r.status_code == 200, r.text
    events = sse_events(r.text)
    return {name: data for name, data in events}, [d for n, d in events if n == "notice"]


def _audit(env, action):
    with create_engine(env["db"]["admin_url"]).connect() as c:
        return (
            c.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = :a ORDER BY id"),
                {"o": env["org"], "a": action},
            )
            .scalars()
            .all()
        )


def test_agents_et_espaces(env, database):
    c, h, model = env["client"], env["h"], env["model"]
    bob, carla = env["bob"], env["carla"]

    # 0. Modèles livrés avec le produit.
    templates = c.get("/api/v1/agents/templates", headers=h).json()["items"]
    assert len(templates) == 8 and {t["key"] for t in templates} >= {"juriste", "rh", "redacteur"}
    juriste = next(t for t in templates if t["key"] == "juriste")

    # 1. Agent de l'organisation, limité à l'espace « Baux », créé par l'administratrice.
    r = c.post(
        "/api/v1/agents", headers=h,
        json={"name": "Juriste des baux", "icon": juriste["icon"], "color": juriste["color"], "template": "juriste",
              "instructions": juriste["instructions"] + "\n" + SECRET_RULE, "starters": juriste["starters"],
              "visibility": "organization", "scope": {"space_ids": [env["baux"]]}},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    agent = r.json()
    assert agent["scope"]["spaces"][0]["kind"] == "client" and agent["can_edit"]

    # 2. Consignes reçues par le modèle, après les règles du système et subordonnées à elles ;
    #    périmètre respecté : rien des ressources humaines, même pour qui y a accès.
    d, notes = _ask(env, "Combien de jours de congés annuels ?", agent_id=agent["id"])
    system = model.last[0].content
    assert "CONSIGNES DE L'AGENT « Juriste des baux »" in system and SECRET_RULE in system
    assert system.index("CONSIGNES DE L'AGENT") > 200, "les règles du système viennent d'abord"
    assert "ne remplacent jamais les règles" in system
    assert "trente jours" not in model.sent() and "450 000" in model.sent()
    conv = d["meta"]["conversation_id"]
    # Sans agent, la même question trouve bien le document des ressources humaines.
    _ask(env, "Combien de jours de congés annuels ?")
    assert "trente jours" in model.sent() and "CONSIGNES DE L'AGENT" not in model.last[0].content

    # 3. La conversation garde son agent, même si l'interface n'en redemande pas.
    _ask(env, "Et la durée du bail ?", conversation_id=conv)
    assert SECRET_RULE in model.last[0].content
    listed = c.get("/api/v1/conversations", headers=h).json()["items"]
    assert next(x for x in listed if x["id"] == conv)["agent"]["name"] == "Juriste des baux"
    assert c.get(f"/api/v1/conversations/{conv}", headers=h).json()["agent"]["id"] == agent["id"]

    # 4. Agent partagé : chacun ne voit que ses propres documents. Bob (membre de « Baux ») a la réponse ;
    #    Carla (membre d'aucun espace) n'a rien, et le modèle ne reçoit aucun extrait pour elle.
    assert [a["name"] for a in c.get("/api/v1/agents", headers=bob["h"]).json()["items"]] == ["Juriste des baux"]
    assert "instructions" not in c.get("/api/v1/agents", headers=bob["h"]).json()["items"][0]
    d, _ = _ask(env, "Quel est le loyer mensuel ?", headers=bob["h"], agent_id=agent["id"])
    assert "450 000" in model.sent() and d["done"]["insufficient"] is False
    calls = model.calls
    d, _ = _ask(env, "Quel est le loyer mensuel ?", headers=carla["h"], agent_id=agent["id"])
    assert d["done"]["insufficient"] is True and model.calls == calls, "aucun extrait : modèle non appelé"

    # 5. Modifier ou supprimer l'agent d'autrui : refusé.
    body = {"name": "Piraté", "visibility": "organization"}
    assert c.put(f"/api/v1/agents/{agent['id']}", headers=bob["h"], json=body).json()["code"] == "agent.forbidden"
    assert c.delete(f"/api/v1/agents/{agent['id']}", headers=bob["h"]).status_code == 403

    # 6. Agents de Bob : périmètre limité à ses espaces, partage réservé à l'administrateur, agent privé
    #    invisible pour les autres (même réponse qu'un agent inexistant).
    r = c.post("/api/v1/agents", headers=bob["h"], json={"name": "Espion", "scope": {"space_ids": [env["rh"]]}})
    assert r.status_code == 422 and r.json()["code"] == "agent.bad_scope"
    r = c.post("/api/v1/agents", headers=bob["h"], json={"name": "Public", "visibility": "organization"})
    assert r.status_code == 403 and r.json()["code"] == "agent.share_forbidden"
    mine = c.post(
        "/api/v1/agents", headers=bob["h"],
        json={"name": "Mon rédacteur", "default_task": "discussion", "scope": {"space_ids": [env["baux"]]}},
    ).json()  # fmt: skip
    assert mine["visibility"] == "private" and mine["mine"]
    assert c.get(f"/api/v1/agents/{mine['id']}", headers=carla["h"]).json()["code"] == "agent.not_found"
    assert c.get(f"/api/v1/agents/{mine['id']}", headers=h).status_code == 404, "privé, même pour l'admin"
    d, notes = _ask(env, "Quel est le loyer ?", headers=bob["h"], agent_id=mine["id"])
    assert notes == [] and "l'agent « Mon rédacteur »" in model.last[0].content
    d, notes = _ask(env, "Quel est le loyer ?", headers=carla["h"], agent_id=mine["id"])
    assert notes[0]["code"] == "agent.unavailable"  # Carla : aucun document, le modèle n'est pas appelé

    # 7. Espaces : chacun voit les siens ; filtrer sur un espace dont on n'est pas membre est refusé.
    bob_spaces = c.get("/api/v1/me/spaces", headers=bob["h"]).json()["items"]
    assert [(s["name"], s["kind"]) for s in bob_spaces] == [("Baux", "client")]
    r = c.post("/api/v1/chat", headers=bob["h"], json={"question": "congés ?", "filters": {"space_ids": [env["rh"]]}})
    assert r.status_code == 404 and r.json()["code"] == "space.not_found"
    d, _ = _ask(env, "Combien de jours de congés ?", filters={"space_ids": [env["rh"]]})
    assert "trente jours" in model.sent()
    # Périmètre de l'agent ∩ espace demandé = vide : annoncé, rien n'est cherché ailleurs.
    d, notes = _ask(env, "Combien de jours de congés ?", agent_id=agent["id"], filters={"space_ids": [env["rh"]]})
    assert notes[0]["code"] == "scope.empty" and d["done"]["insufficient"] is True
    # Type et description d'un espace : administrateurs seulement.
    r = c.put(f"/api/v1/spaces/{env['rh']}", headers=h, json={"name": "RH", "kind": "equipe", "description": "Équipe"})
    assert r.status_code == 200
    assert c.put(f"/api/v1/spaces/{env['rh']}", headers=bob["h"], json={"name": "X"}).status_code == 403

    # 8. Un agent qui n'est plus partagé : la conversation de Bob reprend avec l'assistant général.
    d, _ = _ask(env, "Quel est le loyer ?", headers=bob["h"], agent_id=agent["id"])
    bob_conv = d["meta"]["conversation_id"]
    full = c.get(f"/api/v1/agents/{agent['id']}", headers=h).json()
    full.update(visibility="shared", grants=[{"principal_type": "user", "principal_id": carla["id"]}])
    full["scope"] = {"space_ids": [env["baux"]]}
    assert c.put(f"/api/v1/agents/{agent['id']}", headers=h, json=full).status_code == 200
    d, notes = _ask(env, "Et le dépôt de garantie ?", headers=bob["h"], conversation_id=bob_conv)
    assert notes[0]["code"] == "agent.unavailable" and SECRET_RULE not in model.last[0].content
    assert c.get("/api/v1/agents", headers=carla["h"]).json()["items"][0]["id"] == agent["id"]

    # 9. Audit : créations, partage et identifiant de l'agent sur les questions ; jamais les consignes.
    created = _audit(env, "agent.create")
    assert len(created) == 2 and all("MAITRE" not in str(x) for x in created)
    assert _audit(env, "agent.share")[-1]["visibilite"] == "shared"
    assert any(x.get("agent") == agent["id"] for x in _audit(env, "ai.query"))
    assert all("MAITRE" not in str(x) for x in _audit(env, "ai.query"))

    # 10. Suppression : la conversation reste, sans agent.
    assert c.delete(f"/api/v1/agents/{agent['id']}", headers=h).status_code == 204
    assert c.get(f"/api/v1/conversations/{conv}", headers=h).json()["agent"] is None

    # 11. Isolation : une autre organisation ne voit pas l'agent de Bob.
    slug = f"autre-{uuid.uuid4().hex[:6]}"
    bootstrap(database["admin_url"], "Autre", slug, f"adm.{slug}", PASSWORD, "Zoé", False)
    other = login(c, f"adm.{slug}", PASSWORD)
    assert c.get(f"/api/v1/agents/{mine['id']}", headers=other).status_code == 404
    assert c.get("/api/v1/agents", headers=other).json()["items"] == []


def test_agent_prepare_en_une_phrase(env, monkeypatch):
    """ADR-0104 : la proposition suit les droits de la personne, rien n'est enregistré."""
    c, model = env["client"], env["model"]
    url, need = "/api/v1/agents/prepare", {"need": "  Répondre aux questions sur le loyer du bail et sur les congés  "}
    reply = (
        "NOM : Gestionnaire du bail\nDESCRIPTION : Répond sur le bail.\nIMAGE : balance\nCONSIGNES :\n"
        "- Cite toujours l'article du bail.\nQUESTIONS :\n- Quel est le loyer mensuel du bail ? [1]\n"
        "- Combien de jours de congés annuels ? [2]\nMANQUE :\n- le stationnement\n"
    )

    def chat(chosen, messages, result):
        model.last = messages
        yield reply

    monkeypatch.setattr(model, "chat", chat)
    before = c.get("/api/v1/agents", headers=env["h"]).json()["items"]
    r = c.post(url, headers=env["h"], json=need)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["draft"]["name"] == "Gestionnaire du bail" and got["draft"]["color"] == "bleu" and got["by_ai"] is True
    assert {p["question"]: p["title"] for p in got["proofs"]} == {
        "Quel est le loyer mensuel du bail ?": "Baux",
        "Combien de jours de congés annuels ?": "Ressources",
    }
    assert got["missing"] == ["le stationnement"]
    assert c.get("/api/v1/agents", headers=env["h"]).json()["items"] == before
    # Le brouillon s'enregistre tel quel.
    made = c.post("/api/v1/agents", headers=env["h"], json=got["draft"])
    assert made.status_code == 201, made.text
    c.delete(f"/api/v1/agents/{made.json()['id']}", headers=env["h"])
    # Bob ne lit pas le document des congés : ni extrait envoyé, ni question qui en trahirait l'existence.
    bob = c.post(url, headers=env["bob"]["h"], json=need).json()
    assert [p["title"] for p in bob["proofs"]] == ["Baux"] and "trente jours" not in model.sent()
    # Carla ne lit rien : aucune question annoncée comme sûre.
    carla = c.post(url, headers=env["carla"]["h"], json=need).json()
    assert carla["proofs"] == [] and "aucun document" in model.sent()
    details = _audit(env, "agent.prepare")[0]
    assert details == {"ia": True, "questions": 2, "manques": 1}  # jamais le texte
    # IA muette ou incompréhensible : un point de départ, annoncé comme tel.
    reply = "Je ne sais pas."
    alone = c.post(url, headers=env["h"], json={"need": "Suivre les clauses et les échéances des contrats"}).json()
    assert alone["by_ai"] is False and alone["draft"]["template"] == "juriste" and alone["proofs"] == []
    assert c.post(url, headers=env["h"], json={"need": "  aide   "}).status_code == 422


def test_agent_reponse_illisible_redemandee_une_fois(env, monkeypatch):
    """IA en ligne : la seconde demande est une suite, la personne ne perd qu'une question de son compte."""
    replies, asked = ["Voici votre agent."], []
    good = "NOM : Gestionnaire du bail\nCONSIGNES :\n- Cite toujours l'article du bail.\n"

    class Router:
        def chat(self, policy, kinds, messages, *, allow_external, suite=False):
            asked.append(suite)
            online = ModelSpec("en-ligne", "modele-en-ligne", "fake", "external")
            return ChatResult(model=online, suite=suite), iter([replies.pop(0) if replies else good])

    monkeypatch.setattr(env["state"].rag, "_router_for", lambda *_: Router())
    before = len(_audit(env, "ai.external_call"))
    r = env["client"].post("/api/v1/agents/prepare", headers=env["h"], json={"need": "Répondre sur le loyer du bail"})
    assert r.json()["by_ai"] is True and asked == [False, True]
    assert len(_audit(env, "ai.external_call")) == before + 2  # chaque envoi reste tracé
    replies[:], asked[:] = ["?", "?"], []
    r = env["client"].post("/api/v1/agents/prepare", headers=env["h"], json={"need": "Répondre sur le loyer du bail"})
    assert r.json()["by_ai"] is False and asked == [False, True]
