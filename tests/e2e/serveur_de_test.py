# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Serveur de démonstration et de test de l'interface web (phase 4).

Lance la **vraie API** sur une base PostgreSQL neuve, avec un petit corpus indexé, un worker en
tâche de fond et un modèle de réponse **déterministe** (cite le premier extrait, mot à mot, pour
tester l'affichage progressif et l'annulation). Jamais utilisé en production.

Les identifiants générés sont écrits dans le fichier ``--info`` (hors du dépôt), lu par les tests
Playwright ; la base est supprimée à l'arrêt.

    uv run python tests/e2e/serveur_de_test.py --port 8000 --info /tmp/urag-e2e.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


class DemoAdapter:
    """Répond à partir du premier extrait fourni, en le citant, mot à mot."""

    def __init__(self, delay: float) -> None:
        self.delay = delay

    def health(self) -> bool:
        return True

    def chat(self, model, messages, result):
        from urag_core.agent_express import PREPARE_PROMPT_LOCAL
        from urag_core.calculs import CALCULATION_RULE_LOCAL
        from urag_core.papiers import PAPER_FORM
        from urag_core.rag import GENERAL_MARK, PLAN_PROMPT, REWRITE_PROMPT
        from urag_core.renommage import SYSTEM_PROMPT as NAMING_PROMPT
        from urag_core.workflows import SUGGEST_PROMPT

        content = messages[-1].content
        if messages[0].content == NAMING_PROMPT:  # renommage (ADR-0040) : champs relevés dans le texte
            result.finish_reason = "STOP"
            yield json.dumps(naming_fields(content), ensure_ascii=False)
            return
        if messages[0].content == PREPARE_PROMPT_LOCAL:  # agent préparé à partir d'une phrase (ADR-0104)
            result.finish_reason = "stop"
            yield (
                "NOM : Conseiller du bail\nDESCRIPTION : Répond sur le loyer et le bail.\nIMAGE : balance\n"
                "CONSIGNES :\n- Réponds avec politesse, en deux phrases.\n- Rappelle le loyer de 450 000 FCFA.\n"
                "QUESTIONS :\n- Quel est le loyer mensuel du bail ? [1]\n- Où garer son hélicoptère personnel ? [1]\n"
                "MANQUE :\n- le prix du stationnement souterrain\n"
            )
            return
        if messages[0].content == PLAN_PROMPT:  # recherche approfondie (ADR-0061) : deux angles fixes
            topic = content.split("QUESTION : ", 1)[-1].strip().rstrip(" ?")
            result.finish_reason = "STOP"
            yield f"Quelles règles encadrent : {topic} ?\nQuelles conditions s'appliquent : {topic} ?"
            return
        if messages[0].content == SUGGEST_PROMPT:  # actions suggérées (ADR-0062) : trois propositions fixes
            said = content.split("RÉPONSE :", 1)[-1].strip().split(".")[0][:180]
            result.finish_reason = "STOP"
            yield (
                f"TACHE | Informer l'équipe de cette règle | - | haute | {said}.\n"
                f"VALIDATION | Faire valider l'application de la règle | - | normale | {said}.\n"
                "CIRCUIT-RELECTURE | Relire le document cité | - | normale | Relecture puis approbation."
            )
            return
        if messages[0].content == REWRITE_PROMPT:  # reformulation : la question, plus le sujet précédent
            previous = re.findall(r"Utilisateur : (.*)", content)
            last = re.search(r"DERNIÈRE QUESTION : (.*)", content)
            result.finish_reason = "STOP"
            # « Et sa durée ? » après « … du bail ? » → « Quelle est la durée du bail ? »
            noun = re.findall(r"\w+", last.group(1))[-1]
            subject = re.findall(r"\w+", previous[-1])[-1]
            yield f"Quelle est la {noun} du {subject} ?"
            return
        site = demo_site(messages[0].content, content)
        if site is not None:  # site codé (ADR-0100), pour le partage par un lien (ADR-0101)
            result.finish_reason = "STOP"
            yield site
            return
        blocks = re.findall(r"<<<EXTRAIT\n(.*?)\nEXTRAIT>>>", content, flags=re.S)
        months = re.search(r"QUESTION : .*?loyer.*?(\d+) mois", content)
        rent = next((i for i, b in enumerate(blocks, start=1) if "450 000 FCFA" in " ".join(b.split())), 0)
        if CALCULATION_RULE_LOCAL in content and months and rent:
            # Calcul posé par le modèle (ADR-0103), faux pour douze mois : le serveur doit le corriger.
            n = int(months[1])
            total = "5 040 000" if n == 12 else f"{450_000 * n:,}".replace(",", " ")
            said = (
                f"[CALCUL]\nLoyer de {n} mois : 450 000 × {n} = {total} FCFA [{rent}]\n[/CALCUL]\n\n"
                f"Il faut prévoir {total} FCFA pour {n} mois de loyer."
            )
            result.tokens_in, result.tokens_out, result.finish_reason = len(content) // 4, 40, "STOP"
            for piece in re.findall(r"\S+\s*", said):
                time.sleep(self.delay)
                yield piece
            return
        asked = content.rsplit("QUESTION :", 1)[-1].lower()
        if "capitale" in asked and GENERAL_MARK in messages[0].content:
            # Question de culture générale, absente des documents (ADR-0089).
            words = f"{GENERAL_MARK}\nEn général : la capitale du Bénin est Porto-Novo.".split(" ")
        elif not blocks or "capitale" in asked:
            from urag_core.citations import INSUFFICIENT

            words = INSUFFICIENT.split(" ")
        elif any(PAPER_FORM in m.content for m in messages):  # « Comprendre un papier » (ADR-0090)
            parts = [x.strip() for x in re.split(r"(?<=[.!?])\s", " ".join(blocks[0].split())) if len(x.strip()) > 20]
            todo = "\n".join(f"{i}. {x} [1]" for i, x in enumerate(parts[1:4], start=1))
            words = f"### En bref\n{parts[0]} [1]\n\n### Ce que vous devez faire\n{todo}".split(" ")
        else:
            # Phrase la plus proche de la question, parmi tous les extraits (citée avec son numéro) ;
            # un intertitre court (« Article 3 - Durée. ») est rattaché à la phrase qui le suit.
            asked = re.search(r"(?:QUESTION|MESSAGE) : (.*)", content)
            wanted = set(re.findall(r"\w{4,}", (asked.group(1) if asked else "").lower()))
            best, rank, score = "", 1, -1
            for n, block in enumerate(blocks, start=1):
                parts, merged = re.split(r"(?<=[.!?])\s", " ".join(block.split())), []
                for part in parts:
                    if merged and len(merged[-1]) < 25:
                        merged[-1] = f"{merged[-1]} {part}"
                    else:
                        merged.append(part)
                for sentence in (x.strip(" .…") for x in merged):
                    hits = len(wanted & set(re.findall(r"\w{4,}", sentence.lower())))
                    if sentence and hits > score:
                        best, rank, score = sentence, n, hits
            words = f"D'après les documents : {best} [{rank}].".split()
        result.tokens_in, result.tokens_out, result.finish_reason = len(content) // 4, len(words), "STOP"
        for i, word in enumerate(words):
            time.sleep(self.delay)
            yield word if i == 0 else f" {word}"


