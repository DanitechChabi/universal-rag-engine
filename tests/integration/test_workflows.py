# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Workflows (ADR-0062) : tâches et affectation, droits de lecture (document masqué), circuit avec
corrections puis approbation, refus et annulation, actions suggérées gardées et jamais exécutées."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec, ProviderError
from urag_core.citations import INSUFFICIENT
from urag_core.embeddings import HashingEncoder
from urag_core.workflows import SUGGEST_PROMPT
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"


class Temoin:
    """Modèle factice : propose des actions quand on le lui demande, sinon cite l'extrait [1]."""

    def __init__(self) -> None:
        self.actions = ""
        self.down = False
        self.calls: list[list] = []

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.calls.append(messages)
        result.tokens_in, result.tokens_out = 30, 8
        if messages[0].content == SUGGEST_PROMPT:
            if self.down:
                raise ProviderError("indisponible")
            yield self.actions
            return
        user = messages[-1].content
        yield "Le contrat Alpha expire le 31 mars 2027 et doit être renouvelé [1]." if "[1]" in user else INSUFFICIENT


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("workflows")
    model = Temoin()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"wf-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    people = {"awa": {"id": str(ids["user_id"]), "h": h}}
    for who, roles in (("bob", ["user"]), ("carla", ["user"]), ("dan", ["user"]), ("eve", ["auditor"])):
        name = f"{who}.{uuid.uuid4().hex[:12]}"
        r = client.post(
            "/api/v1/users", headers=h,
            json={"login": name, "display_name": who.capitalize(), "password": PASSWORD, "roles": roles},
        )  # fmt: skip
        assert r.status_code == 201, r.text
        people[who] = {"id": r.json()["id"], "h": login(client, name, PASSWORD)}

    corpus = tmp / "direction"
    corpus.mkdir()
    (corpus / "contrat-alpha.txt").write_text(
        "Contrat de maintenance Alpha. Le contrat expire le 31 mars 2027. Il doit être renouvelé par écrit.",
        encoding="utf-8",
    )
    sid = client.post("/api/v1/spaces", headers=h, json={"name": "Direction", "kind": "equipe"}).json()["id"]
    grants = [{"principal_type": "user", "principal_id": people["awa"]["id"]}]
    assert client.put(f"/api/v1/spaces/{sid}/grants", headers=h, json=grants).status_code == 200
    src = client.post(
        "/api/v1/sources", headers=h,
        json={"kind": "local_files", "name": "Direction", "space_id": sid, "config": {"roots": [str(corpus)]},
              "inherit_space_access": True},
    ).json()["id"]  # fmt: skip
    assert client.post(f"/api/v1/sources/{src}/sync", headers=h).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    admin = create_engine(database["admin_url"])
    with admin.connect() as c:
        doc = str(
            c.execute(
                text("SELECT id FROM documents WHERE org_id = :o AND filename = 'contrat-alpha.txt'"),
                {"o": ids["org_id"]},
            ).scalar_one()
        )
    return {"client": client, "model": model, "admin": admin, "org": ids["org_id"], "doc": doc, **people}


def _audit(env, action):
    with env["admin"].connect() as c:
        return (
            c.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = :a ORDER BY id"),
                {"o": env["org"], "a": action},
            )
            .scalars()
            .all()
        )


