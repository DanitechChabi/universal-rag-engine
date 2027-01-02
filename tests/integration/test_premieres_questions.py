# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Un papier lu propose les questions auxquelles il répond (ADR-0148), de bout en bout : du dépôt à la page de la
réponse, pour la seule personne qui peut le lire, et aussi pour les documents lus avant."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, text
from urag_core import premieres_questions

from tests.fixtures.documents import CONTRACT_PAGE_1, CONTRACT_PAGE_2, write_docx, write_pdf
from tests.integration.conftest import sse_events
from tests.integration.test_mes_documents import _send, _user
from tests.integration.test_phase1 import env  # noqa: F401

pytestmark = pytest.mark.integration

LEASE = [
    {"text": "Quel est le loyer mensuel ?", "place": "page 2"},
    {"text": "Quand le bail prend-il fin ?", "place": "page 2"},
]


# Un long texte où chaque page parle du préavis, et une seule dit combien il dure.
LONG = [
    f"Chapitre {n}\n\nLe préavis est donné par écrit. Quel que soit le préavis, l'agent remet sa lettre de préavis au "
    f"chef de service {n}, qui accuse réception du préavis. " + "Le service tient le dossier de chaque agent. " * 8
    for n in range(1, 41)
]
LONG[22] = "Chapitre 23\n\n" + "Les agents suivent la voie hiérarchique pour toute demande. " * 6
LONG[22] += "L'agent qui démissionne respecte un préavis de trois mois, sauf accord de la direction."


@pytest.fixture(scope="module")
def lease(env, tmp_path_factory):
    """Dina dépose un bail de deux pages, une note de service et un statut de quarante pages ; les trois sont lus."""
    tmp = tmp_path_factory.mktemp("questions")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("URAG_UPLOADS_DIR", str(tmp / "depots"))
        opened, url = {"enabled": True, "max_documents": 20, "max_size_mb": 5}, "/api/v1/admin/settings/uploads"
        assert env["client"].put(url, headers=env["admin_a"], json=opened).status_code == 204
        _, dina = _user(env, "Dina")
        write_pdf(tmp / "bail.pdf", [CONTRACT_PAGE_1, CONTRACT_PAGE_2])
        write_docx(tmp / "note.docx")
        write_pdf(tmp / "statut.pdf", LONG)
        assert _send(env, dina, "Statut du personnel.pdf", (tmp / "statut.pdf").read_bytes()).status_code == 201
        assert _send(env, dina, "Bail commercial.pdf", (tmp / "bail.pdf").read_bytes()).status_code == 201
        assert _send(env, dina, "Note de service.docx", (tmp / "note.docx").read_bytes()).status_code == 201
        env["worker"].run_until_idle()
        yield dina


def _mine(env, headers) -> dict[str, dict]:
    got = env["client"].get("/api/v1/me/documents", headers=headers)
    assert got.status_code == 200, got.text
    return {x["name"]: x for x in got.json()["items"]}


def _readable(env, headers) -> dict[str, dict]:
    got = env["client"].get("/api/v1/me/readable", headers=headers)
    assert got.status_code == 200, got.text
    return {d["title"]: d for s in got.json()["spaces"] for d in s["documents"]}


def test_un_document_depose_propose_ses_questions(env, lease):
    """Dès qu'il est lu, et aux deux endroits : sous le document joint, et dans « Vos documents »."""
    mine = _mine(env, lease)
    assert mine["Bail commercial.pdf"]["questions"] == LEASE
    assert [q["text"] for q in mine["Note de service.docx"]["questions"]] == [
        "À combien de jours de congé a-t-on droit ?",
        "Combien de jours de télétravail par semaine ?",
    ]
    assert _readable(env, lease)["Bail commercial"]["questions"] == LEASE


def test_la_reponse_propose_les_autres_questions_du_document_cite(env, lease):
    """« Pour aller plus loin » : mêmes questions, mêmes droits que la recherche."""
    for name, doc in _mine(env, lease).items():
        url = f"/api/v1/documents/{doc['document_id']}/questions"
        assert env["client"].get(url, headers=lease).json() == {"items": doc["questions"]}, name
        for other in (env["admin_a"], env["admin_b"], env["bob"]):
            assert env["client"].get(url, headers=other).status_code == 404


def test_la_reponse_vient_de_la_page_annoncee(env, lease, monkeypatch):
    """Même dans un long texte où d'autres pages ressemblent plus à la question : l'IA reçoit d'abord le bon passage."""
    c, question = env["client"], "Quel est le préavis ?"
    doc = _mine(env, lease)["Statut du personnel.pdf"]
    assert doc["questions"] == [{"text": question, "place": "page 23"}]
    only = {"document_ids": [doc["document_id"]]}
    found = c.post("/api/v1/search", headers=lease, json={"query": question, "filters": only}).json()["items"]
    assert "page 23" not in [p["pages"] for p in found[:6]]  # seule, la recherche ne le mettrait pas devant

    given: list[str] = []

    def chat(model, messages, result):
        given.append(messages[-1].content)
        yield "L'agent qui démissionne respecte un préavis de trois mois [1]."

    monkeypatch.setattr(env["adapter"], "chat", chat)
    conversation = None
    for turn in (1, 2):
        r = c.post(
            "/api/v1/chat", headers=lease,
            json={"question": question, "conversation_id": conversation, "filters": only},
        )  # fmt: skip
        events = dict(sse_events(r.text))
        assert [x["pages"] for x in events["citations"]["items"]] == ["page 23"]
        assert "trois mois" in given[-1].split("EXTRAIT>>>")[0]  # le premier extrait donné à l'IA
        # Dans la suite d'une conversation, elle ne passe pas par l'IA pour être reformulée : elle se suffit.
        assert len(given) == turn
        conversation = events["meta"]["conversation_id"]


def test_personne_d_autre_ne_voit_ces_questions(env, lease):
    for other in (env["admin_a"], env["admin_b"], env["bob"]):
        assert "Bail commercial" not in _readable(env, other)
        assert "Bail commercial.pdf" not in _mine(env, other)


def test_un_document_lu_avant_recoit_les_siennes_a_l_affichage(env, lease, database, monkeypatch):
    """Ni relecture ni attente : ses passages sont déjà là. De nouvelles règles font de même, une seule fois."""
    engine = create_engine(database["admin_url"])
    stored = "SELECT questions FROM document_versions v JOIN documents d ON d.current_version_id = v.id WHERE d.id = :d"
    lease_id = _mine(env, lease)["Bail commercial.pdf"]["document_id"]
    ancient = json.dumps({"v": 0, "q": [{"q": "Une ancienne question ?", "p": 1}]})
    for before in (None, ancient):
        with engine.begin() as c:
            c.execute(
                text("UPDATE document_versions SET questions = CAST(:q AS jsonb) WHERE document_id = :d"),
                {"q": before, "d": lease_id},
            )
        assert _readable(env, lease)["Bail commercial"]["questions"] == LEASE
        with engine.begin() as c:
            assert c.execute(text(stored), {"d": lease_id}).scalar_one()["v"] == premieres_questions.VERSION
    # Gardées, elles ne sont plus cherchées.
    monkeypatch.setattr(premieres_questions, "of_chunks", lambda *_: pytest.fail("déjà trouvées"))
    assert _readable(env, lease)["Bail commercial"]["questions"] == LEASE
    engine.dispose()
