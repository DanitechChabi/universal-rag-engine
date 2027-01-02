# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""La licence garde l'IA en ligne après l'essai (ADR-0140).

Trois programmes se parlent ici, chacun avec son vrai code : le site signe la licence, l'application l'active puis la
présente, la passerelle la vérifie. Aucun appel réseau : le fournisseur d'IA est imité.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import uuid
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from urag_api.cli import bootstrap
from urag_api.main import create_app
from urag_core import sharing
from urag_core.ai import ModelRouter, online
from urag_core.ai.catalog import provider_secret_purpose
from urag_core.embeddings import HashingEncoder

from tests.integration.conftest import login, make_state
from tests.integration.test_paiement import _signe_par_le_site

PASSERELLE = Path(__file__).resolve().parents[2] / "services" / "gateway" / "api" / "_lib" / "passerelle.js"
MDP = "mot de passe admin 2026 assez long"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")


def _passerelle(authorization: str, cle_boutique: str, jour: date) -> dict:
    """Une question posée à la vraie passerelle, avec l'en-tête que l'application enverrait."""
    script = (
        f"import {{ completer }} from {json.dumps(PASSERELLE.as_uri())};"
        "const m = new Map();"
        "const store = { lire: async (k) => m.get(k) ?? null, ecrire: async (k, v) => (m.set(k, v), true),"
        "  ajouter: async (k) => { m.set(k, (m.get(k) || 0) + 1); return m.get(k); } };"
        "const ia = [{ nom: 'un', url: 'https://ia.exemple/v1', cle: 'IA', modele: 'm' }];"
        "const env = { PASSERELLE_SECRET: 'x'.repeat(40), ARCHIVEXA_CLE_BOUTIQUE: process.env.CLE, IA: 'k',"
        "  PASSERELLE_FOURNISSEURS: JSON.stringify(ia) };"
        "const r = await completer(new Request('https://p.exemple/v1/chat/completions', { method: 'POST',"
        "  headers: { authorization: process.env.AUTH },"
        "  body: JSON.stringify({ messages: [{ role: 'user', content: 'Quel est le loyer ?' }] }) }),"
        "  { env, store, fetchFn: async () => new Response('data: oui\\n\\n'), maintenant: Number(process.env.T) });"
        "const corps = await r.text();"
        "process.stdout.write(JSON.stringify({ statut: r.status, quota: r.headers.get('x-ragoria-quota'), corps }));"
    )
    out = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        env={
            **os.environ,
            "AUTH": authorization,
            "CLE": cle_boutique,
            "T": str((jour - date(1970, 1, 1)).days * 86400 + 43200),
        },
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(out.stdout)


@pytest.fixture
def monde(database, tmp_path, monkeypatch):
    monkeypatch.delenv("URAG_ONLINE_AI_URL", raising=False)
    slug = f"lic-{uuid.uuid4().hex[:6]}"
    nom = f"Étude « Dossou & fils » {slug}"  # accents et guillemets : la signature porte sur ces octets-là
    org = bootstrap(database["admin_url"], nom, slug, f"admin.{slug}", MDP, "Awa Sossou", online_ai=False)["org_id"]
    state = make_state(database, tmp_path, HashingEncoder(64), ModelRouter({}, []))
    cle = Ed25519PrivateKey.generate()
    state.license_shop_key = cle.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    prive = cle.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    engine = create_engine(database["admin_url"])
    with engine.begin() as c:
        online.provision(c, state.secrets, org, "essai.abc.def", online.DEFAULT_URL)
    client = TestClient(create_app(state))

    def licence(mois: int = 1, paye: date | None = None) -> str:
        commande = {
            "id": f"270101-{secrets.token_hex(8)}",
            "organisation": nom,
            "utilisateurs": 3,
            "mois": mois,
            "debut_demande": None,
        }
        return json.dumps(_signe_par_le_site(prive, commande, (paye or date.today()).isoformat()))

    def presente() -> str:
        """Ce que l'application envoie vraiment avec une question."""
        router = state.routers.get(org)
        return next(iter(router.adapters.values()))._headers()["authorization"]

    yield {
        "org": org, "state": state, "client": client, "engine": engine, "licence": licence, "presente": presente,
        "cle": state.license_shop_key.decode(), "admin": login(client, f"admin.{slug}", MDP),
    }  # fmt: skip
    engine.dispose()


def _activer(m, document: str) -> str:
    r = m["client"].post("/api/v1/admin/license", headers=m["admin"], json={"document": document})
    assert r.status_code == 201, r.text
    return r.json()["license_id"]


