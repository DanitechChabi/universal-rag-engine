# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""« Comprendre un papier » (ADR-0090) : dépôt d'un courrier (photo comprise), relevé sans IA, échéances de ses
seuls papiers, rappel par une tâche, agenda. Bureau : dépôt ouvert sans réglage."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_api.routes import papers
from urag_core.ai import ChatResult, ModelRouter, ModelSpec
from urag_core.embeddings import HashingEncoder
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"
TODAY = date.today()
LIMITE = TODAY + timedelta(days=12)
NOMS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"
MOIS = NOMS.split(" ")


def en_lettres(d: date) -> str:
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


COURRIER = f"""Société des Eaux
Cotonou, le {en_lettres(TODAY - timedelta(days=5))}

Votre facture d'eau de 18 750 FCFA reste impayée. Merci de la régler avant le {en_lettres(LIMITE)}, au guichet.
Passé ce délai, votre compteur sera fermé."""


class Lecteur:
    """Modèle factice : explique le papier en citant l'extrait, et garde ce qu'il a reçu."""

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.last = messages
        result.tokens_in, result.tokens_out = 10, 10
        yield "### En bref\nLa Société des Eaux réclame 18 750 FCFA [1]."


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("papiers")
    model = Lecteur()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"pap-{uuid.uuid4().hex[:6]}"
    bootstrap(database["admin_url"], "Famille", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    other = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users",
        headers=h,
        json={"login": other, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )
    assert r.status_code == 201, r.text
    return {"c": client, "awa": h, "bob": login(client, other, PASSWORD), "state": state, "model": model, "tmp": tmp}


def _depose(env, monkeypatch, name: str, content: bytes) -> str:
    c = env["c"]
    r = c.post(f"/api/v1/me/documents?name={name}", headers=env["awa"], content=content)
    assert r.status_code == 201, r.text
    Worker(env["state"].db, env["state"].ingestion).run_until_idle()
    item = next(i for i in c.get("/api/v1/me/documents", headers=env["awa"]).json()["items"] if i["name"] == name)
    assert item["document_id"], item
    return item["document_id"]


def test_courrier_releve_rappel_et_agenda(env, monkeypatch):
    c = env["c"]
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(env["tmp"] / "depots"))
    assert c.get("/api/v1/me/documents", headers=env["awa"]).json()["enabled"] is False  # serveur : fermé par défaut
    monkeypatch.setattr(env["state"].settings, "mode", "desktop")  # bureau : ouvert sans réglage
    assert c.get("/api/v1/me/documents", headers=env["awa"]).json()["enabled"] is True
    doc = _depose(env, monkeypatch, "eau.txt", COURRIER.encode())

    # 1. Relevé, sans aucun appel au modèle.
    r = c.get(f"/api/v1/documents/{doc}/papier", headers=env["awa"]).json()
    assert r["lisible"] and r["vigilance"] == {"niveau": "rien", "signes": []}
    [e] = r["echeances"]
    assert (e["genre"], e["date"], e["jours_restants"], e["rappel"]) == ("paiement", LIMITE.isoformat(), 12, None)
    assert e["phrase"].startswith("Merci de la régler avant le")
    assert [s["texte"] for s in r["sommes"]] == ["18 750 FCFA"]
    assert not hasattr(env["model"], "last")

    # 2. Droits : Bob n'apprend rien, ni du papier ni de ses échéances.
    assert c.get(f"/api/v1/documents/{doc}/papier", headers=env["bob"]).status_code == 404
    url = f"/api/v1/documents/{doc}/papier/agenda.ics?jour={LIMITE}"
    assert c.get(url, headers=env["bob"]).status_code == 404
    assert c.get("/api/v1/me/echeances", headers=env["bob"]).json() == {"items": [], "papiers": 0}

    # 3. Ses échéances ; le rappel est une tâche ordinaire, réglée quand la tâche est terminée.
    [mine] = c.get("/api/v1/me/echeances", headers=env["awa"]).json()["items"]
    assert mine["document_id"] == doc and mine["rappel"] is None and mine["douteux"] is False
    me = c.get("/api/v1/auth/me", headers=env["awa"]).json()["user_id"]
    task = c.post(
        "/api/v1/tasks",
        headers=env["awa"],
        json={"title": "Payer l'eau", "assignee_id": me, "document_id": doc, "due_date": LIMITE.isoformat()},
    )
    assert task.status_code == 201, task.text
    [mine] = c.get("/api/v1/me/echeances", headers=env["awa"]).json()["items"]
    assert mine["rappel"] == {"id": task.json()["id"], "regle": False}
    r = c.post(f"/api/v1/tasks/{task.json()['id']}/status", headers=env["awa"], json={"status": "terminee"})
    assert r.status_code == 200, r.text
    [mine] = c.get("/api/v1/me/echeances", headers=env["awa"]).json()["items"]
    assert mine["rappel"]["regle"] is True

    # 4. Agenda : l'échéance écrite dans le papier, et aucune autre date.
    r = c.get(url, headers=env["awa"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert f"DTSTART;VALUE=DATE:{LIMITE:%Y%m%d}" in r.text and r.text.count("BEGIN:VALARM") == 2
    assert all(len(line.encode()) <= 75 for line in r.text.split("\r\n"))
    r = c.get(f"/api/v1/documents/{doc}/papier/agenda.ics?jour=2031-01-01", headers=env["awa"])
    assert r.status_code == 404

    # 5. L'explication : le papier lu en entier, la forme imposée, le document gardé avec la réponse.
    r = c.post(
        "/api/v1/chat",
        headers=env["awa"],
        json={"question": "Explique-moi ce papier", "task": "papier", "filters": {"document_ids": [doc]}},
    )
    d = dict(sse_events(r.text))
    assert d["done"]["insufficient"] is False and d["citations"]["items"][0]["document_id"] == doc
    sent = env["model"].last[-1].content
    assert "votre compteur sera fermé" in sent and "Ce que vous devez faire" in sent
    detail = c.get(f"/api/v1/conversations/{d['meta']['conversation_id']}", headers=env["awa"]).json()
    assert detail["messages"][-1]["analysis"] == {"type": "papier", "documents": [doc]}


def test_photo_de_courrier_prise_de_travers(env, monkeypatch, tmp_path):
    """Une photo de téléphone (rotation notée à part dans le fichier) est lue comme une page à l'endroit."""
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(env["tmp"] / "depots"))
    monkeypatch.setattr(env["state"].settings, "mode", "desktop")
    seen = {}

    class Ocr:
        name = "factice"

        def recognize(self, image):
            from urag_core.ocr import OcrPage

            seen["size"] = image.size
            return OcrPage(COURRIER, 0.95)

    monkeypatch.setattr(env["state"].ingestion, "ocr", Ocr())
    page = Image.new("RGB", (2400, 1600), "white")
    ImageDraw.Draw(page).text((100, 100), "Société des Eaux", fill="black", font=ImageFont.load_default(60))
    exif = page.getexif()
    exif[0x0112] = 6  # tournée d'un quart de tour
    path = tmp_path / "photo.jpg"
    page.save(path, exif=exif)
    doc = _depose(env, monkeypatch, "photo.jpg", path.read_bytes())
    assert seen["size"] == (1600, 2400), "photo remise à l'endroit avant la lecture"
    r = env["c"].get(f"/api/v1/documents/{doc}/papier", headers=env["awa"]).json()
    assert r["echeances"][0]["date"] == LIMITE.isoformat()


def test_agenda_accents_et_caracteres_speciaux():
    from datetime import UTC, datetime

    note = "Règle ; à payer, « été » " + "é" * 120 + "\nligne 2"
    out = papers.agenda("x@ragoria", "À payer : eau", date(2027, 1, 15), note, datetime(2026, 12, 22, tzinfo=UTC))
    assert all(len(line.encode()) <= 75 for line in out.split("\r\n"))
    unfolded = out.replace("\r\n ", "")
    assert "DESCRIPTION:Règle \\; à payer\\, « été » " + "é" * 120 + "\\nligne 2\r\n" in unfolded
    assert "DTEND;VALUE=DATE:20270116" in unfolded


def test_echeance_d_une_arnaque_signalee(env, monkeypatch):
    """Une arnaque presse de répondre : sa date n'est jamais rappelée sans dire que le papier est douteux."""
    monkeypatch.setenv("URAG_UPLOADS_DIR", str(env["tmp"] / "depots"))
    monkeypatch.setattr(env["state"].settings, "mode", "desktop")
    texte = (
        "Félicitations, vous avez gagné la somme de 25 000 000 FCFA.\n\n"
        "Pour recevoir votre gain, payez les frais de dossier par Western Union.\n\n"
        f"Répondez avant le {en_lettres(TODAY + timedelta(days=2))}."
    )
    doc = _depose(env, monkeypatch, "loterie.txt", texte.encode())
    items = env["c"].get("/api/v1/me/echeances", headers=env["awa"]).json()["items"]
    assert [i["douteux"] for i in items if i["document_id"] == doc] == [True]