def demo_site(system: str, content: str) -> str | None:
    """Étapes de l'atelier : une page qui reprend la première phrase du premier extrait, ou le contenu d'un site
    décrit par la personne (ADR-0111), avec les photos proposées."""
    from urag_core import site_redaction
    from urag_core.rag import workshop

    if system.startswith(site_redaction.CONTENT_SYSTEM[:120]):
        name = (re.search(r"- Nom : (.+)", content) or ["", "Notre maison"])[1]
        photos = [m for m in re.findall(r"^- ([\w-]+) : ", content.split("PHOTOS :", 1)[-1], re.M)]
        hero, first, second = (p for p in [x for x in photos if not x.startswith("p-")][:3])
        return json.dumps(
            {
                "titre": f"{name}, boulangerie de quartier",
                "description": "Des pains et des gâteaux préparés sur place.",
                "accroche": {"titre": "Le pain du quartier", "chapeau": "Des pains et des gâteaux préparés sur place.",
                             "photo": hero, "bouton": "Commander"},
                "sections": [
                    {"type": "cartes", "menu": "Nos produits", "titre": "Ce que nous préparons", "elements": [
                        {"titre": "Les pains", "texte": "Ils sortent du four devant vous.", "photo": first},
                        {"titre": "Les gâteaux", "texte": "Vous choisissez le décor au comptoir.", "photo": second}]},
                    {"type": "tarifs", "menu": "Prix", "titre": "Nos prix",
                     "elements": [{"titre": "Baguette", "prix": "150 FCFA"}]},
                ],
                "contact": {"titre": "Venir nous voir"},
            },
            ensure_ascii=False,
        )  # fmt: skip
    if system.startswith(workshop.SITE_SYSTEM[:120]):
        block = re.search(r"<<<EXTRAIT\n(.*?)\nEXTRAIT>>>", content, flags=re.S)
        said = re.split(r"(?<=[.!?])\s", " ".join((block.group(1) if block else "Aucun document.").split()))
        said = next((x for x in said if len(x) > 30), said[0])
        return (
            "Voici le site [1].\n\n```html\n<!-- fichier : index.html -->\n<!DOCTYPE html>\n"
            '<html lang="fr"><head><meta charset="utf-8"><title>Notre règlement</title>\n'
            '<link rel="stylesheet" href="style.css"></head>\n<body><header><h1>Notre règlement</h1></header>\n'
            f'<main><p class="texte" data-source="1">{said}</p>\n<p>Contact : [[téléphone]]</p></main>\n'
            "</body></html>\n```"
        )
    if system.startswith(workshop.STYLE_SYSTEM[:120]):
        return "```css\n/* fichier : style.css */\nbody { margin: 0; color: rgb(16, 16, 16); }\n```"
    if system.startswith(workshop.SCRIPT_SYSTEM[:120]):
        return "aucune"
    return "Rien à changer." if system.startswith(workshop.EDIT_SYSTEM[:120]) else None


