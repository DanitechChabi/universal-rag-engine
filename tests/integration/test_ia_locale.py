# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » réutilisée depuis le module de la phase 1
"""IA de cet ordinateur et choix de l'IA en mots simples (ADR-0094), de l'API à la réponse affichée.

Le moteur du poste est remplacé par un gestionnaire factice qui mène au faux fournisseur de la phase 5 ;
le vrai gestionnaire et son processus sont essayés dans ``services/desktop/tests/test_local_ai.py``.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from urag_core.ai import local
from urag_core.ai.online import provision

from tests.integration.test_phase1 import env, sync  # noqa: F401
from tests.integration.test_phase5 import chat, meta, provider  # noqa: F401

pytestmark = pytest.mark.integration
URL = "/api/v1/admin/ai"


class FakeEngine:
    def __init__(self, url: str) -> None:
        self.url, self.asked, self.used, self.on = url, [], 0, False

    def installed(self) -> bool:
        return self.on

    def status(self) -> dict:
        return {"state": "ready" if self.on else "absent", "message": None, "pct": None}

    def install(self, model: str) -> None:
        if model != "legere":
            raise ValueError("modèle inconnu")
        if self.asked:
            raise RuntimeError("déjà en cours")
        self.asked.append(model)

    def cancel(self) -> None:
        self.asked.clear()

    def remove(self) -> None:
        self.on = False

    def acquire(self) -> tuple[str, str]:
        if not self.on:
            raise RuntimeError("L'IA de cet ordinateur n'est pas installée.")
        self.used += 1
        return self.url, "cle-du-poste"

    def release(self) -> None:
        self.used -= 1


@pytest.fixture(scope="module")
def engine(env, provider):
    value = FakeEngine(provider.url)
    yield value
    env["state"].local_ai = None
    local.set_engine(None)


@pytest.fixture(scope="module")
def org_a(env):
    token = env["admin_a"]["Authorization"].removeprefix("Bearer ")
    return env["state"].tokens.verify_access(token).org_id


def models(env) -> list[str]:
    return [m["name"] for m in env["client"].get("/api/v1/models", headers=env["bob"]).json()["items"]]


def test_01_absente_d_un_serveur_et_reservee_a_l_administrateur(env):
    c = env["client"]
    assert c.get(f"{URL}/local", headers=env["admin_a"]).json() == {"available": False}
    r = c.post(f"{URL}/local", headers=env["admin_a"], json={"model": "legere"})
    assert r.status_code == 404 and r.json()["code"] == "ai.local_unavailable"
    for method, path in (("GET", "local"), ("DELETE", "local"), ("GET", "choice")):
        assert c.request(method, f"{URL}/{path}", headers=env["bob"]).status_code == 403
    assert c.put(f"{URL}/choice", headers=env["bob"], json={"choice": "online"}).status_code == 403


def test_02_installation_demandee_par_l_api(env, engine):
    env["state"].local_ai = engine
    c, h = env["client"], env["admin_a"]
    assert c.get(f"{URL}/local", headers=h).json()["available"] is True
    assert c.post(f"{URL}/local", headers=h, json={"model": "inconnu"}).status_code == 422
    assert c.post(f"{URL}/local", headers=h, json={"model": "legere"}).status_code == 202
    assert c.post(f"{URL}/local", headers=h, json={"model": "legere"}).status_code == 409
    assert c.post(f"{URL}/local/cancel", headers=h).status_code == 202
    r = c.put(f"{URL}/choice", headers=h, json={"choice": "computer"})
    assert r.status_code == 409 and r.json()["code"] == "ai.choice_no_local"


def test_03_repond_aux_questions_sans_rien_envoyer(env, org_a, engine, provider, database):
    sync(env)
    engine.on = True
    local.set_engine(engine)
    db = create_engine(database["admin_url"])
    with db.begin() as conn:
        local.register(conn, org_a, 8192)
        local.register(conn, org_a, 8192)  # sans doublon
        assert (
            conn.execute(text("SELECT count(*) FROM ai_models WHERE name = :n"), {"n": local.PROVIDER_NAME}).scalar()
            == 1
        )
    env["state"].routers.invalidate(org_a)
    assert models(env) == [local.PROVIDER_NAME]
    assert env["client"].put(f"{URL}/choice", headers=env["admin_a"], json={"choice": "computer"}).status_code == 204
    assert env["client"].get(f"{URL}/choice", headers=env["admin_a"]).json()["choice"] == "computer"
    provider.calls.clear()
    events = chat(env, "Quel est le loyer mensuel de l'agence ?")
    assert "450 000 FCFA" in "".join(d["text"] for n, d in events if n == "token")
    assert meta(events)["model"]["locality"] == "local"
    assert provider.calls and provider.calls[-1]["auth"] == "Bearer cle-du-poste" and engine.used == 0


def test_04_passer_a_l_ia_en_ligne_puis_revenir(env, org_a, engine, provider, database):
    c, h = env["client"], env["admin_a"]
    r = c.put(f"{URL}/choice", headers=h, json={"choice": "online"})
    assert r.status_code == 409 and r.json()["code"] == "ai.choice_no_online"
    with create_engine(database["admin_url"]).begin() as conn:
        provision(conn, env["state"].secrets, org_a, "jeton", provider.url)
    env["state"].routers.invalidate(org_a)
    assert c.put(f"{URL}/choice", headers=h, json={"choice": "online"}).status_code == 204
    assert c.get(f"{URL}/choice", headers=h).json()["choice"] == "online"
    first, second = models(env)
    assert first != local.PROVIDER_NAME and second == local.PROVIDER_NAME  # en ligne d'abord, le poste en secours
    assert c.put(f"{URL}/choice", headers=h, json={"choice": "computer"}).status_code == 204
    assert models(env) == [local.PROVIDER_NAME]  # rien ne peut plus sortir


def test_05_sans_reseau_l_ia_du_poste_prend_le_relais(env, org_a, engine, provider, database):
    """En ligne d'abord ; la connexion tombe : la réponse arrive quand même, de cet ordinateur."""
    c, h = env["client"], env["admin_a"]
    c.put(f"{URL}/choice", headers=h, json={"choice": "online"})
    with create_engine(database["admin_url"]).begin() as conn:
        conn.execute(text("UPDATE ai_providers SET endpoint = 'http://127.0.0.1:9/v1' WHERE locality = 'external'"))
    env["state"].routers.invalidate(org_a)
    events = chat(env, "Quel est le loyer mensuel de l'agence, sans réseau ?")
    assert "450 000 FCFA" in "".join(d["text"] for n, d in events if n == "token")
    assert meta(events)["model"]["name"] == local.PROVIDER_NAME  # l'écran nomme l'IA qui a vraiment répondu


