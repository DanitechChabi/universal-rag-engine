# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Les mêmes parcours que les autres essais, mais contre de **vrais** serveurs (ADR-0113). Rien ne tourne sans les
variables ci-dessous ; à relancer avant un essai chez quelqu'un, ou pour une version pas encore vérifiée.

- Alfresco : ``RAGORIA_ALFRESCO_URL``, ``_COMPTE``, ``_MOT_DE_PASSE``, ``_TEMOINS`` (``nom:motdepasse,…``) ;
  lecture seule.
- Nextcloud : ``RAGORIA_NEXTCLOUD_URL``, ``_COMPTE``, ``_MOT_DE_PASSE`` ; écrit un dossier « Essai Ragoria », puis
  le retire ; l'accord est donné par un vrai navigateur (``tests/e2e/approuver-nextcloud.mjs``).
- Messagerie : ``RAGORIA_IMAP_HOTE``, ``_PORT``, ``_ADRESSE``, ``_MOT_DE_PASSE`` ; boîte d'essai vide, remplie ici.

Une autorité de certification propre à l'essai se donne par ``SSL_CERT_FILE``."""

# ruff: noqa: F811 - fixture « env » importée de test_phase1
from __future__ import annotations

import imaplib
import os
import subprocess
import uuid
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
import pytest
from sqlalchemy import create_engine, text

from tests.fixtures.serveur_https import HttpsServer
from tests.integration.test_connexion_par_adresse import _discover, _titles, _user
from tests.integration.test_phase1 import env  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.mark.skipif("RAGORIA_ALFRESCO_URL" not in os.environ, reason="aucun vrai Alfresco donné")
def test_vrai_alfresco_de_bout_en_bout(env, database):
    """Tout le parcours d'un administrateur contre un vrai Alfresco, en lecture seule : adresse, compte, première
    lecture, personnes confirmées ensemble. Puis, pour chaque témoin et chaque document : ce que Ragoria ouvre est
    exactement ce que ce compte ouvre dans Alfresco. Mêmes variables que ``connectors/alfresco/test_alfresco.py``."""
    c, admin = env["client"], env["admin_a"]
    account, password = os.environ["RAGORIA_ALFRESCO_COMPTE"], os.environ["RAGORIA_ALFRESCO_MOT_DE_PASSE"]
    found = _discover(env, os.environ["RAGORIA_ALFRESCO_URL"]).json()
    assert found["kind"] == "alfresco", found
    body = {"address": found["address"], "username": account, "password": password}
    r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body)
    assert r.status_code == 200, r.text
    source = r.json()["id"]
    base = f"{found['address']}/api/-default-/public/alfresco/versions/1"
    witnesses = dict(w.split(":", 1) for w in os.environ["RAGORIA_ALFRESCO_TEMOINS"].split(","))
    with httpx.Client(auth=(account, password), timeout=30) as root:
        mails = {w: root.get(f"{base}/people/{w}").json()["entry"]["email"] for w in witnesses}
    people = {w: _user(env, w, mails[w]) for w in witnesses}
    env["worker"].run_until_idle()

    items = c.get(f"/api/v1/sources/{source}/identities", headers=admin).json()["items"]
    asked = [i["id"] for i in items if i["link"] and not i["link"]["verified"]]
    confirm = f"/api/v1/sources/{source}/principal-links/confirm"
    assert c.post(confirm, headers=admin, json={"identities": asked}).json() == {"confirmed": len(witnesses)}
    documents = c.get("/api/v1/documents", headers=admin, params={"source_id": source}).json()["items"]
    assert documents
    with create_engine(database["admin_url"]).connect() as conn:
        nodes = dict(
            conn.execute(text("SELECT id::text, external_id FROM documents WHERE source_id = :s"), {"s": source}).all()
        )
    gaps, opened = [], 0
    for name, headers in people.items():
        with httpx.Client(auth=(name.encode(), witnesses[name].encode()), timeout=30) as real:
            for d in documents:
                truth = real.get(f"{base}/nodes/{nodes[d['id']]}/content").status_code == 200
                here = c.get(f"/api/v1/documents/{d['id']}/open", headers=headers).status_code
                opened += truth
                if (here == 200) != truth:
                    gaps.append((name, d["title"], truth, here))
    assert gaps == []
    assert 0 < opened < len(people) * len(documents)  # les témoins ne lisent pas tous la même chose
    print(f"{len(documents)} documents, {len(people)} personnes : {opened} ouvertures permises, aucun écart")