def forward_to(host: str):
    """Hébergement des pages partagées : le vrai code de la passerelle, servi par services/partage/tests."""

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v1")
        headers = {k: v for k, v in request.headers.items() if k == "x-ragoria-gestion"}
        r = httpx.request(request.method, f"{host}/v1{path}", content=request.content, headers=headers, timeout=10)
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": "application/json"})

    return httpx.MockTransport(handle)


def fake_team():
    """L'équipe Ragoria (ADR-0136) : le vrai code de la passerelle, en mémoire sur ce poste. Rend son processus, son
    adresse (les essais y jouent l'équipe) et de quoi y conduire l'application."""
    gateway = subprocess.Popen(
        ["node", str(ROOT / "tests" / "integration" / "passerelle_de_test.mjs")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    host = f"http://127.0.0.1:{gateway.stdout.readline().strip()}"

    def handle(request: httpx.Request) -> httpx.Response:
        headers = {k: v for k, v in request.headers.items() if k in ("authorization", "x-ragoria-installation")}
        r = httpx.request(request.method, host + request.url.path, content=request.content, headers=headers, timeout=10)
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": "application/json"})

    return gateway, host, httpx.MockTransport(handle)


MONTHS = "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"


def naming_fields(content: str) -> dict:
    """Relevé déterministe pour la démonstration du renommage : date en toutes lettres, nature
    (procès-verbal, contrat, facture), organisme en tête, objet ; chaque valeur avec son passage."""
    document = content.split("<<<", 1)[-1]
    out: dict = {}
    d = re.search(rf"(\d{{1,2}}) ({MONTHS}) (\d{{4}})", document)
    if d:
        month = MONTHS.split("|").index(d.group(2)) + 1
        out["date"] = {"valeur": f"{d.group(3)}-{month:02d}-{int(d.group(1)):02d}", "extrait": d.group(0)}
    for word, code in (("Procès-verbal", "PV"), ("Contrat", "CONTRAT"), ("FACTURE", "FACTURE")):
        if word in document:
            out["type"] = {"valeur": code, "extrait": word}
            break
    first = document.strip().splitlines()[0]
    org = first.split(" — ")[0].strip()
    out["tiers"] = {"valeur": org, "extrait": org}
    if " — " in first:
        out["objet"] = {"valeur": first.split(" — ")[1].split(" du ")[-1], "extrait": first.split(" — ")[1]}
    return out


def fake_openai_app(adapter: DemoAdapter):
    """Faux fournisseur compatible OpenAI (même logique que le modèle de démonstration) : permet de
    configurer des modèles « locaux » et « externes » depuis l'interface, sans clé ni Internet."""
    from urag_core.ai import ChatMessage, ChatResult

    fake = FastAPI()

    @fake.get("/v1/models")
    def models():
        return {"data": [{"id": "demo-local"}, {"id": "demo-externe"}]}

    @fake.post("/v1/chat/completions")
    async def chat(request: Request):
        body = await request.json()
        messages = [ChatMessage(m["role"], m["content"]) for m in body["messages"]]

        def stream():
            result = ChatResult()
            for piece in adapter.chat(None, messages, result):
                yield f"data: {json.dumps({'choices': [{'delta': {'content': piece}, 'finish_reason': None}]})}\n\n"
            yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}]})}\n\n"
            usage = {"prompt_tokens": result.tokens_in, "completion_tokens": result.tokens_out}
            yield f"data: {json.dumps({'choices': [], 'usage': usage})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    return fake


FAKE_ISSUER = "https://annuaire.exemple.test"


