# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Le bureau et l'ordinateur de la personne (ADR-0095) : « Ouvrir avec Ragoria », « Où sont vos papiers ? »,
le rappel du matin, l'état de Ragoria et sa remise en état."""

from __future__ import annotations

import dataclasses
import json
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.embeddings import HashingEncoder
from urag_core.ingestion import IngestionService
from urag_desktop.poste import Poste, survey
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state

pytestmark = pytest.mark.integration
SECRET = {"X-Urag-Desktop-Secret": "s" * 43}
PASSWORD = "Mot-de-passe-1234!"


def _facture(jour: date, objet: str = "d'électricité") -> str:
    return (
        f"Cotonou, le {date.today():%d/%m/%Y}\n\nObjet : facture {objet}\n\nMadame, Monsieur,\n\n"
        f"Le montant de votre facture est de 12 500 FCFA. Merci de la régler avant le {jour:%d/%m/%Y}.\n"
    )


@pytest.fixture(scope="module")
def poste(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("bureau")
    home, data = tmp / "maison", tmp / "donnees"
    for d in (home / "Documents" / "Maison", home / "Téléchargements", home / "Bureau", data / "logs"):
        d.mkdir(parents=True)
    (home / "Documents" / "Maison" / "bail.txt").write_text("Bail de location de la maison d'Akpakpa. " * 5, "utf-8")
    (home / "Documents" / "photo.gif").write_bytes(b"GIF89a")
    (home / "Téléchargements" / "facture.txt").write_text(_facture(date.today() + timedelta(days=1)), "utf-8")
    (home / "Téléchargements" / "releve.pdf").write_bytes(b"%PDF-1.4 vide")
    (home / "Téléchargements" / "~$brouillon.docx").write_bytes(b"x")

    slug = f"bureau-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Mon espace", slug, f"adm.{slug}", PASSWORD, "Zoé", False)
    with create_engine(database["admin_url"]).begin() as conn:
        space = conn.execute(
            text("INSERT INTO spaces (org_id, name) VALUES (:o, 'Mes documents') RETURNING id"), {"o": ids["org_id"]}
        ).scalar_one()
        conn.execute(
            text("""INSERT INTO space_grants (org_id, space_id, principal_type, principal_id)
                    VALUES (:o, :s, 'user', :u)"""),
            {"o": ids["org_id"], "s": space, "u": ids["user_id"]},
        )
    base = make_state(database, tmp, HashingEncoder(256), None)
    settings = base.settings.model_copy(
        update={"mode": "desktop", "desktop_secret": SecretStr("s" * 43), "desktop_login": f"adm.{slug}"}
    )

    state = dataclasses.replace(base, settings=settings, poste=Poste(data, home))
    client = TestClient(create_app(state))
    h = login(client, f"adm.{slug}", PASSWORD)
    r = client.post(
        "/api/v1/users", headers=h,
        json={"login": f"bob.{slug}", "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    worker = Worker(state.db, state.ingestion)
    return {"c": client, "h": h, "bob": login(client, f"bob.{slug}", PASSWORD), "home": home, "data": data,
            "state": state, "worker": worker, "org": ids["org_id"], "space": space}  # fmt: skip


@pytest.fixture(autouse=True)
def allowed(monkeypatch, request):
    if "poste" in request.fixturenames:
        p = request.getfixturevalue("poste")
        monkeypatch.setenv("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(p["home"].parent))
        monkeypatch.setenv("URAG_LOCAL_FILES_EXCLUDED", str(p["data"]))


def test_ouvrir_avec_ragoria(poste):
    c, h, home = poste["c"], poste["h"], poste["home"]
    facture, dossier = home / "Téléchargements" / "facture.txt", home / "Documents"
    body = {"paths": [str(facture), str(facture), str(dossier), str(home / "absent.pdf"), "facture.txt", "\0"]}
    assert c.post("/api/v1/desktop/opened", json=body).status_code == 403  # seule la fenêtre annonce des fichiers
    assert c.post("/api/v1/desktop/opened", json=body, headers=h).status_code == 403
    assert c.post("/api/v1/desktop/opened", json=body, headers=SECRET).json() == {"count": 2}
    c.cookies.clear()
    assert c.get("/api/v1/desktop/opened").status_code == 401
    assert c.get("/api/v1/desktop/opened", headers=poste["bob"]).status_code == 403
    got = c.get("/api/v1/desktop/opened", headers=h).json()
    [f], [d] = got["files"], got["folders"]
    assert (f["name"], f["size"]) == ("facture.txt", facture.stat().st_size)
    assert (d["name"], d["path"], d["count"]) == ("Documents", str(dossier), 1)
    r = c.get(f"/api/v1/desktop/opened/{f['id']}", headers=h)
    assert r.content == facture.read_bytes() and r.headers["content-disposition"].startswith("attachment")
    assert c.get(f"/api/v1/desktop/opened/{f['id']}", headers=poste["bob"]).status_code == 403
    assert c.get(f"/api/v1/desktop/opened/{d['id']}", headers=h).status_code == 404  # un dossier ne se lit pas ainsi
    assert c.get("/api/v1/desktop/opened/..%2F..%2Fetc%2Fpasswd", headers=h).status_code == 404
    assert c.delete("/api/v1/desktop/opened", headers=h).status_code == 204
    assert c.get("/api/v1/desktop/opened", headers=h).json() == {"files": [], "folders": []}


def test_ou_sont_vos_papiers(poste):
    c, h, home = poste["c"], poste["h"], poste["home"]
    assert c.get("/api/v1/desktop/folders", headers=poste["bob"]).status_code == 403
    items = {i["kind"]: i for i in c.get("/api/v1/desktop/folders", headers=h).json()["items"]}
    assert set(items) == {"documents", "telechargements"}  # le Bureau est vide : pas proposé
    assert items["telechargements"]["count"] == 2 and items["telechargements"]["kinds"] == {"textes": 1, "pdf": 1}
    assert not any(i["added"] for i in items.values())

    r = c.post("/api/v1/desktop/folders", headers=h, json={"paths": [str(home / "nulle-part")]})
    assert r.status_code == 404 and r.json()["code"] == "desktop.folder_missing"
    r = c.post("/api/v1/desktop/folders", headers=h, json={"paths": [str(poste["data"] / "logs")]})
    assert r.status_code == 422 and r.json()["code"] == "source.root_not_allowed"  # dossiers de Ragoria : jamais
    paths = [items[k]["path"] for k in ("documents", "telechargements")]
    r = c.post("/api/v1/desktop/folders", headers=h, json={"paths": paths})
    assert r.status_code == 201 and len(r.json()["added"]) == 2 and r.json()["already"] == []
    inside = str(home / "Documents" / "Maison")
    assert c.post("/api/v1/desktop/folders", headers=h, json={"paths": [inside]}).json()["already"] == [inside]
    assert all(i["added"] for i in c.get("/api/v1/desktop/folders", headers=h).json()["items"])
    poste["worker"].run_until_idle()
    names = {s["name"]: s["documents"] for s in c.get("/api/v1/sources", headers=h).json()["items"]}
    assert names == {"Documents": 1, "Téléchargements": 2}


def test_rappel_du_matin(poste, monkeypatch):
    from urag_api.routes import desktop

    c, h = poste["c"], poste["h"]
    monkeypatch.setattr(desktop, "_now", lambda: datetime.combine(date.today(), time(7, 59)))
    assert c.get("/api/v1/desktop/reminder", headers=SECRET).json() == {"day": None, "title": None, "body": None}
    monkeypatch.setattr(desktop, "_now", lambda: datetime.combine(date.today(), time(8, 0)))
    assert c.get("/api/v1/desktop/reminder").status_code == 403
    assert c.get("/api/v1/desktop/reminder", headers=h).status_code == 403
    got = c.get("/api/v1/desktop/reminder", headers=SECRET).json()
    assert got == {"day": date.today().isoformat(), "title": "Demain : une somme à payer", "body": "facture"}

    # Une tâche pour aujourd'hui passe devant ; réglée, elle ne rappelle plus rien.
    me = c.get("/api/v1/auth/me", headers=h).json()["user_id"]
    body = {"title": "Renvoyer le bail signé", "assignee_id": me, "due_date": date.today().isoformat()}
    task = c.post("/api/v1/tasks", headers=h, json=body).json()["id"]
    got = c.get("/api/v1/desktop/reminder", headers=SECRET).json()
    assert got["title"] == "Aujourd'hui : une tâche à finir"
    assert got["body"] == "Renvoyer le bail signé, et une autre échéance proche"
    assert c.post(f"/api/v1/tasks/{task}/status", headers=h, json={"status": "terminee"}).status_code == 200
    assert c.get("/api/v1/desktop/reminder", headers=SECRET).json()["title"] == "Demain : une somme à payer"

    # Un papier douteux ne déclenche jamais de rappel : une arnaque presse toujours.
    trap = poste["home"] / "Documents" / "gain.txt"
    trap.write_text(
        "Félicitations, vous avez gagné 5 000 000 FCFA à notre loterie. Pour recevoir votre lot, envoyez les frais de "
        f"dossier par Western Union avant le {date.today():%d/%m/%Y}. Ne parlez de cela à personne.", "utf-8",
    )  # fmt: skip
    for s in c.get("/api/v1/sources", headers=h).json()["items"]:
        assert c.post(f"/api/v1/sources/{s['id']}/sync", headers=h).status_code == 202
    poste["worker"].run_until_idle()
    mine = c.get("/api/v1/me/echeances", headers=h).json()["items"]
    assert any(i["douteux"] and i["jours_restants"] == 0 for i in mine), mine
    assert c.get("/api/v1/desktop/reminder", headers=SECRET).json()["title"] == "Demain : une somme à payer"


def test_etat_et_remise_en_etat(poste):
    c, h, state = poste["c"], poste["h"], poste["state"]
    assert c.get("/api/v1/admin/entretien", headers=poste["bob"]).status_code == 403
    assert c.post("/api/v1/admin/entretien", headers=poste["bob"]).status_code == 403
    got = c.get("/api/v1/admin/entretien", headers=h).json()
    assert got["documents"] == 3 and got["index"] == {"available": True, "lost": 0, "restoring": 0}
    assert got["failed"]["count"] == 1 and got["failed"]["items"][0]["title"] == "releve"
    assert got["disk"]["free"] > 0 and got["last_backup"] is None

    # Un index vidé et un reste d'ancien document : tout est vu, puis remis d'aplomb.
    ingestion: IngestionService = state.ingestion
    with state.db.org(poste["org"]) as conn:
        name = ingestion.profile(conn).collection
        doc, version = conn.execute(
            text("SELECT id, current_version_id FROM documents WHERE title = 'bail'")
        ).one()  # fmt: skip
        keys = conn.execute(text("SELECT access_keys FROM documents WHERE id = :d"), {"d": doc}).scalar_one()
    state.vectors.delete_where(name, poste["org"], "version_id", version)
    from urag_core.storage import VectorPoint

    stray = {"org_id": str(poste["org"]), "version_id": str(uuid.uuid4()), "document_id": str(uuid.uuid4())}
    state.vectors.upsert(name, poste["org"], [VectorPoint(uuid.uuid4(), [0.1] * 256, stray)])
    assert c.get("/api/v1/admin/entretien", headers=h).json()["index"]["lost"] == 1
    assert c.post("/api/v1/admin/entretien", headers=h).json() == {"restored": 1, "retried": 1, "removed": 1}
    assert c.post("/api/v1/admin/entretien", headers=h).json()["removed"] == 0
    poste["worker"].run_until_idle()
    assert c.get("/api/v1/admin/entretien", headers=h).json()["index"] == {
        "available": True, "lost": 0, "restoring": 0,
    }  # fmt: skip
    hits = state.vectors.search(name, poste["org"], state.encoder.encode(["bail de location"])[0], keys, 5)
    assert version in {uuid.UUID(x.payload["version_id"]) for x in hits}  # mêmes droits, même version


def test_dossiers_relus_tout_seuls_et_disque_debranche(poste, monkeypatch):
    """Un nouveau papier est lu sans rien demander ; une clé USB retirée ne fait rien oublier."""
    c, h, state, worker = poste["c"], poste["h"], poste["state"], poste["worker"]
    usb = poste["home"] / "cle"
    usb.mkdir()
    (usb / "acte.txt").write_text("Acte de naissance de la famille. " * 5, "utf-8")
    monkeypatch.setenv("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(poste["home"]))
    body = {"name": "Clé", "kind": "local_files", "space_id": str(poste["space"]), "config": {"roots": [str(usb)]}}
    r = c.post("/api/v1/sources", headers=h, json=body)
    assert r.status_code == 201, r.text
    source = r.json()["id"]

    def later(hours: int = 1) -> dict:
        """Le temps passe, puis Ragoria fait son tour comme toutes les minutes."""
        with state.db.org(poste["org"]) as conn:
            row = conn.execute(text("SELECT last_sync_status FROM sources WHERE id = :i"), {"i": source}).scalar()
            status = json.loads(row or "{}")
            if status.get("empty_since"):
                since = datetime.fromisoformat(status["empty_since"]) - timedelta(hours=hours)
                status["empty_since"] = since.isoformat()
            conn.execute(
                text("""UPDATE sources SET last_sync_at = last_sync_at - make_interval(hours => :h),
                        last_sync_status = :l WHERE id = :i"""),
                {"h": hours, "l": json.dumps(status), "i": source},
            )
        worker.schedule_syncs()
        worker.run_until_idle()
        return next(x for x in c.get("/api/v1/sources", headers=h).json()["items"] if x["id"] == source)

    def last() -> dict:
        return c.get(f"/api/v1/sources/{source}", headers=h).json()["last_sync"]

    seen = later()
    assert (seen["documents"], seen["cadence_minutes"], seen["waiting"]) == (1, 3, None)
    assert later()["documents"] == 1 and last()["mode"] == "quick"  # rien de neuf : rien n'est refait
    assert worker.schedule_syncs() == 0  # pas avant trois minutes

    (usb / "diplome.txt").write_text("Diplôme de fin d'études. " * 5, "utf-8")
    assert later()["documents"] == 2 and last()["mode"] == "full"

    usb.rename(poste["home"] / "ailleurs")  # clé retirée
    gone = later()
    assert gone["documents"] == 2 and gone["status"] == "active" and "débranché" in gone["waiting"]
    assert c.get("/api/v1/admin/entretien", headers=h).json()["away"] == [{"name": "Clé", "reason": gone["waiting"]}]
    usb.mkdir()  # dossier de montage vide : prudence pendant un jour
    assert later()["documents"] == 2 and "24 h" in later()["waiting"]
    usb.rmdir()
    (poste["home"] / "ailleurs").rename(usb)  # clé remise
    back = later()
    assert back["documents"] == 2 and back["waiting"] is None and last()["queued"] == 0
    assert c.get("/api/v1/admin/entretien", headers=h).json()["away"] == []

    # « Demander à Ragoria » sur un papier déjà lu : c'est ce document-là qui est interrogé, sans copie.
    (poste["home"] / "neuf.txt").write_text("Jamais lu.", "utf-8")
    body = {"paths": [str(usb / "acte.txt"), str(poste["home"] / "neuf.txt")]}
    c.post("/api/v1/desktop/opened", json=body, headers=SECRET)
    known = {f["name"]: f["document_id"] for f in c.get("/api/v1/desktop/opened", headers=h).json()["files"]}
    c.delete("/api/v1/desktop/opened", headers=h)
    assert known["neuf.txt"] is None
    assert c.get(f"/api/v1/documents/{known['acte.txt']}", headers=h).json()["title"] == "acte"

    for f in usb.iterdir():
        f.unlink()
    assert later()["documents"] == 2
    assert later(hours=25)["documents"] == 0  # vidé pour de bon


def test_fichier_reste_dans_le_cloud(poste, monkeypatch):
    """OneDrive libère de la place : ce qui était lu reste retrouvable, ce qui ne l'a jamais été n'est pas un échec."""
    import urag_connector_local_files as local

    c, h, worker = poste["c"], poste["h"], poste["worker"]
    cloud = poste["home"] / "OneDrive"
    cloud.mkdir()
    (cloud / "assurance.txt").write_text("Contrat d'assurance de la voiture. " * 5, "utf-8")
    monkeypatch.setenv("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(poste["home"]))
    source = c.post("/api/v1/desktop/folders", headers=h, json={"paths": [str(cloud)]}).json()["added"][0]
    worker.run_until_idle()
    (cloud / "vieux.txt").write_text("Jamais téléchargé. " * 5, "utf-8")
    monkeypatch.setattr(local, "online_only", lambda st: True)
    c.post(f"/api/v1/sources/{source}/sync", headers=h)
    worker.run_until_idle()
    item = next(x for x in c.get("/api/v1/sources", headers=h).json()["items"] if x["id"] == source)
    assert (item["documents"], item["errors"]) == (1, 0)
    assert c.get(f"/api/v1/sources/{source}", headers=h).json()["last_sync"]["deferred"] == 1
    monkeypatch.setattr(local, "online_only", lambda st: False)  # téléchargé depuis
    c.post(f"/api/v1/sources/{source}/sync", headers=h)
    worker.run_until_idle()
    item = next(x for x in c.get("/api/v1/sources", headers=h).json()["items"] if x["id"] == source)
    assert item["documents"] == 2


def test_dossiers_prives_jamais_lus(tmp_path, monkeypatch):
    from urag_connector_local_files import LocalFilesConnector
    from urag_connectors_base import AccessDeniedError

    private = tmp_path / "AppData"
    (private / "Local").mkdir(parents=True)
    (private / "Local" / "secret.txt").write_text("cache")
    (tmp_path / "bail.txt").write_text("bail")
    monkeypatch.setenv("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(tmp_path))
    monkeypatch.setenv("URAG_LOCAL_FILES_EXCLUDED", str(private))
    with LocalFilesConnector({"roots": [str(tmp_path)]}) as source:
        assert [d.ref.external_id.split("|")[1] for d in source.list_documents()] == ["bail.txt"]
    with pytest.raises(AccessDeniedError, match="système"):
        LocalFilesConnector({"roots": [str(private / "Local")]})
    assert survey(tmp_path)["count"] == 1


def test_menu_de_windows_et_connecteur_lisent_les_memes_formats():
    import re

    from urag_connector_local_files import DEFAULT_EXTENSIONS

    hooks = Path(__file__).resolve().parents[2] / "apps/desktop/src-tauri/installer-hooks.nsh"
    raw = hooks.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # sans BOM, NSIS abîme les accents du menu
    found = re.findall(r'"SystemFileAssociations\\(\.\w+)"', raw.decode("utf-8-sig"))
    assert found == list(DEFAULT_EXTENSIONS)
