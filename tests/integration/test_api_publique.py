# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""API publique (ADR-0084) : clés d'API par organisation, réponses citées, périmètre qui restreint sans
jamais élargir, espaces personnels exclus, permissions, quotas et débit des offres, question non aboutie
rendue, révocation immédiate, isolation entre organisations, audit sans contenu, schéma OpenAPI."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec, ProviderError
from urag_core.citations import INSUFFICIENT
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
API = "/api/public/v1"
SECRET_QUESTION = "Combien de jours de congés annuels ZORGLUB-91 ?"


class Modele:
    """Modèle factice : cite l'extrait [1] s'il en reçoit un ; peut tomber en panne sur demande."""

    def __init__(self) -> None:
        self.down = False

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        if self.down:
            raise ProviderError("modèle arrêté")
        result.tokens_in, result.tokens_out = 40, 10
        yield "Selon le document, voici la réponse [1]." if "[1]" in messages[-1].content else INSUFFICIENT


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("api")
    model = Modele()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"api-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Société Kpossi", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    bob_login = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users",
        headers=h,
        json={"login": bob_login, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    bob = {"id": r.json()["id"], "login": bob_login}
    awa = str(ids["user_id"])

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

    rh, _ = space(
        "Ressources humaines",
        "equipe",
        "Congés annuels : trente jours ouvrables par an et par salarié.",
        [awa, bob["id"]],
    )
    achats, _ = space(
        "Achats", "equipe", "Demande d'achat : bon signé par le chef de service puis visa du contrôle.", [awa]
    )
    paie, _ = space("Paie", "equipe", "Grille des salaires : confidentiel, service paie seulement.", [bob["id"]])
    perso, _ = space("Carnet d'Awa", "equipe", "Congés annuels personnels : note privée d'Awa, quarante jours.", [awa])
    Worker(state.db, state.ingestion).run_until_idle()
    admin = create_engine(database["admin_url"])
    with admin.begin() as c:  # espace personnel (« Mes documents ») : jamais lu par une clé
        c.execute(text("UPDATE spaces SET kind = 'personnel' WHERE id = :s"), {"s": perso})
    return {
        "client": client, "h": h, "bob": bob, "model": model, "admin": admin, "org": ids["org_id"], "awa": awa,
        "rh": rh, "achats": achats, "perso": perso, "paie": paie, "database": database, "state": state,
    }  # fmt: skip


def _plan(env, value: dict | None) -> None:
    with env["admin"].begin() as c:
        c.execute(text("DELETE FROM settings WHERE org_id = :o AND key = 'api.plan'"), {"o": env["org"]})
        c.execute(text("DELETE FROM api_rate WHERE org_id = :o"), {"o": env["org"]})
        if value:
            c.execute(
                text("INSERT INTO settings (org_id, key, value) VALUES (:o, 'api.plan', CAST(:v AS jsonb))"),
                {"o": env["org"], "v": json.dumps(value)},
            )


def _key(env, **body) -> dict:
    r = env["client"].post("/api/v1/admin/api-keys", headers=env["h"], json={"name": "Intranet", **body})
    assert r.status_code == 201, r.text
    return r.json()


def _auth(key: dict) -> dict:
    return {"Authorization": f"Bearer {key['key']}"}


def _audit(env, action: str) -> list:
    with env["admin"].connect() as c:
        return c.execute(
            text("SELECT details FROM audit_log WHERE org_id = :o AND action = :a ORDER BY id"),
            {"o": env["org"], "a": action},
        ).scalars().all()  # fmt: skip


def _fresh_minute():
    # Les essais de débit tiennent dans une même minute.
    if datetime.now(UTC).second > 45:
        time.sleep(61 - datetime.now(UTC).second)


def test_cles_reponses_citees_et_perimetre(env):
    c, h = env["client"], env["h"]
    _plan(env, {"plan": "entreprise"})

    # 0. Schéma OpenAPI public : routes publiques seulement, toujours publié.
    schema = c.get(f"{API}/openapi.json").json()
    assert schema["info"]["title"] == "API Ragoria"
    assert {"/questions", "/search", "/documents", "/me"} <= set(schema["paths"])
    assert not any("admin" in p for p in schema["paths"])
    assert c.get(f"{API}/docs").status_code == 200

    # 1. Portée avant création : espaces partagés seulement, aucun titre de document.
    reach = c.post("/api/v1/admin/api-keys/reach", headers=h, json={}).json()
    assert {s["name"] for s in reach["spaces"]} >= {"Ressources humaines", "Achats"}
    assert reach["documents"] == 2 and reach["personal_included"] is False and reach["beyond_yours"] == 0
    assert "Carnet" not in json.dumps(reach)

    # 2. Création : la clé n'est montrée qu'une fois.
    key = _key(env)
    assert key["key"].startswith("rgr_") and key["prefix"] == key["key"][:12]
    assert key["scopes"] == ["questions", "search", "documents:read"]
    listing = c.get("/api/v1/admin/api-keys", headers=h).json()
    assert key["key"] not in json.dumps(listing) and listing["plan"]["plan"] == "entreprise"
    with env["admin"].connect() as db:
        stored = db.execute(text("SELECT token_hash FROM api_keys WHERE id = :k"), {"k": key["id"]}).scalar_one()
    assert key["key"].encode() not in bytes(stored)

    # 3. Sans clé, ou avec une fausse : 401 au format problem+json.
    r = c.get(f"{API}/me")
    assert r.status_code == 401 and r.json()["code"] == "api.invalid_key"
    assert r.headers["content-type"].startswith("application/problem+json")
    assert c.get(f"{API}/me", headers={"Authorization": "Bearer rgr_faux"}).status_code == 401

    # 4. /me et en-têtes de débit ; X-API-Key accepté aussi.
    r = c.get(f"{API}/me", headers={"X-API-Key": key["key"]})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["organization"] == "Société Kpossi" and me["account"] == "Awa" and me["plan"]["plan"] == "entreprise"
    assert int(r.headers["RateLimit-Limit"]) == 120

    # 5. Espaces et documents : jamais l'espace personnel.
    spaces = c.get(f"{API}/spaces", headers=_auth(key)).json()
    assert {s["name"] for s in spaces} == {"Ressources humaines", "Achats", "Paie"}
    docs = c.get(f"{API}/documents", headers=_auth(key)).json()
    assert len(docs["items"]) == 2 and all(d["ready"] for d in docs["items"])
    assert "Carnet" not in json.dumps(docs)
    page = c.get(f"{API}/documents", headers=_auth(key), params={"limit": 1}).json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    page2 = c.get(f"{API}/documents", headers=_auth(key), params={"limit": 1, "cursor": page["next_cursor"]}).json()
    assert (
        len(page2["items"]) == 1 and page2["items"][0]["id"] != page["items"][0]["id"] and page2["next_cursor"] is None
    )
    one = c.get(f"{API}/documents/{page['items'][0]['id']}", headers=_auth(key))
    assert one.status_code == 200 and one.json()["space"]["name"] in {"Ressources humaines", "Achats"}
    with env["admin"].connect() as db:
        perso_doc = db.execute(
            text("SELECT d.id FROM documents d JOIN sources s ON s.id = d.source_id WHERE s.space_id = :s"),
            {"s": env["perso"]},
        ).scalar_one()
    assert c.get(f"{API}/documents/{perso_doc}", headers=_auth(key)).json()["code"] == "document.not_found"

    # 6. Question : réponse citée, quota décompté, conversation hors historique web.
    r = c.post(f"{API}/questions", headers=_auth(key), json={"question": SECRET_QUESTION})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["insufficient"] is False and a["citations"][0]["title"].startswith("Ressources")
    assert "trente jours" in a["citations"][0]["excerpt"] and "quarante" not in json.dumps(a)
    assert a["model_locality"] == "local" and a["usage"]["used"] == 1
    assert r.headers["X-Quota-Remaining"] == str(50000 - 1)
    web_list = c.get("/api/v1/conversations", headers=h).json()["items"]
    assert a["conversation_id"] not in {x["id"] for x in web_list}

    # 7. Question de suite dans la même conversation ; une conversation web n'est pas reprise par la clé.
    r = c.post(
        f"{API}/questions",
        headers=_auth(key),
        json={"question": "Et pour un salarié ?", "conversation_id": a["conversation_id"]},
    )
    assert r.status_code == 200 and r.json()["conversation_id"] == a["conversation_id"]
    from tests.integration.conftest import sse_events as parse

    web = parse(c.post("/api/v1/chat", headers=h, json={"question": "Congés annuels ?"}).text)
    web_conv = next(d for n, d in web if n == "meta")["conversation_id"]
    r = c.post(f"{API}/questions", headers=_auth(key), json={"question": "Suite ?", "conversation_id": web_conv})
    assert r.status_code == 404 and r.json()["code"] == "conversation.not_found"

    # 7 bis. Relire la conversation de la clé ; ouvrir le document cité (droits revérifiés).
    conv = c.get(f"{API}/conversations/{a['conversation_id']}", headers=_auth(key)).json()
    assert [m["role"] for m in conv["messages"]] == ["question", "answer", "question", "answer"]
    assert conv["messages"][1]["citations"][0]["content_url"] == a["citations"][0]["content_url"]
    assert c.get(f"{API}/conversations/{web_conv}", headers=_auth(key)).status_code == 404
    opened = c.get(a["citations"][0]["content_url"], headers=_auth(key))
    assert opened.status_code == 200 and "trente jours" in opened.text
    assert c.get(f"{API}/documents/{perso_doc}/content", headers=_auth(key)).status_code == 404

    # 8. Flux SSE.
    r = c.post(f"{API}/questions", headers=_auth(key), json={"question": "Congés annuels ?", "stream": True})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r.text)
    names = [n for n, _ in events]
    assert "meta" in names and "citations" in names and names[-1] == "done"
    assert "X-Quota-Remaining" in r.headers

    # 9. Recherche sans génération.
    r = c.post(f"{API}/search", headers=_auth(key), json={"query": "demande d'achat", "limit": 3})
    assert r.status_code == 200 and r.json()["items"][0]["title"] == "Achats"

    # 10. Clé limitée à l'espace Achats : rien d'autre n'est lu.
    achats = _key(env, name="Achats seulement", space_ids=[env["achats"]], scopes=["questions", "documents:read"])
    assert achats["reach"]["documents"] == 1
    docs = c.get(f"{API}/documents", headers=_auth(achats)).json()["items"]
    assert [d["title"] for d in docs] == ["Achats"]
    r = c.post(f"{API}/questions", headers=_auth(achats), json={"question": "Combien de jours de congés annuels ?"})
    assert all(x["title"] == "Achats" for x in r.json()["citations"])
    r = c.post(f"{API}/questions", headers=_auth(achats), json={"question": "Congés ?", "space_ids": [env["rh"]]})
    assert r.status_code == 404 and r.json()["code"] == "space.not_found"
    # Permission absente : recherche refusée.
    r = c.post(f"{API}/search", headers=_auth(achats), json={"query": "achat"})
    assert r.status_code == 403 and r.json()["code"] == "api.scope"

    # 11. Un espace personnel ne se choisit pas ; un espace hors du compte non plus.
    r = c.post("/api/v1/admin/api-keys", headers=h, json={"name": "x", "space_ids": [env["perso"]]})
    assert r.status_code == 422 and r.json()["code"] == "api.bad_scope"
    r = c.post(
        "/api/v1/admin/api-keys",
        headers=h,
        json={"name": "x", "account_id": env["bob"]["id"], "space_ids": [env["achats"]]},
    )
    assert r.status_code == 422 and r.json()["code"] == "api.bad_scope"

    # 12. Une clé ne contourne pas les droits de qui la crée : au nom de Bob, la Paie (que Bob seul lit) est refusée.
    beyond = c.post("/api/v1/admin/api-keys/reach", headers=h, json={"account_id": env["bob"]["id"]}).json()
    assert beyond["beyond_yours"] == 1
    r = c.post("/api/v1/admin/api-keys", headers=h, json={"name": "Bob", "account_id": env["bob"]["id"]})
    assert r.status_code == 403 and r.json()["code"] == "api.account_wider" and "Paie" not in r.text
    # Limitée aux Ressources humaines, la clé au nom de Bob ne voit que ce que Bob voit ; Bob désactivé, elle s'arrête.
    bob_key = _key(env, name="Bob", account_id=env["bob"]["id"], space_ids=[env["rh"]])
    docs = c.get(f"{API}/documents", headers=_auth(bob_key)).json()["items"]
    assert [d["title"] for d in docs] == ["Ressources humaines"]
    assert c.patch(f"/api/v1/users/{env['bob']['id']}", headers=h, json={"status": "disabled"}).status_code in (
        200,
        204,
    )
    assert c.get(f"{API}/me", headers=_auth(bob_key)).status_code == 401
    assert c.patch(f"/api/v1/users/{env['bob']['id']}", headers=h, json={"status": "active"}).status_code in (200, 204)

    # 13. Révocation immédiate.
    assert c.delete(f"/api/v1/admin/api-keys/{achats['id']}", headers=h).status_code == 204
    assert c.get(f"{API}/me", headers=_auth(achats)).status_code == 401
    assert c.delete(f"/api/v1/admin/api-keys/{achats['id']}", headers=h).status_code == 404

    # 14. Administration réservée : Bob ne gère pas les clés ; l'offre se règle par le super-administrateur.
    bob_h = login(c, env["bob"]["login"], PASSWORD)  # sa désactivation a fermé ses sessions
    assert c.get("/api/v1/admin/api-keys", headers=bob_h).status_code == 403
    assert c.put("/api/v1/admin/api/plan", headers=h, json={"plan": "entreprise"}).status_code == 403

    # 15. Audit : actions de l'API tracées sans le texte des questions (le journal « ai.query » suit, lui, le
    # réglage de l'organisation, décision Q5) ; la clé n'apparaît nulle part.
    assert len(_audit(env, "api.key.create")) >= 3 and _audit(env, "api.key.revoke")
    assert len(_audit(env, "api.question")) >= 3
    with env["admin"].connect() as db:
        api_dump = json.dumps(
            [
                str(x)
                for x in db.execute(
                    text("SELECT details FROM audit_log WHERE org_id = :o AND action LIKE 'api.%'"), {"o": env["org"]}
                ).scalars()
            ]
        )
        dump = json.dumps(
            [
                str(x)
                for x in db.execute(
                    text("SELECT details FROM audit_log WHERE org_id = :o"), {"o": env["org"]}
                ).scalars()
            ]
        )
    assert "ZORGLUB" not in api_dump and key["key"] not in dump

    for k in (key, bob_key):
        c.delete(f"/api/v1/admin/api-keys/{k['id']}", headers=h)