def fake_directory_transport():
    """Annuaire d'entreprise fictif (ADR-0064) : seul son document de découverte répond, rien ne sort."""

    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url) == f"{FAKE_ISSUER}/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": FAKE_ISSUER,
                    "authorization_endpoint": f"{FAKE_ISSUER}/authorize",
                    "token_endpoint": f"{FAKE_ISSUER}/token",
                    "userinfo_endpoint": f"{FAKE_ISSUER}/userinfo",
                    "jwks_uri": f"{FAKE_ISSUER}/keys",
                    "response_types_supported": ["code"],
                    "subject_types_supported": ["public"],
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        return httpx.Response(404)

    return httpx.MockTransport(handle)


RELAIS = "https://relais.exemple.test"


def fake_one_click() -> None:
    """Connexion en un clic (ADR-0096) : faux relais, faux Outlook et faux Dropbox. Le parcours joue lui-même la page
    d'accord du fournisseur ; Google Drive et SharePoint ne sont pas encore proposés par ce relais."""
    for kind in ("messagerie", "dropbox"):
        sys.path.insert(0, str(ROOT / "connectors" / kind))
    import urag_connector_dropbox as dbx
    import urag_connector_messagerie.commun as mails
    from fake_dropbox import FakeDropbox
    from fake_messagerie import MARC, MOI, FakeOutlook, FakeRelay, Msg
    from urag_api.routes import connexion
    from urag_connectors_base import relais

    relay = FakeRelay(offered=["outlook", "gmail", "onedrive", "dropbox"])
    outlook = FakeOutlook(
        [
            Msg("o1", "p1", "Bail du local Kapokier", MARC, [MOI], "Le loyer du Kapokier est de 120 000 FCFA.", 3),
            Msg("o2", "p2", "Devis de peinture", MARC, [MOI], "Le devis de peinture est de 310 000 FCFA.", 2),
        ]
    )
    dropbox = FakeDropbox()
    dropbox.add("/Contrats/Assurance.txt", "La prime d'assurance est de 48 000 FCFA par trimestre.")

    def serve(request: httpx.Request) -> httpx.Response:
        if request.url.host == "graph.microsoft.com":
            return outlook(request)
        dropbox.token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return dropbox.handle(request)

    relais.TRANSPORT = httpx.MockTransport(relay)
    for module in (dbx, mails, connexion):
        module.TRANSPORT = httpx.MockTransport(serve)


