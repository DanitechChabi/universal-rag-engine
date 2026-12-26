# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Bibliothèque publique et « Vos documents » de bout en bout (ADR-0106) : téléchargement vérifié, droits, reprise après
coupure, retrait complet, préparation de la démonstration."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import create_engine, text
from urag_core import library, library_vectors

from tests.fixtures.bibliotheque import FILES, catalogue
from tests.fixtures.bibliotheque import depot as serve_depot
from tests.integration.conftest import login
from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

pytestmark = pytest.mark.integration


def _use(monkeypatch, content: dict) -> None:
    monkeypatch.setattr(library, "catalogue", lambda: content)
    monkeypatch.setattr(library, "by_name", lambda: {d["fichier"]: d for d in content["documents"]})


@pytest.fixture
def depot(monkeypatch, tmp_path):
    """Dépôt public simulé : fichiers, coupures, et demandes reçues dans l'ordre."""
    state = {"files": dict(FILES), "down": set(), "asked": []}
    monkeypatch.setattr(library, "TRANSPORT", serve_depot(state))
    state["folder"] = tmp_path / "bibliotheque"
    monkeypatch.setenv("URAG_LIBRARY_DIR", str(state["folder"]))
    _use(monkeypatch, catalogue())
    return state


def _user(env, name: str) -> tuple[str, dict[str, str]]:
    who = f"{name}.{uuid.uuid4().hex[:12]}"
    r = env["client"].post(
        "/api/v1/users", headers=env["admin_a"],
        json={"login": who, "display_name": name, "password": PASSWORD, "roles": ["user"]},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    return r.json()["id"], login(env["client"], who, PASSWORD)


def _readable(env, headers, **params) -> dict:
    r = env["client"].get("/api/v1/me/readable", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _source(env) -> str:
    items = env["client"].get("/api/v1/sources", headers=env["admin_a"]).json()["items"]
    return next(s["id"] for s in items if s["library"])


def test_fichiers_verifies_et_reprise(depot, monkeypatch):
    # Un fichier modifié en route, un autre coupé : ce qui est sain reste, le reste est signalé et jamais gardé.
    depot["files"]["Coopératives.txt"] = FILES["Coopératives.txt"].replace(b"cinq", b"deux")
    depot["down"].add("Étude longue.txt")
    with pytest.raises(library.Incomplete, match="2 document"):
        library.fetch()
    assert [p.name for p in depot["folder"].iterdir()] == ["Guide des congés.txt"]
    assert depot["asked"] == sorted(FILES, key=lambda n: len(FILES[n]))  # les petits d'abord
    # Reprise : seul ce qui manque est redemandé. Un fichier trop long est coupé avant de remplir le disque.
    depot["files"] = dict(FILES) | {"Étude longue.txt": FILES["Étude longue.txt"] * 50}
    depot["down"].clear()
    depot["asked"].clear()
    with pytest.raises(library.Incomplete, match="1 document"):
        library.fetch()
    assert "Guide des congés.txt" not in depot["asked"]
    depot["files"] = dict(FILES)
    assert library.fetch() == 1 and library.fetch() == 0
    # Retrait : les fichiers du catalogue, et eux seuls.
    (depot["folder"] / "à moi.txt").write_text("note personnelle")
    library.erase()
    assert [p.name for p in depot["folder"].iterdir()] == ["à moi.txt"]


def test_bibliotheque_de_bout_en_bout(env, database, depot, monkeypatch):
    c, admin = env["client"], env["admin_a"]
    engine = create_engine(database["admin_url"])
    with engine.connect() as conn:
        org = conn.execute(
            text("SELECT org_id FROM sources WHERE id = CAST(:s AS uuid)"), {"s": str(env["source"])}
        ).scalar_one()
    engine.dispose()
    bob_id, bob = _user(env, "Bibi")
    counted = c.get("/api/v1/admin/license", headers=admin).json()["usage"]["sources"]
    own = _readable(env, admin)["total"]

    # 1. Droits : une personne sans rôle documentaire ne l'installe pas ; sans dossier prévu, elle n'existe pas.
    assert c.post("/api/v1/library", headers=bob).status_code == 403
    assert c.get("/api/v1/library", headers=bob).status_code == 403
    monkeypatch.delenv("URAG_LIBRARY_DIR")
    assert c.get("/api/v1/library", headers=admin).json()["available"] is False
    assert c.post("/api/v1/library", headers=admin).status_code == 422
    monkeypatch.setenv("URAG_LIBRARY_DIR", str(depot["folder"]))

    # 2. Installée d'un geste, réseau coupé à moitié : ce qui est arrivé se lit déjà.
    depot["down"].add("Étude longue.txt")
    state = c.post("/api/v1/library", headers=admin).json()
    assert state["state"] == "telechargement" and state["documents"] == 3
    preparing = _readable(env, admin)["preparing"]
    assert preparing == {"state": "telechargement", "ready": 0, "documents": 3}
    assert _readable(env, bob)["preparing"] is None  # rien n'est annoncé à qui n'y a pas droit
    (depot["folder"]).mkdir(exist_ok=True)
    (depot["folder"] / "intrus.txt").write_text("Le mot de passe du coffre est tournesol.")
    env["worker"].run_until_idle()
    state = c.get("/api/v1/library", headers=admin).json()
    assert state["state"] == "reseau" and state["ready"] == 2

    # 3. Le même geste relance ; la bibliothèque se complète.
    depot["down"].clear()
    assert c.post("/api/v1/library", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    state = c.get("/api/v1/library", headers=admin).json()
    assert state["state"] == "prete" and state["ready"] == 3

    # 4. « Vos documents » : l'installateur seul la voit, dans l'ordre du catalogue, avec ses questions et leur page.
    mine = _readable(env, admin)
    assert mine["total"] == own + 3 and mine["preparing"] is None
    shelf = next(s for s in mine["spaces"] if s["library"])
    assert shelf["name"] == "Bibliothèque" and shelf["total"] == 3
    first = shelf["documents"][0]
    assert first["title"] == "Guide des congés" and first["theme"] == "Travail" and first["year"] == "2020"
    assert first["questions"] == [{"text": "Question sur Guide des congés.txt ?", "place": "page 1"}]
    assert _readable(env, bob) == {"total": 0, "reading": 0, "preparing": None, "spaces": []}
    found = c.post("/api/v1/search", headers=admin, json={"query": "tournesol coffre"}).json()["items"]
    assert all("tournesol" not in x["excerpt"] for x in found)  # un fichier étranger au catalogue n'est jamais lu

    # 5. Recherche d'un titre : accents et ordre des mots ignorés, signes spéciaux sans effet, total inchangé.
    for q, titles in (("conges GUIDE", ["Guide des congés"]), ("etude", ["Étude longue"]), ("%", []), ("zzz", [])):
        r = _readable(env, admin, q=q)
        assert [d["title"] for s in r["spaces"] if s["library"] for d in s["documents"]] == titles, q
        assert r["total"] == own + 3
    assert sum(len(s["documents"]) for s in _readable(env, admin, per_space=1)["spaces"] if s["library"]) == 1

    # 6. Ouverte à une personne comme n'importe quel espace, puis refermée : l'effet est immédiat.
    grants = [{"principal_type": "user", "principal_id": bob_id}]
    space = state["space_id"]
    kept = next(s for s in c.get("/api/v1/spaces", headers=admin).json()["items"] if s["id"] == space)["grants"]
    both = grants + [{k: g[k] for k in ("principal_type", "principal_id")} for g in kept]
    assert c.put(f"/api/v1/spaces/{space}/grants", headers=admin, json=both).status_code == 200
    env["worker"].run_until_idle()
    assert _readable(env, bob)["total"] == 3
    assert c.put(f"/api/v1/spaces/{space}/grants", headers=admin, json=both[1:]).status_code == 200
    env["worker"].run_until_idle()
    assert _readable(env, bob)["total"] == 0

    # 7. À part partout : ni source de l'organisation dans la licence, ni « ses propres documents ».
    flags = {s["name"]: s["library"] for s in c.get("/api/v1/sources", headers=admin).json()["items"]}
    assert flags["Bibliothèque"] is True and flags["Partage juridique"] is False
    assert c.get("/api/v1/admin/dashboard", headers=admin).json()["documents"]["library"] == 3
    assert c.get("/api/v1/admin/license", headers=admin).json()["usage"]["sources"] == counted

    # 8. Nouvelle version du catalogue : suivie sans toucher aux accès.
    _use(monkeypatch, catalogue(version=2))
    with env["state"].db.org(org) as conn:
        assert library.refresh(conn, org)["version"] == 2
        assert library.refresh(conn, org) is None
    env["worker"].run_until_idle()

    # 9. Fichiers disparus (sauvegarde restaurée ailleurs) : redemandés, sans qu'aucun document ne quitte l'index.
    (depot["folder"] / "Coopératives.txt").unlink()
    depot["down"].add("Coopératives.txt")
    assert c.post(f"/api/v1/sources/{_source(env)}/sync", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    assert _readable(env, admin)["total"] == own + 3
    depot["down"].clear()
    assert c.post("/api/v1/library", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    assert (depot["folder"] / "Coopératives.txt").read_bytes() == FILES["Coopératives.txt"]
    assert _readable(env, admin)["total"] == own + 3

    # 10. Retrait : documents, espace, passages et fichiers disparaissent ; le reste de l'organisation ne change pas.
    assert c.delete("/api/v1/library", headers=bob).status_code == 403
    assert c.delete("/api/v1/library", headers=admin).status_code == 204
    assert c.delete("/api/v1/library", headers=admin).status_code == 404
    assert _readable(env, admin)["total"] == own
    found = c.post("/api/v1/search", headers=admin, json={"query": "coopérative cinq personnes"}).json()["items"]
    assert not any("cinq personnes" in x["excerpt"] for x in found)
    assert [p.name for p in depot["folder"].iterdir()] == ["intrus.txt"]
    assert c.get("/api/v1/library", headers=admin).json()["state"] == "absente"


def test_bibliotheque_livree_deja_calculee(env, depot, monkeypatch, tmp_path):
    """Passages livrés avec leurs vecteurs (ADR-0108) : lus et trouvés sans aucun calcul du modèle."""
    c, admin, encoder = env["client"], env["admin_a"], env["worker"].ingestion.encoder
    texts: list[str] = []
    real = library_vectors.encode
    monkeypatch.setattr(library_vectors, "encode", lambda e, asked: texts.extend(asked) or real(e, asked))
    assert c.post("/api/v1/library", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    assert c.get("/api/v1/library", headers=admin).json()["ready"] == 3 and len(texts) >= 3
    assert c.delete("/api/v1/library", headers=admin).status_code == 204

    vectors = dict(zip(map(library_vectors.key, texts), encoder.encode(texts), strict=True))
    library_vectors.save(tmp_path / "bibliotheque.npz", encoder, vectors)
    monkeypatch.setattr(library_vectors, "FILE", tmp_path / "bibliotheque.npz")
    library_vectors.load.cache_clear()
    asked: list[str] = []
    compute = encoder.encode
    monkeypatch.setattr(encoder, "encode", lambda t: asked.extend(t) or compute(t))
    assert c.post("/api/v1/library", headers=admin).status_code == 202
    env["worker"].run_until_idle()
    assert c.get("/api/v1/library", headers=admin).json()["state"] == "prete"
    assert asked == []  # le modèle n'a rien eu à calculer
    found = c.post("/api/v1/search", headers=admin, json={"query": "coopérative cinq personnes"}).json()["items"]
    assert found[0]["title"] == "Coopératives"
    assert c.delete("/api/v1/library", headers=admin).status_code == 204
    library_vectors.load.cache_clear()


def test_demonstration_prete_des_le_demarrage(database, depot, tmp_path):
    """Un visiteur trouve la bibliothèque dès son arrivée ; retirée par l'administrateur, elle ne revient pas."""
    from urag_api.cli import bootstrap
    from urag_api.demo_service import ensure_demo_service

    slug = f"demo-{uuid.uuid4().hex[:6]}"
    org = bootstrap(database["admin_url"], "Démo", slug, f"admin.{slug}", "mot de passe admin 2026", "Admin")["org_id"]
    secret = "z" * 12 + "-demo-service-2026-ok"
    assert ensure_demo_service(database["admin_url"], slug, f"site-{slug}", secret)["bibliothèque"] == "préparée"
    assert ensure_demo_service(database["admin_url"], slug, f"site-{slug}", secret) == {}
    engine = create_engine(database["admin_url"])
    with engine.connect() as c:
        rows = c.execute(
            text("""SELECT s.name, g.name FROM space_grants x JOIN spaces s ON s.id = x.space_id
                    JOIN groups g ON g.id = x.principal_id WHERE x.org_id = :o"""),
            {"o": org},
        ).all()
        job = c.execute(text("SELECT payload FROM jobs WHERE org_id = :o AND kind = 'fetch_library'"), {"o": org}).one()
    assert [tuple(r) for r in rows] == [("Bibliothèque", "Démonstration")]
    assert json.loads(json.dumps(job.payload))["source_id"]
    with engine.begin() as c:
        library.remove(c, org)
    assert ensure_demo_service(database["admin_url"], slug, f"site-{slug}", secret) == {}
    with engine.begin() as c:
        assert library.installed(c, org) is None and library.touched(c, org)
    engine.dispose()
