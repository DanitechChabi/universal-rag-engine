# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""M-Files de bout en bout (ADR-0085) : source créée par l'API avec un mot de passe chiffré,
synchronisation par le worker contre le faux serveur gRPC M-Files, droits effectifs donnés par M-Files,
revérification à la question quand un droit est retiré dans M-Files après l'indexation."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "mfiles"))
from fake_mfiles import VAULT, FakeMFiles  # noqa: E402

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


def test_mfiles_de_bout_en_bout(env, database):
    fake = FakeMFiles()
    try:
        suffix = uuid.uuid4().hex[:6]
        alice_mail, bruno_mail = f"alice.{suffix}@entreprise.test", f"bruno.{suffix}@entreprise.test"
        fake.users[10] = ("Alice Adjovi", "alice", alice_mail)
        fake.users[11] = ("Bruno Houngbo", "bruno", bruno_mail)
        contrat = fake.add_document("Contrat de caution Zinsou", "Le montant garanti M-Files est de 12 millions FCFA.",
                                    readers=(10, 20))  # fmt: skip
        fake.add_document("Note de service", "La réunion M-Files du personnel est fixée au mardi.",
                          readers=(10, 11, 20), class_id=2)  # fmt: skip

        c = env["client"]
        space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"M-Files {suffix}"}).json()["id"]
        config = {"address": fake.address, "vault_guid": VAULT, "tls": False, "username": fake.username}
        # Mot de passe jamais dans la configuration, jamais renvoyé.
        bad = c.post("/api/v1/sources", headers=env["admin_a"],
                     json={"kind": "mfiles", "name": "x", "space_id": space,
                           "config": {**config, "password": "fuite"}})  # fmt: skip
        assert bad.status_code == 422 and "fuite" not in bad.text
        bad = c.post("/api/v1/sources", headers=env["admin_a"],
                     json={"kind": "mfiles", "name": "x", "space_id": space,
                           "config": {**config, "vault_guid": "coffre"}, "credentials": {"password": "p"}})  # fmt: skip
        assert bad.status_code == 422
        r = c.post("/api/v1/sources", headers=env["admin_a"],
                   json={"kind": "mfiles", "name": "Archives générales", "space_id": space, "config": config,
                         "credentials": {"password": fake.password}})  # fmt: skip
        assert r.status_code == 201, r.text
        source = r.json()["id"]
        detail = c.get(f"/api/v1/sources/{source}", headers=env["admin_a"])
        assert detail.json()["credentials_configured"] is True and fake.password not in detail.text
        test = c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).json()
        assert test["ok"] is True and "Archives générales" in test["message"]
        with create_engine(database["admin_url"]).connect() as conn:
            stored = conn.execute(
                text("SELECT ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id WHERE src.id = :s"),
                {"s": source},
            ).scalar_one()
            assert fake.password.encode() not in bytes(stored)

        h_alice, alice_id = _user(env, alice_mail)
        h_bruno, bruno_id = _user(env, bruno_mail)
        grant = c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"],
                      json=[{"principal_type": "user", "principal_id": i} for i in (alice_id, bruno_id)])  # fmt: skip
        assert grant.status_code == 200, grant.text
        assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
        env["worker"].run_until_idle()
        xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
        assert xray["documents"] == 2 and xray["audience"]["nobody"] == 2  # rien d'ouvert avant correspondance
        for item in c.get(f"/api/v1/sources/{source}/identities", headers=env["admin_a"]).json()["items"]:
            if item["kind"] == "user" and item["link"] and not item["link"]["verified"]:
                confirm = c.post(f"/api/v1/principal-links/{item['id']}/confirm", headers=env["admin_a"])
                assert confirm.status_code == 204
        env["worker"].run_until_idle()

        def ask(headers, question: str) -> str:
            env["adapter"].last_messages = None
            r = c.post("/api/v1/chat", headers=headers, json={"question": question})
            assert r.status_code == 200, r.text
            dict(sse_events(r.text))
            return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

        question = "Quel est le montant garanti M-Files du contrat de caution Zinsou ?"
        assert "12 millions" in ask(h_alice, question)
        assert "12 millions" not in ask(h_bruno, question)  # M-Files ne lui ouvre pas le contrat
        assert "mardi" in ask(h_bruno, "Quand a lieu la réunion M-Files du personnel ?")

        # Droit retiré dans M-Files après l'indexation : la revérification à la question l'écarte aussitôt.
        contrat.readers.discard(10)
        contrat.version += 1
        assert "12 millions" not in ask(h_alice, question)
    finally:
        fake.stop()
