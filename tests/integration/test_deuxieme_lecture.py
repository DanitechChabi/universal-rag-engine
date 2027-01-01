# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Deuxième lecture (ADR-0089) : quand les premiers extraits ne suffisent pas, le serveur relit plus large ; à
défaut, une question générale reçoit une réponse générale, à part, jamais citée. Refus gardé partout ailleurs."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec, ProviderError
from urag_core.citations import INSUFFICIENT
from urag_core.embeddings import HashingEncoder
from urag_core.rag import GENERAL_MARK
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
CLE = "La caution est rendue par virement sous vingt et un jours."


class Modele:
    """Répond si l'extrait utile est là ; sinon refuse, ou suit la consigne de connaissance générale."""

    def __init__(self) -> None:
        self.calls: list = []
        self.panne = False
        self.occupee: list[int | None] = []  # avant chaque appel : secondes annoncées par l'IA occupée, ou rien

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        if self.occupee and (seconds := self.occupee.pop(0)):
            raise ProviderError("limite", public=f"Elle revient dans {seconds} secondes.", retry_after=seconds)
        self.calls.append(messages)
        result.tokens_in, result.tokens_out = 100, 10
        last = messages[-1].content
        if self.panne and len(self.calls) == 2:
            raise ProviderError("coupure")
        if "QUESTION :" not in last:
            yield "Version courte."
        elif CLE in last and "caution" in last.split("QUESTION :")[1]:
            n = last.split(CLE)[0].count("[EXTRAIT ") or last.split(CLE)[0].count("[")
            yield from (f"Elle est rendue sous vingt et un jours [{n}].",)
        elif GENERAL_MARK in messages[0].content and "préavis" in last:
            yield from ("[HORS", " DOCUMENTS]\n", "Un préavis est le délai ", "avant de partir [1].")
        else:
            yield from (INSUFFICIENT[:20], INSUFFICIENT[20:])