def test_tache_affectee_droits_et_document_masque(env):
    c, awa, bob, carla, eve = env["client"], env["awa"], env["bob"], env["carla"], env["eve"]
    body = {
        "title": "Renouveler le contrat Alpha",
        "description": "Clause de renouvellement écrit",
        "priority": "haute",
        "due_date": "2027-03-31",
        "assignee_id": bob["id"],
        "document_id": env["doc"],
    }
    # Personne qui ne peut pas recevoir de tâche (auditeur) ; document hors de portée de l'auteur.
    assert c.post("/api/v1/tasks", headers=awa["h"], json={**body, "assignee_id": eve["id"]}).status_code == 422
    assert c.post("/api/v1/tasks", headers=bob["h"], json={**body, "assignee_id": carla["id"]}).status_code == 422
    r = c.post("/api/v1/tasks", headers=awa["h"], json=body)
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["document"] == {"id": env["doc"], "title": task["document"]["title"]} and task["document"]["title"]
    tid = task["id"]

    # Bob : la tâche l'attend (non vue), mais le document lui reste masqué.
    assert c.get("/api/v1/tasks/summary", headers=bob["h"]).json() == {"open": 1, "unseen": 1, "overdue": 0}
    mine = c.get("/api/v1/tasks", headers=bob["h"]).json()["items"]
    assert [t["id"] for t in mine] == [tid] and mine[0]["unseen"] is True
    detail = c.get(f"/api/v1/tasks/{tid}", headers=bob["h"]).json()
    assert detail["document"] == {"id": None, "title": None, "hidden": True}
    assert detail["can"] == {"edit": False, "status": True, "decide": False, "delete": False, "comment": True}
    assert c.get("/api/v1/tasks/summary", headers=bob["h"]).json()["unseen"] == 0
    # Personne étrangère à la tâche : introuvable.
    assert c.get(f"/api/v1/tasks/{tid}", headers=carla["h"]).status_code == 404
    assert c.post(f"/api/v1/tasks/{tid}/comments", headers=carla["h"], json={"body": "?"}).status_code == 404

    # Bob ne modifie pas la tâche ; il la commente et la fait avancer.
    assert c.patch(f"/api/v1/tasks/{tid}", headers=bob["h"], json={"title": "Autre"}).status_code == 403
    assert c.post(f"/api/v1/tasks/{tid}/comments", headers=bob["h"], json={"body": "Je m'en occupe"}).status_code == 201
    assert c.post(f"/api/v1/tasks/{tid}/status", headers=bob["h"], json={"status": "en_cours"}).json()["status"] == (
        "en_cours"
    )
    # Awa réaffecte à Carla : Carla la voit, non vue ; l'échéance change, tracée.
    r = c.patch(f"/api/v1/tasks/{tid}", headers=awa["h"], json={"assignee_id": carla["id"], "due_date": "2027-03-15"})
    assert r.status_code == 200 and r.json()["assignee"]["name"] == "Carla"
    assert c.get("/api/v1/tasks/summary", headers=carla["h"]).json()["unseen"] == 1
    assert c.get(f"/api/v1/tasks/{tid}", headers=bob["h"]).status_code == 404  # plus concerné
    r = c.post(f"/api/v1/tasks/{tid}/status", headers=carla["h"], json={"status": "terminee"})
    assert r.json()["status"] == "terminee" and r.json()["completed_at"]
    events = c.get(f"/api/v1/tasks/{tid}", headers=awa["h"]).json()["events"]
    assert [e["kind"] for e in events] == ["creation", "commentaire", "statut", "affectation", "echeance", "statut"]
    assert events[1]["body"] == "Je m'en occupe" and events[1]["actor"]["name"] == "Bob"

    # Une tâche « validation » isolée se clôt par une décision, pas par « terminée ».
    v = c.post(
        "/api/v1/tasks", headers=awa["h"],
        json={"title": "Valider le budget", "kind": "validation", "assignee_id": carla["id"]},
    ).json()  # fmt: skip
    assert c.post(f"/api/v1/tasks/{v['id']}/status", headers=carla["h"], json={"status": "terminee"}).status_code == 422
    assert c.post(f"/api/v1/tasks/{v['id']}/decision", headers=awa["h"], json={"decision": "approuve"}).status_code == (
        403
    )
    r = c.post(f"/api/v1/tasks/{v['id']}/decision", headers=carla["h"], json={"decision": "approuve"})
    assert r.json()["decision"] == "approuve" and r.json()["status"] == "terminee"

    # Audit : sans le texte des tâches ni des commentaires.
    created = _audit(env, "task.create")
    assert created[0] == {"genre": "tache", "origine": "manuelle", "affectee_a_soi": False, "document": True}
    assert "Renouveler" not in str(_audit(env, "task.update") + _audit(env, "task.assign") + created)
    assert _audit(env, "task.assign")[0] == {"champs": ["assignee_id", "due_date"]}
    # Suppression : auteur seulement.
    assert c.delete(f"/api/v1/tasks/{tid}", headers=carla["h"]).status_code == 403
    assert c.delete(f"/api/v1/tasks/{tid}", headers=awa["h"]).status_code == 204