def test_06_retrait(env, org_a, engine, database):
    assert env["client"].delete(f"{URL}/local", headers=env["admin_a"]).status_code == 204
    with create_engine(database["admin_url"]).begin() as conn:
        assert local.unregister(conn, org_a) and not local.unregister(conn, org_a)
    env["state"].routers.invalidate(org_a)
    assert local.PROVIDER_NAME not in models(env)


def test_07_son_propre_compte_essaye_avant_d_etre_enregistre(env, org_a, provider, database, monkeypatch):
    """La clé est essayée, les modèles sont ceux du fournisseur, et rien n'est gardé sans une vraie réponse."""
    from urag_core.ai.catalog import DEFAULT_ENDPOINTS

    c, h = env["client"], env["admin_a"]
    monkeypatch.setitem(DEFAULT_ENDPOINTS, "mistral", "http://127.0.0.1:9/v1")
    body = {"kind": "mistral", "api_key": "cle-de-mon-compte-1"}
    r = c.post(f"{URL}/account", headers=h, json=body)
    assert r.status_code == 422 and "Clé refusée" in r.text
    assert c.post(f"{URL}/account", headers=h, json=body | {"api_key": "cle avec espace"}).status_code == 422
    monkeypatch.setitem(DEFAULT_ENDPOINTS, "mistral", provider.url)
    r = c.post(f"{URL}/account", headers=h, json=body).json()
    assert r == {"models": ["cloud-large", "local-7b"], "advised": "cloud-large"}
    assert c.get(f"{URL}/choice", headers=h).json()["account"] is None  # encore rien d'enregistré
    assert c.post(f"{URL}/account", headers=h, json=body | {"model": "inconnu"}).status_code == 422
    r = c.post(f"{URL}/account", headers=h, json=body | {"model": "cloud-large"})
    assert r.status_code == 200, r.text
    state = c.get(f"{URL}/choice", headers=h).json()
    assert state["choice"] == "online" and state["account"] == {
        "provider": "Mon compte Mistral",
        "model": "cloud-large",
    }
    assert body["api_key"] not in c.get(URL, headers=h).text
    provider.calls.clear()
    assert "450 000" in "".join(d["text"] for n, d in chat(env, "Quel loyer, avec mon compte ?") if n == "token")
    assert provider.calls[-1]["auth"] == "Bearer cle-de-mon-compte-1"
    # Clé remplacée puis retirée : aucune ancienne clé ne reste en base.
    assert c.post(f"{URL}/account", headers=h, json=body | {"model": "local-7b"}).status_code == 200
    count = text(
        "SELECT count(*) FROM secrets s JOIN ai_providers p ON p.secret_id = s.id WHERE p.name LIKE 'Mon compte%'"
    )
    with create_engine(database["admin_url"]).connect() as conn:
        assert conn.execute(count).scalar() == 1
        total = conn.execute(text("SELECT count(*) FROM secrets")).scalar()
    assert c.request("DELETE", f"{URL}/account", headers=h).status_code == 204
    with create_engine(database["admin_url"]).connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM secrets")).scalar() == total - 1
    assert c.get(f"{URL}/choice", headers=h).json()["account"] is None


