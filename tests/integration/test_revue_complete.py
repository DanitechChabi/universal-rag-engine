# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » importée de test_phase1
"""Revue complète de fin décembre 2026 (ADR-0120, ADR-0121) : chaque défaut trouvé dans l'API a son essai."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from tests.integration.test_phase1 import PASSWORD, env, sync  # noqa: F401

pytestmark = pytest.mark.integration


def _scim_token(env) -> dict:
    r = env["client"].post("/api/v1/admin/scim/token", headers=env["admin_a"])
    return {"Authorization": f"Bearer {r.json()['token']}", "Content-Type": "application/scim+json"}


def test_scim_corps_invalide(env):
    c, headers = env["client"], _scim_token(env)
    for body in (b"", b"{pas du json", b"[1]", b"[" * 200_000, b"\xff\xfe"):
        r = c.post("/api/v1/scim/v2/Users", headers=headers, content=body)
        assert r.status_code == 400 and r.json()["scimType"] == "invalidSyntax"
    assert c.post("/api/v1/scim/v2/Users", headers=headers, content=b" " * 6_000_000).status_code == 413
    # Sans jeton valable, le corps n'est même pas lu.
    r = c.post("/api/v1/scim/v2/Users", headers={"Authorization": "Bearer scim_faux"}, content=b"{pas du json")
    assert r.status_code == 401
    c.delete("/api/v1/admin/scim/token", headers=env["admin_a"])


def test_caracteres_inattendus_refuses_proprement(env):
    from fastapi.testclient import TestClient
    from urag_api.deps import same

    assert same("é", "e") is False and same("jeton", "jeton") is True
    browser = TestClient(env["client"].app, raise_server_exceptions=False)
    login = env["client"].get("/api/v1/auth/me", headers=env["admin_a"]).json()["login"]
    assert browser.post("/api/v1/auth/login", json={"login": login, "password": PASSWORD}).status_code == 200
    r = browser.post("/api/v1/spaces", json={"name": "x"}, headers={"X-CSRF-Token": "é".encode("latin-1")})
    assert r.status_code == 403 and r.json()["code"] == "auth.csrf"


def test_tache_relancee_deux_fois(env):
    db, key = env["worker"].db, f"essai:{uuid.uuid4().hex}"
    org = uuid.UUID(env["client"].get("/api/v1/auth/me", headers=env["admin_a"]).json().get("org_id") or _org(env))
    with db.org(org) as conn:
        failed, _ = (
            conn.execute(
                text("""INSERT INTO jobs (org_id, kind, payload, dedup_key, status, run_after)
                        VALUES (:o, 'sync_source', '{}', :k, CAST(:s AS job_status), now() + interval '1 day')
                        RETURNING id"""),
                {"o": org, "k": key, "s": status},
            ).scalar_one()
            for status in ("failed", "queued")
        )
    r = env["client"].post(f"/api/v1/admin/jobs/{failed}/retry", headers=env["admin_a"])
    assert r.status_code == 409 and r.json()["code"] == "job.already_queued"
    with db.org(org) as conn:
        conn.execute(text("DELETE FROM jobs WHERE dedup_key = :k"), {"k": key})


def _org(env) -> str:
    with env["worker"].db.anonymous() as conn:
        login = env["client"].get("/api/v1/auth/me", headers=env["admin_a"]).json()["login"]
        return str(conn.execute(text("SELECT org_id FROM urag_auth_lookup(:l)"), {"l": login}).scalar_one())


def test_meme_personne_deux_fois_dans_un_espace(env):
    c = env["client"]
    space = c.post("/api/v1/spaces", headers=env["admin_a"], json={"name": f"E {uuid.uuid4().hex[:6]}"}).json()["id"]
    me = c.get("/api/v1/auth/me", headers=env["admin_a"]).json()["user_id"]
    grant = {"principal_type": "user", "principal_id": me}
    r = c.put(f"/api/v1/spaces/{space}/grants", headers=env["admin_a"], json=[grant, grant])
    assert r.status_code == 200 and r.json()["count"] == 1


@pytest.mark.parametrize("name", ["CON.pdf", "nul.txt", "Com1.docx", "lpt9.a.pdf"])
def test_noms_reserves_par_windows(name):
    from urag_api.routes.me_documents import clean_name

    assert clean_name(name).lower() == f"_{name}".lower()
    assert clean_name("Contrat.pdf") == "Contrat.pdf" and clean_name("Conseil.pdf") == "Conseil.pdf"


def test_document_bureautique_deja_lu_est_relu_une_fois(env):
    """Un document indexé avant la lecture fidèle retrouve ce qui manquait, sans jamais tourner en boucle."""
    sync(env)
    db, org = env["worker"].db, uuid.UUID(_org(env))
    query = text("""SELECT v.id, v.extractor FROM document_versions v JOIN documents d ON d.current_version_id = v.id
                    WHERE v.extractor LIKE '%+fidele' ORDER BY v.id""")
    with db.org(org) as conn:
        before = conn.execute(query).all()
        assert before
        conn.execute(text("UPDATE document_versions SET extractor = replace(extractor, '+fidele', '')"))
    env["worker"].ingestion.sync_source(org, _source(env, org), "auto")
    env["worker"].run_until_idle()
    with db.org(org) as conn:
        after = conn.execute(query).all()
        assert after == before  # même texte : même version, seulement notée comme relue
    assert env["worker"].ingestion.sync_source(org, _source(env, org), "full").queued == 0


def _source(env, org) -> uuid.UUID:
    with env["worker"].db.org(org) as conn:
        return conn.execute(
            text("""SELECT d.source_id FROM documents d JOIN document_versions v ON v.id = d.current_version_id
                    WHERE v.extractor LIKE 'text%' GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
        ).scalar_one()