def test_offres_quotas_et_debit(env):
    c, h = env["client"], env["h"]
    with env["admin"].begin() as db:
        db.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE org_id = :o AND revoked_at IS NULL"), {"o": env["org"]}
        )

    # 1. Offre Gratuit par défaut : 2 clés actives au plus.
    _plan(env, None)
    plan = c.get("/api/v1/admin/api/plan", headers=h).json()
    assert plan["plan"] == "gratuit" and plan["source"] == "defaut" and plan["max_keys"] == 2
    k1, k2 = _key(env, name="Un"), _key(env, name="Deux")
    r = c.post("/api/v1/admin/api-keys", headers=h, json={"name": "Trois"})
    assert r.status_code == 409 and r.json()["code"] == "api.key_limit"
    c.delete(f"/api/v1/admin/api-keys/{k2['id']}", headers=h)

    # 2. Débit : au-delà des appels permis par minute, 429 avec Retry-After.
    _plan(env, {"plan": "entreprise", "per_minute": 3, "monthly_requests": 1000})
    _fresh_minute()
    for _ in range(3):
        assert c.get(f"{API}/me", headers=_auth(k1)).status_code == 200
    r = c.get(f"{API}/me", headers=_auth(k1))
    assert r.status_code == 429 and r.json()["code"] == "api.rate_limited" and int(r.headers["Retry-After"]) >= 1

    # 3. Quota du mois : questions et recherches comptées, puis 429 api.quota_exceeded.
    with env["admin"].begin() as db:
        used = db.execute(
            text(
                "SELECT coalesce(sum(questions + searches), 0) FROM api_usage"
                " WHERE org_id = :o AND month = date_trunc('month', now())::date"
            ),
            {"o": env["org"]},
        ).scalar_one()
    _plan(env, {"plan": "entreprise", "per_minute": 100, "monthly_requests": used + 2})
    assert c.post(f"{API}/questions", headers=_auth(k1), json={"question": "Congés annuels ?"}).status_code == 200
    assert c.post(f"{API}/search", headers=_auth(k1), json={"query": "achat"}).status_code == 200
    r = c.post(f"{API}/questions", headers=_auth(k1), json={"question": "Congés annuels ?"})
    assert r.status_code == 429 and r.json()["code"] == "api.quota_exceeded" and r.headers["X-Quota-Remaining"] == "0"

    # 4. Une question qui n'aboutit pas est rendue au quota.
    _plan(env, {"plan": "entreprise", "per_minute": 100, "monthly_requests": used + 3})
    env["model"].down = True
    try:
        r = c.post(f"{API}/questions", headers=_auth(k1), json={"question": "Congés annuels ?"})
        assert r.status_code == 503 and r.json()["code"] == "ai.unavailable"
        r = c.post(f"{API}/questions", headers=_auth(k1), json={"question": "Congés annuels ?", "stream": True})
        assert sse_events(r.text)[-1][0] == "error"
    finally:
        env["model"].down = False
    usage = c.get(f"{API}/usage", headers=_auth(k1)).json()
    assert usage["organization"]["remaining"] == 1
    assert c.post(f"{API}/questions", headers=_auth(k1), json={"question": "Congés annuels ?"}).status_code == 200

    # 5. Commande de l'exploitant : offre posée puis retirée.
    from urag_api.cli import set_api_plan

    slug = None
    with env["admin"].connect() as db:
        slug = db.execute(text("SELECT slug FROM organizations WHERE id = :o"), {"o": env["org"]}).scalar_one()
    set_api_plan(env["database"]["admin_url"], slug, "entreprise", monthly_requests=123456)
    plan = c.get("/api/v1/admin/api/plan", headers=h).json()
    assert plan["plan"] == "entreprise" and plan["monthly_requests"] == 123456 and plan["source"] == "reglage"
    with pytest.raises(SystemExit):
        set_api_plan(env["database"]["admin_url"], slug, "gratuit", monthly_requests=5)
    set_api_plan(env["database"]["admin_url"], slug, "aucune")
    assert c.get("/api/v1/admin/api/plan", headers=h).json()["plan"] == "gratuit"

    # 6. Offre posée par la licence (fonction api:particulier) quand aucun réglage ne la fixe.
    _plan(env, None)
    with env["state"].db.org(uuid.UUID(str(env["org"]))) as conn:
        from urag_core.api_plans import resolve_plan

        assert resolve_plan(conn, ["api:particulier"]).monthly_requests == 2000
        assert resolve_plan(conn, ["api:inconnue"]).key == "gratuit"


