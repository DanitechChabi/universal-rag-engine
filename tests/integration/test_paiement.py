# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Achat en ligne d'une licence (ADR-0079), contre une fausse boutique.

La fausse boutique signe ses licences avec le **vrai code du site** (`site/api/_boutique.js`, exécuté
par Node) : on vérifie ainsi que le produit accepte exactement ce que la boutique produit.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_api.routes import license as license_routes
from urag_core.ai import ModelRouter
from urag_core.embeddings import HashingEncoder
from urag_core.licensing import sign

from tests.integration.conftest import login, make_state

BOUTIQUE_JS = Path(__file__).resolve().parents[2] / "site" / "api" / "_boutique.js"
MDP = "mot de passe admin 2026 assez long"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")


def _signe_par_le_site(prive_pem: bytes, commande: dict, paye_le: str) -> dict:
    script = (
        f"import {{ contenuLicence, signerLicence }} from {json.dumps(BOUTIQUE_JS.as_uri())};"
        "import crypto from 'node:crypto';"
        "const c = JSON.parse(process.env.CMD);"
        "const k = crypto.createPrivateKey(process.env.PRIVE);"
        "process.stdout.write(JSON.stringify(signerLicence(contenuLicence(c, process.env.PAYE), k)));"
    )
    out = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        env={**os.environ, "CMD": json.dumps(commande), "PRIVE": prive_pem.decode(), "PAYE": paye_le},
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(out.stdout)


class FausseBoutique:
    """Imite /api/boutique, /api/achat et /api/commande du site."""

    def __init__(self, prive_pem: bytes):
        self.prive = prive_pem
        self.commandes: dict[str, dict] = {}
        self.recues: list[dict] = []
        self.falsifier = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "boutique.test"
        chemin = request.url.path
        if chemin == "/api/boutique":
            return httpx.Response(
                200,
                json={"ouvert": True, "prix_utilisateur_mois": 12000, "devise": "XOF", "durees": [1, 3, 6, 12],
                      "max_utilisateurs": 1000, "bac_a_sable": True},
            )  # fmt: skip
        corps = json.loads(request.content)
        if chemin == "/api/achat":
            self.recues.append(corps)
            cid = f"271201-{uuid.uuid4().hex[:16]}"
            self.commandes[cid] = {
                "id": cid,
                "jeton": f"jeton-{uuid.uuid4().hex}",
                "statut": "en_attente",
                "organisation": corps["organisation"],
                "utilisateurs": corps["utilisateurs"],
                "mois": corps["mois"],
                "debut_demande": corps.get("debut"),
            }
            c = self.commandes[cid]
            return httpx.Response(
                201,
                json={"commande": cid, "jeton": c["jeton"], "checkout_url": f"https://sandbox-checkout.saspay.me/{cid}",
                      "montant": 12000 * corps["utilisateurs"] * corps["mois"], "devise": "XOF"},
            )  # fmt: skip
        if chemin == "/api/commande":
            c = self.commandes.get(corps["commande"])
            if not c or c["jeton"] != corps["jeton"]:
                return httpx.Response(404, json={"erreur": "Commande introuvable."})
            vue = {"commande": c["id"], "statut": c["statut"], "licence": None, "checkout_url": None}
            if c["statut"] == "payee":
                licence = _signe_par_le_site(self.prive, c, date.today().isoformat())
                if self.falsifier:  # licence de boutique sans plafond d'utilisateurs, re-signée
                    p = {k: v for k, v in licence["payload"].items() if k != "max_users"}
                    licence = sign(p, self.prive)
                vue["licence"] = licence
            elif c["statut"] == "en_attente":
                vue["checkout_url"] = f"https://sandbox-checkout.saspay.me/{c['id']}"
            return httpx.Response(200, json=vue)
        return httpx.Response(404, json={"erreur": "?"})


