# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Assistance depuis l'application (ADR-0136) : l'application et la passerelle, chacune avec son vrai code.

Ce qui est vérifié d'abord : rien ne part sans accord, rien d'indiscret n'est préparé, et tout ce que l'écran montre est
ce que l'équipe reçoit, ni plus ni moins.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core import assistance
from urag_core.ai import ModelRouter, ProviderError, online
from urag_core.embeddings import HashingEncoder
from urag_core.rag import Event, unavailable
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")
MDP = "mot de passe admin 2026 assez long"
SECRETS = (
    "Contrat Agbodjan",
    "agbodjan",
    "Combien gagne Koffi",
    "koffi@",
    "Koffi Agbodjan",
    "10.20.30.40",
    "/home/koffi",
)


@pytest.fixture(scope="module")
def equipe():
    """La passerelle, et de quoi jouer l'équipe : lire la liste des postes, écrire un message, répondre."""
    p = subprocess.Popen(
        ["node", str(Path(__file__).with_name("passerelle_de_test.mjs"))],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    base = f"http://127.0.0.1:{p.stdout.readline().strip()}"

    def dire(chemin: str, **corps):
        r = httpx.post(base + chemin, json=corps, timeout=20)
        assert r.status_code == 200, r.text
        return r.json()

    yield SimpleNamespace(base=base, dire=dire, panne=lambda oui: dire("/_regler", panne=oui))
    p.stdin.close()
    p.wait(timeout=10)


@pytest.fixture
def monde(database, tmp_path, monkeypatch, equipe):
    monkeypatch.setenv("URAG_ONLINE_AI_URL", f"{equipe.base}/v1")
    slug = f"aide-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(
        database["admin_url"], f"Étude {slug}", slug, f"admin.{slug}", MDP, "Koffi Agbodjan", online_ai=False
    )
    state = make_state(database, tmp_path, HashingEncoder(256), ModelRouter({}, []))
    engine = create_engine(database["admin_url"])
    client = TestClient(create_app(state), headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130 Edg/130"})
    worker = Worker(state.db, state.ingestion, box=state.secrets)
    worker.surroundings = assistance.Surroundings(tmp_path, None, server_model=state.settings.chat_model)
    yield SimpleNamespace(
        org=ids["org_id"], user=ids["user_id"], nom=f"Étude {slug}", slug=slug, state=state, engine=engine,
        client=client, worker=worker, admin=login(client, f"admin.{slug}", MDP), equipe=equipe, tmp=tmp_path,
    )  # fmt: skip
    with engine.begin() as c:  # la base sert à d'autres essais : plus personne n'a donné son accord
        c.execute(text("DELETE FROM settings WHERE key LIKE 'assistance%'"))
    engine.dispose()


def _put(m, accord: bool = True, client: str | None = None, poste: str = "Accueil") -> dict:
    corps = {"accord": accord, "client": m.nom if client is None else client, "poste": poste}
    r = m.client.put("/api/v1/admin/assistance", headers=m.admin, json=corps)
    assert r.status_code == 200, r.text
    return r.json()


def _siens(m) -> list[dict]:
    return [p for p in m.equipe.dire("/_postes")["postes"] if p["client"] == m.nom]


def _remplir(m) -> None:
    """Une installation qui a vécu, pleine de choses que l'équipe ne doit jamais voir."""
    with m.engine.begin() as c:
        space = c.execute(
            text("INSERT INTO spaces (org_id, name) VALUES (:o, 'Étude Agbodjan') RETURNING id"), {"o": m.org}
        ).scalar_one()
        source = c.execute(
            text("""INSERT INTO sources (org_id, space_id, kind, name, config, last_sync_status) VALUES
                    (:o, :s, 'local_files', 'Dossiers de Koffi Agbodjan', '{"path": "/home/koffi/Contrats"}',
                     '{"waiting": "Le disque /home/koffi est débranché"}') RETURNING id"""),
            {"o": m.org, "s": space},
        ).scalar_one()
        for i, (status, detail) in enumerate([
            ("indexed", None), ("indexed", None), ("indexed_with_warning", None),
            ("failed", "PDF illisible : /home/koffi/Contrat Agbodjan.pdf (PDFium: Incorrect password error)"),
            ("failed", "aucun texte extractible (aucun texte reconnu par l'OCR)"),
            ("failed", "chose jamais vue avec Koffi Agbodjan"),
        ]):  # fmt: skip
            c.execute(
                text("""INSERT INTO documents (org_id, source_id, external_id, title, filename, status, status_detail)
                        VALUES (:o, :s, :e, 'Contrat Agbodjan', 'Contrat Agbodjan.pdf', :st, :d)"""),
                {"o": m.org, "s": source, "e": str(i), "st": status, "d": detail},
            )
        c.execute(
            text("""INSERT INTO jobs (org_id, kind, status, last_error, finished_at) VALUES
                    (:o, 'sync_source', 'failed', 'ConnectError : 10.20.30.40 injoignable', now())"""),
            {"o": m.org},
        )
        conv = c.execute(
            text("INSERT INTO conversations (org_id, user_id, title) VALUES (:o, :u, 'Agbodjan') RETURNING id"),
            {"o": m.org, "u": m.user},
        ).scalar_one()
        for role, said, weak in (
            ("user", "Combien gagne Koffi Agbodjan ?", False),
            ("assistant", "Je ne sais pas.", True),
        ):
            c.execute(
                text("""INSERT INTO messages (org_id, conversation_id, role, content, insufficient)
                        VALUES (:o, :c, :r, :t, :i)"""),
                {"o": m.org, "c": conv, "r": role, "t": said, "i": weak},
            )
        c.execute(
            text("""INSERT INTO audit_log (org_id, action, outcome, details) VALUES
                    (:o, 'ai.failed', 'failure', '{"motif": "quota"}'),
                    (:o, 'ai.failed', 'failure', '{"motif": "Koffi Agbodjan : koffi@exemple.bj"}')"""),
            {"o": m.org},
        )


def _plus_tard(m) -> None:
    """Fait comme si la dernière question posée à l'équipe (« du nouveau ? ») datait."""
    with m.engine.begin() as c:
        c.execute(
            text("""UPDATE settings SET value = value || '{"verifie": "2026-01-01T00:00:00+00:00"}'
                    WHERE org_id = :o AND key = 'assistance.demandes'"""),
            {"o": m.org},
        )


def _mot(m) -> dict:
    r = m.client.get("/api/v1/admin/assistance/message", headers=m.admin)
    assert r.status_code == 200, r.text
    return r.json()


def test_rien_ne_part_sans_accord_et_personne_d_autre_ne_decide(monde):
    m = monde
    avant = len(m.equipe.dire("/_recus"))
    vu = m.client.get("/api/v1/admin/assistance", headers=m.admin).json()
    assert (vu["accord"], vu["envoye"], vu["client"]) == (False, None, m.nom)
    assert vu["contact"] == {"nom": "Koffi Agbodjan", "courriel": ""}
    assert m.worker.tell_team() == 0
    assert m.client.post("/api/v1/admin/assistance/envoyer", headers=m.admin).status_code == 409
    assert _mot(m) == {"message": None, "reponses": []}
    _put(m, accord=False)  # enregistrer un nom sans accepter n'envoie rien non plus
    assert len(m.equipe.dire("/_recus")) == avant
    # Un utilisateur et un gestionnaire de documents n'y ont pas accès.
    for role in ("user", "doc_admin", "auditor"):
        corps = {"login": f"{role}.{m.slug}", "display_name": "X", "password": MDP, "roles": [role]}
        assert m.client.post("/api/v1/users", headers=m.admin, json=corps).status_code == 201
        h = login(m.client, f"{role}.{m.slug}", MDP)
        for methode, suite in (
            ("GET", ""),
            ("PUT", ""),
            ("GET", "/message"),
            ("POST", "/envoyer"),
            ("POST", "/demandes"),
        ):
            assert m.client.request(methode, f"/api/v1/admin/assistance{suite}", headers=h, json={}).status_code == 403


def test_ce_que_l_ecran_montre_est_ce_que_l_equipe_recoit(monde):
    m = monde
    _remplir(m)
    apercu = m.client.get("/api/v1/admin/assistance", headers=m.admin).json()["apercu"]
    dit = json.dumps(apercu, ensure_ascii=False).lower()
    for s in SECRETS:
        assert s.lower() not in dit, s
    assert apercu["documents"] == {
        "lus": 3, "attente": 0, "sources": {"local_files": 1},
        "erreurs": {"mot_de_passe": 1, "sans_texte": 1, "autre": 1},
    }  # fmt: skip
    assert apercu["ia"]["questions_7j"] == 1 and apercu["ia"]["sans_reponse_7j"] == 1
    codes = {e["code"]: e["fois"] for e in apercu["erreurs"]}
    assert codes == {"lecture.mot_de_passe": 1, "lecture.sans_texte": 1, "lecture.autre": 1, "source.injoignable": 1,
                     "ia.quota": 1, "ia.autre": 1}  # fmt: skip
    pieces = {p["piece"]: (p["etat"], p["code"]) for p in apercu["pieces"]}
    assert pieces["sources"] == ("attention", "sources.injoignable") and pieces["recherche"][0] == "ok"
    assert pieces["sauvegarde"] == ("attention", "sauvegarde.aucune")
    [session] = apercu["sessions"]
    assert (session["role"], session["appareil"], session["systeme"]) == (
        "administrateur",
        "ordinateur",
        "Windows, Edge",
    )

    vu = _put(m)
    assert vu["accord"] and vu["envoye"] and vu["echec"] is None
    parti = [r for r in m.equipe.dire("/_recus") if r["corps"].get("client") == m.nom][-1]["corps"]
    assert parti.pop("accord") is True
    assert set(parti) == set(apercu) and {**parti["poste"], "nom": ""}.keys() == apercu["poste"].keys()
    [ligne] = _siens(m)
    garde = m.equipe.dire("/_poste", id=ligne["id"])["poste"]["etat"]
    # La passerelle garde tout ce qui est montré : aucun champ n'est jeté en silence, aucun n'est ajouté.
    plat = lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False).replace('""', "null")  # noqa: E731
    for champ in ("pieces", "ia", "sessions", "personnes", "sauvegarde", "erreurs"):
        assert plat(garde[champ]) == plat(parti[champ]), champ
    assert {k: garde["licence"][k] for k in parti["licence"]} == parti["licence"]
    assert garde["documents"] == parti["documents"]
    assert {k: garde[{"nom": "poste"}.get(k, k)] for k in parti["poste"]} == parti["poste"]
    for s in SECRETS:
        assert s.lower() not in json.dumps(garde, ensure_ascii=False).lower()