def test_isolation_entre_organisations(env, database):
    c = env["client"]
    _plan(env, {"plan": "entreprise"})
    slug = f"autre-{uuid.uuid4().hex[:6]}"
    bootstrap(database["admin_url"], "Autre", slug, f"adm.{slug}", PASSWORD, "Zoé", False)
    h2 = login(c, f"adm.{slug}", PASSWORD)
    other = c.post("/api/v1/admin/api-keys", headers=h2, json={"name": "Autre"}).json()
    assert c.get(f"{API}/documents", headers=_auth(other)).json()["items"] == []
    with env["admin"].connect() as db:
        doc = db.execute(
            text("SELECT d.id FROM documents d JOIN sources s ON s.id = d.source_id WHERE s.space_id = :s"),
            {"s": env["rh"]},
        ).scalar_one()
    assert c.get(f"{API}/documents/{doc}", headers=_auth(other)).status_code == 404
    a = c.post(
        f"{API}/questions", headers=_auth(other), json={"question": "Combien de jours de congés annuels ?"}
    ).json()
    assert a["insufficient"] is True and a["citations"] == []
    # Les clés d'une organisation n'apparaissent pas chez l'autre.
    assert all(i["name"] != "Autre" for i in c.get("/api/v1/admin/api-keys", headers=env["h"]).json()["items"])


