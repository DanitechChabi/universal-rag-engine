# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Mes documents » de bout en bout (ADR-0038) : fermé par défaut, plafond par personne, documents
visibles de leur seul propriétaire, suppression retirée de l'index, source protégée."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import threading
import uuid

import pytest

from tests.integration.conftest import login
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

pytestmark = pytest.mark.integration

TEXTE_A = b"Note de Dina : le budget du projet Baobab est de 4 812 000 FCFA, valide jusqu'en mars."
TEXTE_B = b"Compte rendu de Dina : la reunion Baobab a lieu chaque mardi a 9 heures."


def _user(env, name: str) -> tuple[str, dict[str, str]]:
    login_name = f"{name}.{uuid.uuid4().hex[:12]}"
    r = env["client"].post(
        "/api/v1/users",
        headers=env["admin_a"],
        json={"login": login_name, "display_name": name, "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], login(env["client"], login_name, PASSWORD)


def _send(env, headers, name: str, body: bytes):
    return env["client"].post(
        "/api/v1/me/documents", params={"name": name}, headers={**headers, "content-type": "application/octet-stream"},
        content=body,
    )  # fmt: skip


def _search(env, headers, query: str) -> list[dict]:
    r = env["client"].post("/api/v1/search", headers=headers, json={"query": query})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_mes_documents_de_bout_en_bout(env, monkeypatch, tmp_path):
    c = env["client"]
    _, dina = _user(env, "Dina")
    _, eli = _user(env, "Eli")

    # 1. Installation sans dossier de dépôt : la fonction n'existe pas et ne peut pas être ouverte.
    monkeypatch.delenv("URAG_UPLOADS_DIR", raising=False)
    mine = c.get("/api/v1/me/documents", headers=dina).json()
    assert mine["enabled"] is False and mine["available"] is False  # l'écran ne propose pas de l'ouvrir
    r = c.put("/api/v1/admin/settings/uploads", headers=env["admin_a"], json={"enabled": True})
    assert r.status_code == 422 and "URAG" not in r.text

    # 2. Dossier fixé, mais fermé par l'organisation (défaut) : dépôt refusé.
    depots = tmp_path / "depots"
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(depots))
    assert c.get("/api/v1/me/documents", headers=dina).json()["available"] is True
    assert c.get("/api/v1/admin/settings/uploads", headers=env["admin_a"]).json()["enabled"] is False
    assert _send(env, dina, "note.txt", TEXTE_A).status_code == 403

    # 3. Réglage réservé à l'administrateur de l'organisation.
    assert c.put("/api/v1/admin/settings/uploads", headers=dina, json={"enabled": True}).status_code == 403
    r = c.put(
        "/api/v1/admin/settings/uploads",
        headers=env["admin_a"],
        json={"enabled": True, "max_documents": 2, "max_size_mb": 1},
    )
    assert r.status_code == 204, r.text

    # 4. Contrôles : format, nom, taille, fichier vide.
    assert _send(env, dina, "programme.exe", b"MZ").status_code == 422
    assert _send(env, dina, "../../etc/passwd.txt", TEXTE_A).json()["name"] == "passwd.txt"
    assert c.delete("/api/v1/me/documents/passwd.txt", headers=dina).status_code == 204
    assert _send(env, dina, "gros.txt", b"x" * (1024 * 1024 + 1)).status_code == 413
    assert _send(env, dina, "vide.txt", b"").status_code == 422
    assert not list(depots.rglob("*.part")), "fichier temporaire laissé"

    # 5. Deux dépôts acceptés, le troisième refusé (plafond), un nom déjà pris refusé.
    r = _send(env, dina, "Note Baobab.txt", TEXTE_A)
    assert r.status_code == 201, r.text
    assert _send(env, dina, "Note Baobab.txt", TEXTE_B).status_code == 409
    assert _send(env, dina, "reunion.md", TEXTE_B).status_code == 201
    r = _send(env, dina, "troisieme.txt", TEXTE_B)
    assert r.status_code == 409 and r.json()["code"] == "uploads.quota"

    # 6. Indexés par le worker ; visibles de Dina seule (ni Eli, ni l'administrateur, ni l'autre organisation).
    env["worker"].run_until_idle()
    mine = c.get("/api/v1/me/documents", headers=dina).json()
    assert mine["used"] == 2 and mine["max_documents"] == 2
    assert {i["status"] for i in mine["items"]} <= {"indexed", "indexed_with_warning"}, mine
    assert any("4 812 000" in p["excerpt"] for p in _search(env, dina, "budget du projet Baobab"))
    for other in (eli, env["admin_a"], env["admin_b"], env["bob"]):
        assert not any("Baobab" in p["excerpt"] for p in _search(env, other, "budget du projet Baobab"))
    assert c.get("/api/v1/me/documents", headers=eli).json()["used"] == 0

    # 7. Source protégée : ni paramètres ni héritage modifiables par l'administration ; hors licence.
    sources = c.get("/api/v1/sources", headers=env["admin_a"]).json()["items"]
    perso = next(s for s in sources if s["kind"] == "user_upload")
    r = c.put(
        f"/api/v1/sources/{perso['id']}",
        headers=env["admin_a"],
        json={"config": {"org_id": str(uuid.uuid4()), "owner_user_id": str(uuid.uuid4())}},
    )
    assert r.status_code == 422
    assert (
        c.post(
            "/api/v1/sources",
            headers=env["admin_a"],
            json={"kind": "user_upload", "name": "x", "space_id": env["space"], "config": {}},
        ).status_code
        == 422
    )
    # Une source « fichiers locaux » ne peut pas viser le dossier de dépôt.
    r = c.post(
        "/api/v1/sources",
        headers=env["admin_a"],
        json={"kind": "local_files", "name": "x", "space_id": env["space"], "config": {"roots": [str(depots)]}},
    )
    assert r.status_code == 422

    # 8. Suppression : le document disparaît des recherches ; une place se libère.
    assert c.delete("/api/v1/me/documents/Note Baobab.txt", headers=dina).status_code == 204
    assert c.delete("/api/v1/me/documents/Note Baobab.txt", headers=dina).status_code == 404
    assert c.delete("/api/v1/me/documents/reunion.md", headers=eli).status_code == 404  # pas le sien
    env["worker"].run_until_idle()
    assert not any("4 812 000" in p["excerpt"] for p in _search(env, dina, "budget du projet Baobab"))
    assert _send(env, dina, "troisieme.txt", TEXTE_B).status_code == 201

    # 9. Envois simultanés : le plafond tient.
    _, fred = _user(env, "Fred")
    codes: list[int] = []
    fils = [
        threading.Thread(target=lambda i=i: codes.append(_send(env, fred, f"f{i}.txt", TEXTE_B).status_code))
        for i in range(6)
    ]
    for t in fils:
        t.start()
    for t in fils:
        t.join()
    assert sorted(codes).count(201) == 2, codes
    env["worker"].run_until_idle()