def test_un_changement_repart_le_reste_attend(monde):
    m = monde
    _put(m)
    n = lambda: len([r for r in m.equipe.dire("/_recus") if r["corps"].get("client") == m.nom])  # noqa: E731
    assert n() == 1
    assert m.worker.tell_team() == 0 and n() == 1  # rien de neuf : rien ne part
    with m.engine.begin() as c:
        c.execute(
            text("""INSERT INTO backups (org_id, kind, status, location, finished_at)
                    VALUES (:o, 'scheduled', 'failed', '', now())"""),
            {"o": m.org},
        )
    assert m.worker.tell_team() == 1 and n() == 2  # une sauvegarde échoue : l'équipe le sait au passage suivant
    assert _siens(m)[0]["niveau"] == "panne"
    with m.engine.begin() as c:
        c.execute(
            text("""UPDATE settings SET value = value || jsonb_build_object('envoye', CAST(:t AS text))
                    WHERE org_id = :o AND key = 'assistance'"""),
            {"o": m.org, "t": (datetime.now(UTC) - timedelta(hours=7)).isoformat()},
        )
    assert m.worker.tell_team() == 1 and n() == 3  # le dernier envoi date
    m.worker.surroundings = None  # fonction retirée de l'installation
    assert m.worker.tell_team() == 0 and n() == 3