def test_circuit_corrections_puis_approbation(env):
    c, awa, bob, carla, dan = env["client"], env["awa"], env["bob"], env["carla"], env["dan"]
    tpl = {t["key"]: t for t in c.get("/api/v1/tasks/templates", headers=bob["h"]).json()["items"]}
    assert [s["kind"] for s in tpl["relecture"]["steps"]] == ["tache", "validation"]
    r = c.post(
        "/api/v1/workflows", headers=awa["h"],
        json={"title": "Relecture du contrat Alpha", "template": "relecture", "document_id": env["doc"],
              "steps": [{"kind": "tache", "title": "Relire et corriger", "assignee_id": bob["id"]},
                        {"kind": "validation", "title": "Approuver", "assignee_id": carla["id"]}]},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    wf = r.json()
    wid = wf["id"]
    step1, step2 = (s["id"] for s in wf["steps"])
    assert [s["status"] for s in wf["steps"]] == ["a_faire", "bloquee"] and wf["current_position"] == 1

    # Carla voit le circuit (participante) mais sa validation n'est pas encore « à faire ».
    assert c.get("/api/v1/tasks", headers=carla["h"]).json()["items"] == []
    assert [w["id"] for w in c.get("/api/v1/tasks?view=circuits", headers=carla["h"]).json()["items"]] == [wid]
    assert c.get(f"/api/v1/workflows/{wid}", headers=dan["h"]).status_code == 404
    r = c.post(f"/api/v1/tasks/{step2}/decision", headers=carla["h"], json={"decision": "approuve"})
    assert r.status_code == 409 and r.json()["code"] == "task.not_open"
    assert c.post(f"/api/v1/tasks/{step2}/status", headers=carla["h"], json={"status": "en_cours"}).status_code == 409

    # Bob termine : la validation s'ouvre pour Carla.
    c.post(f"/api/v1/tasks/{step1}/status", headers=bob["h"], json={"status": "terminee"})
    assert c.get("/api/v1/tasks/summary", headers=carla["h"]).json()["unseen"] >= 1
    assert c.get(f"/api/v1/workflows/{wid}", headers=awa["h"]).json()["current_position"] == 2
    # Ni Bob, ni l'administratrice ne décident à la place de Carla.
    for who in (bob, awa):
        r = c.post(f"/api/v1/tasks/{step2}/decision", headers=who["h"], json={"decision": "approuve"})
        assert r.status_code == 403
    # Corrections : commentaire obligatoire ; l'étape de Bob se rouvre.
    r = c.post(f"/api/v1/tasks/{step2}/decision", headers=carla["h"], json={"decision": "corrections"})
    assert r.status_code == 422 and r.json()["code"] == "task.comment_required"
    r = c.post(
        f"/api/v1/tasks/{step2}/decision", headers=carla["h"],
        json={"decision": "corrections", "comment": "Préciser la date de préavis"},
    )  # fmt: skip
    assert r.status_code == 200 and r.json()["status"] == "bloquee"
    detail = c.get(f"/api/v1/workflows/{wid}", headers=bob["h"]).json()
    assert [s["status"] for s in detail["steps"]] == ["a_faire", "bloquee"]
    assert detail["steps"][1]["decision"] == "corrections"
    # Une étape de circuit ne se rouvre ni ne s'annule seule.
    assert c.post(f"/api/v1/tasks/{step1}/status", headers=bob["h"], json={"status": "annulee"}).status_code == 409
    assert c.delete(f"/api/v1/tasks/{step1}", headers=awa["h"]).status_code == 409

    c.post(f"/api/v1/tasks/{step1}/status", headers=bob["h"], json={"status": "terminee"})
    r = c.post(f"/api/v1/tasks/{step2}/decision", headers=carla["h"], json={"decision": "approuve"})
    assert r.json()["workflow"]["status"] == "termine"
    detail = c.get(f"/api/v1/workflows/{wid}", headers=awa["h"]).json()
    assert detail["status"] == "termine" and detail["completed_at"] and detail["can_cancel"] is False
    kinds = [(e["kind"], (e["data"] or {}).get("decision") or (e["data"] or {}).get("etat")) for e in detail["events"]]
    assert (
        ("decision", "corrections") in kinds
        and ("decision", "approuve") in kinds
        and kinds[-1]
        == (
            "circuit",
            "termine",
        )
    )
    assert any(e["body"] == "Préciser la date de préavis" for e in detail["events"])
    assert _audit(env, "workflow.create")[-1] == {"etapes": 2, "validations": 1, "modele": "relecture"}
    assert [d["decision"] for d in _audit(env, "task.decision")][-2:] == ["corrections", "approuve"]


def test_circuit_refuse_et_annule(env):
    c, awa, bob, carla = env["client"], env["awa"], env["bob"], env["carla"]

    def circuit(owner, first_kind="validation"):
        r = c.post(
            "/api/v1/workflows", headers=owner["h"],
            json={"title": "Demande d'achat", "steps": [
                {"kind": first_kind, "title": "Accord du responsable", "assignee_id": carla["id"]},
                {"kind": "tache", "title": "Passer la commande", "assignee_id": bob["id"]}]},
        )  # fmt: skip
        assert r.status_code == 201, r.text
        return r.json()

    wf = circuit(bob)  # tout le monde peut lancer un circuit
    first = wf["steps"][0]["id"]
    r = c.post(f"/api/v1/tasks/{first}/decision", headers=carla["h"], json={"decision": "corrections", "comment": "x"})
    assert r.status_code == 422 and r.json()["code"] == "task.no_previous"
    refus = {"decision": "refuse", "comment": "Hors budget"}
    r = c.post(f"/api/v1/tasks/{first}/decision", headers=carla["h"], json=refus)
    assert r.json()["workflow"]["status"] == "refuse"
    detail = c.get(f"/api/v1/workflows/{wf['id']}", headers=bob["h"]).json()
    assert [s["status"] for s in detail["steps"]] == ["terminee", "annulee"] and detail["status"] == "refuse"

    wf = circuit(awa, "tache")
    assert c.post(f"/api/v1/workflows/{wf['id']}/cancel", headers=bob["h"], json={}).status_code == 403
    r = c.post(f"/api/v1/workflows/{wf['id']}/cancel", headers=awa["h"], json={"reason": "Projet abandonné"})
    assert r.json()["status"] == "annule" and {s["status"] for s in r.json()["steps"]} == {"annulee"}
    assert c.post(f"/api/v1/workflows/{wf['id']}/cancel", headers=awa["h"], json={}).status_code == 409
    # Circuits : trop court, modèle inconnu.
    one = [{"kind": "tache", "title": "Seule étape", "assignee_id": bob["id"]}]
    assert c.post("/api/v1/workflows", headers=awa["h"], json={"title": "Court", "steps": one}).status_code == 422
    r = c.post("/api/v1/workflows", headers=awa["h"], json={"title": "Modèle", "template": "inconnu", "steps": one * 2})
    assert r.status_code == 422


def test_actions_suggerees_gardees_et_jamais_executees(env):
    c, model, awa, bob = env["client"], env["model"], env["awa"], env["bob"]
    r = c.post("/api/v1/chat", headers=awa["h"], json={"question": "Quand expire le contrat de maintenance Alpha ?"})
    events = sse_events(r.text)
    meta = dict(events)["meta"]
    message_id = meta["message_id"]
    assert dict(events)["done"]["insufficient"] is False

    model.down = True
    assert c.post(f"/api/v1/messages/{message_id}/actions", headers=awa["h"]).json() == {
        "items": [],
        "available": False,
        "cached": False,
    }
    model.down = False
    model.actions = (
        "TACHE | Renouveler le contrat de maintenance Alpha | 2027-03-31 | haute | Le contrat expire le 31 mars 2027.\n"
        "CIRCUIT-RELECTURE | Relire le renouvellement | 2027-06-01 | normale | Date inventée écartée.\n"
    )
    tasks_before = c.get("/api/v1/tasks?view=confiees&etat=toutes", headers=awa["h"]).json()["items"]
    before = len(model.calls)
    r = c.post(f"/api/v1/messages/{message_id}/actions", headers=awa["h"]).json()
    assert r["available"] is True and r["cached"] is False
    assert [(s["kind"], s["template"], s["due_date"]) for s in r["items"]] == [
        ("tache", None, "2027-03-31"),
        ("circuit", "relecture", None),
    ]
    call = model.calls[-1]
    assert call[0].content == SUGGEST_PROMPT and "RÉPONSE" in call[-1].content and "[1]" not in call[-1].content
    # Rien n'a été créé ; un second appel relit la copie sans solliciter le modèle.
    assert c.get("/api/v1/tasks?view=confiees&etat=toutes", headers=awa["h"]).json()["items"] == tasks_before
    again = c.post(f"/api/v1/messages/{message_id}/actions", headers=awa["h"]).json()
    assert again["cached"] is True and again["items"] == r["items"] and len(model.calls) == before + 1
    # La réponse d'une autre personne : introuvable.
    assert c.post(f"/api/v1/messages/{message_id}/actions", headers=bob["h"]).status_code == 404
    assert _audit(env, "actions.suggest") == [{"suggestions": 2}]

    # Une personne valide la suggestion : tâche créée, liée à la réponse.
    s = r["items"][0]
    r = c.post(
        "/api/v1/tasks", headers=awa["h"],
        json={"title": s["title"], "description": s["detail"], "priority": s["priority"], "due_date": s["due_date"],
              "assignee_id": bob["id"], "message_id": message_id, "origin": "suggestion"},
    )  # fmt: skip
    assert r.status_code == 201 and r.json()["conversation_id"] == meta["conversation_id"]
    linked = c.get(f"/api/v1/tasks?message_id={message_id}", headers=awa["h"]).json()["items"]
    assert [t["origin"] for t in linked] == ["suggestion"]
    # Bob voit la tâche, pas la conversation d'Awa ; il ne peut pas lier une tâche à cette réponse.
    assert c.get(f"/api/v1/tasks/{linked[0]['id']}", headers=bob["h"]).json()["conversation_id"] is None
    r = c.post(
        "/api/v1/tasks", headers=bob["h"],
        json={"title": "Copie", "assignee_id": bob["id"], "message_id": message_id},
    )  # fmt: skip
    assert r.status_code == 422
    people = c.get("/api/v1/tasks/people", headers=bob["h"]).json()["items"]
    assert {p["name"] for p in people} >= {"Awa", "Bob", "Carla", "Dan"} and "Eve" not in {p["name"] for p in people}
    assert set(people[0]) == {"id", "name", "me"}