def test_apres_l_achat_la_question_suivante_presente_la_licence(monde):
    m, aujourdhui = monde, date.today()
    assert m["presente"]() == "Bearer essai.abc.def"  # pendant l'essai
    with m["engine"].begin() as c:  # « Tester » après la fin de l'essai : l'IA en ligne est marquée indisponible
        c.execute(text("UPDATE ai_models SET available = false WHERE org_id = :o"), {"o": m["org"]})
    _activer(m, m["licence"]())
    entete = m["presente"]()  # sans attendre, sans redémarrer
    assert entete.startswith("Bearer licence.")
    lu = _passerelle(entete, m["cle"], aujourdhui)
    assert (lu["statut"], lu["quota"]) == (200, "100"), lu
    # Une autre clé que celle de la boutique : refusée. La passerelle vérifie vraiment la signature.
    autre = Ed25519PrivateKey.generate().public_key()
    pem = autre.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    assert _passerelle(entete, pem, aujourdhui)["statut"] == 401


def test_licence_arrivee_a_sa_fin_le_dit_et_le_renouvellement_suffit(monde):
    m = monde
    _activer(m, m["licence"](paye=date.today() - timedelta(days=70)))
    lu = _passerelle(m["presente"](), m["cle"], date.today())
    assert lu["statut"] == 401 and "date de fin" in json.loads(lu["corps"])["error"]["message"], lu
    _activer(m, m["licence"](mois=6))
    assert _passerelle(m["presente"](), m["cle"], date.today())["statut"] == 200


def test_la_licence_ne_part_que_vers_la_passerelle(monde):
    m = monde
    _activer(m, m["licence"]())
    with m["engine"].begin() as c:  # un autre fournisseur en ligne, avec sa propre clé
        pid = uuid.uuid4()
        n, ct = m["state"].secrets.encrypt(m["org"], provider_secret_purpose(pid), b"cle-du-client")
        sid = c.execute(
            text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                    VALUES (:o, :p, 1, :n, :c) RETURNING id"""),
            {"o": m["org"], "p": provider_secret_purpose(pid), "n": n, "c": ct},
        ).scalar_one()
        c.execute(
            text("""INSERT INTO ai_providers (id, org_id, kind, name, endpoint, locality, secret_id, enabled) VALUES
                    (:i, :o, 'openai_compatible', 'Ailleurs', 'https://ragoria-ia.vercel.app.ailleurs.exemple/v1',
                     'external', :s, true)"""),
            {"i": pid, "o": m["org"], "s": sid},
        )
        c.execute(
            text("""INSERT INTO ai_models (org_id, provider_id, name, purpose, enabled, available)
                    VALUES (:o, :p, 'm', 'chat', true, true)"""),
            {"o": m["org"], "p": pid},
        )
    m["state"].routers.invalidate(m["org"])
    cles = {a.base_url: a._headers()["authorization"] for a in m["state"].routers.get(m["org"]).adapters.values()}
    assert cles.pop("https://ragoria-ia.vercel.app.ailleurs.exemple/v1") == "Bearer cle-du-client"
    assert [v.split(".")[0] for v in cles.values()] == ["Bearer licence"]
    # Les pages partagées par un lien suivent la même règle.
    with m["state"].db.org(m["org"]) as conn:
        assert (sharing.host_for(conn, m["org"], m["state"].secrets).token or "").startswith("licence.")


def test_une_organisation_ne_presente_pas_la_licence_d_une_autre(monde, database):
    m = monde
    _activer(m, m["licence"]())
    autre = bootstrap(database["admin_url"], "Autre", f"autre-{uuid.uuid4().hex[:6]}", f"a{uuid.uuid4().hex[:6]}",
                      MDP, "B", online_ai=False)["org_id"]  # fmt: skip
    with m["engine"].begin() as c:
        online.provision(c, m["state"].secrets, autre, "essai.autre.jeton", online.DEFAULT_URL)
    router = m["state"].routers.get(autre)
    assert next(iter(router.adapters.values()))._headers()["authorization"] == "Bearer essai.autre.jeton"


def test_cliente_avant_sa_premiere_connexion_aucun_essai_demande(monde):
    """Installée hors ligne, licence activée, puis Internet revient : la licence suffit, même si les essais du jour sont
    épuisés pour cette adresse."""
    m = monde
    with m["engine"].begin() as c:
        c.execute(text("DELETE FROM ai_providers WHERE org_id = :o"), {"o": m["org"]})
        online.mark_pending(c, m["org"])
        sienne = c.execute(
            text("SELECT value->>'installation' FROM settings WHERE org_id = :o AND key = :k"),
            {"o": m["org"], "k": online.PENDING_KEY},
        ).scalar_one()
    _activer(m, m["licence"]())
    demandes = []

    def essais_epuises(request):
        demandes.append(json.loads(request.content)["installation"])
        return httpx.Response(429, json={"error": {"message": "Trop d'essais demandés."}})

    client = httpx.Client(transport=httpx.MockTransport(essais_epuises))
    assert m["org"] in online.activate_pending(m["engine"], m["state"].secrets, client)
    assert sienne not in demandes
    m["state"].routers.invalidate(m["org"])
    assert _passerelle(m["presente"](), m["cle"], date.today())["statut"] == 200
