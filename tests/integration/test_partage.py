# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Partage d'un site par un lien (ADR-0101), avec un faux hébergement qui répond comme la passerelle.

Vérifié ici : page chiffrée avant l'envoi et lisible avec la seule clé du lien, aucune trace interne, ce que le lien
révèle, même adresse après une correction, règle de l'organisation, et arrêt des liens que plus aucun droit ne permet.
"""

from __future__ import annotations

import base64
import json
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import text
from urag_core import sharing
from urag_core.ai.catalog import provider_secret_purpose
from urag_core.ai.online import PROVIDER_NAME, gateway_url
from urag_worker.main import Worker

from tests.integration.test_atelier import (  # noqa: F401 - « env » et « sans_attente » sont des fixtures
    PAGE,
    SCRIPT,
    STYLE,
    _ask,
    env,
    sans_attente,
)

pytestmark = pytest.mark.integration


class Hebergement:
    """La passerelle, vue de Ragoria."""

    def __init__(self) -> None:
        self.pages: dict[str, dict] = {}
        self.calls: list[httpx.Request] = []
        self.down = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if self.down:
            raise httpx.ConnectError("réseau coupé")
        body = json.loads(request.content) if request.content else {}
        end = int((datetime.now(UTC) + timedelta(days=body.get("jours", 30))).timestamp())
        if request.method == "POST":
            rid = base64.urlsafe_b64encode(uuid.uuid4().bytes).decode()[:22]
            self.pages[rid] = {"contenu": body["contenu"], "fin": end, "gestion": f"g-{rid}"}
            return httpx.Response(201, json={"id": rid, "gestion": f"g-{rid}", "fin": end})
        page = self.pages.get(request.url.path.rsplit("/", 1)[1])
        if page is None or request.headers["x-ragoria-gestion"] != page["gestion"]:
            return httpx.Response(404, json={"error": {"message": "Lien inconnu.", "code": "inconnu"}})
        if request.method == "DELETE":
            page.update(arret=True, contenu=None)
            return httpx.Response(204)
        if page.get("arret"):
            return httpx.Response(410, json={"error": {"message": "Ce lien est arrêté.", "code": "arrete"}})
        if "contenu" in body:
            page["contenu"] = body["contenu"]
        if "jours" in body:
            page["fin"] = end
        return httpx.Response(200, json={"fin": page["fin"]})

    def ouvrir(self, url: str) -> dict:
        """Ce que fait la page de lecture : la clé du lien ouvre la page, et elle seule."""
        rid, key = re.fullmatch(r"https://ragoria-partage\.vercel\.app/([\w-]{22})#(\w+)", url).groups()
        n = 0
        for c in key:
            n = n * 58 + sharing._B58.index(c)
        raw = base64.urlsafe_b64decode(self.pages[rid]["contenu"] + "==")
        return json.loads(AESGCM(n.to_bytes(16)).decrypt(raw[:12], raw[12:], None))


@pytest.fixture
def host(env):  # noqa: F811
    host = Hebergement()
    env["state"].share_transport = httpx.MockTransport(host)
    with env["admin"].begin() as c:
        c.execute(text("DELETE FROM shared_pages"))
        c.execute(text("DELETE FROM secrets WHERE purpose LIKE 'share:%'"))
        c.execute(text("DELETE FROM settings WHERE key = 'sharing'"))
    yield host
    env["state"].share_transport = None


def _site(env, headers=None, page=PAGE, conversation=None) -> dict:  # noqa: F811
    env["coder"].play(page=page, style=STYLE, script=SCRIPT, change="Rien à changer.")
    extra = {"conversation_id": conversation} if conversation else {}
    data, _ = _ask(env, "Crée un site web sur nos contrats de maintenance", headers, **extra)
    return data["meta"]


def _url(meta) -> str:
    return f"/api/v1/conversations/{meta['conversation_id']}/messages/{meta['message_id']}/partage"


def _share(env, meta, headers=None, status=201, **body):  # noqa: F811
    r = env["client"].post(_url(meta), headers=headers or env["h"], json=body)
    assert r.status_code == status, r.text
    return r.json()


def _mine(env, headers=None) -> dict:  # noqa: F811
    return env["client"].get("/api/v1/partages", headers=headers or env["h"]).json()


def _worker(env) -> Worker:  # noqa: F811
    return Worker(env["state"].db, env["state"].ingestion, box=env["state"].secrets, share_site="https://x.exemple")


def _review(env) -> int:  # noqa: F811
    return _worker(env).review_shares(env["state"].share_transport)


def test_page_chiffree_et_lisible_avec_le_seul_lien(env, host):  # noqa: F811
    meta = _site(env)
    before = env["client"].get(_url(meta), headers=env["h"]).json()
    assert before["permis"] and before["lien"] is None and before["durees"] == [7, 30, 90, 365]
    # Ce que le lien donnera à lire, avant tout envoi.
    assert before["documents"] == [
        {"titre": "contrat-alpha", "informations": 1},
        {"titre": "contrat-beta", "informations": 1},
    ]
    assert before["a_completer"] == ["téléphone"] and before["a_verifier"] == 1
    assert not host.calls

    lien = _share(env, meta, jours=7)
    sent = host.calls[-1]
    assert str(sent.url) == f"{gateway_url()}/partages" and json.loads(sent.content)["jours"] == 7
    key = lien["url"].split("#")[1]
    for clear in (b"30 jours", b"contrat", b"Nos contrats", key.encode()):  # l'hébergement ne lit rien
        assert clear not in sent.content
    page = host.ouvrir(lien["url"])
    assert page["titre"] == "Nos contrats de maintenance" and "30 jours" in page["html"]
    for trace in ("data-source", "data-origine", "contrat-alpha", "source 1", "ragoria:"):
        assert trace not in page["html"], trace
    assert lien["etat"] == "ouvert" and lien["modifies"] == [] and lien["documents"] == 2
    assert timedelta(days=6) < datetime.fromisoformat(lien["fin"]) - datetime.now(UTC) <= timedelta(days=7)
    with env["admin"].connect() as c:
        row = c.execute(text("SELECT details FROM audit_log WHERE action = 'share.create'")).scalar_one()
        kept = c.execute(text("SELECT to_jsonb(s)::text FROM shared_pages s")).scalar_one()
    assert row["documents"] == 2 and key not in json.dumps(row) and key not in kept  # la clé n'est que chiffrée


def test_jeton_de_l_installation_joint(env, host):  # noqa: F811
    with env["admin"].begin() as c:
        pid = c.execute(
            text("""INSERT INTO ai_providers (org_id, name, kind, endpoint, locality)
                    VALUES (:o, :n, 'openai_compatible', 'https://passerelle.exemple/v1', 'external') RETURNING id"""),
            {"o": env["org"], "n": PROVIDER_NAME},
        ).scalar_one()
        n, ct = env["state"].secrets.encrypt(env["org"], provider_secret_purpose(pid), b"jeton-essai")
        sid = c.execute(
            text("""INSERT INTO secrets (org_id, purpose, key_version, nonce, ciphertext)
                    VALUES (:o, :p, 1, :n, :c) RETURNING id"""),
            {"o": env["org"], "p": provider_secret_purpose(pid), "n": n, "c": ct},
        ).scalar_one()
        c.execute(text("UPDATE ai_providers SET secret_id = :s WHERE id = :p"), {"s": sid, "p": pid})
    try:
        _share(env, _site(env))
        assert str(host.calls[-1].url) == "https://passerelle.exemple/v1/partages"
        assert host.calls[-1].headers["authorization"] == "Bearer jeton-essai"
    finally:
        with env["admin"].begin() as c:
            c.execute(text("DELETE FROM ai_providers WHERE id = :p"), {"p": pid})


def test_le_meme_lien_suit_les_corrections(env, host):  # noqa: F811
    first = _site(env)
    lien = _share(env, first)
    seen = env["client"].get(_url(first), headers=env["h"]).json()["lien"]
    assert seen["url"] == lien["url"] and seen["change"] is False
    colors = "138,98,12:20,90,160"
    assert env["client"].get(_url(first), headers=env["h"], params={"couleurs": colors}).json()["lien"]["change"]

    second = _site(
        env, page=PAGE.replace("Nos contrats</h1>", "Nos garanties</h1>"), conversation=first["conversation_id"]
    )
    seen = env["client"].get(_url(second), headers=env["h"]).json()["lien"]
    assert seen["id"] == lien["id"] and seen["change"] is True
    new = _share(env, second, lien=lien["id"], couleurs=colors)
    assert new["url"] == lien["url"] and new["fin"] == lien["fin"] and len(host.pages) == 1
    page = host.ouvrir(lien["url"])["html"]
    assert "Nos garanties" in page and "rgb(20, 90, 160)" in page
    seen = env["client"].get(_url(second), headers=env["h"], params={"couleurs": colors}).json()["lien"]
    assert seen["change"] is False
    # La durée se prolonge sans renvoyer la page.
    r = env["client"].patch(f"/api/v1/partages/{lien['id']}", headers=env["h"], json={"jours": 90})
    assert r.status_code == 200 and "contenu" not in json.loads(host.calls[-1].content)
    assert datetime.fromisoformat(r.json()["fin"]) - datetime.now(UTC) > timedelta(days=89)


def test_arret_par_la_personne_meme_sans_reseau(env, host):  # noqa: F811
    lien = _share(env, _site(env))
    host.down = True
    assert env["client"].delete(f"/api/v1/partages/{lien['id']}", headers=env["h"]).json() == {"arrete": False}
    mine = _mine(env)["liens"][0]
    assert mine["etat"] == "arret" and "url" not in mine  # demandé, pas encore confirmé
    assert _review(env) == 0
    host.down = False
    assert _review(env) == 1
    assert _mine(env)["liens"][0]["etat"] == "arrete" and next(iter(host.pages.values()))["contenu"] is None
    with env["admin"].connect() as c:
        assert c.execute(text("SELECT count(*) FROM secrets WHERE purpose LIKE 'share:%'")).scalar_one() == 0
        assert c.execute(
            text("SELECT details->>'raison' FROM audit_log WHERE action = 'share.stop' ORDER BY id DESC LIMIT 1")
        ).scalar_one() == "auteur"  # fmt: skip
    assert _review(env) == 0


def test_ferme_par_defaut_puis_ouvert_puis_resserre(env, host):  # noqa: F811
    bob, h, client = env["bob"], env["h"], env["client"]
    mine = _site(env)
    assert client.get(_url(mine), headers=bob["h"]).status_code == 404  # réponse d'une autre personne
    space = client.get("/api/v1/spaces", headers=h).json()["items"][0]["id"]
    awa = next(u["id"] for u in client.get("/api/v1/users", headers=h).json()["items"] if u["id"] != bob["id"])
    grants = [{"principal_type": "user", "principal_id": x} for x in (awa, bob["id"])]
    assert client.put(f"/api/v1/spaces/{space}/grants", headers=h, json=grants).status_code < 300
    his = _site(env, bob["h"])
    before = client.get(_url(his), headers=bob["h"]).json()
    assert before["permis"] is False and before["motif"] == "admins"
    assert _share(env, his, bob["h"], status=403)["code"] == "share.admins" and not host.calls
    assert client.get("/api/v1/admin/settings/partage", headers=bob["h"]).status_code == 403

    assert client.put("/api/v1/admin/settings/partage", headers=h, json={"qui": "tous"}).status_code == 204
    lien = _share(env, his, bob["h"])
    _share(env, mine)
    seen = client.get("/api/v1/admin/settings/partage", headers=h).json()
    assert seen["qui"] == "tous" and {x["auteur"] for x in seen["liens"]} == {"Awa", "Bob"}
    assert lien["url"].split("#")[1] not in json.dumps(seen) and "contrat-alpha" not in json.dumps(seen)
    # Bob n'arrête pas le lien d'un autre ; l'administrateur arrête le sien.
    other = next(x for x in seen["liens"] if x["auteur"] == "Awa")
    assert client.delete(f"/api/v1/partages/{other['id']}", headers=bob["h"]).status_code == 404
    # Resserrer la règle ferme aussitôt les liens qu'elle ne permet plus, et eux seuls.
    assert client.put("/api/v1/admin/settings/partage", headers=h, json={"qui": "admins"}).status_code == 204
    after = _mine(env, bob["h"])["liens"][0]
    assert after["etat"] == "arrete" and after["raison"] == "regle"
    assert _mine(env)["liens"][0]["etat"] == "ouvert"
    env["state"].settings.share_site, kept = "", env["state"].settings.share_site  # fonction éteinte à l'installation
    try:
        assert _share(env, mine, status=403)["code"] == "share.eteint"
    finally:
        env["state"].settings.share_site = kept


def test_un_lien_ne_survit_pas_aux_droits_qui_l_ont_permis(env, host):  # noqa: F811
    lien = _share(env, _site(env))
    assert _review(env) == 0
    with env["admin"].begin() as c:  # nouvelle version du contrat : le lien reste, et le signale
        doc = c.execute(
            text("SELECT id, current_version_id FROM documents WHERE title = 'contrat-beta' AND org_id = :o"),
            {"o": env["org"]},
        ).one()
        c.execute(text("UPDATE documents SET current_version_id = NULL WHERE id = :d"), {"d": doc.id})
    seen = _mine(env)["liens"][0]
    assert seen["modifies"] == ["contrat-beta"] and seen["etat"] == "ouvert" and _review(env) == 0
    with env["admin"].begin() as c:
        c.execute(
            text("UPDATE documents SET current_version_id = :v, access_keys = '{}' WHERE id = :d"),
            {"v": doc.current_version_id, "d": doc.id},
        )
        keys = c.execute(
            text("SELECT access_keys FROM documents WHERE title = 'contrat-alpha' AND org_id = :o"), {"o": env["org"]}
        ).scalar_one()
    try:
        assert _review(env) == 1
        after = _mine(env)["liens"][0]
        assert after["etat"] == "arrete" and after["raison"] == "document" and "url" not in after
        r = env["client"].patch(f"/api/v1/partages/{lien['id']}", headers=env["h"], json={"jours": 7})
        assert r.status_code == 409 and r.json()["code"] == "share.gone"
    finally:
        with env["admin"].begin() as c:
            c.execute(text("UPDATE documents SET access_keys = :k WHERE id = :d"), {"k": keys, "d": doc.id})


def test_date_de_fin_et_panne_de_l_hebergement(env, host):  # noqa: F811
    meta = _site(env)
    host.down = True
    r = _share(env, meta, status=503)
    assert r["code"] == "share.host" and "Internet" in r["title"] and _mine(env)["liens"] == []
    host.down = False
    _share(env, meta)
    with env["admin"].begin() as c:
        c.execute(text("UPDATE shared_pages SET expires_at = now() - interval '1 minute'"))
    assert _mine(env)["liens"][0]["etat"] == "fini"
    assert env["client"].get(_url(meta), headers=env["h"]).json()["lien"] is None
    assert _review(env) == 1 and _mine(env)["liens"][0]["etat"] == "fini"
    # Une réponse ordinaire ne se partage pas.
    env["usual"].play(question="Le délai du contrat Alpha est de 30 jours [1].")
    data, _ = _ask(env, "Quel est le délai de paiement du contrat Alpha ?")
    assert env["client"].get(_url(data["meta"]), headers=env["h"]).json()["code"] == "share.not_a_page"
