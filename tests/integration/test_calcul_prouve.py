# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Calcul refait par le serveur, réponse sans source signalée, une question comptée une fois (ADR-0103)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec, ProviderError
from urag_core.calculs import CALCULATION_RULE_LOCAL
from urag_core.embeddings import HashingEncoder
from urag_core.rag import repeats_question
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
CATALOGUE = (
    "Formation Excel. Prix : 95 000 FCFA par personne. Remise de 10 % à partir de 5 inscrits d'une même organisation, "
    "et de 15 % à partir de 10 inscrits. La formation Excel dure 3 jours."
)
BON = (
    "[CALCUL]\nPrix pour 12 personnes : 95 000 × 12 = 1 140 000 FCFA [{n}]\n"
    "Remise de 15 % : 1 140 000 × 15 % = 171 000 FCFA [{n}]\n"
    "À payer : 1 140 000 − 171 000 = 969 000 FCFA\n[/CALCUL]\n\n"
    "La formation Excel coûte 969 000 FCFA pour 12 personnes, remise de 15 % comprise [{n}]."
)


class Modele:
    def __init__(self) -> None:
        self.calls: list = []
        self.suites: list[bool] = []
        self.said = BON
        self.panne = False

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.calls.append(messages)
        self.suites.append(result.suite)
        if self.panne:
            self.panne = False
            raise ProviderError("coupure")
        if "DERNIÈRE QUESTION" in messages[-1].content:
            yield "Combien coûte la formation Excel pour 12 personnes ?"
            return
        body = messages[-1].content.split("QUESTION :")[0]
        n = body.split("95 000 FCFA")[0].count("[")
        said = self.said.format(n=n)
        yield from (said[i : i + 9] for i in range(0, len(said), 9))


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("calcul")
    (tmp / "corpus").mkdir()
    (tmp / "corpus" / "catalogue.txt").write_text(CATALOGUE, encoding="utf-8")
    (tmp / "corpus" / "salle.txt").write_text("La salle de formation Excel ouvre à 8 heures.", encoding="utf-8")
    model = Modele()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"cal-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Horizon", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Offres"}).json()["id"]
    grant = [{"principal_type": "user", "principal_id": str(ids["user_id"])}]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grant).status_code == 200
    source = client.post(
        "/api/v1/sources",
        headers=h,
        json={"kind": "local_files", "name": "Offres", "space_id": space, "inherit_space_access": True,
              "config": {"roots": [str(tmp / "corpus")]}},
    ).json()["id"]  # fmt: skip
    assert client.post(f"/api/v1/sources/{source}/sync", headers=h).status_code == 202
    Worker(state.db, state.ingestion).run_until_idle()
    settings = {"log_question_text": True, "context_passages": 8, "reconstruction": False}
    assert client.put("/api/v1/admin/settings", headers=h, json=settings).status_code == 204
    return {"c": client, "h": h, "model": model}


def ask(env, question: str, said: str | None = None, **extra):
    env["model"].calls.clear()
    env["model"].suites.clear()
    env["model"].said = said or BON
    r = env["c"].post("/api/v1/chat", headers=env["h"], json={"question": question, **extra})
    assert r.status_code == 200, r.text
    events = sse_events(r.text)
    return dict(events), "".join(d["text"] for n, d in events if n == "token"), [n for n, _ in events]


def last_analysis(env, conversation: str):
    detail = env["c"].get(f"/api/v1/conversations/{conversation}", headers=env["h"]).json()
    return detail["messages"][-1]["analysis"]


Q = "Combien coûte la formation Excel pour 12 personnes ?"


def test_calcul_refait_montre_et_source(env):
    d, shown, names = ask(env, Q)
    assert env["model"].calls[0][-1].content.count(CALCULATION_RULE_LOCAL) == 1
    assert "CALCUL" not in shown and shown.strip() == d["done"]["answer"]
    assert d["done"]["answer"].startswith("La formation Excel coûte 969 000 FCFA")
    sheet = d["done"]["analyse"]
    assert sheet["type"] == "calcul" and sheet["verifie"] is True
    assert [x["etat"] for x in sheet["lignes"]] == ["juste"] * 3
    assert names.index("calcul") < names.index("token")  # la fiche se remplit avant la réponse
    # Le renvoi reste malgré un résultat qui n'est écrit dans aucun document.
    [source] = d["citations"]["items"]
    assert source["title"].startswith("catalogue") and not source.get("inferred")
    ranks = {t["r"] for x in sheet["lignes"] for t in x["termes"] if "r" in t}
    assert ranks == {source["rank"]}
    # Conversation rouverte : même fiche.
    assert last_analysis(env, d["meta"]["conversation_id"]) == sheet


