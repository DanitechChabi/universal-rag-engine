# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""IA en ligne d'Archivexa par défaut (ADR-0035) : activation à la création de l'espace, passerelle simulée."""

from __future__ import annotations

import json
import secrets
import uuid

import httpx
import pytest
from sqlalchemy import create_engine, text


def _gateway(calls: list, status: int = 200, body: dict | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, json.loads(request.content or b"{}")))
        return httpx.Response(status, json=body if body is not None else {"jeton": "essai.abc.def"})

    return httpx.Client(transport=httpx.MockTransport(handler))


def _new_org(database, online_ai=True) -> uuid.UUID:
    from urag_api.cli import bootstrap

    slug = f"ia-{uuid.uuid4().hex[:8]}"
    return bootstrap(database["admin_url"], "Essai IA", slug, f"adm-{slug}", "M0t-de-passe-solide!", "Adm", online_ai)[
        "org_id"
    ]


def _policy(engine, org_id):
    with engine.begin() as c:
        return c.execute(
            text("""SELECT mode::text, allow_external_questions, allow_external_documents, notify_user_on_external
                    FROM ai_policies WHERE org_id = :o"""),
            {"o": org_id},
        ).one()


def _pending(engine, org_id):
    with engine.begin() as c:
        return c.execute(
            text("SELECT value FROM settings WHERE org_id = :o AND key = 'online_ai.pending'"), {"o": org_id}
        ).scalar_one_or_none()


@pytest.fixture
def box():
    from urag_core.security import SecretBox

    return SecretBox(secrets.token_bytes(32))


def test_nouvel_espace_ia_en_ligne_activee_par_defaut(database, box, monkeypatch):
    from urag_core.ai import online
    from urag_core.ai.catalog import load_router

    monkeypatch.delenv("URAG_ONLINE_AI", raising=False)
    engine = create_engine(database["admin_url"])
    org = _new_org(database)
    # Tant que la passerelle n'a pas répondu : IA locale seulement, activation en attente.
    assert _policy(engine, org).mode == "local_only"
    installation = _pending(engine, org)["installation"]
    uuid.UUID(installation)

    calls: list = []
    done = online.activate_pending(engine, box, _gateway(calls))
    assert org in done
    assert ("/v1/essai", {"installation": installation}) in calls
    assert _pending(engine, org) is None
    p = _policy(engine, org)
    assert (p.mode, p.allow_external_questions, p.allow_external_documents, p.notify_user_on_external) == (
        "cloud_allowed",
        True,
        True,
        True,
    )
    with engine.begin() as c:
        prov = c.execute(
            text("SELECT kind::text, locality::text, endpoint, enabled FROM ai_providers WHERE org_id = :o"), {"o": org}
        ).one()
        audit = c.execute(
            text("SELECT count(*) FROM audit_log WHERE org_id = :o AND action = 'ai.online.activated'"), {"o": org}
        ).scalar_one()
    from urag_core.storage import Database

    app_db = Database(database["app_url"])  # comme l'application : compte cloisonné par organisation (RLS)
    with app_db.org(org) as c:
        router = load_router(c, org, box)
    app_db.dispose()
    assert prov == ("openai_compatible", "external", online.DEFAULT_URL, True)
    assert audit == 1
    # Le routeur de l'organisation présente la passerelle, avec le jeton d'essai (stocké chiffré) comme clé.
    assert [m.name for m in router.models] == [online.PROVIDER_NAME]
    assert router.models[0].locality == "external"
    adapter = next(iter(router.adapters.values()))
    assert adapter.base_url == online.DEFAULT_URL
    assert adapter._headers()["authorization"] == "Bearer essai.abc.def"
    with engine.begin() as c:
        stored = c.execute(text("SELECT ciphertext FROM secrets WHERE org_id = :o"), {"o": org}).scalar_one()
    assert b"essai.abc.def" not in bytes(stored)

    # Relancer ne refait rien (aucune organisation en attente).
    assert org not in online.activate_pending(engine, box, _gateway(calls := []))


def test_passerelle_injoignable_ou_refus_reste_en_local_et_reessaie(database, box, monkeypatch):
    from urag_core.ai import online

    monkeypatch.delenv("URAG_ONLINE_AI", raising=False)
    engine = create_engine(database["admin_url"])
    org = _new_org(database)
    refus = {"error": {"message": "Trop d'essais demandés depuis cette adresse aujourd'hui."}}
    assert org not in online.activate_pending(engine, box, _gateway([], status=429, body=refus))

    def coupure(request):
        raise httpx.ConnectError("hors ligne", request=request)

    assert org not in online.activate_pending(engine, box, httpx.Client(transport=httpx.MockTransport(coupure)))
    assert _policy(engine, org).mode == "local_only"
    assert _pending(engine, org) is not None  # nouvel essai au prochain lancement
    assert org in online.activate_pending(engine, box, _gateway([]))


def test_ia_locale_choisie_ou_desactivee_aucun_appel(database, box, monkeypatch):
    from urag_core.ai import online

    engine = create_engine(database["admin_url"])
    org = _new_org(database, online_ai=False)  # installation serveur : --ia-locale
    assert _pending(engine, org) is None
    monkeypatch.setenv("URAG_ONLINE_AI", "0")
    org2 = _new_org(database)
    assert _pending(engine, org2) is None
    calls: list = []
    assert online.activate_pending(engine, box, _gateway(calls)) == []
    assert calls == []
    assert _policy(engine, org).mode == _policy(engine, org2).mode == "local_only"


def test_message_de_la_passerelle_affiche_a_l_utilisateur():
    from urag_core.ai import _error_message

    quota = httpx.Response(429, json={"error": {"message": "Quota du jour atteint (10 questions)."}})
    assert _error_message(quota) == "Quota du jour atteint (10 questions)."
    assert _error_message(httpx.Response(502, text="<html>erreur</html>")) == "HTTP 502"
