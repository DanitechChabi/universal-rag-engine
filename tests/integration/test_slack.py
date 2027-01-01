# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Slack de bout en bout (ADR-0076) : source créée par l'API avec un jeton chiffré, synchronisation par
le worker contre un faux Slack, droits suivant les membres du canal, fil cité comme un document."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "slack"))
from fake_slack import FakeSlack  # noqa: E402

pytestmark = pytest.mark.integration


def _user(env, email: str) -> tuple[dict[str, str], str]:
    login_name = email.split("@")[0] + "." + uuid.uuid4().hex[:4]
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": email, "email": email, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return login(env["client"], login_name, PASSWORD), r.json()["id"]


def test_slack_de_bout_en_bout(env, database, monkeypatch):
    import urag_connector_slack as slack

    fake = FakeSlack()
    monkeypatch.setattr(slack, "TRANSPORT", fake.transport())
    suffix = uuid.uuid4().hex[:6]
    alice_mail, bob_mail = f"alice.{suffix}@cabinet.test", f"bob.{suffix}@cabinet.test"
    alice = fake.user("Alice Martin", alice_mail)
    bob = fake.user("Bob Durand", bob_mail)
    direction = fake.channel("direction", [alice], private=True)
    general = fake.channel("general", [alice, bob])
    parent = fake.post(direction, alice, "Prime de fin d'année Slack : quel montant ?")
    fake.reply(direction, parent, alice, "Décision : la prime Slack sera de 800 euros par salarié.")
    fake.post(general, bob, "La réunion Slack d'équipe est déplacée au jeudi.")

    c = env["client"]
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"Slack {suffix}"}).json()["id"]
    # Jeton jamais dans la configuration, jamais d'une autre forme qu'un jeton Slack, jamais renvoyé.
    bad = c.post("/api/v1/sources", headers=env["admin_a"],
                 json={"kind": "slack", "name": "x", "space_id": space, "config": {"token": "fuite"}})  # fmt: skip
    assert bad.status_code == 422 and "fuite" not in bad.text
    bad = c.post("/api/v1/sources", headers=env["admin_a"],
                 json={"kind": "slack", "name": "x", "space_id": space, "config": {},
                       "credentials": {"token": "ghp_pas_un_jeton_slack"}})  # fmt: skip
    assert bad.status_code == 422 and "xoxb" in bad.text
    r = c.post("/api/v1/sources", headers=env["admin_a"],
               json={"kind": "slack", "name": "Slack équipe", "space_id": space, "config": {},
                     "credentials": {"token": fake.token}})  # fmt: skip
    assert r.status_code == 201, r.text
    source = r.json()["id"]
    detail = c.get(f"/api/v1/sources/{source}", headers=env["admin_a"])
    assert detail.json()["credentials_configured"] is True and fake.token not in detail.text
    test = c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).json()
    assert test["ok"] is True and "2 canaux (#direction, #general)" in test["message"]
    with create_engine(database["admin_url"]).connect() as conn:
        stored = conn.execute(
            text("SELECT ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id WHERE src.id = :s"),
            {"s": source},
        ).scalar_one()
        assert fake.token.encode() not in bytes(stored)

    # Comptes Ragoria aux adresses Slack, membres de l'espace ; correspondances confirmées par l'administrateur.
    h_alice, alice_id = _user(env, alice_mail)
    h_bob, bob_id = _user(env, bob_mail)
    grant = c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"],
                  json=[{"principal_type": "user", "principal_id": i} for i in (alice_id, bob_id)])  # fmt: skip
    assert grant.status_code == 200, grant.text
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["documents"] == 2 and xray["audience"]["nobody"] == 2  # rien d'ouvert avant correspondance
    for item in c.get(f"/api/v1/sources/{source}/identities", headers=env["admin_a"]).json()["items"]:
        if item["kind"] == "user" and item["link"] and not item["link"]["verified"]:
            assert c.post(f"/api/v1/principal-links/{item['id']}/confirm", headers=env["admin_a"]).status_code == 204
    env["worker"].run_until_idle()

    def ask(headers, question: str) -> str:
        env["adapter"].last_messages = None
        r = c.post("/api/v1/chat", headers=headers, json={"question": question})
        assert r.status_code == 200, r.text
        dict(sse_events(r.text))
        return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

    # Canal privé : seule Alice, membre du canal, lit le fil ; Bob, membre de l'espace, non.
    ctx = ask(h_alice, "Quel est le montant de la prime Slack de fin d'année ?")
    assert "800 euros" in ctx and "fil de Alice Martin" in ctx
    assert "800 euros" not in ask(h_bob, "Quel est le montant de la prime Slack de fin d'année ?")
    assert "jeudi" in ask(h_bob, "Quand a lieu la réunion Slack d'équipe ?")