def test_resultat_faux_corrige_avant_affichage(env):
    d, shown, _ = ask(env, Q, BON.replace("1 140 000", "1 104 000").replace("171 000", "165 600").replace("969", "938"))
    assert "938" not in shown and "938" not in d["done"]["answer"]
    assert "969\u202f000 FCFA" in d["done"]["answer"]
    lines = d["done"]["analyse"]["lignes"]
    assert [x["etat"] for x in lines] == ["corrige"] * 3 and lines[2]["resultat"] == "969\u202f000"
    assert "ecart" not in d["done"]["analyse"]


def test_reponse_sans_numero_d_extrait_garde_sa_preuve(env):
    """Le cas constaté en vrai : bon résultat, aucune citation, aucun calcul montré."""
    said = BON.replace(" [{n}]", "")
    d, *_ = ask(env, Q, said)
    [source] = d["citations"]["items"]
    assert source["title"].startswith("catalogue") and source["inferred"] is True
    assert d["done"]["analyse"]["verifie"] is True


def test_modele_arrete_apres_ses_operations(env):
    d, *_ = ask(env, Q, BON.split("[/CALCUL]")[0])
    assert d["done"]["answer"] == "À payer : 969\u202f000 FCFA."
    assert len(d["citations"]["items"]) == 1


def test_reponse_que_rien_ne_prouve(env):
    d, *_ = ask(
        env, "Qui signe les attestations de la formation Excel ?", "Mme Zinsou, présidente du conseil, les signe."
    )
    assert d["citations"]["items"] == [] and d["done"]["insufficient"] is False
    assert d["done"]["analyse"] == {"type": "sans_source"}
    assert last_analysis(env, d["meta"]["conversation_id"]) == {"type": "sans_source"}


def test_question_sans_operation(env):
    d, shown, names = ask(env, "Qui forme les participants à Excel ?", "La formation Excel dure 3 jours [{n}].")
    assert CALCULATION_RULE_LOCAL not in env["model"].calls[0][-1].content
    assert "calcul" not in names and "analyse" not in d["done"]
    assert len(d["citations"]["items"]) == 1


def test_une_question_posee_est_comptee_une_fois(env):
    d, *_ = ask(env, Q)
    assert env["model"].suites == [False]
    ask(env, "et pour 12 ?", conversation_id=d["meta"]["conversation_id"])
    # Reformulation puis réponse : la seconde étape est une suite.
    assert len(env["model"].suites) == 2 and env["model"].suites == [False, True]


def test_une_etape_en_panne_ne_compte_pas(env):
    d, *_ = ask(env, Q)
    env["model"].panne = True
    ask(env, "et pour 12 ?", conversation_id=d["meta"]["conversation_id"])
    assert env["model"].suites == [False, False]


def test_le_calcul_suit_la_reponse_exportee(env):
    import io

    import pypdfium2
    from docx import Document

    d, *_ = ask(env, Q)
    url = f"/api/v1/conversations/{d['meta']['conversation_id']}/export?format="
    get = {f: env["c"].get(url + f, headers=env["h"]).content for f in ("md", "docx", "pdf")}
    texts = {
        "md": get["md"].decode(),
        "docx": "\n".join(p.text for p in Document(io.BytesIO(get["docx"])).paragraphs),
        "pdf": "\n".join(p.get_textpage().get_text_range() for p in pypdfium2.PdfDocument(get["pdf"])),
    }
    for name, said in texts.items():
        said = said.replace("\u202f", " ").replace("\u00a0", " ").replace("**", "").replace("\n", " ")
        assert "Le calcul (opérations refaites et vérifiées par Ragoria)" in said, name
        assert "Prix pour 12 personnes : 95 000 × 12 = 1 140 000 FCFA" in said, name
        assert "969?000" not in said, name

    d, *_ = ask(env, "Qui signe les attestations de formation ?", "Mme Zinsou les signe toutes elle-même.")
    md = env["c"].get(f"/api/v1/conversations/{d['meta']['conversation_id']}/export?format=md", headers=env["h"]).text
    assert "Aucun passage des documents ne confirme cette réponse" in md


def test_question_repetee_n_est_pas_une_reponse(env):
    """Une petite IA répète la question avec un renvoi : relue plus largement, sinon refus honnête."""
    question = "Quand ouvre la salle de formation Excel ?"
    d, shown, _ = ask(env, question, "Quand ouvre la salle de formation Excel ? [1]")
    assert "?" not in d["done"]["answer"] and not d["citations"]["items"]
    assert d["done"]["answer"].startswith("Les documents")
    assert repeats_question(
        "8 personnes : combien il reste à payer après l'acompte ?", "Combien il reste à payer ? [2]"
    )
    assert not repeats_question(question, "Pour quelle date voulez-vous réserver la salle ?")
    assert not repeats_question(question, "La salle de formation Excel ouvre à 8 heures [1].")
