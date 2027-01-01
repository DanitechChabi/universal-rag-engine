# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Tableaux des PDF (ADR-0116) : les documents déjà lus sont repris une seule fois, et seulement s'il le faut."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ModelRouter
from urag_core.embeddings import HashingEncoder
from urag_core.extraction import tableaux
from urag_worker.main import Worker

from tests.fixtures.documents import write_scanned_pdf
from tests.integration.conftest import login, make_state

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
ROWS = [
    ["Service", "Dossiers 2024", "Metres 2024", "Dossiers 2025", "Metres 2025"],
    ["Finances", "400", "12,5", "", "14"],
    ["Archives", "1 250", "31", "1 300", "33"],
]


class Finder:
    """À la place du modèle : la page entière est un tableau."""

    def __init__(self) -> None:
        self.pages = 0

    def find(self, page):
        self.pages += 1
        return [tableaux.Box(0, 0, 595, 842)], []

    def release(self) -> None: ...


class Reader:
    """Le modèle arrive plus tard, comme après une mise à jour."""

    def __init__(self) -> None:
        self.here: Finder | None = None

    def finder(self):
        return self.here


class Counting(HashingEncoder):
    encoded = 0

    def encode(self, texts, *args, **kwargs):
        self.encoded += len(texts)
        return super().encode(texts, *args, **kwargs)


def _pdf(path: Path, lines: list[list[tuple[int, str]]]) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 10)
    for n, line in enumerate(lines):
        for x, value in line:
            c.drawString(x, 740 - 18 * n, value)
    c.save()


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("tableaux")
    corpus = tmp / "corpus"
    corpus.mkdir()
    _pdf(corpus / "fonds.pdf", [list(zip([60, 150, 250, 340, 440], r, strict=True)) for r in ROWS])
    _pdf(
        corpus / "note.pdf",
        [[(60, f"Le service courrier ouvre a huit heures, consigne numero {n}.")] for n in range(8)],
    )
    write_scanned_pdf(corpus / "scan.pdf")
    encoder = Counting(256)
    state = make_state(database, tmp, encoder, ModelRouter({}, []))
    state.ingestion.tables = Reader()
    client = TestClient(create_app(state))
    who = bootstrap(
        database["admin_url"],
        "Mairie",
        f"mairie-{uuid.uuid4().hex[:6]}",
        f"admin.{uuid.uuid4().hex[:6]}",
        PASSWORD,
        "A",
    )
    admin = create_engine(database["admin_url"])
    with admin.connect() as c:
        name = c.execute(text("SELECT login FROM users WHERE id = :u"), {"u": who["user_id"]}).scalar_one()
    headers = login(client, name, PASSWORD)
    space = client.post("/api/v1/spaces", headers=headers, json={"name": "Archives"}).json()["id"]
    source = client.post(
        "/api/v1/sources",
        headers=headers,
        json={
            "kind": "local_files",
            "name": "Archives",
            "space_id": space,
            "config": {"roots": [str(corpus)]},
            "inherit_space_access": True,
        },
    ).json()["id"]
    yield {
        "client": client,
        "headers": headers,
        "source": source,
        "worker": Worker(state.db, state.ingestion),
        "reader": state.ingestion.tables,
        "encoder": encoder,
        "admin": admin,
        "org": who["org_id"],
    }
    admin.dispose()


def _sync(env) -> int:
    """Lance une lecture ; rend le nombre de textes encodés."""
    before = env["encoder"].encoded
    r = env["client"].post(f"/api/v1/sources/{env['source']}/sync", headers=env["headers"])
    assert r.status_code == 202, r.text
    env["worker"].run_until_idle()
    return env["encoder"].encoded - before


def _state(env) -> dict[str, tuple]:
    with env["admin"].connect() as c:
        rows = c.execute(
            text("""
            SELECT d.filename, d.status::text AS status, v.id, v.extractor, v.ocr_engine,
                   (SELECT string_agg(k.kind || ':' || k.text, E'\\n' ORDER BY k.ordinal)
                    FROM chunks k WHERE k.version_id = v.id) AS passages
            FROM documents d JOIN document_versions v ON v.id = d.current_version_id WHERE d.org_id = :o"""),
            {"o": env["org"]},
        ).all()
    return {r.filename: r for r in rows}


def test_les_documents_deja_lus_sont_repris_quand_le_modele_arrive(env):
    assert _sync(env) > 0
    old = _state(env)
    assert {r.status for r in old.values()} == {"indexed"}
    assert "Finances 400 12,5 14" in old["fonds.pdf"].passages  # la case vide a disparu

    env["reader"].here = Finder()
    _sync(env)
    new = _state(env)
    # Le tableau garde ses colonnes, dans une nouvelle version du document.
    assert "table:" in new["fonds.pdf"].passages and "Finances | 400 | 12,5 | | 14" in new["fonds.pdf"].passages
    assert new["fonds.pdf"].id != old["fonds.pdf"].id
    # La note n'a pas de tableau : même version, mêmes passages ; il est seulement noté qu'elle a été regardée.
    assert new["note.pdf"].id == old["note.pdf"].id and new["note.pdf"].passages == old["note.pdf"].passages
    assert new["note.pdf"].extractor.endswith("+tableaux") and new["note.pdf"].status == "indexed"
    # Le document scanné ne repart ni à l'OCR ni à la lecture en ligne.
    assert new["scan.pdf"] == old["scan.pdf"]


def test_jamais_repris_en_boucle(env):
    pages, before = env["reader"].here.pages, _state(env)
    assert _sync(env) == 0
    assert env["reader"].here.pages == pages and _state(env) == before


def test_sans_modele_rien_ne_change(env):
    env["reader"].here = None
    before = _state(env)
    assert _sync(env) == 0 and _state(env) == before
