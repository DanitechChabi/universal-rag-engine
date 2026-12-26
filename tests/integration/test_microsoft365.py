# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Microsoft 365 de bout en bout (ADR-0066) : source créée par l'API avec un secret client chiffré,
synchronisation par le worker contre un faux Microsoft Graph, droits SharePoint appliqués aux réponses."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.integration.conftest import login, sse_events
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "microsoft365"))
from fake_graph import FakeGraph  # noqa: E402

pytestmark = pytest.mark.integration


def _user(env, email: str) -> dict[str, str]:
    login_name = email.split("@")[0] + "." + uuid.uuid4().hex[:4]
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": email, "email": email, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return login(env["client"], login_name, PASSWORD)


def _ask(env, headers, question: str) -> dict:
    env["adapter"].last_messages = None  # le modèle n'est pas appelé si aucun passage n'est autorisé
    r = env["client"].post("/api/v1/chat", headers=headers, json={"question": question})
    assert r.status_code == 200, r.text
    return dict(sse_events(r.text))


def test_microsoft365_de_bout_en_bout(env, database, monkeypatch):
    import urag_connector_microsoft365 as m365

    suffix = uuid.uuid4().hex[:6]
    domain = f"contoso-{suffix}.example"
    fake = FakeGraph()
    for u in fake.users:  # adresses propres à ce test
        local = u["userPrincipalName"].split("@")[0]
        u["userPrincipalName"] = f"{local}@{domain}"
        u["mail"] = f"{local}@{domain}" if u["mail"] else None
    monkeypatch.setattr(m365, "TRANSPORT", fake.transport())
    fake.add_file(
        "bail_sharepoint.txt",
        "Contrat de bail SharePoint. Le loyer mensuel du local SharePoint est fixé à 888 000 FCFA.",
        perms=[{"id": "1", "roles": ["read"], "grantedToV2": {"user": {"id": "u-alice"}}}],
    )
    fake.add_file(
        "note_sharepoint.txt",
        "Note du service juridique SharePoint : le délai de recours SharePoint est de deux mois.",
        perms=[{"id": "2", "roles": ["read"], "grantedToV2": {"group": {"id": "g-juridique"}}}],
    )
    fake.add_file(
        "lien_public.txt",
        "Document partagé par lien SharePoint : le code de la salle SharePoint est 5151.",
        perms=[{"id": "3", "roles": ["read"], "link": {"scope": "anonymous", "type": "view"}}],
    )
    fake.add_file(
        "compte_rendu_sharepoint.txt",
        "Compte rendu SharePoint : la prochaine audience SharePoint est fixée au 14 mars.",
        perms=[{"id": "4", "roles": ["read"], "grantedToV2": {"siteGroup": {"displayName": "Membres de Juridique"}}}],
    )
    c = env["client"]
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"SharePoint {suffix}"}).json()["id"]
    config = {
        "tenant_id": fake.tenant,
        "client_id": fake.client_id,
        "sites": ["contoso.sharepoint.com/sites/Juridique"],
        "drive_ids": ["b!jur"],
    }

    # Paramètres fermés par défaut ; secret jamais dans la configuration ni renvoyé.
    for bad_config in ({"tenant_id": fake.tenant, "client_id": "x"}, {**config, "client_secret": "fuite"}):
        bad = c.post("/api/v1/sources", headers=env["admin_a"],
                     json={"kind": "microsoft365", "name": "x", "space_id": space, "config": bad_config})  # fmt: skip
        assert bad.status_code == 422 and "fuite" not in bad.text
    bad = c.post("/api/v1/sources", headers=env["admin_a"],
                 json={"kind": "microsoft365", "name": "x", "space_id": space, "config": config,
                       "credentials": {"client_secret": "court"}})  # fmt: skip
    assert bad.status_code == 422
    r = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "microsoft365", "name": "SharePoint juridique", "space_id": space, "config": config,
              "credentials": {"client_secret": fake.client_secret}},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    source = r.json()["id"]
    detail = c.get(f"/api/v1/sources/{source}", headers=env["admin_a"])
    assert detail.json()["credentials_configured"] is True and fake.client_secret not in detail.text
    test = c.post(f"/api/v1/sources/{source}/test", headers=env["admin_a"]).json()
    assert test["ok"] is True and "Juridique · Documents" in test["message"]
    with create_engine(database["admin_url"]).connect() as conn:
        stored = conn.execute(
            text("SELECT ciphertext FROM secrets s JOIN sources src ON src.secret_id = s.id WHERE src.id = :s"),
            {"s": source},
        ).scalar_one()
        assert fake.client_secret.encode() not in bytes(stored)  # chiffré
        audit = " ".join(
            str(x) for x in conn.execute(text("SELECT details FROM audit_log WHERE target_id = :s"), {"s": source})
        )
        assert fake.client_secret not in audit

    # Comptes locaux aux adresses de l'annuaire Entra : correspondances proposées puis confirmées.
    alice, bob = _user(env, f"alice@{domain}"), _user(env, f"bob@{domain}")
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    # Radiographie (ADR-0067) avant toute correspondance confirmée : personne ne voit rien, et
    # Ragoria dit pourquoi (titulaires non reliés, lien anonyme, groupe SharePoint non relié).
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["documents"] == 4 and xray["audience"]["nobody"] == 4
    causes = {k["kind"]: k["documents"] for k in xray["causes"]}
    assert causes == {"unlinked": 2, "uncertain": 2}  # droits non retenus : fermé par défaut
    assert {h["kind"] for h in xray["holders"]} >= {"user", "group"}
    sp = next(i for i in xray["ignored"] if i["kind"] == "sharepoint_group")
    assert sp["group"] == "Membres de Juridique" and sp["documents"] == 1
    assert sp["suggestion"]["id"] == "g-juridique"  # « Juridique » figure dans « Membres de Juridique »
    assert any(i["label"].startswith("Lien anonyme") for i in xray["ignored"])
    assert c.get(f"/api/v1/sources/{source}/xray", headers=alice).status_code == 403
    identities = c.get(f"/api/v1/sources/{source}/identities", headers=env["admin_a"]).json()["items"]
    for item in identities:
        if item["kind"] == "user" and item["link"] and not item["link"]["verified"]:
            assert c.post(f"/api/v1/principal-links/{item['id']}/confirm", headers=env["admin_a"]).status_code == 204
    assert {i["external_id"] for i in identities if i["kind"] == "group"} >= {"g-juridique"}
    env["worker"].run_until_idle()
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["audience"]["nobody"] == 2 and xray["audience"]["one"] == 1  # bail : Alice seule

    # Relier le groupe SharePoint au groupe Entra suggéré : droits recalculés, Bob lit le compte rendu.
    link = f"/api/v1/sources/{source}/site-groups"
    bad = c.post(
        link, headers=env["admin_a"], json={"sharepoint_group": "Membres de Juridique", "entra_group_id": "g-inconnu"}
    )
    assert bad.status_code == 422
    ok = c.post(
        link, headers=env["admin_a"], json={"sharepoint_group": "Membres de Juridique", "entra_group_id": "g-juridique"}
    )
    assert ok.status_code == 200 and ok.json()["resync"] is True
    env["worker"].run_until_idle()
    xray = c.get(f"/api/v1/sources/{source}/xray", headers=env["admin_a"]).json()
    assert xray["audience"]["nobody"] == 1 and not any(i["kind"] == "sharepoint_group" for i in xray["ignored"])

    def sources(events):
        return {i["title"] for i in (events.get("citations") or {}).get("items", [])}

    def context():
        return env["adapter"].last_messages[-1].content if env["adapter"].last_messages else ""

    # Ce que le modèle reçoit est exactement ce que la personne a le droit de lire.
    _ask(env, alice, "Quel est le loyer mensuel du local SharePoint ?")
    assert "888 000" in context()
    _ask(env, bob, "Quel est le délai de recours SharePoint ?")  # par le groupe Entra « Juridique »
    assert "deux mois" in context()
    _ask(env, bob, "Quand est fixée la prochaine audience SharePoint ?")  # groupe SharePoint relié
    assert "14 mars" in context()
    assert "bail_sharepoint" not in sources(_ask(env, bob, "Quel est le loyer mensuel du local SharePoint ?"))
    assert "888 000" not in context()
    for who in (alice, bob):  # lien « tout le monde » : jamais un droit
        assert "lien_public" not in sources(_ask(env, who, "Quel est le code de la salle SharePoint ?"))
        assert "5151" not in context()

    # Changement incrémental par le journal delta : un document supprimé disparaît des réponses.
    bail = next(f"{d}::{k}" for (d, k), i in fake.items.items() if i["name"] == "bail_sharepoint.txt")
    fake.remove(bail)
    assert c.post(f"/api/v1/sources/{source}/sync", headers=env["admin_a"]).status_code == 202
    env["worker"].run_until_idle()
    _ask(env, alice, "Quel est le loyer mensuel du local SharePoint ?")
    assert "888 000" not in context()
    # aucun appel à Graph sans jeton, aucun jeton vers l'adresse de téléchargement (vérifié par le faux)
    assert any("/root/delta?token=" in call for call in fake.calls)
