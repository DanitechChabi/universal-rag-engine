# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Renommage assisté de bout en bout (ADR-0040) : règle, propositions justifiées par le contenu,
autorisation explicite de l'utilisateur, fichier modifié entre-temps, jamais d'écrasement,
journal d'audit, retour arrière, droits et isolement des organisations."""

from __future__ import annotations

import json
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"

SIKA = """Coopérative agricole Sika — Procès-verbal du conseil d'administration
Séance du 14 novembre 2026, à Lokossa.
Article 1 - Budget. Le budget d'investissement 2027 est fixé à 27 500 000 FCFA."""
BAOBAB = """Note interne du projet Baobab.
La réunion de suivi a lieu chaque mardi à 9 heures."""
FACTURE = """FACTURE n° 2026-118 du 3 décembre 2026
Client : Pharmacie du Port, Cotonou. Montant : 1 250 000 FCFA."""

RULE = {
    "template": "{date}_{type}_{tiers}_{objet}",
    "fields": [
        {"name": "date", "kind": "date", "description": "date du document"},
        {"name": "type", "kind": "list", "values": ["PV", "CONTRAT", "FACTURE", "NOTE"]},
        {"name": "tiers", "kind": "text", "max_length": 30, "description": "organisme concerné"},
        {"name": "objet", "kind": "text", "max_length": 40, "description": "objet"},
    ],
}


