# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La page qui prouve la réponse (ADR-0133), de bout en bout : la page demandée, la place de ses mots, et les droits de
l'ouverture, revérifiés."""

from __future__ import annotations

import base64
import io
import shutil
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_api.routes import documents
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.fixtures.documents import CONTRACT_PAGE_1, CONTRACT_PAGE_2, write_docx, write_pdf, write_scan
from tests.integration.conftest import login, make_state

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("page")
    state = make_state(database, tmp, HashingEncoder(256), None)
    client = TestClient(create_app(state))
    slug = f"page-{uuid.uuid4().hex[:6]}"
    bootstrap(database["admin_url"], "Cabinet", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    admin = login(client, f"adm.{slug}", PASSWORD)
    people = {}
    for who in ("bob", "carol"):
        name = f"{who}.{uuid.uuid4().hex[:12]}"
        made = client.post(
            "/api/v1/users", headers=admin,
            json={"login": name, "display_name": who, "password": PASSWORD, "roles": ["user"]},
        )  # fmt: skip
        assert made.status_code == 201, made.text
        people[who] = {"id": made.json()["id"], "h": login(client, name, PASSWORD)}
    corpus = tmp / "corpus"
    corpus.mkdir()
    write_pdf(corpus / "bail.pdf", [CONTRACT_PAGE_1, CONTRACT_PAGE_2])
    write_docx(corpus / "note.docx")
    write_scan(corpus / "scan.pdf", corpus / "bail.pdf", 2)
    sid = client.post("/api/v1/spaces", headers=admin, json={"name": "Juridique", "kind": "equipe"}).json()["id"]
    grants = [{"principal_type": "user", "principal_id": people["bob"]["id"]}]
    assert client.put(f"/api/v1/spaces/{sid}/grants", headers=admin, json=grants).status_code == 200
    source = client.post(
        "/api/v1/sources", headers=admin,
        json={"kind": "local_files", "name": "Partage", "space_id": sid, "config": {"roots": [str(corpus)]},
              "inherit_space_access": True},
    ).json()["id"]  # fmt: skip
    assert client.post(f"/api/v1/sources/{source}/sync", headers=admin).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    owner = create_engine(database["admin_url"])
    with owner.connect() as c:
        ids = dict(c.execute(text("SELECT title, id FROM documents WHERE source_id = :s"), {"s": source}).all())
    yield {"client": client, "bob": people["bob"]["h"], "carol": people["carol"]["h"], "ids": ids, "db": owner,
           "corpus": corpus, "work": state.settings.tmp_dir}  # fmt: skip
    owner.dispose()


def _page(env, title: str, number: int, who: str = "bob"):
    return env["client"].get(f"/api/v1/documents/{env['ids'][title]}/pages/{number}", headers=env[who])


def _journal(env, title: str) -> list[tuple[str, dict]]:
    with env["db"].connect() as c:
        rows = c.execute(
            text("SELECT action, details FROM audit_log WHERE target_id = :d"),
            {"d": str(env["ids"][title])},
        ).all()
    return [(r.action, r.details) for r in rows]


def test_la_page_citee_avec_la_place_de_ses_mots(env):
    r = _page(env, "bail", 2)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    page = r.json()
    assert (page["page"], page["pages"]) == (2, 2)
    words = [w[0] for w in page["words"]]
    assert " ".join(words).startswith("Article 2 - Loyer. Le loyer mensuel est fixé à 450 000 FCFA")
    kind, _, data = page["image"].partition(",")
    assert kind == "data:image/webp;base64"
    assert Image.open(io.BytesIO(base64.b64decode(data))).size == (page["width"], page["height"])
    assert ("document.page", {"page": 2}) in _journal(env, "bail")
    assert list(env["work"].iterdir()) == []  # aucune copie gardée


def test_les_droits_de_l_ouverture(env):
    """Sans droit ou identifiant inconnu : même réponse, et rien sur le nombre de pages."""
    refused = _page(env, "bail", 2, "carol")
    unknown = env["client"].get(f"/api/v1/documents/{uuid.uuid4()}/pages/2", headers=env["bob"])
    assert refused.status_code == unknown.status_code == 404
    assert refused.json()["code"] == unknown.json()["code"] == "document.not_found"
    assert _page(env, "bail", 99, "carol").json() == refused.json()
    assert "document.open_denied" in [a for a, _ in _journal(env, "bail")]
    stranger = TestClient(env["client"].app)  # sans session
    assert stranger.get(f"/api/v1/documents/{env['ids']['bail']}/pages/2").status_code == 401


def _as_drawn(env, words: list) -> bool:
    """Les mots du scan tombent là où ils sont sur la même page, avant d'être scannée."""
    place = {w[0]: w[1:] for w in words}
    drawn = {w[0]: w[1:] for w in _page(env, "bail", 2).json()["words"]}
    asked = ("mensuel", "payable")
    return set(asked) <= set(place) and all(
        abs(a - b) < 120 for word in asked for a, b in zip(place[word], drawn[word], strict=True)
    )


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract absent")
def test_une_page_scannee_dit_tout_de_suite_ou_sont_ses_mots(env, monkeypatch):
    """ADR-0147 : leur place a été gardée à la lecture. Personne n'attend que la page soit relue."""
    monkeypatch.setattr(documents, "scanned_words", lambda *_: pytest.fail("la page n'est pas relue"))
    assert _as_drawn(env, _page(env, "scan", 1).json()["words"])
    path = env["corpus"] / "scan.pdf"
    kept = path.read_bytes()
    try:  # fichier modifié depuis sa lecture : rien n'est surligné d'après l'ancien
        write_scan(path, env["corpus"] / "bail.pdf", 1)
        assert _page(env, "scan", 1).json()["words"] == []
    finally:
        path.write_bytes(kept)
    assert _page(env, "scan", 1, "carol").status_code == 404


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract absent")
def test_un_scan_lu_par_une_version_d_avant_est_relu_une_fois(env, monkeypatch):
    """Document lu avant l'ADR-0147 : l'image d'abord, puis la place des mots, relue sur la machine et gardée."""
    with env["db"].begin() as c:
        assert c.execute(text("DELETE FROM page_words WHERE document_id = :d"), {"d": env["ids"]["scan"]}).rowcount == 1
    assert _page(env, "scan", 1).json()["words"] == []
    url = f"/api/v1/documents/{env['ids']['scan']}/pages/1/words"
    assert env["client"].get(url, headers=env["carol"]).status_code == 404
    words = env["client"].get(url, headers=env["bob"]).json()["words"]
    assert _as_drawn(env, words)
    monkeypatch.setattr(documents, "scanned_words", lambda *_: pytest.fail("la page n'est pas relue deux fois"))
    assert _page(env, "scan", 1).json()["words"] == words
    assert env["client"].get(url.replace("pages/1", "pages/0"), headers=env["bob"]).status_code == 422


def test_la_citation_dit_si_une_page_peut_etre_montree():
    from urag_core.page_image import has_page

    assert has_page("pdf", 2) and has_page(".TIFF", 1)  # avec ou sans son point
    assert not any(
        (has_page("pdf", None), has_page("pptx", 3), has_page("docx", 1), has_page(None, 1), has_page("", 1))
    )


def test_la_recherche_rapporte_de_quoi_le_dire(env, monkeypatch):
    """Le passage cité porte l'extension de son document : sans elle, aucune page ne serait jamais proposée."""
    from urag_core.citations import Citation
    from urag_core.permissions import AccessScope
    from urag_core.rag import citation_item

    state = env["client"].app.state.urag
    with env["db"].connect() as c:
        org, bob = c.execute(
            text("SELECT org_id, id FROM users WHERE display_name = 'bob' ORDER BY created_at DESC")
        ).first()
    with state.db.org(org) as conn:
        found = state.retriever.search(conn, AccessScope.for_user(conn, org, bob), "loyer mensuel du bail", limit=5)
    shown = {p.title: citation_item(Citation(1, p))["page_image"] for p in found}
    assert shown["bail"] is True and shown.get("note", False) is False


def test_pages_et_formats_sans_image(env, monkeypatch):
    assert _page(env, "bail", 3).json()["code"] == "document.page_not_found"
    assert _page(env, "bail", 0).status_code == 422
    monkeypatch.setattr(documents, "_workspace", lambda _: pytest.fail("un Word n'est pas téléchargé pour rien"))
    docx = _page(env, "note", 1)
    assert (docx.status_code, docx.json()["code"]) == (415, "document.no_page_image")


def test_deux_dessins_a_la_fois_puis_on_renonce(env, monkeypatch):
    monkeypatch.setattr(documents, "DRAWING_WAIT_S", 0.05)
    with documents.DRAWING, documents.DRAWING:
        busy = _page(env, "bail", 1)
    assert (busy.status_code, busy.json()["code"]) == (503, "document.page_busy")
    for _ in range(10):  # dix demandes déjà en cours : la onzième est refusée tout de suite, sans occuper un fil
        assert documents.PAGES.acquire(blocking=False)
    try:
        assert _page(env, "bail", 1).status_code == 503
    finally:
        documents.PAGES.release(10)
    assert _page(env, "bail", 1).status_code == 200  # la place est bien rendue


def test_fichier_abime_ou_disparu_depuis_sa_lecture(env):
    path = env["corpus"] / "bail.pdf"
    kept = path.read_bytes()
    try:
        path.write_bytes(b"%PDF-1.7\n" + b"\x00" * 300)
        assert _page(env, "bail", 2).json()["code"] == "document.page_unreadable"
        path.unlink()
        assert _page(env, "bail", 2).status_code in (404, 502)
    finally:
        path.write_bytes(kept)
    assert _page(env, "bail", 2).status_code == 200
    assert list(env["work"].iterdir()) == []


def test_la_place_des_mots_part_avec_le_document(env):
    """Retiré de son dossier, exclu, ou remplacé : ce que Ragoria gardait de ses pages disparaît (ADR-0147)."""
    from urag_core import page_words

    def left() -> int:
        with env["db"].connect() as c:
            return c.execute(
                text("SELECT count(*) FROM page_words WHERE document_id = :d"), {"d": env["ids"]["scan"]}
            ).scalar_one()

    state, scan = env["client"].app.state.urag, env["ids"]["scan"]
    with env["db"].connect() as c:
        org, source = c.execute(text("SELECT org_id, source_id FROM documents WHERE id = :d"), {"d": scan}).one()
    with state.db.org(org) as conn:  # un contenu d'avant, oublié par une lecture interrompue
        page_words.remember(conn, scan, b"v" * 32, 1, [["ancien", 1, 2, 3, 4]])
    before = left()
    with state.db.org(org) as conn:
        page_words.keep_current(conn, scan)
    assert left() == before - 1  # seul reste celui qui répond
    with env["db"].begin() as c:
        c.execute(text("UPDATE documents SET excluded = true WHERE id = :d"), {"d": scan})
    with state.db.org(org) as conn:
        page_words.remember(conn, scan, b"w" * 32, 1, [["interdit", 1, 2, 3, 4]])  # exclu : rien ne s'ajoute
        page_words.tidy(conn)
    assert left() == 0
    with env["db"].begin() as c:
        c.execute(text("UPDATE documents SET excluded = false WHERE id = :d"), {"d": scan})
    with state.db.org(org) as conn:
        page_words.remember(conn, scan, b"x" * 32, 1, [["encore", 1, 2, 3, 4]])
    assert left() == 1
    (env["corpus"] / "scan.pdf").unlink()
    state.ingestion.sync_source(org, source)
    assert left() == 0
