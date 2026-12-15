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

    # Premier démarrage : compte, groupe, espace partagé ouvert, « Mes documents » ouvert.
    faits = ensure_demo_service(database["admin_url"], slug, "site-demo", MDP)
    assert faits == {
        "compte": "créé",
        "role": "org_admin",
        "groupe": "créé",
        "espaces_ouverts": 1,
        "mes_documents": "ouvert (2 documents de 10 Mo)",
    }
    assert _connexion(client, "site-demo", MDP) == 200
    with engine.connect() as c:
        ouverts = (
            c.execute(
                text("""SELECT s.name FROM space_grants g JOIN spaces s ON s.id = g.space_id
                    JOIN groups gr ON gr.id = g.principal_id WHERE gr.name = 'Démonstration' AND g.org_id = :o"""),
                {"o": ids["org_id"]},
            )
            .scalars()
            .all()
        )
    assert ouverts == ["Documents"]  # jamais l'espace personnel

    # Redémarrage sans changement : rien n'est écrit.
    assert ensure_demo_service(database["admin_url"], slug, "site-demo", MDP) == {}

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
