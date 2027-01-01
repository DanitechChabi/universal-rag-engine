# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Compte de service de la démonstration publique tenu à jour au démarrage (ADR-0077).

Reproduit la panne du 15 décembre 2026 : serveur de démonstration réinstallé, mot de passe du site
vitrine refusé (401) puis compte verrouillé (423). Le démarrage doit tout remettre en état.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.demo_service import ensure_demo_service
from urag_api.main import create_app
from urag_core.ai import ModelRouter
from urag_core.embeddings import HashingEncoder

from tests.integration.conftest import make_state

MDP = "x" * 12 + "-demo-service-2026-ok"
AUTRE = "y" * 12 + "-nouveau-secret-2026-ok"


def _connexion(client, login, password):
    return client.post("/api/v1/auth/login", json={"login": login, "password": password}).status_code


def test_compte_de_service_remis_en_etat(database, tmp_path):
    slug = f"demo-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Démo", slug, f"admin.{slug}", "mot de passe admin 2026", "Admin")
    engine = create_engine(database["admin_url"])
    with engine.begin() as c:
        espace = c.execute(
            text("INSERT INTO spaces (org_id, name) VALUES (:o, 'Documents') RETURNING id"), {"o": ids["org_id"]}
        ).scalar_one()
        perso = c.execute(
            text("INSERT INTO spaces (org_id, name) VALUES (:o, 'Drive perso') RETURNING id"), {"o": ids["org_id"]}
        ).scalar_one()
        for sid, kind in ((espace, "local_files"), (perso, "google_drive")):
            c.execute(
                text("""INSERT INTO sources (org_id, space_id, name, kind, config)
                        VALUES (:o, :s, :n, CAST(:k AS source_kind), '{}'::jsonb)"""),
                {"o": ids["org_id"], "s": sid, "n": f"src-{kind}", "k": kind},
            )
    client = TestClient(create_app(make_state(database, tmp_path, HashingEncoder(64), ModelRouter({}, []))))

    with pytest.raises(ValueError):
        ensure_demo_service(database["admin_url"], slug, "site-demo", "court")

    # Accès ouvert par une version précédente : tout dossier du serveur l'était, même privé.
    with engine.begin() as c:
        gid = c.execute(
            text("INSERT INTO groups (org_id, name) VALUES (:o, 'Démonstration') RETURNING id"), {"o": ids["org_id"]}
        ).scalar_one()
        grant = text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                        VALUES (:o, :s, 'group', :g)""")
        c.execute(grant, {"o": ids["org_id"], "s": espace, "g": gid})

    # Premier démarrage : compte créé, « Mes documents » ouvert, documents du serveur fermés aux visiteurs.
    faits = ensure_demo_service(database["admin_url"], slug, "site-demo", MDP)
    assert faits == {
        "compte": "créé",
        "role": "org_admin",
        "espaces_fermés": 1,
        "mes_documents": "ouvert (2 documents de 10 Mo)",
        "partage_par_lien": "ouvert à tous les comptes",
    }
    assert _connexion(client, "site-demo", MDP) == 200

    def ouverts() -> list[str]:
        with engine.connect() as c:
            found = c.execute(
                text("""SELECT s.name FROM space_grants g JOIN spaces s ON s.id = g.space_id
                    WHERE g.principal_id = :g AND g.org_id = :o"""),
                {"o": ids["org_id"], "g": gid},
            )
            return list(found.scalars())

    assert ouverts() == []

    # Ce qu'un administrateur ouvre ensuite reste ouvert, et rien d'autre ne s'ouvre au redémarrage.
    with engine.begin() as c:
        c.execute(grant, {"o": ids["org_id"], "s": perso, "g": gid})
    # Redémarrage sans changement : rien n'est écrit.
    assert ensure_demo_service(database["admin_url"], slug, "site-demo", MDP) == {}
    assert ouverts() == ["Drive perso"]

    # La panne : un autre mot de passe côté site, refusé jusqu'au verrou.
    codes = [_connexion(client, "site-demo", AUTRE) for _ in range(8)]
    assert codes[0] == 401 and codes[-1] == 423

    # Nouveau mot de passe saisi chez l'hébergeur : aligné et déverrouillé au démarrage.
    assert ensure_demo_service(database["admin_url"], slug, "site-demo", AUTRE) == {"compte": "mot de passe aligné"}
    assert _connexion(client, "site-demo", AUTRE) == 200
    assert _connexion(client, "site-demo", MDP) == 401

    # Compte désactivé par erreur dans l'administration : réactivé, même mot de passe.
    with engine.begin() as c:
        c.execute(text("UPDATE users SET status = 'disabled' WHERE login = 'site-demo' AND org_id = :o"),
                  {"o": ids["org_id"]})  # fmt: skip
    assert ensure_demo_service(database["admin_url"], slug, "site-demo", AUTRE) == {"compte": "remis en état"}
    assert _connexion(client, "site-demo", AUTRE) == 200

    with engine.connect() as c:
        traces = (
            c.execute(
                text("SELECT details::text FROM audit_log WHERE org_id = :o AND action = 'demo.service_account'"),
                {"o": ids["org_id"]},
            )
            .scalars()
            .all()
        )
    assert len(traces) == 3 and not any(MDP in t or AUTRE in t for t in traces)
    engine.dispose()


def _signe_par_node(pem: str, login: str) -> dict:
    """Signature produite par le code du site (site/api/_cle-site.js), pour vérifier le format commun."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    module = Path(__file__).resolve().parents[2] / "site" / "api" / "_cle-site.js"
    script = (
        f"import crypto from 'node:crypto'; import {{ signer }} from {json.dumps(module.as_uri())};"
        f"console.log(JSON.stringify(signer(crypto.createPrivateKey({json.dumps(pem)}), {json.dumps(login)})));"
    )
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_connexion_signee_du_site(database, tmp_path, monkeypatch):
    import base64

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    prive = Ed25519PrivateKey.generate()
    publique = base64.b64encode(prive.public_key().public_bytes_raw()).decode()
    pem = prive.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    slug = f"demo-{uuid.uuid4().hex[:6]}"
    login_service = f"site-demo-{slug}"
    bootstrap(database["admin_url"], "Démo", slug, f"admin.{slug}", "mot de passe admin 2026", "Admin")

    # Sans clé configurée, la route n'existe pas (le site retombe sur le mot de passe).
    sans = TestClient(create_app(make_state(database, tmp_path, HashingEncoder(64), ModelRouter({}, []))))
    assert sans.post("/api/v1/auth/site-demo", json=_signe_par_node(pem, login_service)).status_code == 404

    monkeypatch.setenv("URAG_DEMO_SITE_KEY", publique)
    monkeypatch.setenv("URAG_DEMO_SERVICE_LOGIN", login_service)
    client = TestClient(create_app(make_state(database, tmp_path, HashingEncoder(64), ModelRouter({}, []))))

    # Compte préparé au démarrage sans mot de passe connu de quiconque.
    assert ensure_demo_service(database["admin_url"], slug, login_service, None)["compte"] == "créé"

    corps = _signe_par_node(pem, login_service)
    r = client.post("/api/v1/auth/site-demo", json=corps)
    assert r.status_code == 200, r.text
    jeton = r.json()["access_token"]
    assert "org_admin" in r.json()["roles"]
    assert client.get("/api/v1/users", headers={"Authorization": f"Bearer {jeton}"}).status_code == 200

    # Rejouée : refusée. Autre compte, signature fausse, heure trop vieille : refusées.
    assert client.post("/api/v1/auth/site-demo", json=corps).status_code == 401
    autre = _signe_par_node(pem, f"admin.{slug}")
    assert client.post("/api/v1/auth/site-demo", json=autre).status_code == 401
    faux = dict(_signe_par_node(pem, login_service), signature=base64.b64encode(b"x" * 64).decode())
    assert client.post("/api/v1/auth/site-demo", json=faux).status_code == 401
    vieux = _signe_par_node(pem, login_service)
    vieux["ts"] -= 600
    assert client.post("/api/v1/auth/site-demo", json=vieux).status_code == 401
    intrus = (
        Ed25519PrivateKey.generate()
        .private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        .decode()
    )
    assert client.post("/api/v1/auth/site-demo", json=_signe_par_node(intrus, login_service)).status_code == 401

    # Redémarrage : le mot de passe aléatoire n'est pas changé, rien n'est écrit.
    assert ensure_demo_service(database["admin_url"], slug, login_service, None) == {}