def test_le_message_de_l_equipe_arrive_est_lu_puis_ne_revient_pas(monde):
    m = monde
    _put(m)
    [ligne] = _siens(m)
    message = lambda: m.equipe.dire("/_poste", id=ligne["id"])["poste"]["message"]  # noqa: E731
    assert _mot(m)["message"] is None
    m.equipe.dire(
        "/_poste", id=ligne["id"], geste="message", texte="Ajoutez 8 Go de mémoire.\nOu gardez l’IA en ligne."
    )
    envois = len(m.equipe.dire("/_recus"))
    assert _mot(m)["message"] is None and len(m.equipe.dire("/_recus")) == envois  # demandé il y a un instant
    _plus_tard(m)
    vu = _mot(m)["message"]  # il arrive sans attendre le prochain envoi de l'état
    assert vu["texte"].startswith("Ajoutez 8 Go") and message()["recu"] and not message()["lu"]
    assert m.client.post("/api/v1/admin/assistance/envoyer", headers=m.admin).json()["message"] == vu
    # « J'ai lu » sans réseau : l'écran l'oublie, et l'équipe l'apprend à l'échange suivant.
    m.equipe.panne(True)
    try:
        assert m.client.post("/api/v1/admin/assistance/lu", headers=m.admin).status_code == 204
        _plus_tard(m)
        assert _mot(m) == {"message": None, "reponses": []}  # équipe injoignable : rien de nouveau, et rien ne casse
    finally:
        m.equipe.panne(False)
    assert message()["lu"] is None
    _plus_tard(m)
    assert _mot(m)["message"] is None and message()["lu"]
    m.equipe.dire("/_regler", avance=60)  # une minute plus tard, un autre message
    m.equipe.dire("/_poste", id=ligne["id"], geste="message", texte="Merci, tout va bien maintenant.")
    vu = m.client.post("/api/v1/admin/assistance/envoyer", headers=m.admin).json()
    assert vu["message"]["texte"].startswith("Merci")