@pytest.mark.skipif("RAGORIA_ALFRESCO_URL" not in os.environ, reason="aucun vrai Alfresco donné")
def test_vrai_alfresco_derriere_un_certificat_d_entreprise(env):
    """Le même serveur, ouvert en https avec un certificat signé par « l'entreprise » (ADR-0114)."""
    c, admin = env["client"], env["admin_a"]
    real = "http://{0.hostname}:{0.port}".format(urlsplit(os.environ["RAGORIA_ALFRESCO_URL"]))
    with httpx.Client(trust_env=False, timeout=60) as inner:

        def forward(r: httpx.Request) -> httpx.Response:
            headers = {k: v for k, v in r.headers.items() if k not in ("host", "accept-encoding", "content-length")}
            got = inner.request(r.method, real + r.url.raw_path.decode(), headers=headers, content=r.content)
            kept = {k: v for k, v in got.headers.items() if k not in ("content-encoding", "content-disposition")}
            return httpx.Response(got.status_code, headers=kept, content=got.content)

        with HttpsServer(forward) as server:
            seen = _discover(env, f"{server.url}/share").json()
            assert (seen["kind"], seen["reason"]) == (None, "certificate")
            trust = seen["certificate"]["fingerprint"]
            ask = {"address": server.url, "trust": trust}
            found = c.post("/api/v1/sources/discover", headers=admin, json=ask).json()
            assert found["kind"] == "alfresco", found
            body = {**ask, "username": os.environ["RAGORIA_ALFRESCO_COMPTE"],
                    "password": os.environ["RAGORIA_ALFRESCO_MOT_DE_PASSE"]}  # fmt: skip
            r = c.post("/api/v1/sources/connect/alfresco", headers=admin, json=body)
            assert r.status_code == 200, r.text
            env["worker"].run_until_idle()
            row = next(s for s in c.get("/api/v1/sources", headers=admin).json()["items"] if s["id"] == r.json()["id"])
            assert row["documents"] > 0 and row["waiting"] is None and row["errors"] == 0
            print(f"\n{found['version']} en https : {row['documents']} documents lus")


@pytest.mark.skipif("RAGORIA_NEXTCLOUD_URL" not in os.environ, reason="aucun vrai Nextcloud donné")
def test_vrai_nextcloud_de_bout_en_bout(env, database):
    """Adresse, accord donné par un navigateur dans la page Nextcloud, lecture, modification, suppression, retrait."""
    from urag_core.sources import load_source_secret

    c, admin = env["client"], env["admin_a"]
    url, account = os.environ["RAGORIA_NEXTCLOUD_URL"].rstrip("/"), os.environ["RAGORIA_NEXTCLOUD_COMPTE"]
    password = os.environ["RAGORIA_NEXTCLOUD_MOT_DE_PASSE"]
    dav = f"{url}/remote.php/dav/files/{account}"
    with httpx.Client(auth=(account, password), timeout=30) as real:
        real.delete(f"{dav}/Essai Ragoria")
        for folder in ("Essai Ragoria", "Essai Ragoria/Équipe n°1 & Cie"):
            assert real.request("MKCOL", f"{dav}/{folder}").status_code == 201
        lease = f"{dav}/Essai Ragoria/Équipe n°1 & Cie/Bail de Parakou.txt"
        assert real.put(lease, content=b"Le loyer de Parakou est de 90 000 FCFA par mois.").status_code == 201
        leave = f"{dav}/Essai Ragoria/{quote('Congés 100 %.txt')}"
        assert real.put(leave, content="Les congés de Parakou durent 30 jours.".encode()).status_code == 201

        found = _discover(env, f"{url}/index.php/apps/files/files?dir=/Essai%20Ragoria").json()
        assert (found["kind"], found["how"]) == ("webdav", "approval"), found
        flow = c.post("/api/v1/sources/connect/nextcloud/start", headers=admin, json={"address": url}).json()
        ticket = {"ticket": flow["ticket"]}
        assert c.post("/api/v1/sources/connect/nextcloud/wait", headers=admin, json=ticket).json()["state"] == "waiting"
        script = Path(__file__).resolve().parents[1] / "e2e" / "approuver-nextcloud.mjs"
        page = subprocess.run(["node", str(script), flow["login_url"], account], capture_output=True, text=True,
                              timeout=90, env={**os.environ, "NEXTCLOUD_MDP": password}, check=False)  # fmt: skip
        assert page.returncode == 0, page.stderr[-1500:]
        r = c.post("/api/v1/sources/connect/nextcloud/wait", headers=admin, json=ticket)
        assert r.status_code == 200 and r.json()["state"] == "connected", r.text
        source = r.json()["id"]

        def indexed() -> set[str]:
            wanted = {"source_id": source, "status": "indexed"}
            return {d["title"] for d in c.get("/api/v1/documents", headers=admin, params=wanted).json()["items"]}

        def lease_text() -> str:
            return str(c.post("/api/v1/search", headers=admin, json={"query": "loyer Parakou"}).json()["items"])

        env["worker"].run_until_idle()
        assert indexed() >= {"Bail de Parakou", "Congés 100 %"} and "90 000" in lease_text()
        assert "Bail de Parakou" not in _titles(env, env["bob"], "loyer Parakou")

        real.put(lease, content="Le loyer de Parakou passe à 120 000 FCFA par mois.".encode())
        assert real.delete(leave).status_code == 204
        c.post(f"/api/v1/sources/{source}/sync", headers=admin)
        env["worker"].run_until_idle()
        assert "120 000" in lease_text() and "90 000" not in lease_text()
        assert "Bail de Parakou" in indexed() and "Congés 100 %" not in indexed()

        with create_engine(database["admin_url"]).connect() as conn:
            org = conn.execute(text("SELECT org_id FROM sources WHERE id = :s"), {"s": source}).scalar_one()
        with env["state"].db.org(org) as conn:
            secret_id, config = conn.execute(
                text("SELECT secret_id, config FROM sources WHERE id = :s"), {"s": source}
            ).one()
            given = load_source_secret(conn, org, uuid.UUID(source), secret_id)
        own = (config["login"], given["password"])
        assert given["password"] != password  # Nextcloud a donné un mot de passe propre à Ragoria
        assert httpx.request("PROPFIND", dav, auth=own, headers={"Depth": "0"}).status_code == 207
        assert c.delete(f"/api/v1/sources/{source}", headers=admin).status_code == 204
        assert httpx.request("PROPFIND", dav, auth=own, headers={"Depth": "0"}).status_code == 401  # rendu
        real.delete(f"{dav}/Essai Ragoria")