def test_idempotence_renouvellement_et_alerte(env):
    c, h = env["client"], env["h"]
    with env["admin"].begin() as db:
        db.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE org_id = :o AND revoked_at IS NULL"), {"o": env["org"]}
        )
    _plan(env, {"plan": "entreprise", "per_minute": 100})
    key = _key(env, name="Idempotence")

    # 1. Même Idempotency-Key, même requête : même réponse, comptée une fois.
    idem = {**_auth(key), "Idempotency-Key": "commande-42"}
    first = c.post(f"{API}/questions", headers=idem, json={"question": "Congés annuels ?"})
    assert first.status_code == 200, first.text
    again = c.post(f"{API}/questions", headers=idem, json={"question": "Congés annuels ?"})
    assert again.status_code == 200 and again.headers["Idempotent-Replayed"] == "true"
    assert again.json()["id"] == first.json()["id"]
    usage = c.get(f"{API}/usage", headers=_auth(key)).json()
    assert usage["key"]["questions"] == 1
    # Autre requête avec la même valeur : refusée ; flux : non pris en charge.
    r = c.post(f"{API}/questions", headers=idem, json={"question": "Autre chose ?"})
    assert r.status_code == 422 and r.json()["code"] == "idempotency.mismatch"
    r = c.post(
        f"{API}/questions", headers={**_auth(key), "Idempotency-Key": "flux"}, json={"question": "x", "stream": True}
    )
    assert r.status_code == 422 and r.json()["code"] == "idempotency.stream"
    # Recherche aussi.
    s1 = c.post(f"{API}/search", headers={**_auth(key), "Idempotency-Key": "r1"}, json={"query": "achat"})
    s2 = c.post(f"{API}/search", headers={**_auth(key), "Idempotency-Key": "r1"}, json={"query": "achat"})
    assert s1.json()["items"] == s2.json()["items"] and s2.headers["Idempotent-Replayed"] == "true"
    assert c.get(f"{API}/usage", headers=_auth(key)).json()["key"]["searches"] == 1

    # 2. Échec : la valeur est libérée, un nouvel essai est traité comme neuf.
    env["model"].down = True
    try:
        r = c.post(
            f"{API}/questions", headers={**_auth(key), "Idempotency-Key": "panne"}, json={"question": "Congés ?"}
        )
        assert r.status_code == 503
    finally:
        env["model"].down = False
    r = c.post(f"{API}/questions", headers={**_auth(key), "Idempotency-Key": "panne"}, json={"question": "Congés ?"})
    assert r.status_code == 200 and "Idempotent-Replayed" not in r.headers

    # 3. Renouveler la clé : nouvelle valeur, mêmes réglages et consommation ; l'ancienne est refusée.
    r = c.post(f"/api/v1/admin/api-keys/{key['id']}/rotate", headers=h)
    assert r.status_code == 200, r.text
    fresh = r.json()
    assert fresh["key"] != key["key"] and fresh["id"] == key["id"] and fresh["name"] == "Idempotence"
    assert fresh["usage_month"]["questions"] >= 2
    assert c.get(f"{API}/me", headers=_auth(key)).status_code == 401
    assert c.get(f"{API}/me", headers=_auth(fresh)).status_code == 200
    assert _audit(env, "api.key.rotate")
    c.delete(f"/api/v1/admin/api-keys/{key['id']}", headers=h)
    assert c.post(f"/api/v1/admin/api-keys/{key['id']}/rotate", headers=h).status_code == 404

    # 4. Alerte à 80 % du quota : champ et en-tête.
    with env["admin"].begin() as db:
        used = db.execute(
            text(
                "SELECT coalesce(sum(questions + searches), 0) FROM api_usage"
                " WHERE org_id = :o AND month = date_trunc('month', now())::date"
            ),
            {"o": env["org"]},
        ).scalar_one()
    _plan(env, {"plan": "entreprise", "per_minute": 100, "monthly_requests": used + 1})
    k2 = _key(env, name="Alerte")
    r = c.post(f"{API}/search", headers=_auth(k2), json={"query": "achat"})
    assert r.status_code == 200 and r.json()["usage"]["warning"] is True and r.headers["X-Quota-Warning"] == "80"
    assert c.get("/api/v1/admin/api-keys", headers=h).json()["usage"]["warning"] is True
    c.delete(f"/api/v1/admin/api-keys/{k2['id']}", headers=h)