def remplissage(sujet: str) -> str:
    return " ".join(f"Le {sujet} numéro {i} suit la règle habituelle du service." for i in range(1, 22))


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("relecture")
    corpus = tmp / "corpus"
    corpus.mkdir()
    # La phrase utile est dans le passage qui suit celui que la recherche trouve.
    parts = ["Remise des clés du logement et caution.", remplissage("logement"), CLE, remplissage("jardin")]
    (corpus / "logement.txt").write_text("\n\n".join(parts), encoding="utf-8")
    for i in range(8):
        (corpus / f"note{i}.txt").write_text(
            f"Remise de la caution du logement, note {i}. " + remplissage(f"dossier{i}")[:300], encoding="utf-8"
        )
    model = Modele()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"rel-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Agence", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Baux"}).json()["id"]
    grant = [{"principal_type": "user", "principal_id": str(ids["user_id"])}]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grant).status_code == 200
    source = client.post(
        "/api/v1/sources",
        headers=h,
        json={"kind": "local_files", "name": "Baux", "space_id": space, "config": {"roots": [str(corpus)]},
              "inherit_space_access": True},
    ).json()["id"]  # fmt: skip
    assert client.post(f"/api/v1/sources/{source}/sync", headers=h).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    other = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users",
        headers=h,
        json={"login": other, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    settings = {"log_question_text": True, "context_passages": 2, "reconstruction": True}
    assert client.put("/api/v1/admin/settings", headers=h, json=settings).status_code == 204
    return {"c": client, "h": h, "bob": login(client, other, PASSWORD), "model": model, "state": state, "ids": ids,
            "space": space, "settings": settings}  # fmt: skip


def ask(env, question: str, headers=None, **extra):
    env["model"].calls.clear()
    r = env["c"].post("/api/v1/chat", headers=headers or env["h"], json={"question": question, **extra})
    assert r.status_code == 200, r.text
    events = sse_events(r.text)
    shown = "".join(d["text"] for n, d in events if n == "token")
    steps = [d["etape"] for n, d in events if n == "progression"]
    return dict(events), shown, steps, [n for n, _ in events]


def test_la_reponse_etait_de_l_autre_cote_d_une_coupure(env):
    d, shown, steps, _ = ask(env, "Remise de la caution du logement : quand ?")
    assert CLE not in env["model"].calls[0][-1].content and CLE in env["model"].calls[1][-1].content
    assert len(env["model"].calls) == 2 and steps[-1] == "relecture"
    assert d["done"]["insufficient"] is False and d["done"]["answer"].startswith("Elle est rendue sous vingt et un")
    assert d["citations"]["items"][0]["title"].startswith("logement")
    # Le premier refus n'a jamais été affiché ; la consommation des deux lectures est comptée.
    assert "ne permettent pas" not in shown and shown == d["done"]["answer"]
    assert d["done"]["tokens_in"] == 200


def test_connaissance_generale_a_part_et_jamais_citee(env):
    d, shown, _, names = ask(env, "C'est quoi un préavis ?")
    assert d["done"]["generale"] is True and d["done"]["insufficient"] is True
    assert d["done"]["answer"] == "Un préavis est le délai avant de partir."
    assert GENERAL_MARK not in shown and shown.startswith("Un préavis")
    assert d["citations"]["items"] == [] and names.index("generale") < names.index("token")
    conv = d["meta"]["conversation_id"]
    detail = env["c"].get(f"/api/v1/conversations/{conv}", headers=env["h"]).json()
    assert detail["messages"][-1]["analysis"] == {"type": "generale"} and detail["messages"][-1]["insufficient"]

    # « Plus court » : la conversation se poursuit, sans chercher dans les documents.
    d, *_ = ask(env, "plus court", conversation_id=conv)
    assert d["done"]["answer"] == "Version courte." and d["done"]["discussion"] is True


def test_sans_aucun_document_visible(env):
    d, *_ = ask(env, "C'est quoi un préavis ?", headers=env["bob"])
    [messages] = env["model"].calls
    assert "(aucun)" in messages[-1].content and "caution" not in messages[-1].content
    assert d["done"]["generale"] is True


def test_un_fait_introuvable_reste_un_refus(env):
    d, shown, *_ = ask(env, "Quel est le numéro de téléphone de Koffi Mensah ?")
    assert d["done"]["answer"] == shown == INSUFFICIENT
    assert d["done"]["insufficient"] is True and "generale" not in d["done"]


def test_perimetre_choisi_reglage_coupe_et_api(env):
    # Espace choisi : la réponse doit en venir.
    d, *_ = ask(env, "C'est quoi un préavis ?", filters={"space_ids": [env["space"]]})
    assert d["done"]["answer"] == INSUFFICIENT
    assert all(GENERAL_MARK not in m[0].content for m in env["model"].calls)
    # Réglage de l'organisation.
    off = {**env["settings"], "general_knowledge": False}
    assert env["c"].put("/api/v1/admin/settings", headers=env["h"], json=off).status_code == 204
    assert env["c"].get("/api/v1/admin/settings", headers=env["h"]).json()["general_knowledge"] is False
    d, *_ = ask(env, "C'est quoi un préavis ?")
    assert d["done"]["answer"] == INSUFFICIENT and "generale" not in d["done"]
    # Un ancien écran, qui ne connaît pas le réglage, ne le change pas ; puis il est rouvert.
    assert env["c"].put("/api/v1/admin/settings", headers=env["h"], json=env["settings"]).status_code == 204
    assert env["c"].get("/api/v1/admin/settings", headers=env["h"]).json()["general_knowledge"] is False
    on = {**env["settings"], "general_knowledge": True}
    assert env["c"].put("/api/v1/admin/settings", headers=env["h"], json=on).status_code == 204
    # API publique : documents seulement.
    ids = env["ids"]
    events = list(env["state"].rag.answer(ids["org_id"], ids["user_id"], "C'est quoi un préavis ?", general=False))
    assert events[-1].data["answer"] == INSUFFICIENT


def test_panne_de_la_deuxieme_lecture(env):
    env["model"].panne = True
    try:
        d, shown, *_ = ask(env, "C'est quoi un préavis ?")
    finally:
        env["model"].panne = False
    assert d["done"]["answer"] == shown == INSUFFICIENT and "error" not in d


# ------------------------------------------------------------ IA occupée : la question attend (ADR-0110)


@pytest.fixture
def pauses(env, monkeypatch):
    done: list[int] = []
    monkeypatch.setattr("urag_core.rag.sleep", done.append)
    yield done
    env["model"].occupee = []


def attentes(env, question: str, **extra):
    r = env["c"].post("/api/v1/chat", headers=env["h"], json={"question": question, **extra})
    events = sse_events(r.text)
    return dict(events), [d for n, d in events if n == "progression"]


@pytest.mark.parametrize("occupee", [[7], [None, 7]], ids=["première lecture", "deuxième lecture"])
def test_ia_occupee_la_question_attend_et_repart_seule(env, pauses, occupee):
    env["model"].occupee = list(occupee)
    d, steps = attentes(env, "Remise de la caution du logement : quand ?")
    assert d["done"]["answer"].startswith("Elle est rendue sous vingt et un") and "error" not in d
    left = [x["secondes"] for x in steps if x["etape"] == "attente"]
    assert left == list(range(len(pauses), 0, -1)) and 8 <= len(left) <= 10  # 7 s annoncées, plus 1 à 3
    after = steps[[x["etape"] for x in steps].index("attente") + len(left)]["etape"]
    assert after == ("lecture" if occupee == [7] else "relecture")  # l'écran reprend l'étape en cours


def test_ia_occupee_en_discussion(env, pauses):
    env["model"].occupee = [3]
    d, steps = attentes(env, "Bonjour", task="discussion")
    assert d["done"]["answer"] == "Version courte." and 4 <= len(pauses) <= 6
    assert steps[-1]["etape"] == "reflexion"


@pytest.mark.parametrize("occupee, most", [([90], 0), ([40, 40, 40], 86), ([None], None)])
def test_ia_occupee_l_attente_reste_bornee(env, pauses, occupee, most):
    env["model"].occupee = list(occupee)
    d, _ = attentes(env, "Remise de la caution du logement : quand ?")
    if most is None:
        assert "error" not in d and not pauses  # rien à attendre
        return
    assert d["error"]["code"] == "ai.unavailable" and "Elle revient dans" in d["error"]["message"]
    assert "done" not in d and len(pauses) <= most