@pytest.mark.skipif("RAGORIA_IMAP_HOTE" not in os.environ, reason="aucun vrai serveur de messagerie donné")
def test_vraie_messagerie_de_bout_en_bout(env):
    """Boîte d'équipe sur un vrai serveur IMAP chiffré : conversation, pièce jointe, accents, mauvais mot de passe."""
    c, admin = env["client"], env["admin_a"]
    host, port = os.environ["RAGORIA_IMAP_HOTE"], int(os.environ.get("RAGORIA_IMAP_PORT", "993"))
    address, password = os.environ["RAGORIA_IMAP_ADRESSE"], os.environ["RAGORIA_IMAP_MOT_DE_PASSE"]

    def message(subject: str, body: str, number: int, reply: int | None = None, attached: bytes | None = None) -> bytes:
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = subject, "Mairie de Ségbana <mairie@essai.test>", address
        m["Date"], m["Message-ID"] = f"Mon, 21 Dec 2026 09:{number:02}:00 +0100", f"<n{number}@essai.test>"
        if reply is not None:
            m["In-Reply-To"] = m["References"] = f"<n{reply}@essai.test>"
        m.set_content(body)
        if attached is not None:
            m.add_attachment(attached, maintype="text", subtype="plain", filename="Barème de Ségbana.txt")
        return m.as_bytes()

    with imaplib.IMAP4_SSL(host, port, timeout=20) as box:
        box.login(address, password)
        for raw in (
            message("Permis de construire à Ségbana", "Le permis de Ségbana coûte 45 000 FCFA.", 1),
            message("Re: Permis de construire à Ségbana", "Le délai de Ségbana est de 21 jours.", 2, reply=1),
            message("Barème", "Voir la pièce jointe.", 3, attached="La taxe de Ségbana est de 7 000 FCFA.".encode()),
        ):
            assert box.append("INBOX", None, None, raw)[0] == "OK"
    space = c.post("/api/v1/spaces", headers=admin, json={"name": f"Secrétariat {uuid.uuid4().hex[:6]}"}).json()["id"]
    me = c.get("/api/v1/auth/me", headers=admin).json()
    c.put(f"/api/v1/spaces/{space}/grants", headers=admin,
          json=[{"principal_type": "user", "principal_id": me["user_id"]}])  # fmt: skip
    body = {"kind": "imap", "name": "Secrétariat", "space_id": space, "inherit_space_access": True,
            "config": {"address": address, "host": host, "port": port, "days": 365},
            "credentials": {"password": "faux"}}  # fmt: skip
    source = c.post("/api/v1/sources", headers=admin, json=body).json()["id"]
    wrong = c.post(f"/api/v1/sources/{source}/test", headers=admin).json()
    assert wrong["ok"] is False and "faux" not in str(wrong)
    given = {"credentials": {"password": password}}
    assert c.put(f"/api/v1/sources/{source}/credentials", headers=admin, json=given).status_code == 204
    assert c.post(f"/api/v1/sources/{source}/test", headers=admin).json()["ok"] is True
    c.post(f"/api/v1/sources/{source}/sync", headers=admin)
    env["worker"].run_until_idle()
    r = str(c.post("/api/v1/search", headers=admin, json={"query": "Ségbana permis délai taxe"}).json()["items"])
    assert "45 000" in r and "21 jours" in r and "7 000" in r
    assert "Permis de construire à Ségbana" not in str(_titles(env, env["bob"], "permis Ségbana"))