class NamingAdapter:
    """Modèle factice : réponses justifiées pour le PV et la facture ; pour la note Baobab, il
    invente une date et un organisme absents du document (rejetés par le serveur)."""

    def __init__(self) -> None:
        self.calls = 0

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.calls += 1
        document = messages[-1].content
        result.tokens_in, result.tokens_out = 300, 60
        if "Sika" in document:
            answer = {
                "date": {"valeur": "2026-11-14", "extrait": "Séance du 14 novembre 2026"},
                "type": {"valeur": "PV", "extrait": "Procès-verbal du conseil d'administration"},
                "tiers": {"valeur": "Coopérative Sika", "extrait": "Coopérative agricole Sika"},
                "objet": {"valeur": "Conseil d'administration", "extrait": "Procès-verbal du conseil d'administration"},
            }
        elif "FACTURE" in document:
            answer = {
                "date": {"valeur": "2026-12-03", "extrait": "FACTURE n° 2026-118 du 3 décembre 2026"},
                "type": {"valeur": "FACTURE", "extrait": "FACTURE n° 2026-118"},
                "tiers": {"valeur": "Pharmacie du Port", "extrait": "Client : Pharmacie du Port"},
                "objet": {"valeur": "Facture 2026-118", "extrait": "FACTURE n° 2026-118"},
            }
        else:
            answer = {
                "date": {"valeur": "2026-01-01", "extrait": "réunion de suivi le 1er janvier 2026"},
                "type": {"valeur": "NOTE", "extrait": "Note interne du projet Baobab"},
                "tiers": {"valeur": "Banque Atlantique", "extrait": "Banque Atlantique"},
                "objet": {"valeur": "Suivi Baobab", "extrait": "Note interne du projet Baobab"},
            }
        yield "Voici le résultat : " + json.dumps(answer, ensure_ascii=False)


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("renommage")
    corpus = tmp / "dossier"
    corpus.mkdir()
    (corpus / "scan0034.txt").write_text(SIKA, encoding="utf-8")
    (corpus / "Document final v2 (1).txt").write_text(BAOBAB, encoding="utf-8")
    (corpus / "facture.txt").write_text(FACTURE, encoding="utf-8")
    adapter = NamingAdapter()
    router = ModelRouter({"fake": adapter}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    orgs = [
        bootstrap(
            database["admin_url"],
            name,
            f"{slug}-{uuid.uuid4().hex[:6]}",
            f"admin.{slug}.{uuid.uuid4().hex[:6]}",
            PASSWORD,
            f"Admin {name}",
        )  # fmt: skip
        for name, slug in (("Cabinet A", "cab-a"), ("Cabinet B", "cab-b"))
    ]
    with create_engine(database["admin_url"]).connect() as c:
        logins = [c.execute(text("SELECT login FROM users WHERE id = :u"), {"u": o["user_id"]}).scalar() for o in orgs]
    admin = login(client, logins[0], PASSWORD)
    other_admin = login(client, logins[1], PASSWORD)
    user_login = f"ines.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users",
        headers=admin,
        json={"login": user_login, "display_name": "Inès", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    space = client.post("/api/v1/spaces", headers=admin, json={"name": "Dossiers"}).json()["id"]
    source = client.post(
        "/api/v1/sources",
        headers=admin,
        json={"kind": "local_files", "name": "Partage", "space_id": space, "config": {"roots": [str(corpus)]}},
    ).json()["id"]
    worker = Worker(state.db, state.ingestion)
    assert client.post(f"/api/v1/sources/{source}/sync", headers=admin).status_code in (200, 202)
    worker.run_until_idle()
    return {
        "client": client,
        "admin": admin,
        "other_admin": other_admin,
        "user": login(client, user_login, PASSWORD),
        "source": source,
        "corpus": corpus,
        "worker": worker,
        "adapter": adapter,
        "state": state,
    }


def _versions(env) -> int:
    with env["state"].db.anonymous() as conn:
        return conn.execute(text("SELECT count(*) FROM document_versions")).scalar_one()


def test_renommage_de_bout_en_bout(env):
    c, admin, corpus, source = env["client"], env["admin"], env["corpus"], env["source"]

    # 1. Règles : réservées aux administrateurs documentaires, validées.
    assert (
        c.post("/api/v1/admin/naming-rules", headers=env["user"], json={"name": "x", "definition": RULE}).status_code
        == 403
    )
    bad = {"name": "Mauvaise", "definition": {"template": "{date}/{type}", "fields": []}}
    assert c.post("/api/v1/admin/naming-rules", headers=admin, json=bad).status_code == 422
    r = c.post(
        "/api/v1/admin/naming-rules", headers=admin, json={"name": "Cabinet", "definition": RULE, "is_default": True}
    )
    assert r.status_code == 201, r.text

    # 2. Fermé par défaut : la source n'autorise pas l'écriture.
    r = c.post("/api/v1/renaming/batches", headers=admin, json={"source_id": source})
    assert r.status_code == 403 and r.json()["code"] == "renaming.disabled"
    assert (
        c.put(f"/api/v1/admin/sources/{source}/renaming", headers=env["user"], json={"enabled": True}).status_code
        == 403
    )
    assert c.put(f"/api/v1/admin/sources/{source}/renaming", headers=admin, json={"enabled": True}).status_code == 204
    r = c.post("/api/v1/renaming/batches", headers=env["user"], json={"source_id": source})
    assert r.status_code == 403  # simple utilisateur : pas de droit de renommage sur un partage

    # 3. Lot : rien n'est renommé tant que personne n'a décidé.
    r = c.post("/api/v1/renaming/batches", headers=admin, json={"source_id": source})
    assert r.status_code == 201, r.text
    batch = r.json()
    assert {p["status"] for p in batch["proposals"]} == {"pending"} and len(batch["proposals"]) == 3
    by_old = {}
    for p in batch["proposals"]:
        r = c.post(f"/api/v1/renaming/proposals/{p['id']}/propose", headers=admin)
        assert r.status_code == 200, r.text
        by_old[p["old_name"]] = r.json()
    assert sorted(os.listdir(corpus)) == ["Document final v2 (1).txt", "facture.txt", "scan0034.txt"]

    pv, note, facture = by_old["scan0034.txt"], by_old["Document final v2 (1).txt"], by_old["facture.txt"]
    assert pv["status"] == "proposed"
    assert pv["proposed_name"] == "2026-11-14_PV_Cooperative-Sika_Conseil-d-administration.txt"
    assert {f["name"]: f["evidence"] for f in pv["fields"]}["date"] == "Séance du 14 novembre 2026"
    # Note Baobab : date et organisme inventés par l'IA rejetés, aucun nom proposé.
    assert note["status"] == "incomplete" and note["proposed_name"] is None
    reasons = {f["name"]: f["reason"] for f in note["fields"]}
    assert reasons["date"] == "passage introuvable dans le document"
    assert reasons["tiers"] == "passage introuvable dans le document"
    assert facture["status"] == "proposed"

    # 4. Autorisation du nom exact affiché : fichier renommé, index suivi sans réindexation.
    versions = _versions(env)
    r = c.post(
        f"/api/v1/renaming/batches/{batch['id']}/decisions",
        headers=admin,
        json={"decisions": [{"proposal_id": pv["id"], "action": "approve", "name": pv["proposed_name"]}]},
    )
    assert r.status_code == 200 and r.json()["applied"] == 1, r.text
    assert (corpus / pv["proposed_name"]).read_text(encoding="utf-8") == SIKA
    assert not (corpus / "scan0034.txt").exists()
    env["worker"].run_until_idle()  # synchronisation de contrôle
    assert _versions(env) == versions  # aucune réindexation
    docs = c.get("/api/v1/documents", headers=admin, params={"source_id": source}).json()["items"]
    names = {d["filename"] for d in docs if d.get("status") != "deleted"}
    assert pv["proposed_name"] in names and "scan0034.txt" not in names

    # 5. Fichier modifié après la proposition : autorisation refusée, rien n'est renommé.
    (corpus / "facture.txt").write_text(FACTURE + "\nAvoir joint.", encoding="utf-8")
    r = c.post(
        f"/api/v1/renaming/batches/{batch['id']}/decisions",
        headers=admin,
        json={"decisions": [{"proposal_id": facture["id"], "action": "approve", "name": facture["proposed_name"]}]},
    )
    assert r.json()["results"][0]["status"] == "stale" and (corpus / "facture.txt").exists()

    # 6. Nom corrigé par l'utilisateur : extension imposée, jamais d'écrasement, puis accepté.
    def decide(name):
        return c.post(
            f"/api/v1/renaming/batches/{batch['id']}/decisions",
            headers=admin,
            json={"decisions": [{"proposal_id": note["id"], "action": "approve", "name": name}]},
        ).json()["results"][0]

    assert "extension" in decide("Note Baobab.pdf")["detail"]
    assert "invalide" in decide("../Note.txt")["detail"]
    assert decide("facture.txt")["status"] == "failed"  # nom d'un autre fichier : refusé
    assert (corpus / "facture.txt").read_text(encoding="utf-8").endswith("Avoir joint.")
    assert decide("2026_NOTE_Baobab_Suivi.txt")["status"] == "applied"
    assert decide("autre.txt")["detail"] == "déjà décidé"

    # 7. Journal d'audit : qui a autorisé quoi.
    audit = c.get("/api/v1/admin/audit", headers=admin, params={"action": "document.rename"}).json()["items"]
    renamed = {(a["details"]["old"], a["details"]["new"]) for a in audit if a["action"] == "document.rename"}
    assert ("scan0034.txt", pv["proposed_name"]) in renamed
    assert ("Document final v2 (1).txt", "2026_NOTE_Baobab_Suivi.txt") in renamed

    # 8. Autre organisation : lot invisible.
    assert c.get(f"/api/v1/renaming/batches/{batch['id']}", headers=env["other_admin"]).status_code == 404

    # 9. Retour arrière du lot : anciens noms rendus.
    r = c.post(f"/api/v1/renaming/batches/{batch['id']}/revert", headers=admin)
    assert r.status_code == 200 and r.json()["reverted"] == 2, r.text
    assert sorted(os.listdir(corpus)) == ["Document final v2 (1).txt", "facture.txt", "scan0034.txt"]
    statuses = {
        p["old_name"]: p["status"]
        for p in c.get(f"/api/v1/renaming/batches/{batch['id']}", headers=admin).json()["proposals"]
    }
    assert statuses == {"scan0034.txt": "reverted", "Document final v2 (1).txt": "reverted", "facture.txt": "stale"}
    env["worker"].run_until_idle()
    assert _versions(env) == versions

    # 10. Verrou retiré : plus aucune décision possible sur la source.
    assert c.put(f"/api/v1/admin/sources/{source}/renaming", headers=admin, json={"enabled": False}).status_code == 204
    r = c.post(
        f"/api/v1/renaming/batches/{batch['id']}/decisions",
        headers=admin,
        json={"decisions": [{"proposal_id": facture["id"], "action": "refuse"}]},
    )
    assert r.status_code == 403


def test_renommage_de_ses_propres_documents(env, monkeypatch, tmp_path):
    """« Mes documents » : la personne renomme ses seuls dépôts, après son autorisation, sans
    verrou administrateur (ADR-0040, point 6) ; personne d'autre ne voit ni ne décide."""
    c, admin = env["client"], env["admin"]
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(tmp_path / "depots"))
    assert c.put("/api/v1/admin/settings/uploads", headers=admin, json={"enabled": True}).status_code == 204
    r = c.post(
        "/api/v1/me/documents",
        params={"name": "scan0099.txt"},
        headers={**env["user"], "content-type": "application/octet-stream"},
        content=SIKA.encode(),
    )
    assert r.status_code in (200, 201), r.text
    env["worker"].run_until_idle()
    mine = c.get("/api/v1/me/documents", headers=env["user"]).json()
    assert mine["naming_rule"] == "Cabinet" and mine["source_id"]
    assert mine["items"][0]["status"].startswith("indexed")

    # Un administrateur ne décide pas pour la personne ; elle seule prépare et autorise.
    r = c.post("/api/v1/renaming/batches", headers=admin, json={"source_id": mine["source_id"]})
    assert r.status_code == 404
    r = c.post("/api/v1/renaming/batches", headers=env["user"], json={"source_id": mine["source_id"]})
    assert r.status_code == 201, r.text
    batch = r.json()
    (proposal,) = batch["proposals"]
    proposal = c.post(f"/api/v1/renaming/proposals/{proposal['id']}/propose", headers=env["user"]).json()
    assert proposal["status"] == "proposed", proposal
    name = proposal["proposed_name"]
    assert name.startswith("2026-11-14_PV_") and name.endswith(".txt")
    r = c.post(
        f"/api/v1/renaming/batches/{batch['id']}/decisions",
        headers=env["user"],
        json={"decisions": [{"proposal_id": proposal["id"], "action": "approve", "name": name}]},
    )
    assert r.status_code == 200 and r.json()["applied"] == 1, r.text
    assert [i["name"] for i in c.get("/api/v1/me/documents", headers=env["user"]).json()["items"]] == [name]

    r = c.post(f"/api/v1/renaming/batches/{batch['id']}/revert", headers=env["user"])
    assert r.status_code == 200 and r.json()["reverted"] == 1
    assert [i["name"] for i in c.get("/api/v1/me/documents", headers=env["user"]).json()["items"]] == ["scan0099.txt"]


def test_synchronisation_au_meme_instant(env):
    """Une synchronisation a déjà vu le nouveau nom : le fichier reprend le sien, le lot continue (ADR-0122)."""
    c, admin, corpus = env["client"], env["admin"], env["corpus"]
    url = f"/api/v1/admin/sources/{env['source']}/renaming"
    assert c.put(url, headers=admin, json={"enabled": True}).status_code == 204
    (corpus / "course.txt").write_text(FACTURE + "\nExemplaire de contrôle", encoding="utf-8")
    assert c.post(f"/api/v1/sources/{env['source']}/sync", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    items = c.get("/api/v1/documents", headers=admin, params={"q": "course"}).json()["items"]
    r = c.post("/api/v1/renaming/batches", headers=admin,
               json={"source_id": env["source"], "document_ids": [items[0]["id"]]})  # fmt: skip
    batch = r.json()
    done = c.post(f"/api/v1/renaming/proposals/{batch['proposals'][0]['id']}/propose", headers=admin).json()
    name = done["proposed_name"]
    org = uuid.UUID(_org_of(env))
    with env["state"].db.org(org) as conn:  # la fiche que la synchronisation vient de créer pour le nouveau nom
        conn.execute(
            text("""INSERT INTO documents (org_id, source_id, external_id, title, filename)
                    SELECT org_id, source_id, replace(external_id, 'course.txt', :n), 'x', :n FROM documents
                    WHERE id = :d"""),
            {"n": name, "d": items[0]["id"]},
        )
    r = c.post(f"/api/v1/renaming/batches/{batch['id']}/decisions", headers=admin,
               json={"decisions": [{"proposal_id": done["id"], "action": "approve", "name": name}]})  # fmt: skip
    assert r.status_code == 200, r.text
    (result,) = r.json()["results"]
    assert result["status"] == "failed" and "synchronisation" in result["detail"]
    assert (corpus / "course.txt").is_file() and not (corpus / name).exists()

    # Même situation au retour arrière : le fichier garde son nouveau nom, rien n'est à moitié fait.
    with env["state"].db.org(org) as conn:
        conn.execute(text("DELETE FROM documents WHERE filename = :n AND title = 'x'"), {"n": name})
    r = c.post(f"/api/v1/renaming/batches/{batch['id']}/decisions", headers=admin,
               json={"decisions": [{"proposal_id": done["id"], "action": "approve", "name": name}]})  # fmt: skip
    assert r.json()["applied"] == 1, r.text
    with env["state"].db.org(org) as conn:
        conn.execute(
            text("""INSERT INTO documents (org_id, source_id, external_id, title, filename)
                    SELECT org_id, source_id, replace(external_id, :n, 'course.txt'), 'x', 'course.txt'
                    FROM documents WHERE id = :d"""),
            {"n": name, "d": items[0]["id"]},
        )
    r = c.post(f"/api/v1/renaming/batches/{batch['id']}/revert", headers=admin)
    assert r.status_code == 200 and r.json()["reverted"] == 0, r.text
    assert (corpus / name).is_file() and not (corpus / "course.txt").exists()


def _org_of(env) -> str:
    me = env["client"].get("/api/v1/auth/me", headers=env["admin"]).json()["login"]
    with env["state"].db.anonymous() as conn:
        return str(conn.execute(text("SELECT org_id FROM urag_auth_lookup(:l)"), {"l": me}).scalar_one())