def fake_local_ai(work: Path, admin_db: str, org_id, state):
    """Le vrai gestionnaire de l'IA du poste : téléchargement (faux site, volontairement lent), essai, activation."""
    import hashlib

    from urag_core.ai import local
    from urag_desktop import local_ai

    part = b"R" * 60_000
    names = [f"partie-{i:02d}.bin" for i in range(20)]

    class Shown(local_ai.Choice):
        """Annonce la taille du vrai modèle ; quelques kilo-octets sont réellement échangés."""

    def choice(real: local_ai.Choice, memory: int) -> local_ai.Choice:
        files = tuple((n, hashlib.sha256(part).hexdigest(), len(part)) for n in names)
        return Shown(real.id, real.name, "essai/modele", "rev", files, memory, 8192, real.right)

    light, precise = local_ai.CHOICES
    Shown.size = property(lambda c: light.size if c.id == light.id else precise.size)  # type: ignore[assignment]
    local_ai.CHOICES = (choice(light, light.memory), choice(precise, precise.memory))
    local_ai.total_memory = lambda: int(7.8 * 1024**3)  # un portable courant de 8 Go

    def serve(request: httpx.Request) -> httpx.Response:
        time.sleep(0.12)
        return httpx.Response(200, content=part)

    def follow(chosen) -> None:
        engine = create_engine(admin_db)
        with engine.begin() as conn:
            if chosen is None:
                local.unregister(conn, org_id)
            else:
                local.register(conn, org_id, chosen.context_window)
        engine.dispose()
        state.routers.invalidate(org_id)

    script = Path(__file__).with_name("faux_moteur_ia.py")
    manager = local_ai.LocalAI(
        work / "ia-locale",
        on_change=follow,
        command=lambda model: [sys.executable, str(script), str(model)],
        client=httpx.Client(transport=httpx.MockTransport(serve)),
    )
    local.set_engine(manager)
    return manager


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--info", type=Path, required=True)
    p.add_argument("--delay", type=float, default=0.04, help="délai entre deux mots de la réponse (s)")
    p.add_argument(
        "--admin-url",
        default=os.environ.get(
            "URAG_TEST_ADMIN_URL", "postgresql+psycopg://postgres:postgres-dev@127.0.0.1:5432/postgres"
        ),
    )
    p.add_argument("--qdrant-url", default=os.environ.get("URAG_TEST_QDRANT_URL", "http://127.0.0.1:6333"))
    p.add_argument("--partage", default="", help="adresse de la page de lecture d'essai (ADR-0101)")
    p.add_argument("--qdrant-key", default=os.environ.get("URAG_TEST_QDRANT_KEY", "dev-qdrant-key"))
    args = p.parse_args()

    import uvicorn
    from urag_api import cli
    from urag_api.main import create_app
    from urag_api.state import AppState
    from urag_core import assistance
    from urag_core.ai import ModelRouter, ModelSpec
    from urag_core.config import Settings
    from urag_core.embeddings import HashingEncoder
    from urag_core.security import SecretBox, TokenService
    from urag_core.storage import Database, VectorStore
    from urag_worker.main import Worker

    from tests.fixtures.documents import build_corpus

    name = f"urag_e2e_{uuid.uuid4().hex[:8]}"
    admin = create_engine(args.admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    admin_db = make_url(args.admin_url).set(database=name).render_as_string(hide_password=False)
    cli.main(["--admin-url", admin_db, "migrate"])
    role, role_password = f"urag_run_{secrets.token_hex(6)}", secrets.token_urlsafe(18)
    cli.create_run_role(admin_db, role, role_password)
    app_url = make_url(admin_db).set(username=role, password=role_password).render_as_string(hide_password=False)

    work = Path(tempfile.mkdtemp(prefix="urag-e2e-"))
    os.environ.setdefault("URAG_LOCAL_FILES_ALLOWED_ROOTS", str(work))  # seule racine indexable
    os.environ.setdefault("URAG_UPLOADS_DIR", str(work / "depots"))  # « Mes documents » (ADR-0038), fermé par défaut
    corpus = build_corpus(work / "corpus")
    for junk in ("~$brouillon.docx", "Thumbs.db"):
        (corpus / junk).unlink(missing_ok=True)
    password = secrets.token_urlsafe(14)
    sfx = uuid.uuid4().hex[:4]
    org = cli.bootstrap(admin_db, "Cabinet Démo", f"cabinet-demo-{sfx}", f"admin.{sfx}", password, "Awa Diallo")

    settings = Settings(
        database_url=app_url,
        qdrant_url=args.qdrant_url,
        cookie_secure=False,
        tmp_dir=work / "tmp",
        context_passages=4,
        boutique_url=None,  # aucun appel réseau en test ; le test Playwright simule la boutique
        connect_relay=RELAIS,  # faux relais de connexion (ADR-0096) : jamais le vrai site
        share_site=args.partage,  # page de lecture servie sur ce poste (ADR-0101) ; vide : partage éteint
    )
    tokens = TokenService(secrets.token_bytes(32), timedelta(minutes=15), timedelta(hours=12))
    model = ModelSpec("local-demo", "modèle de démonstration", "demo", "local", context_window=32_000)
    state = AppState(
        settings,
        Database(app_url),
        VectorStore(args.qdrant_url, args.qdrant_key),
        tokens,
        encoder_override=HashingEncoder(256),
        router_override=ModelRouter({"demo": DemoAdapter(args.delay)}, [model]),
        secrets=SecretBox(secrets.token_bytes(32)),  # clé maîtresse jetable (démonstration)
    )
    state.oauth_transport = fake_directory_transport()
    if args.partage:
        state.share_transport = forward_to(args.partage)
    gateway, team_host, state.assistance_transport = fake_team()
    assistance.CHECK_EVERY = timedelta(0)  # une réponse de l'équipe s'annonce tout de suite, sans attendre dix minutes
    # Microsoft 365 (ADR-0066) : faux Microsoft Graph, rien ne sort vers Microsoft.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "microsoft365"))
    import urag_connector_microsoft365 as m365
    from fake_graph import FakeGraph

    graph = FakeGraph()
    graph.add_file("Bail commercial.txt", "Bail commercial : loyer annuel de 24 000 euros.")
    graph.add_file(
        "Compte rendu.txt",
        "Compte rendu : prochaine audience le 14 mars.",
        perms=[{"id": "9", "roles": ["read"], "grantedToV2": {"siteGroup": {"displayName": "Membres de Juridique"}}}],
    )
    m365.TRANSPORT = graph.transport()
    # Notion (ADR-0068) : faux Notion, un bloc synchronisé répété dans deux pages.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "notion"))
    import urag_connector_notion as notion
    from fake_notion import FakeNotion

    fake_notion = FakeNotion()

    # Courriels (ADR-0075) : faux serveur SMTP local ; les messages reçus sont écrits pour le navigateur de test.
    from tests.fake_smtp import FakeSMTP

    outbox = work / "courriels"
    smtp = FakeSMTP(outbox=outbox)
    wiki = fake_notion.add_root("Wiki interne")
    charte = fake_notion.sub_page(wiki, "Charte informatique")
    rule = fake_notion.synced_original(charte)
    fake_notion.text(rule, "Le mot de passe se change tous les 90 jours.")
    for team in ("Équipe juridique", "Équipe comptable"):
        fake_notion.synced_copy(fake_notion.sub_page(wiki, team), rule)
    notion.TRANSPORT = fake_notion.transport()
    # Slack (ADR-0076) : faux Slack, un canal privé et un fil de discussion.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / "slack"))
    import urag_connector_slack as slack
    from fake_slack import FakeSlack

    fake_slack = FakeSlack()
    awa = fake_slack.user("Awa Diallo", "awa.diallo@exemple.test")
    direction = fake_slack.channel("direction", [awa], private=True)
    thread = fake_slack.post(direction, awa, "Quel budget pour le séminaire ?")
    fake_slack.reply(direction, thread, awa, "Décision : 4 000 euros, validés en comité.")
    slack.TRANSPORT = fake_slack.transport()
    # Boîte mail et Nextcloud (ADR-0092) : faux serveurs ; l'accord Nextcloud est donné au troisième essai.
    for kind in ("imap", "webdav", "alfresco", "mfiles"):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "connectors" / kind))
    import imaplib

    import urag_connector_imap as imap
    import urag_connector_webdav as webdav
    from fake_imap import FakeImap
    from fake_nextcloud import FakeNextcloud

    mailbox = FakeImap(login="alice@exemple.test", password="abcd efgh ijkl mnop").start()
    mailbox.message("Garage Koffi <koffi@garage.test>", "Devis pour la voiture", "Le devis est de 85 000 FCFA.")
    mailbox.message("École <ecole@exemple.test>", "Réunion des parents", "La réunion a lieu le 14 mars à 17 heures.")
    imap.CONNECT = lambda host, port, public_only: imaplib.IMAP4("127.0.0.1", mailbox.port, 10)

    class ApprovedLater(FakeNextcloud):
        polls = 0

        def handle(self, request):
            if request.url.path == "/login/v2/poll":
                self.polls += 1
                self.approved = self.polls % 3 == 0
            return super().handle(request)

    nextcloud = ApprovedLater(login="alice")
    nextcloud.user_id = "alice"
    nextcloud.put("Maison/Bail.txt", b"Le loyer de la maison est de 60 000 FCFA par mois.")
    webdav.TRANSPORT = nextcloud.transport()
    # Alfresco et M-Files, reliés par leur adresse (ADR-0113).
    import urag_connector_alfresco as alfresco
    from fake_alfresco import FakeAlfresco
    from fake_mfiles import FakeMFiles

    ged = FakeAlfresco()
    ged.host = "ged.exemple.test"
    ged.person("amensah", "Alice", "Mensah", "alice.ged@exemple.test")
    ged.person("cadjovi", "Chloé", "Adjovi", "chloe.ged@exemple.test")
    ged.group("PAIE", ["amensah"])
    paie = ged.node(ged.root, "Paie", folder=True, inherit=False, local=[("GROUP_PAIE", "Consumer")])
    ged.node(paie, "Prime de garde.txt", content=b"La prime de garde est de 18 500 FCFA par nuit.")
    ged.node(ged.root, "Horaires de la GED.txt", content="La salle des archives ouvre à 8 heures.".encode())
    alfresco.TRANSPORT = ged.transport()
    # Un second Alfresco, sur le réseau interne, avec un certificat signé par l'entreprise (ADR-0114) : vraie
    # connexion chiffrée, vraie vérification.
    from tests.fixtures.serveur_https import HttpsServer

    mairie = FakeAlfresco()
    mairie.host = "127.0.0.1"
    mairie.node(mairie.root, "Arrêté du marché.txt", content="Le marché ouvre à 5 heures 40.".encode())
    interne = HttpsServer(mairie.handle)

    en_ligne = ged.transport()

    def alfresco_client(certificate: str = "") -> httpx.Client:
        return httpx.Client(
            timeout=20,
            follow_redirects=False,
            trust_env=False,
            verify=alfresco.trust(certificate),
            mounts={"all://ged.exemple.test": en_ligne},
        )

    alfresco.make_client = alfresco_client
    coffre = FakeMFiles()
    coffre.vaults["{11111111-2222-4333-8444-555555555555}"] = "Archives 2010"
    coffre.add_document("Caution Zogbodomey", "La caution est de 12 millions FCFA.", readers=(20,))
    fake_one_click()
    # Bibliothèque publique (ADR-0106) : trois textes et un dépôt simulé ; le vrai n'est jamais demandé.
    from urag_core import library

    from tests.fixtures import bibliotheque

    os.environ.setdefault("URAG_LIBRARY_DIR", str(work / "bibliotheque"))
    shelf = bibliotheque.catalogue()
    library.catalogue = lambda: shelf
    library.by_name = lambda: {d["fichier"]: d for d in shelf["documents"]}
    library.TRANSPORT = bibliotheque.depot({"files": bibliotheque.FILES, "down": set(), "asked": []})
    app = create_app(state)
    app.mount("/demo-llm", fake_openai_app(DemoAdapter(args.delay)))  # faux fournisseur « compatible OpenAI »

    @app.post("/demo-poste")
    def demo_poste() -> dict:
        """IA de cet ordinateur (ADR-0094) : vrai gestionnaire, faux modèle, dans une organisation à part pour que les
        autres essais gardent leur modèle. Créée à la demande : l'écran de connexion n'affiche le nom de
        l'organisation, ses connexions externes et ses courriels que s'il n'y en a qu'une."""
        if state.local_ai is None:
            poste = cli.bootstrap(admin_db, "Mon ordinateur", f"poste-{sfx}", f"poste.{sfx}", password, "Mariam Kone")
            state.local_ai = fake_local_ai(work, admin_db, poste["org_id"], state)
        return {"login": f"poste.{sfx}"}

    from fastapi.testclient import TestClient

    client = TestClient(app)
    r = client.post("/api/v1/auth/login", json={"login": f"admin.{sfx}", "password": password})
    r.raise_for_status()
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    users = {}
    for login, display, roles in (
        (f"alice.{sfx}", "Alice Mensah", ["user"]),
        (f"chloe.{sfx}", "Chloé Adjovi", ["user"]),
        (f"doc.{sfx}", "Koffi Agbo", ["doc_admin"]),
        (f"esi.{sfx}", "Esi Houngbo", ["user"]),
    ):
        r = client.post(
            "/api/v1/users",
            headers=h,
            json={
                "login": login,
                "display_name": display,
                "password": password,
                "roles": roles,
                "email": f"{login.split('.')[0]}.ged@exemple.test",
            },
        )
        r.raise_for_status()
        users[login.split(".")[0]] = {"id": r.json()["id"], "login": login}
    space = client.post("/api/v1/spaces", headers=h, json={"name": "Juridique"}).json()["id"]
    client.put(
        f"/api/v1/spaces/{space}/grants",
        headers=h,
        json=[
            {"principal_type": "user", "principal_id": users["alice"]["id"]},
            {"principal_type": "user", "principal_id": str(org["user_id"])},
        ],
    ).raise_for_status()
    source = client.post(
        "/api/v1/sources",
        headers=h,
        json={
            "kind": "local_files",
            "name": "Partage juridique",
            "space_id": space,
            "config": {"roots": [str(corpus)]},
            "inherit_space_access": True,
        },
    ).json()["id"]
    client.post(f"/api/v1/sources/{source}/sync", headers=h).raise_for_status()
    # Dossier à renommer (ADR-0040) : noms quelconques, contenu porteur des informations.
    to_rename = work / "a-renommer"
    to_rename.mkdir()
    (to_rename / "scan0034.txt").write_text(
        "Coopérative agricole Sika — Procès-verbal du conseil d'administration\n"
        "Séance du 14 novembre 2026, à Lokossa.\n"
        "Article 1 - Budget. Le budget d'investissement 2027 est fixé à 27 500 000 FCFA.\n",
        encoding="utf-8",
    )
    archives = client.post("/api/v1/spaces", headers=h, json={"name": "Archives"}).json()["id"]
    renamed = client.post(
        "/api/v1/sources",
        headers=h,
        json={"kind": "local_files", "name": "Archives à renommer", "space_id": archives,
              "config": {"roots": [str(to_rename)]}},
    ).json()["id"]  # fmt: skip
    client.post(f"/api/v1/sources/{renamed}/sync", headers=h).raise_for_status()
    # Source simulée (GED avec identités) : montre la correspondance des comptes.
    vault = work / "ged.json"
    vault.write_text(
        json.dumps(
            {
                "users": [
                    {"id": "42", "name": "Alice Mensah", "login": users["alice"]["login"]},
                    {"id": "57", "name": "Yao Kouassi", "login": "ykouassi", "email": "y.kouassi@exemple.test"},
                ],
                "groups": [{"id": "7", "name": "Direction juridique", "members": ["42", "57"]}],
                "documents": [
                    {
                        "id": "901",
                        "title": "politique_credit_2026",
                        "filename": "politique_credit_2026.txt",
                        "class": "Politique",
                        "text": "Politique de crédit 2026. Le taux d'endettement maximal est fixé à 33 % des revenus.",
                        "acl": [{"group": "7"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    ged_space = client.post("/api/v1/spaces", headers=h, json={"name": "GED"}).json()["id"]
    ged = client.post(
        "/api/v1/sources",
        headers=h,
        json={"kind": "simulator", "name": "GED (simulée)", "space_id": ged_space, "config": {"path": str(vault)}},
    ).json()["id"]
    client.post(f"/api/v1/sources/{ged}/sync", headers=h).raise_for_status()
    # Analyses avancées (ADR-0061) : espace propre à Esi, une politique en deux versions et un règlement.
    rh_dir = work / "rh"
    rh_dir.mkdir()
    policy = rh_dir / "politique_teletravail.txt"
    policy.write_text(
        "Politique de télétravail.\nLe télétravail est autorisé deux jours par semaine.\n"
        "Le matériel informatique est fourni par l'entreprise.\n"
        "Les frais de connexion sont remboursés à hauteur de 20 euros par mois.\n"
        "Les demandes de télétravail sont validées par le responsable d'équipe.\n",
        encoding="utf-8",
    )
    (rh_dir / "reglement_interieur.txt").write_text(
        "Règlement intérieur.\nLe télétravail est limité à deux jours par semaine pour tous les salariés.\n"
        "Les horaires de présence sont de 8 heures à 17 heures.\n",
        encoding="utf-8",
    )
    rh_space = client.post("/api/v1/spaces", headers=h, json={"name": "Ressources humaines", "kind": "equipe"}).json()
    client.put(
        f"/api/v1/spaces/{rh_space['id']}/grants",
        headers=h,
        json=[{"principal_type": "user", "principal_id": users["esi"]["id"]}],
    ).raise_for_status()
    rh = client.post(
        "/api/v1/sources",
        headers=h,
        json={
            "kind": "local_files",
            "name": "Dossier RH",
            "space_id": rh_space["id"],
            "config": {"roots": [str(rh_dir)]},
            "inherit_space_access": True,
        },
    ).json()["id"]
    client.post(f"/api/v1/sources/{rh}/sync", headers=h).raise_for_status()
    worker = Worker(state.db, state.ingestion)
    worker.run_until_idle()
    time.sleep(1.1)  # nouvelle version du fichier : date de modification différente
    policy.write_text(
        "Politique de télétravail.\nLe télétravail est autorisé trois jours par semaine.\n"
        "Le matériel informatique est fourni par l'entreprise.\n"
        "Les demandes de télétravail sont validées par le responsable d'équipe.\n"
        "Une charte d'usage doit être signée avant le premier jour de télétravail.\n",
        encoding="utf-8",
    )
    client.post(f"/api/v1/sources/{rh}/sync", headers=h).raise_for_status()
    worker.run_until_idle()

    stop = threading.Event()

    def background() -> None:  # le worker traite aussi les synchronisations lancées depuis l'interface
        while not stop.is_set():
            worker.run_until_idle()
            stop.wait(1.0)

    threading.Thread(target=background, daemon=True).start()
    args.info.write_text(
        json.dumps(
            {
                "base_url": f"http://127.0.0.1:{args.port}",
                "password": password,
                "admin": f"admin.{sfx}",
                "poste": f"poste.{sfx}",
                "alice": users["alice"]["login"],
                "alfresco_interne": interne.url,
                "mfiles": {"address": coffre.address, "username": coffre.username, "password": coffre.password},
                "chloe": users["chloe"]["login"],
                "doc_admin": users["doc"]["login"],
                "esi": users["esi"]["login"],
                "organization": "Cabinet Démo",
                "corpus": str(corpus),
                "to_rename": str(to_rename),
                "notion_root": fake_notion.pages[wiki]["url"],
                "notion_token": fake_notion.token,
                "notion_app": {"client_id": fake_notion.client_id, "client_secret": fake_notion.client_secret},
                "notion_code": fake_notion.authorize_any(),
                "slack_token": fake_slack.token,
                "smtp_port": smtp.port,
                "equipe": team_host,
                "outbox": str(outbox),
            }
        ),
        encoding="utf-8",
    )
    args.info.chmod(0o600)
    print(f"API prête sur http://127.0.0.1:{args.port} (identifiants dans {args.info})", flush=True)

    def cleanup(*_):
        stop.set()
        gateway.stdin.close()
        if state.local_ai is not None:
            state.local_ai.close()
        state.db.dispose()
        with admin.connect() as c:
            c.execute(text(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{name}'"))
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        cli.drop_run_role(args.admin_url, role)
        args.info.unlink(missing_ok=True)

    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