def test_retirer_son_accord_efface_tout_meme_si_le_reseau_manque(monde):
    m = monde
    _put(m)
    assert len(_siens(m)) == 1
    m.equipe.panne(True)
    try:
        vu = _put(m, accord=False)
        assert (vu["accord"], vu["a_retirer"]) == (False, True)
        assert m.worker.tell_team() == 0
    finally:
        m.equipe.panne(False)
    assert len(_siens(m)) == 1  # l'équipe ne le sait pas encore
    assert m.worker.tell_team() == 1
    assert _siens(m) == []
    vu = m.client.get("/api/v1/admin/assistance", headers=m.admin).json()
    assert (vu["a_retirer"], vu["envoye"]) == (False, None)
    with m.engine.begin() as c:
        actions = c.execute(
            text("SELECT action FROM audit_log WHERE org_id = :o AND action LIKE 'assistance.%' ORDER BY id"),
            {"o": m.org},
        ).scalars()
        assert list(actions) == ["assistance.on", "assistance.off"]


def test_equipe_injoignable_l_ecran_le_dit_et_l_envoi_est_repris(monde):
    m = monde
    m.equipe.panne(True)
    try:
        vu = _put(m)
    finally:
        m.equipe.panne(False)
    assert vu["accord"] and vu["envoye"] is None and "injoignable" in vu["cause"]
    assert m.worker.tell_team() == 1
    vu = m.client.get("/api/v1/admin/assistance", headers=m.admin).json()
    assert vu["envoye"] and vu["echec"] is None and vu["cause"] is None


def test_le_meme_ordinateur_avant_et_apres_l_achat(monde):
    """Essai de l'IA en ligne, puis plus de fournisseur du tout : toujours la même fiche."""
    m = monde
    with m.engine.begin() as c:
        token = online.request_trial(f"{m.equipe.base}/v1", "5f0c2f0e-0000-4000-8000-0000000000aa", httpx.Client())
        online.provision(c, m.state.secrets, m.org, token, f"{m.equipe.base}/v1")
    vu = _put(m)
    pieces = {p["piece"]: p["etat"] for p in vu["apercu"]["pieces"]}
    assert vu["apercu"]["ia"]["mode"] == "en_ligne" and pieces["ia_en_ligne"] == "ok"
    with m.engine.begin() as c:
        c.execute(text("DELETE FROM ai_providers WHERE org_id = :o"), {"o": m.org})
    _put(m)
    assert len(_siens(m)) == 1
    recus = [r for r in m.equipe.dire("/_recus") if r["corps"].get("client") == m.nom]
    assert {r["installation"] for r in recus} == {"5f0c2f0e-0000-4000-8000-0000000000aa"}