def test_client_python(env):
    """Client officiel (clients/python/ragoria.py) contre le vrai serveur de test."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "clients" / "python"))
    from ragoria import Ragoria, RagoriaError

    c, h = env["client"], env["h"]
    with env["admin"].begin() as db:
        db.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE org_id = :o AND revoked_at IS NULL"), {"o": env["org"]}
        )
    _plan(env, {"plan": "entreprise", "per_minute": 100, "monthly_requests": 100000})
    key = _key(env, name="Client Python")
    rg = Ragoria("http://testserver", key["key"], http_client=c)

    assert rg.me()["organization"] == "Société Kpossi"
    a = rg.ask("Combien de jours de congés annuels ?")
    assert a["citations"][0]["title"].startswith("Ressources")
    assert any(k.lower() == "x-quota-remaining" for k in rg.last_quota)
    suite = rg.ask("Et pour un salarié ?", conversation_id=a["conversation_id"])
    assert suite["conversation_id"] == a["conversation_id"]
    events = list(rg.ask_stream("Congés annuels ?"))
    assert events[-1][0] == "done" and any(n == "citations" for n, _ in events)
    assert rg.search("demande d'achat", limit=2)[0]["title"] == "Achats"
    docs = list(rg.documents(page_size=1))
    assert {d["title"] for d in docs} == {"Ressources humaines", "Achats"}
    content, link = rg.download(a["citations"][0]["document_id"])
    assert link is None and b"trente jours" in content
    assert len(rg.conversation(a["conversation_id"])["messages"]) == 4

    try:
        rg.document(str(uuid.uuid4()))
        raise AssertionError("404 attendu")
    except RagoriaError as e:
        assert e.status == 404 and e.code == "document.not_found"
    c.delete(f"/api/v1/admin/api-keys/{key['id']}", headers=h)
    try:
        rg.me()
        raise AssertionError("401 attendu")
    except RagoriaError as e:
        assert e.code == "api.invalid_key"


def test_client_javascript(env):
    """Client officiel (clients/javascript/ragoria.mjs) avec Node, contre un vrai serveur HTTP."""
    import json as _json
    import shutil
    import socket
    import subprocess
    import threading
    from pathlib import Path

    import uvicorn

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node absent")
    c, h = env["client"], env["h"]
    with env["admin"].begin() as db:
        db.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE org_id = :o AND revoked_at IS NULL"), {"o": env["org"]}
        )
    _plan(env, {"plan": "entreprise", "per_minute": 100, "monthly_requests": 100000})
    key = _key(env, name="Client JavaScript")

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(env["state"]), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        script = Path(__file__).resolve().parent / "clients" / "essai_client_js.mjs"
        run = subprocess.run(
            [node, str(script), f"http://127.0.0.1:{port}", key["key"]], capture_output=True, text=True, timeout=120
        )
        assert run.returncode == 0, run.stderr
        out = _json.loads(run.stdout.strip().splitlines()[-1])
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert out["organization"] == "Société Kpossi"
    assert out["title"].startswith("Ressources") and out["quota"] and out["follow"]
    assert out["events"][-1] == "done" and "citations" in out["events"]
    assert out["search"] == "Achats" and out["documents"] == ["Achats", "Ressources humaines"]
    assert out["download"] is True and out["notFound"] == "document.not_found"
    c.delete(f"/api/v1/admin/api-keys/{key['id']}", headers=h)