def test_08_une_ia_seulement_pour_le_code(env, org_a, provider, database, monkeypatch):
    """ADR-0100 : un compte relié pour le code n'écrit que du code, sans toucher à la politique ni à l'ordre
    des autres IA ; retiré, sa clé disparaît."""
    from urag_core.ai.catalog import DEFAULT_ENDPOINTS

    c, h = env["client"], env["admin_a"]
    monkeypatch.setitem(DEFAULT_ENDPOINTS, "mistral", provider.url)
    body = {"kind": "mistral", "api_key": "cle-pour-le-code-1", "usage": "code"}
    policy = {"allow_external_questions": False, "allow_external_documents": False}
    # Rien ne sort de l'organisation : relier un compte ne change pas cette décision à sa place.
    before = c.get(URL, headers=h).json()
    c.put(f"{URL}/policy", headers=h, json={"mode": "local_only", **policy})
    refused = c.post(f"{URL}/account", headers=h, json=body)
    assert refused.status_code == 409 and "ne sortent pas" in refused.text
    c.put(f"{URL}/policy", headers=h, json=before["policy"] | {"mode": "cloud_allowed",
          "allow_external_questions": True, "allow_external_documents": True})  # fmt: skip
    usual = models(env)
    assert c.post(f"{URL}/account", headers=h, json=body | {"model": "cloud-large"}).status_code == 200
    seen = c.get(URL, headers=h).json()
    code = seen["code_model"]
    assert (code["name"], code["provider"], code["reserve"], code["account"], code["usable"]) == (
        "cloud-large", "Mon compte Mistral (code)", True, True, True)  # fmt: skip
    assert body["api_key"] not in str(seen)
    assert models(env) == usual  # il n'est proposé à personne pour les questions
    assert c.get(f"{URL}/choice", headers=h).json()["account"] is None
    listed = c.get("/api/v1/models", headers=env["bob"]).json()
    assert listed["code_model"]["name"] == "cloud-large"
    provider.calls.clear()
    list(chat(env, "Écris un script Python qui calcule le loyer annuel"))
    assert provider.calls[0]["auth"] == "Bearer cle-pour-le-code-1"
    provider.calls.clear()
    list(chat(env, "Quel est le montant du loyer ?"))
    assert all(x["auth"] != "Bearer cle-pour-le-code-1" for x in provider.calls)
    # Réservé aux administrateurs ; un modèle inconnu est refusé.
    assert c.put(f"{URL}/code-model", headers=env["bob"], json={}).status_code == 403
    unknown = {"id": "00000000-0000-0000-0000-000000000001"}
    assert c.put(f"{URL}/code-model", headers=h, json=unknown).status_code == 404
    # Un modèle déjà présent peut écrire le code sans lui être réservé ; le compte relié s'efface avec sa clé.
    other = next(m for m in seen["models"] if m["id"] != code["id"])
    with create_engine(database["admin_url"]).connect() as conn:
        total = conn.execute(text("SELECT count(*) FROM secrets")).scalar()
    assert c.put(f"{URL}/code-model", headers=h, json={"id": other["id"], "reserve": False}).status_code == 204
    after = c.get(URL, headers=h).json()
    assert after["code_model"]["id"] == other["id"] and after["code_model"]["account"] is False
    assert code["id"] not in [m["id"] for m in after["models"]]
    with create_engine(database["admin_url"]).connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM secrets")).scalar() == total - 1
    assert c.put(f"{URL}/code-model", headers=h, json={}).status_code == 204
    assert c.get(URL, headers=h).json()["code_model"] is None