def test_ecrire_a_l_equipe_suivre_la_reponse_dire_si_elle_a_suffi(monde):
    m = monde
    corps = {
        "sujet": "documents",
        "message": "Trois contrats ne sont pas lus.",
        "courriel": "etude@exemple.bj",
        "nom": "K.",
    }
    refus = m.client.post("/api/v1/admin/assistance/demandes", headers=m.admin, json={**corps, "courriel": ""})
    assert (refus.status_code, refus.json()["code"]) == (422, "assistance.courriel")
    refus = m.client.post("/api/v1/admin/assistance/demandes", headers=m.admin, json={**corps, "courriel": "etude@"})
    assert refus.status_code == 422 and "incomplète" in refus.json()["title"]
    r = m.client.post("/api/v1/admin/assistance/demandes", headers=m.admin, json=corps)
    assert r.status_code == 201, r.text
    numero = r.json()["numero"]
    assert "scelle" not in r.json() and "jeton" not in r.json()
    vu = m.client.get("/api/v1/admin/assistance", headers=m.admin).json()
    assert [d["numero"] for d in vu["demandes"]] == [numero] and "scelle" not in vu["demandes"][0]
    assert (vu["demandes"][0]["etat"], vu["demandes"][0]["nouvelle"]) == ("recue", False)
    assert vu["accord"] is False  # écrire n'est pas accepter de partager l'état
    adresse = f"/api/v1/admin/assistance/demandes/{numero}"
    assert m.client.get(adresse, headers=m.admin).json()["etat"] == "recue"
    m.equipe.dire("/_demande", numero=numero, geste="repondre", texte="Ont-ils un mot de passe ?")
    # La réponse s'annonce d'elle-même à l'administrateur, où qu'il soit dans Ragoria, jusqu'à ce qu'il l'ouvre.
    mot = lambda: _mot(m)["reponses"]  # noqa: E731
    assert mot() == [{"numero": numero, "sujet": "documents"}] == mot()
    suite = m.client.get(adresse, headers=m.admin).json()
    assert mot() == []
    assert (suite["etat"], suite["echanges"][-1]["texte"]) == ("repondue", "Ont-ils un mot de passe ?")
    suite = m.client.post(adresse, headers=m.admin, json={"geste": "ajouter", "texte": "Oui, tous les trois."}).json()
    assert suite["etat"] == "recue"
    m.equipe.dire("/_regler", avance=120)
    m.equipe.dire("/_demande", numero=numero, geste="repondre", texte="Retirez-le, puis relancez la lecture.")
    envois = len(m.equipe.dire("/_recus"))
    assert mot() == [] and len(m.equipe.dire("/_recus")) == envois  # regardé il y a un instant
    _plus_tard(m)
    assert [x["numero"] for x in mot()] == [numero]
    suite = m.client.post(adresse, headers=m.admin, json={"geste": "avis", "satisfait": True}).json()
    assert suite["etat"] == "close" and suite["avis"]["satisfait"] is True
    # Le jeton qui ouvre la demande n'est gardé que chiffré.
    with m.engine.begin() as c:
        kept = c.execute(
            text("SELECT value::text FROM settings WHERE org_id = :o AND key = 'assistance.demandes'"), {"o": m.org}
        ).scalar_one()
    jeton = next(r["corps"]["jeton"] for r in m.equipe.dire("/_recus") if r["corps"].get("numero") == numero)
    assert len(jeton) > 20 and jeton not in kept
    assert m.client.post(adresse, headers=m.admin, json={"geste": "effacer"}).json() == {"efface": True}
    assert m.client.get("/api/v1/admin/assistance", headers=m.admin).json()["demandes"] == []
    assert m.client.get(adresse, headers=m.admin).status_code == 404


def test_fonction_retiree_de_l_installation(monde):
    m = monde
    for change in ({"assistance": False}, {"demo": True}):
        reglages = m.state.settings.model_copy(update=change)
        client = TestClient(create_app(replace(m.state, settings=reglages)))
        assert client.get("/api/v1/admin/assistance", headers=m.admin).status_code == 404


def test_une_ia_qui_ne_repond_pas_laisse_sa_cause_au_journal(monde, monkeypatch):
    """La cause, jamais la phrase : elle peut citer une adresse ou un nom."""
    m = monde
    for dit, motif in (
        ("IA en ligne : ConnectTimeout vers 10.20.30.40", "injoignable"),
        ("IA en ligne : HTTP 401 pour koffi@exemple.bj", "acces_refuse"),
        ("quelque chose d'inattendu chez Koffi Agbodjan", "autre"),
    ):
        monkeypatch.setattr(
            m.state.rag, "answer", lambda *a, _dit=dit, **k: iter([Event("error", unavailable(ProviderError(_dit)))])
        )
        r = m.client.post("/api/v1/chat", headers=m.admin, json={"question": "Quel est le loyer ?"})
        assert "ai.unavailable" in r.text and "Koffi" not in r.text
        with m.engine.begin() as c:
            noté = c.execute(
                text("""SELECT details::text FROM audit_log WHERE org_id = :o AND action = 'ai.failed'
                        ORDER BY id DESC LIMIT 1"""),
                {"o": m.org},
            ).scalar_one()
        assert json.loads(noté) == {"motif": motif}
