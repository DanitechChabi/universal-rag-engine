# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Notion de bout en bout (ADR-0068) : source créée par l'API avec un jeton chiffré, synchronisation par
le worker contre un faux Notion, espace fermé puis ouvert, bloc synchronisé cité une seule fois."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "notion"))
from fake_notion import FakeNotion  # noqa: E402

pytestmark = pytest.mark.integration


def test_notion_de_bout_en_bout(env, database, monkeypatch):
    import urag_connector_notion as notion

    fake = FakeNotion()
    monkeypatch.setattr(notion, "TRANSPORT", fake.transport())
    root = fake.add_root("Wiki interne")
    charte = fake.sub_page(root, "Charte informatique")
    original = fake.synced_original(charte)
    fake.text(original, "Le mot de passe Notion du coffre partagé change tous les 90 jours.")
    for team in ("Comptabilité", "Juridique", "Commercial"):
        page = fake.sub_page(root, f"Équipe {team}")
        fake.text(page, f"Présentation de l'équipe {team}.")
        fake.synced_copy(page, original)
    fake.text(root, "Les congés Notion se posent dans l'outil RH au moins quinze jours avant.")

    c = env["client"]
    suffix = uuid.uuid4().hex[:6]
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"Notion {suffix}"}).json()["id"]
    config = {"root_pages": [f"https://app.notion.com/p/Wiki-interne-{root.replace('-', '')}"]}

    # Configuration fermée par défaut ; jeton jamais dans la configuration, jamais renvoyé.
    for bad_config in ({}, {**config, "token": "fuite"}):
        bad = c.post("/api/v1/sources", headers=env["admin_a"],
                     json={"kind": "notion", "name": "x", "space_id": space, "config": bad_config})  # fmt: skip
        assert bad.status_code == 422 and "fuite" not in bad.text
    bad = c.post("/api/v1/sources", headers=env["admin_a"],
                 json={"kind": "notion", "name": "x", "space_id": space, "config": config,
                       "credentials": {"token": "court"}})  # fmt: skip
    assert bad.status_code == 422
    r = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "notion", "name": "Wiki Notion", "space_id": space, "config": config,
              "credentials": {"token": fake.token}},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    source = r.json()["id"]
    detail = c.get(f"/api/v1/sources/{source}", headers=env["admin_a"])
    assert detail.json()["credentials_configured"] is True and fake.token not in detail.text
    test = c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).json()
    assert test["ok"] is True and "Wiki interne" in test["message"]
    with create_engine(database["admin_url"]).connect() as conn:
        stored = conn.execute(
            text("SELECT ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id WHERE src.id = :s"),
            {"s": source},
        ).scalar_one()
        assert fake.token.encode() not in bytes(stored)

    # Membre de l'espace ; la source n'est pas encore ouverte à l'espace : personne ne voit rien.
    login_name = f"lea.{suffix}"
    u = c.post("/api/v1/users", headers=env["admin_a"],
               json={"login": login_name, "display_name": "Léa", "email": f"lea.{suffix}@exemple.test",
                     "password": PASSWORD, "roles": ["user"]})  # fmt: skip
    assert u.status_code == 201, u.text
    grant = c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"],
                  json=[{"principal_type": "user", "principal_id": u.json()["id"]}])  # fmt: skip
    assert grant.status_code == 200, grant.text
    lea = login(c, login_name, PASSWORD)
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["documents"] == 5 and xray["audience"]["nobody"] == 5
    assert xray["causes"] == [
        {"kind": "closed", "label": "Source non ouverte aux personnes autorisées sur l'espace", "documents": 5}
    ]

    def ask(question: str) -> dict:
        env["adapter"].last_messages = None
        r = c.post("/api/v1/chat", headers=lea, json={"question": question})
        assert r.status_code == 200, r.text
        return dict(sse_events(r.text))

    def context() -> str:
        return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

    ask("Tous les combien change le mot de passe Notion du coffre partagé ?")
    assert "90 jours" not in context()

    # L'administrateur ouvre la source à l'espace : droits recalculés, Léa lit le wiki.
    assert c.put(f"/api/v1/sources/{source}", headers=env["admin_a"],
                 json={"inherit_space_access": True}).status_code == 200  # fmt: skip
    env["worker"].run_until_idle()
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["audience"]["nobody"] == 0
    # Espace vidé de ses membres : la radiographie nomme ce cas, distinct d'un compte non relié.
    assert c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"], json=[]).status_code == 200
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert [k["kind"] for k in xray["causes"]] == ["empty_space"] and xray["audience"]["nobody"] == 5
    assert xray["holders"] == [] or all(h["kind"] == "space" for h in xray["holders"])
    assert c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"],
                 json=[{"principal_type": "user", "principal_id": u.json()["id"]}]).status_code == 200  # fmt: skip

    ask("Tous les combien change le mot de passe Notion du coffre partagé ?")
    assert "90 jours" in context()
    # Bloc synchronisé répété dans trois pages : un seul passage, celui de la page d'origine.
    assert context().count("90 jours") == 1
    assert "Charte informatique" in context()  # passage tiré de la page qui porte l'original
    ask("Quand poser les congés Notion ?")
    assert "quinze jours" in context()
