# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Productions (ADR-0086) : Ragoria rédige, prépare un classeur, une présentation, une page web ou du code à
partir des documents ; le fichier est fabriqué au téléchargement, avec les droits du moment.

Vérifié ici : demande reconnue sans choisir de mode (et question ordinaire laissée telle quelle), forme imposée
au modèle et longueur de sortie relevée, droits appliqués à la recherche, classeur (nombres, commentaires
sourcés, feuilles Sources et Traçabilité), présentation (notes de l'orateur), page web à publier sans aucune
référence interne et page de relecture sourcée, code gardé intact (``liste[1]`` n'est pas une citation) et
livré en zip, texte rédigé avec ses champs à compléter, reprise de la réponse précédente (« fais-en une
présentation »), refus pour une autre personne et réponse masquée après retrait d'un droit, journal d'audit.
"""

from __future__ import annotations

import io
import uuid
import zipfile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core.ai import ChatResult, ModelRouter, ModelSpec
from urag_core.embeddings import HashingEncoder
from urag_core.productions import PRODUCTION_RULE
from urag_core.rag.workshop import CODE_SYSTEM
from urag_worker.main import Worker

from tests.integration.conftest import login, make_state, sse_events

pytestmark = pytest.mark.integration
PASSWORD = "mot de passe de test 2026"

REPONSES = {
    "classeur Excel": (
        "### Feuille : Fournisseurs\n"
        "| Fournisseur | Montant (FCFA) | Délai (jours) |\n|---|---|---|\n"
        "| Alpha [1] | 1 250 000 [1] | 30 [1] |\n| Beta [2] | 800 000 [2] | 45 [2] |\n\n"
        "Le classeur reprend les deux contrats [1][2]."
    ),
    "présentation": (
        "# Les contrats de maintenance\n## Délais de paiement\n- Alpha : 30 jours [1].\n- Beta : 45 jours [2].\n"
        "## À retenir\n- Les délais diffèrent selon le contrat [1][2]."
    ),
    "page web": (
        "# Nos contrats\nDeux contrats encadrent la maintenance [1][2].\n## Délais\n- Alpha : 30 jours [1].\n"
        "- Beta : 45 jours [2]."
    ),
    "code demandé": (
        "Ce script reprend le délai du contrat Alpha [1].\n\n```python\n# fichier : ../echeance.py\n"
        "DELAI_ALPHA = 30  # source 1\nliste = [0, 1]\nprint(liste[1])\n```\n\nÀ vérifier : le délai Beta [2]."
    ),
    "minuteur": (
        "Ce minuteur reprend le délai du contrat Alpha [1].\n\n```html\n<!-- fichier : index.html -->\n"
        '<!DOCTYPE html><html><head><link rel="stylesheet" href="style.css">'
        '<script src="https://cdn.example.com/lib.js"></script></head><body><h1 id="t">30 jours</h1>'
        '<script src="app.js"></script></body></html>\n```\n\n'
        "```css\n/* fichier : style.css */\nh1 { color: #1c1a15 }\n```"
        "\n\n```javascript\n// fichier : app.js\nconst DELAI = 30; // source 1\n"
        'document.getElementById("t").textContent = DELAI + " jours </script> restants";\n```'
    ),
    "document demandé": (
        "# Lettre de relance\nMadame, Monsieur [[nom du destinataire]],\nLe délai de paiement est de 30 jours [1].\n"
        "Montant dû : [[montant]]."
    ),
}


class Fabrique:
    """Modèle factice : écrit la production correspondant à la forme demandée, sinon une réponse citée."""

    def __init__(self) -> None:
        self.calls: list[tuple[list, ModelSpec]] = []

    def health(self):
        return True

    def chat(self, model, messages, result: ChatResult):
        self.calls.append((messages, model))
        result.tokens_in, result.tokens_out = 50, 40
        user = messages[-1].content
        if "DEMANDE" in user and "FORME DE LA RÉPONSE" in user and "présentation" in user.split("FORME")[-1]:
            yield REPONSES["présentation"]
            return
        if "minuteur" in user.split("EXTRAITS")[-1].split("FORME")[0]:
            yield REPONSES["minuteur"]
            return
        forme = user.split("FORME DE LA RÉPONSE :")[-1] if "FORME DE LA RÉPONSE" in user else ""
        for key, answer in REPONSES.items():
            if key in forme:
                yield answer
                return
        yield "Le délai de paiement du contrat Alpha est de 30 jours [1]."

    @property
    def last(self) -> tuple[str, ModelSpec]:
        messages, model = self.calls[-1]
        return "\n".join(m.content for m in messages), model


@pytest.fixture(scope="module")
def env(database, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("productions")
    model = Fabrique()
    router = ModelRouter({"fake": model}, [ModelSpec("local-fake", "modele-test", "fake", "local")])
    state = make_state(database, tmp, HashingEncoder(256), router)
    client = TestClient(create_app(state))
    slug = f"prod-{uuid.uuid4().hex[:6]}"
    ids = bootstrap(database["admin_url"], "Cabinet Kossou", slug, f"adm.{slug}", PASSWORD, "Awa", False)
    h = login(client, f"adm.{slug}", PASSWORD)
    name = f"bob.{uuid.uuid4().hex[:12]}"
    r = client.post(
        "/api/v1/users", headers=h,
        json={"login": name, "display_name": "Bob", "password": PASSWORD, "roles": ["user"]},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    bob = {"id": r.json()["id"], "h": login(client, name, PASSWORD)}
    awa = str(ids["user_id"])

    def space(label: str, files: dict[str, str], members: list[str]) -> str:
        corpus = tmp / label
        corpus.mkdir()
        for fname, content in files.items():
            (corpus / fname).write_text(content, encoding="utf-8")
        sid = client.post("/api/v1/spaces", headers=h, json={"name": label, "kind": "equipe"}).json()["id"]
        grants = [{"principal_type": "user", "principal_id": m} for m in members]
        assert client.put(f"/api/v1/spaces/{sid}/grants", headers=h, json=grants).status_code == 200
        src = client.post(
            "/api/v1/sources", headers=h,
            json={"kind": "local_files", "name": label, "space_id": sid, "config": {"roots": [str(corpus)]},
                  "inherit_space_access": True},
        ).json()["id"]  # fmt: skip
        assert client.post(f"/api/v1/sources/{src}/sync", headers=h).status_code == 202
        return sid

    contrats = space(
        "Contrats",
        {
            "contrat-alpha.txt": "Contrat de maintenance Alpha. Le délai de paiement des factures est de 30 jours. "
            "Le montant annuel du contrat est de 1 250 000 FCFA.",
            "contrat-beta.txt": "Contrat de maintenance Beta. Le délai de paiement des factures est de 45 jours. "
            "Le montant annuel du contrat est de 800 000 FCFA.",
        },
        [awa, bob["id"]],
    )
    space(
        "Direction",
        {"budget.txt": "Note confidentielle. Le budget de la direction pour la maintenance est de 9 millions."},
        [awa],
    )
    Worker(state.db, state.ingestion).run_until_idle()
    admin = create_engine(database["admin_url"])
    return {"client": client, "h": h, "bob": bob, "awa": awa, "model": model, "admin": admin,
            "org": ids["org_id"], "contrats": contrats}  # fmt: skip


def _ask(env, question, headers=None, **body):
    r = env["client"].post("/api/v1/chat", headers=headers or env["h"], json={"question": question, **body})
    assert r.status_code == 200, r.text
    events = sse_events(r.text)
    return dict(events), events


def _file(env, meta, fmt, headers=None, apercu=False):
    return env["client"].get(
        f"/api/v1/conversations/{meta['conversation_id']}/messages/{meta['message_id']}/fichier",
        params={"format": fmt, **({"apercu": "true"} if apercu else {})},
        headers=headers or env["h"],
    )


def test_demande_reconnue_et_classeur_source(env):
    data, _ = _ask(env, "Fais-moi un tableau Excel des délais de paiement des contrats de maintenance", env["bob"]["h"])
    assert data["meta"]["livrable"] == "tableur"
    prompt, spec = env["model"].last
    assert "FORME DE LA RÉPONSE : Prépare le contenu d'un classeur Excel" in prompt
    assert PRODUCTION_RULE.strip() in prompt and CODE_SYSTEM[:60] not in prompt
    assert spec.max_output_tokens >= 3500  # une production n'est pas coupée à la longueur d'une réponse
    assert "9 millions" not in prompt  # droits appliqués à la recherche : la note de la direction reste hors de portée
    r = _file(env, data["meta"], "xlsx", env["bob"]["h"])
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"] and r.headers["x-content-type-options"] == "nosniff"
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Fournisseurs", "Sources", "Traçabilité"]
    ws = wb["Fournisseurs"]
    assert [c.value for c in ws[1]] == ["Fournisseur", "Montant (FCFA)", "Délai (jours)", "Sources"]
    assert ws["B2"].value == 1250000 and ws["C3"].value == 45  # nombres, pas du texte
    # La ligne garde ses sources (renvoi corrigé si le modèle s'est trompé de numéro) et l'extrait exact.
    assert ws["D2"].value in ("[1]", "[2]") and "1 250 000 FCFA" in ws["D2"].comment.text
    assert any(cell.comment for cell in ws[2][:3])  # au moins une cellule porte son extrait en commentaire
    assert ws["B4"].value == "=SUM(B2:B3)" and ws["C4"].value is None  # total des montants, pas des délais
    sources = [row for row in wb["Sources"].iter_rows(min_row=2, values_only=True)]
    assert {s[1] for s in sources} == {"contrat-alpha", "contrat-beta"}
    trace = dict(wb["Traçabilité"].iter_rows(values_only=True, max_row=10))
    assert trace["Producteur"] == "Cabinet Kossou" and trace["Établi par"].startswith("Bob")
    assert wb.properties.keywords == "Ragoria"
    audit = _audit(env, "conversation.production")
    assert audit[-1]["format"] == "xlsx" and audit[-1]["forme"] == "tableur"


def test_question_ordinaire_non_detournee(env):
    data, _ = _ask(env, "Quelle est la présentation du contrat Alpha ?")
    assert "livrable" not in data["meta"]
    prompt, spec = env["model"].last
    assert "FORME DE LA RÉPONSE" not in prompt and spec.max_output_tokens == 800
    # Toute réponse peut quand même devenir un classeur (une feuille « Contenu ») ou une présentation.
    r = _file(env, data["meta"], "xlsx")
    assert r.status_code == 200 and "Contenu" in load_workbook(io.BytesIO(r.content)).sheetnames


def test_presentation_avec_notes(env):
    data, _ = _ask(env, "Délais de paiement des contrats de maintenance", task="presentation")
    assert data["meta"]["livrable"] == "presentation"
    r = _file(env, data["meta"], "pptx")
    assert r.status_code == 200
    prs = Presentation(io.BytesIO(r.content))
    titles = [
        next((s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()), "")
        for slide in prs.slides
    ]
    assert titles[0] == "Les contrats de maintenance" and titles[1] == "Délais de paiement" and titles[-1] == "Sources"
    notes = prs.slides[1].notes_slide.notes_text_frame.text
    assert "contrat-alpha" in notes and "30 jours" in notes
    assert "Fiche de traçabilité" in prs.slides[0].notes_slide.notes_text_frame.text
    body = " ".join(s.text_frame.text for s in prs.slides[1].shapes if s.has_text_frame)
    assert "[1]" not in body.split("Sources :")[0]  # renvois retirés du texte affiché, gardés en pied et en notes


def test_page_web_a_publier_sans_reference_interne(env):
    data, _ = _ask(env, "Crée une page web sur les délais de paiement de nos contrats")
    assert data["meta"]["livrable"] == "site"
    publiee = _file(env, data["meta"], "html").text
    relecture = _file(env, data["meta"], "html-relecture").text
    assert "<script" not in publiee and "default-src 'none'" in publiee
    assert (
        "contrat-alpha" not in publiee and "[1]" not in publiee and "Le délai de paiement des factures" not in publiee
    )
    assert "<h1>Nos contrats</h1>" in publiee and "Alpha : 30 jours." in publiee
    assert "contrat-alpha" in relecture and 'href="#source-1"' in relecture and "Version de relecture" in relecture
    assert "Le délai de paiement des factures est de 30 jours" in relecture
    assert 'name="robots" content="noindex"' in relecture


def test_code_garde_intact_et_zip(env):
    data, _ = _ask(env, "Écris un script Python qui calcule l'échéance selon le contrat Alpha")
    assert data["meta"]["livrable"] == "code"
    prompt, _ = env["model"].last
    assert prompt.startswith(CODE_SYSTEM[:200])
    answer = data["done"]["answer"]
    assert "print(liste[1])" in answer and "DELAI_ALPHA = 30  # source 1" in answer
    assert [c["rank"] for c in data["citations"]["items"]] == [1, 2]
    r = _file(env, data["meta"], "zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(z.namelist()) == ["LISEZMOI.md", "SOURCES.md", "echeance.py"]  # jamais de « ../ »
    assert "print(liste[1])" in z.read("echeance.py").decode()
    assert "ne l'a pas exécuté" in z.read("LISEZMOI.md").decode()
    assert "contrat-alpha" in z.read("SOURCES.md").decode()


def test_texte_redige_et_reprise(env):
    data, _ = _ask(env, "Rédige une lettre de relance pour le contrat Alpha")
    assert data["meta"]["livrable"] == "redaction"
    r = _file(env, data["meta"], "docx")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    from docx import Document

    doc = Document(io.BytesIO(r.content))
    highlighted = [run.text for p in doc.paragraphs for run in p.runs if run._r.xpath('.//w:shd[@w:fill="FFE9A3"]')]
    assert "nom du destinataire" in highlighted and "montant" in highlighted
    assert doc.paragraphs[0].text == "Lettre de relance"
    # Reprise : « fais-en une présentation » reprend la réponse précédente et ses sources, sans nouvelle recherche.
    first, _ = _ask(env, "Quel est le délai de paiement du contrat Alpha ?")
    conv = first["meta"]["conversation_id"]
    again, _ = _ask(env, "Fais-en une présentation", conversation_id=conv)
    assert again["meta"]["livrable"] == "presentation" and again["meta"]["reprise"] is True
    prompt, _ = env["model"].last
    assert "RÉPONSE PRÉCÉDENTE" in prompt and "FORME DE LA RÉPONSE : Prépare une présentation" in prompt
    view = env["client"].get(f"/api/v1/conversations/{conv}", headers=env["h"]).json()
    assert view["messages"][-1]["analysis"] == {"type": "livrable", "forme": "presentation"}


def _preview(env, meta, headers=None, **params):
    return env["client"].get(
        f"/api/v1/conversations/{meta['conversation_id']}/messages/{meta['message_id']}/apercu",
        params=params,
        headers=headers or env["h"],
    )


def test_apercu_dans_l_application(env):
    data, _ = _ask(env, "Fais un classeur Excel des montants des contrats de maintenance")
    r = _preview(env, data["meta"])
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    view = r.json()
    assert view["vue"] == "classeur" and view["feuilles"][0]["entetes"][:2] == ["Fournisseur", "Montant (FCFA)"]
    cell = view["feuilles"][0]["lignes"][0][1]
    assert cell["nombre"] is True and cell["texte"] == "1\u202f250\u202f000"
    assert view["feuilles"][0]["total"][1] == "2\u202f050\u202f000"
    assert {s["document"] for s in view["sources"]} == {"contrat-alpha", "contrat-beta"}
    assert all(s["extrait"] for s in view["sources"])
    # Une autre vue peut être demandée (toute réponse se voit aussi en diapositives).
    slides = _preview(env, data["meta"], vue="diapositives").json()
    assert slides["vue"] == "diapositives" and slides["couverture"]["sous_titre"].startswith("Cabinet Kossou")
    assert _preview(env, data["meta"], vue="tableau").status_code == 422
    assert _audit(env, "conversation.preview")[-1]["vue"] == "diapositives"

    # Page web : servie telle quelle, isolée (aucun script, origine opaque), encadrable par l'application seule.
    site, _ = _ask(env, "Crée une page web sur les délais de paiement de nos contrats")
    assert _preview(env, site["meta"]).json()["vue"] == "page"
    page = _file(env, site["meta"], "html", apercu=True)
    assert page.status_code == 200 and page.headers["content-disposition"] == "inline"
    csp = page.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'self'" in csp and csp.endswith("sandbox")
    assert "<h1>Nos contrats</h1>" in page.text
    assert _file(env, site["meta"], "xlsx", apercu=True).status_code == 422  # seul le HTML s'affiche tel quel


def _run(env, meta, headers=None):
    url = f"/api/v1/conversations/{meta['conversation_id']}/messages/{meta['message_id']}/execution"
    return env["client"].get(url, headers=headers or env["h"])


def test_code_execute_comme_un_artefact(env):
    data, _ = _ask(env, "Écris le code d'un minuteur en HTML et JavaScript pour le délai du contrat Alpha")
    assert data["meta"]["livrable"] == "code"
    assert _preview(env, data["meta"]).json()["executable"] is True
    r = _run(env, data["meta"])
    assert r.status_code == 200 and r.headers["content-disposition"] == "inline"
    csp = r.headers["content-security-policy"]
    # Origine opaque, aucun réseau, aucun formulaire : le code ne voit ni la session ni les données.
    assert csp.endswith("sandbox allow-scripts") and "connect-src 'none'" in csp and "default-src 'none'" in csp
    assert "frame-ancestors 'self'" in csp and "allow-same-origin" not in csp
    page = r.text
    assert "<style>/* fichier : style.css */" in page and "const DELAI = 30;" in page  # fichiers de la réponse intégrés
    assert "cdn.example.com" not in page and 'src="' not in page  # rien de l'extérieur
    assert "jours <\\/script> restants" in page  # le code ne peut pas refermer sa balise
    assert _audit(env, "conversation.run")
    # Code Python : rien à exécuter dans un navigateur.
    python, _ = _ask(env, "Écris un script Python qui calcule l'échéance selon le contrat Alpha")
    assert _preview(env, python["meta"]).json()["executable"] is False
    assert _run(env, python["meta"]).json()["code"] == "code.not_runnable"
    # Personne d'autre ne l'exécute.
    assert _run(env, data["meta"], env["bob"]["h"]).status_code == 404


def test_droits_au_telechargement(env):
    data, _ = _ask(env, "Fais un classeur Excel des montants des contrats", env["bob"]["h"])
    meta = data["meta"]
    assert _file(env, meta, "xlsx", env["bob"]["h"]).status_code == 200
    # La conversation de Bob n'existe pas pour Awa (aucune révélation).
    assert _file(env, meta, "xlsx").status_code == 404
    assert _preview(env, meta).status_code == 404
    assert _file(env, {**meta, "message_id": str(uuid.uuid4())}, "xlsx", env["bob"]["h"]).status_code == 404
    assert _file(env, meta, "exe", env["bob"]["h"]).status_code == 422
    # Accès aux contrats retiré à Bob : la réponse est masquée, aucun fichier ne sort.
    c = env["client"]
    awa_only = [{"principal_type": "user", "principal_id": env["awa"]}]
    assert c.put(f"/api/v1/spaces/{env['contrats']}/grants", headers=env["h"], json=awa_only).status_code == 200
    try:
        r = _file(env, meta, "xlsx", env["bob"]["h"])
        assert r.status_code == 409 and r.json()["code"] == "message.masked"
        assert _file(env, meta, "html-relecture", env["bob"]["h"]).status_code == 409
        assert _preview(env, meta, env["bob"]["h"]).status_code == 409  # ni fichier ni aperçu
        assert _run(env, meta, env["bob"]["h"]).status_code == 409
    finally:
        both = awa_only + [{"principal_type": "user", "principal_id": env["bob"]["id"]}]
        assert c.put(f"/api/v1/spaces/{env['contrats']}/grants", headers=env["h"], json=both).status_code == 200


def _audit(env, action):
    with env["admin"].connect() as c:
        return (
            c.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = :a ORDER BY id"),
                {"o": env["org"], "a": action},
            )
            .scalars()
            .all()
        )