def test_achat_en_ligne_puis_activation_automatique(database, tmp_path, monkeypatch):
    slug = f"pay-{uuid.uuid4().hex[:6]}"
    org_name = f"Cabinet Akpo {slug}"
    ids = bootstrap(database["admin_url"], org_name, slug, f"admin.{slug}", MDP, "Awa Sossou")
    engine = create_engine(database["admin_url"])
    state = make_state(database, tmp_path, HashingEncoder(64), ModelRouter({}, []))
    client = TestClient(create_app(state))
    admin = login(client, f"admin.{slug}", MDP)

    cle = Ed25519PrivateKey.generate()
    prive = cle.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    monkeypatch.setattr(
        state,
        "license_shop_key",
        cle.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo),
    )
    boutique = FausseBoutique(prive)
    monkeypatch.setattr(license_routes, "SHOP_TRANSPORT", httpx.MockTransport(boutique))

    # Désactivé (URAG_BOUTIQUE_URL vide) : rien n'est proposé, rien n'est envoyé.
    monkeypatch.setattr(state.settings, "boutique_url", "")
    shop = client.get("/api/v1/admin/license/shop", headers=admin).json()
    assert shop["enabled"] is False and shop["pending"] is None
    assert client.get("/api/v1/admin/license/shop/price", headers=admin).status_code == 404
    retour = "https://ragoria.client.bj/administration?onglet=licence&paiement=1"
    ordre = {"users": 3, "months": 6, "return_url": retour}
    assert client.post("/api/v1/admin/license/shop/order", headers=admin, json=ordre).status_code == 404
    assert boutique.recues == []

    monkeypatch.setattr(state.settings, "boutique_url", "https://boutique.test/")
    assert client.get("/api/v1/admin/license/shop", headers=admin).json()["enabled"] is True
    prix = client.get("/api/v1/admin/license/shop/price", headers=admin).json()
    assert prix["price_per_user_month"] == 12000 and prix["sandbox"] is True

    # Sans adresse électronique : le reçu ne pourrait être envoyé.
    r = client.post("/api/v1/admin/license/shop/order", headers=admin, json=ordre)
    assert r.status_code == 422 and r.json()["code"] == "shop.no_email"
    with engine.begin() as c:
        c.execute(text("UPDATE users SET email = 'awa@example.com' WHERE id = :u"), {"u": ids["user_id"]})
        for i in range(3):
            c.execute(
                text("INSERT INTO users (org_id, login, display_name) VALUES (:o, :l, 'x')"),
                {"o": ids["org_id"], "l": f"u{i}.{slug}"},
            )
    # 4 utilisateurs actifs : jamais moins dans la licence.
    r = client.post("/api/v1/admin/license/shop/order", headers=admin, json=ordre)
    assert r.status_code == 422 and r.json()["code"] == "license.too_few_users"

    r = client.post("/api/v1/admin/license/shop/order", headers=admin, json={**ordre, "users": 5})
    assert r.status_code == 201, r.text
    cmd = r.json()
    assert cmd["checkout_url"].startswith("https://sandbox-checkout.saspay.me/") and cmd["montant"] == 360000
    envoye = boutique.recues[-1]
    assert envoye["organisation"] == org_name and envoye["email"] == "awa@example.com"
    assert envoye["retour"] == retour and envoye["debut"] is None and envoye["origine"] == "application"
    with engine.connect() as c:
        stocke = c.execute(
            text("SELECT value::text FROM settings WHERE org_id = :o AND key = 'license.order'"), {"o": ids["org_id"]}
        ).scalar_one()
    assert boutique.commandes[cmd["commande"]]["jeton"] not in stocke, "jeton chiffré, jamais en clair"
    assert client.get("/api/v1/admin/license/shop", headers=admin).json()["pending"]["commande"] == cmd["commande"]

    # Pas encore payé.
    assert client.post("/api/v1/admin/license/shop/check", headers=admin).json()["status"] == "pending"

    # Payé : la licence signée par le code du site est vérifiée et activée toute seule.
    boutique.commandes[cmd["commande"]]["statut"] = "payee"
    fait = client.post("/api/v1/admin/license/shop/check", headers=admin).json()
    assert fait["status"] == "activated" and fait["max_users"] == 5
    lic = client.get("/api/v1/admin/license", headers=admin).json()
    assert lic["status"] == "active" and lic["license_id"] == f"RAG-{cmd['commande']}" and lic["max_users"] == 5
    fin = date.fromisoformat(lic["expires_at"][:10])
    assert fin > date.today() + timedelta(days=170)
    assert client.post("/api/v1/admin/license/shop/check", headers=admin).json()["status"] == "none"
    with engine.connect() as c:
        actions = c.execute(
            text("SELECT action, details FROM audit_log WHERE org_id = :o AND action LIKE 'license.%' ORDER BY id"),
            {"o": ids["org_id"]},
        ).all()
    assert [a.action for a in actions] == ["license.order", "license.activate"]
    assert actions[1].details["commande"] == cmd["commande"]

    # Renouvellement en avance : la période demandée commence le lendemain de l'échéance.
    r = client.post("/api/v1/admin/license/shop/order", headers=admin, json={**ordre, "users": 6, "months": 1})
    assert r.status_code == 201
    assert boutique.recues[-1]["debut"] == (fin + timedelta(days=1)).isoformat()
    # Une licence de boutique sans plafond est refusée, même bien signée.
    boutique.commandes[r.json()["commande"]]["statut"] = "payee"
    boutique.falsifier = True
    refus = client.post("/api/v1/admin/license/shop/check", headers=admin)
    assert refus.status_code == 422 and refus.json()["code"] == "license.invalid"
    assert client.get("/api/v1/admin/license", headers=admin).json()["max_users"] == 5
    # L'administrateur renonce à la commande.
    assert client.delete("/api/v1/admin/license/shop/order", headers=admin).status_code == 204
    assert client.get("/api/v1/admin/license/shop", headers=admin).json()["pending"] is None

    # La clé de la boutique ne peut pas signer une licence illimitée importée à la main.
    illimitee = sign(
        {"license_id": f"X-{slug}", "organization": org_name, "license_type": "entreprise",
         "issued_at": datetime.now(UTC).date().isoformat()},
        prive,
    )  # fmt: skip
    r = client.post("/api/v1/admin/license", headers=admin, json={"document": json.dumps(illimitee)})
    assert r.status_code == 422

    # Démonstration publique : jamais d'achat.
    monkeypatch.setattr(state.settings, "demo", True)
    assert client.get("/api/v1/admin/license/shop", headers=admin).json()["enabled"] is False
    assert client.get("/api/v1/admin/license/shop/price", headers=admin).status_code == 404
