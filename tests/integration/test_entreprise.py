# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
# ruff: noqa: F811 - fixture « env » réutilisée depuis le module de la phase 1
"""Entreprise (ADR-0064) : connexion unique OpenID Connect contre un faux annuaire (httpx.MockTransport) et
provisionnement SCIM 2.0 (RFC 7643, 7644)."""

from __future__ import annotations

import base64
import json
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests.integration.test_phase1 import PASSWORD, env  # noqa: F401

pytestmark = pytest.mark.integration
ISSUER = "https://idp.entreprise.example"
CLIENT_ID = "ragoria-app"


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


def _id_token(claims: dict) -> str:
    return f"{_b64({'alg': 'RS256', 'typ': 'JWT'})}.{_b64(claims)}.signature"


class FakeIdP:
    """Annuaire : découverte, point de jeton, userinfo."""

    def __init__(self) -> None:
        self.claims: dict = {}
        self.userinfo: dict | None = None
        self.discovery_issuer = ISSUER
        self.token_requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": self.discovery_issuer,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "userinfo_endpoint": f"{ISSUER}/userinfo",
                },
            )
        if request.url.path == "/token":
            self.token_requests.append(dict(httpx.QueryParams(request.content.decode())))
            return httpx.Response(200, json={"access_token": "acces", "id_token": _id_token(self.claims)})
        if request.url.path == "/userinfo":
            return httpx.Response(200, json=self.userinfo or {})
        return httpx.Response(404)


def _audit(database, org: str, action: str) -> list[dict]:
    with create_engine(database["admin_url"]).connect() as conn:
        return (
            conn.execute(
                text("SELECT details FROM audit_log WHERE org_id = :o AND action = :a ORDER BY id"),
                {"o": org, "a": action},
            )
            .scalars()
            .all()
        )


def test_connexion_unique_openid_connect(env, database):
    from urag_api.routes import oauth

    c, state = env["client"], env["state"]
    admin = env["admin_a"]
    me = c.get("/api/v1/auth/me", headers=admin).json()
    org = org_of(database, me["user_id"])
    suffix = uuid.uuid4().hex[:6]
    email = f"dana.{suffix}@entreprise.example"
    r = c.post(
        "/api/v1/users",
        headers=admin,
        json={"login": f"dana.{suffix}", "display_name": "Dana", "email": email, "password": PASSWORD},
    )
    dana = r.json()["id"]
    idp = FakeIdP()
    state.oauth_transport = httpx.MockTransport(idp.handler)
    url = "/api/v1/admin/auth/providers/oidc"
    base = {"client_id": CLIENT_ID, "issuer": ISSUER, "label": "Microsoft", "allowed_domains": ["entreprise.example"]}
    try:
        # Fermé par défaut ; émetteur https exigé ; découverte vérifiée ; création sans domaines refusée.
        items = {p["provider"]: p for p in c.get("/api/v1/admin/auth/providers", headers=admin).json()["items"]}
        assert items["oidc"]["enabled"] is False and items["oidc"]["discovered"] is False
        bad = c.post(f"{url}/discover", headers=admin, json={"issuer": "http://idp.entreprise.example"})
        assert bad.status_code == 422 and bad.json()["code"] == "sso.bad_issuer"
        idp.discovery_issuer = "https://autre.example"
        bad = c.post(f"{url}/discover", headers=admin, json={"issuer": ISSUER})
        assert bad.status_code == 422 and bad.json()["code"] == "sso.issuer_mismatch"
        idp.discovery_issuer = ISSUER
        found = c.post(f"{url}/discover", headers=admin, json={"issuer": ISSUER + "/"}).json()
        assert found["issuer"] == ISSUER and found["endpoints"]["token"] == f"{ISSUER}/token"
        assert c.post(f"{url}/discover", headers=env["bob"], json={"issuer": ISSUER}).status_code == 403
        r = c.put(url, headers=admin, json={**base, "enabled": True, "client_secret": "s3cret", "jit": True,
                                            "allowed_domains": []})  # fmt: skip
        assert r.status_code == 422 and r.json()["code"] == "sso.jit_domains"
        r = c.put(url, headers=admin, json={**base, "enabled": True, "client_secret": "s3cret"})
        assert r.status_code == 204, r.text
        items = {p["provider"]: p for p in c.get("/api/v1/admin/auth/providers", headers=admin).json()["items"]}
        assert items["oidc"] | {"redirect_uri": None} == items["oidc"] | {
            "enabled": True, "label": "Microsoft", "issuer": ISSUER, "discovered": True, "jit": False,
            "enforce": False, "has_secret": True, "redirect_uri": None,
        }  # fmt: skip
        assert items["oidc"]["redirect_uri"].endswith("/api/v1/auth/oauth/oidc/callback")

        def attempt(claims: dict, nonce: str = "nonce-1"):
            idp.claims = {"iss": ISSUER, "aud": CLIENT_ID, "exp": int(time.time()) + 300, "nonce": nonce} | claims
            s = "etat-" + uuid.uuid4().hex
            cookie = oauth._sign(
                state, {"p": "oidc", "o": org, "s": s, "n": "nonce-1", "v": "verif", "exp": int(time.time()) + 60}
            )
            browser = TestClient(c.app)
            browser.cookies.set(oauth.STATE_COOKIE, cookie, path=oauth.STATE_PATH)
            r = browser.get("/api/v1/auth/oauth/oidc/callback", params={"code": "code", "state": s},
                            follow_redirects=False)  # fmt: skip
            return browser, r.headers["location"]

        # 1. Adresse d'un compte actif : session ouverte, identité rattachée, PKCE et secret transmis.
        browser, where = attempt({"sub": f"sub-dana-{suffix}", "email": email})
        assert where == "/" and browser.get("/api/v1/auth/me").json()["user_id"] == dana
        assert (
            idp.token_requests[-1]["code_verifier"] == "verif" and idp.token_requests[-1]["client_secret"] == "s3cret"
        )
        # 2. Même identité, adresse changée dans l'annuaire : même compte (rattachement par sub).
        browser, where = attempt({"sub": f"sub-dana-{suffix}", "email": f"autre.{suffix}@entreprise.example"})
        assert where == "/" and browser.get("/api/v1/auth/me").json()["user_id"] == dana
        # 3. Jeton refusé : nonce, destinataire, émetteur, expiration.
        assert attempt({"sub": "x", "email": email}, nonce="autre")[1] == "/connexion?oauth=bad_token"
        assert attempt({"sub": "x", "email": email, "aud": "autre-app"})[1] == "/connexion?oauth=bad_token"
        assert attempt({"sub": "x", "email": email, "iss": "https://pirate.example"})[1] == "/connexion?oauth=bad_token"
        assert attempt({"sub": "x", "email": email, "exp": int(time.time()) - 3600})[1] == "/connexion?oauth=bad_token"
        # 4. Autre identité du même annuaire avec l'adresse de Dana : refus (adresse réattribuée).
        assert attempt({"sub": f"intrus-{suffix}", "email": email})[1] == "/connexion?oauth=conflict"
        # 5. Adresse non vérifiée ; domaine hors liste ; personne inconnue sans création automatique.
        assert attempt({"sub": "y", "email": email, "email_verified": False})[1] == "/connexion?oauth=unverified"
        assert attempt({"sub": "y", "email": "eve@ailleurs.example"})[1] == "/connexion?oauth=domain"
        newcomer = f"nouveau.{suffix}@entreprise.example"
        assert attempt({"sub": f"sub-new-{suffix}", "email": newcomer})[1] == "/connexion?oauth=no_account"
        # 6. Création à la première connexion : rôle utilisateur, sans mot de passe ; adresse lue par userinfo.
        assert c.put(url, headers=admin, json={**base, "enabled": True, "jit": True}).status_code == 204
        idp.userinfo = {"sub": f"sub-new-{suffix}", "email": newcomer, "name": "Nouvelle Recrue"}
        browser, where = attempt({"sub": f"sub-new-{suffix}"})
        assert where == "/"
        profile = browser.get("/api/v1/auth/me").json()
        assert profile["roles"] == ["user"] and profile["display_name"] == "Nouvelle Recrue"
        r = c.post("/api/v1/auth/login", json={"login": newcomer, "password": PASSWORD})
        assert r.status_code == 401  # aucun mot de passe
        listed = {u["login"]: u for u in c.get("/api/v1/users", headers=admin).json()["items"]}
        assert listed[newcomer]["sso"] is True and listed[newcomer]["managed_by"] is None  # badge « SSO »
        assert listed[me["login"]]["sso"] is False
        # userinfo d'une autre personne : refus.
        idp.userinfo = {"sub": "quelqu-un-d-autre", "email": newcomer}
        assert attempt({"sub": f"sub-other-{suffix}"})[1] == "/connexion?oauth=bad_token"
        idp.userinfo = None
        # 7. SSO obligatoire : mot de passe refusé aux utilisateurs, gardé pour les administrateurs.
        assert c.put(url, headers=admin, json={**base, "enabled": True, "enforce": True}).status_code == 204
        r = c.post("/api/v1/auth/login", json={"login": f"dana.{suffix}", "password": PASSWORD})
        assert r.status_code == 403 and r.json()["code"] == "auth.sso_required"
        assert c.post("/api/v1/auth/login", json={"login": me["login"], "password": PASSWORD}).status_code == 200
        r = c.post("/api/v1/auth/login", json={"login": f"dana.{suffix}", "password": "mauvais"})
        assert r.status_code == 401  # mauvais mot de passe : réponse habituelle, rien de plus révélé
        # 8. Compte désactivé : l'identité rattachée n'ouvre plus rien.
        assert c.patch(f"/api/v1/users/{dana}", headers=admin, json={"status": "disabled"}).status_code == 204
        assert attempt({"sub": f"sub-dana-{suffix}", "email": email})[1] == "/connexion?oauth=no_account"
    finally:
        state.oauth_transport = None
        c.put(url, headers=admin, json={**base, "enabled": False})
    motifs = {d.get("motif") for d in _audit(database, org, "auth.login") if d.get("methode") == "sso"}
    assert {"bad_token", "conflict", "unverified", "domain", "no_account"} <= motifs
    created = [d for d in _audit(database, org, "user.create") if d.get("methode") == "sso"]
    assert created and created[-1]["roles"] == ["user"]
    assert any(d.get("motif") == "sso_required" for d in _audit(database, org, "auth.login"))


def _scim(c, token: str | None, method: str, path: str, body: dict | None = None, **params):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return c.request(method, f"/api/v1/scim/v2{path}", headers=headers, json=body, params=params or None)


def test_provisionnement_scim(env, database):
    c = env["client"]
    admin = env["admin_a"]
    org = org_of(database, c.get("/api/v1/auth/me", headers=admin).json()["user_id"])
    suffix = uuid.uuid4().hex[:6]

    # Désactivé tant qu'aucun jeton n'existe ; jeton réservé à l'administrateur, montré une fois.
    assert c.get("/api/v1/admin/scim", headers=admin).json()["enabled"] is False
    r = _scim(c, None, "GET", "/Users")
    assert r.status_code == 401 and r.headers["content-type"].startswith("application/scim+json")
    assert r.json()["schemas"] == ["urn:ietf:params:scim:api:messages:2.0:Error"]
    assert c.post("/api/v1/admin/scim/token", headers=env["bob"]).status_code == 403
    created = c.post("/api/v1/admin/scim/token", headers=admin).json()
    token = created["token"]
    status = c.get("/api/v1/admin/scim", headers=admin).json()
    assert status["enabled"] and status["token"]["prefix"] == token[:12] and token not in json.dumps(status)
    assert status["base_url"].endswith("/api/v1/scim/v2")
    with create_engine(database["admin_url"]).connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM scim_tokens WHERE org_id = :o"), {"o": org}).scalars().all()
    assert token.encode() not in b"".join(stored)  # seul le hachage est gardé
    assert _scim(c, "scim_faux", "GET", "/Users").status_code == 401

    config = _scim(c, token, "GET", "/ServiceProviderConfig").json()
    assert config["patch"]["supported"] is True and config["bulk"]["supported"] is False
    assert {x["id"] for x in _scim(c, token, "GET", "/ResourceTypes").json()["Resources"]} == {"User", "Group"}

    # Création : rôle « utilisateur », sans mot de passe ; doublon refusé.
    user = {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
        "userName": f"fatou.{suffix}@entreprise.example",
        "externalId": f"ext-{suffix}",
        "name": {"givenName": "Fatou", "familyName": "Diallo"},
        "emails": [{"value": f"fatou.{suffix}@entreprise.example", "type": "work", "primary": True}],
        "active": True,
    }
    r = _scim(c, token, "POST", "/Users", user)
    assert r.status_code == 201, r.text
    fatou = r.json()
    assert fatou["displayName"] == "Fatou Diallo" and r.headers["location"].endswith(f"/Users/{fatou['id']}")
    dup = _scim(c, token, "POST", "/Users", user)
    assert dup.status_code == 409 and dup.json()["scimType"] == "uniqueness"
    assert c.post("/api/v1/auth/login", json={"login": user["userName"], "password": PASSWORD}).status_code == 401
    with create_engine(database["admin_url"]).connect() as conn:
        roles = conn.execute(text("SELECT role::text FROM user_roles WHERE user_id = :u"), {"u": fatou["id"]}).scalars()
        assert list(roles) == ["user"]
    listed = {u["id"]: u for u in c.get("/api/v1/users", headers=admin).json()["items"]}
    assert listed[fatou["id"]]["managed_by"] == "scim"  # badge « Annuaire »

    # Filtres pris en charge ; les autres refusés.
    found = _scim(c, token, "GET", "/Users", filter=f'userName eq "{user["userName"].upper()}"').json()
    assert found["totalResults"] == 1 and found["Resources"][0]["id"] == fatou["id"]
    assert _scim(c, token, "GET", "/Users", filter=f'externalId eq "ext-{suffix}"').json()["totalResults"] == 1
    bad = _scim(c, token, "GET", "/Users", filter='title co "x"')
    assert bad.status_code == 400 and bad.json()["scimType"] == "invalidFilter"

    # PATCH à la manière d'Entra ID (« Replace », booléen en texte), puis objet sans chemin (Okta).
    session = c.post("/api/v1/auth/login", json={"login": env_login(database, env["bob_id"]), "password": PASSWORD})
    assert session.status_code == 200
    ops = {"schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
           "Operations": [{"op": "Replace", "path": "active", "value": "False"}]}  # fmt: skip
    r = _scim(c, token, "PATCH", f"/Users/{env['bob_id']}", ops)
    assert r.status_code == 200 and r.json()["active"] is False
    assert c.get("/api/v1/auth/me", headers=env["bob"]).status_code == 401  # sessions révoquées
    ops = {"Operations": [{"op": "replace", "value": {"displayName": "Bob Martin", "active": True}}]}
    r = _scim(c, token, "PATCH", f"/Users/{env['bob_id']}", ops)
    assert r.json()["displayName"] == "Bob Martin" and r.json()["active"] is True
    r = _scim(c, token, "PUT", f"/Users/{fatou['id']}", {**user, "displayName": "Fatou D.", "emails": []})
    assert r.json()["displayName"] == "Fatou D." and r.json()["emails"] == []

    # Jamais le dernier administrateur actif.
    admin_id = c.get("/api/v1/auth/me", headers=admin).json()["user_id"]
    ops = {"Operations": [{"op": "replace", "path": "active", "value": False}]}
    r = _scim(c, token, "PATCH", f"/Users/{admin_id}", ops)
    assert r.status_code == 409 and r.json()["scimType"] == "mutability"
    assert _scim(c, token, "DELETE", f"/Users/{admin_id}").status_code == 409

    # Groupes : création avec membres, ajout et retrait (formes d'Entra ID), membres omis sur demande.
    r = _scim(c, token, "POST", "/Groups", {"displayName": f"Finance {suffix}", "members": [{"value": fatou["id"]}]})
    assert r.status_code == 201, r.text
    group = r.json()
    assert [m["value"] for m in group["members"]] == [fatou["id"]]
    ops = {
        "Operations": [
            {"op": "Add", "path": "members", "value": [{"value": env["bob_id"]}, {"value": str(uuid.uuid4())}]}
        ]
    }
    assert len(_scim(c, token, "PATCH", f"/Groups/{group['id']}", ops).json()["members"]) == 2
    ops = {"Operations": [{"op": "Remove", "path": f'members[value eq "{fatou["id"]}"]'}]}
    assert [m["value"] for m in _scim(c, token, "PATCH", f"/Groups/{group['id']}", ops).json()["members"]] == [
        env["bob_id"]
    ]
    listed = _scim(
        c, token, "GET", "/Groups", filter=f'displayName eq "Finance {suffix}"', excludedAttributes="members"
    )
    assert listed.json()["totalResults"] == 1 and "members" not in listed.json()["Resources"][0]
    # Un groupe créé dans Ragoria n'est visible de SCIM qu'une fois réclamé par un POST du même nom.
    local = c.post("/api/v1/groups", headers=admin, json={"name": f"Juridique {suffix}"}).json()["id"]
    assert _scim(c, token, "GET", f"/Groups/{local}").status_code == 404
    r = _scim(c, token, "POST", "/Groups", {"displayName": f"Juridique {suffix}"})
    assert r.status_code == 201 and r.json()["id"] == local
    managed = {g["id"]: g["managed_by"] for g in c.get("/api/v1/groups", headers=admin).json()["items"]}
    assert managed[local] == "scim"
    # Suppression : le groupe et les accès qu'il donnait disparaissent.
    grants = [{"principal_type": "group", "principal_id": group["id"]}]
    assert c.put(f"/api/v1/spaces/{env['space']}/grants", headers=admin, json=grants).status_code == 200
    assert _scim(c, token, "DELETE", f"/Groups/{group['id']}").status_code == 204
    with create_engine(database["admin_url"]).connect() as conn:
        left = conn.execute(text("SELECT count(*) FROM space_grants WHERE principal_id = :g"), {"g": group["id"]})
        assert left.scalar_one() == 0

    # Retrait d'un utilisateur : désactivé, invisible de SCIM ; un nouveau POST le réactive (même compte).
    assert _scim(c, token, "DELETE", f"/Users/{fatou['id']}").status_code == 204
    assert _scim(c, token, "GET", f"/Users/{fatou['id']}").status_code == 404
    with create_engine(database["admin_url"]).connect() as conn:
        row = conn.execute(
            text("SELECT status::text, deprovisioned_at IS NOT NULL FROM users WHERE id = :u"), {"u": fatou["id"]}
        ).one()
    assert tuple(row) == ("disabled", True)
    again = _scim(c, token, "POST", "/Users", user)
    assert again.status_code == 201 and again.json()["id"] == fatou["id"] and again.json()["active"] is True

    # Isolation : un compte d'une autre organisation n'existe pas pour ce jeton.
    other = c.get("/api/v1/auth/me", headers=env["admin_b"]).json()["user_id"]
    assert _scim(c, token, "GET", f"/Users/{other}").status_code == 404

    # Traçage sans le jeton ; révocation immédiate.
    actions = {a for a in ("scim.user.create", "scim.user.disable", "scim.user.update", "scim.user.delete",
                           "scim.group.create", "scim.group.update", "scim.group.delete", "scim.token.create")
               if _audit(database, org, a)}  # fmt: skip
    assert len(actions) == 8
    with create_engine(database["admin_url"]).connect() as conn:
        dump = json.dumps(
            conn.execute(text("SELECT details FROM audit_log WHERE org_id = :o"), {"o": org}).scalars().all()
        )
    assert token not in dump
    assert c.delete("/api/v1/admin/scim/token", headers=admin).status_code == 204
    assert _scim(c, token, "GET", "/Users").status_code == 401


def env_login(database, user_id: str) -> str:
    with create_engine(database["admin_url"]).connect() as conn:
        return conn.execute(text("SELECT login FROM users WHERE id = :u"), {"u": user_id}).scalar_one()


def org_of(database, user_id: str) -> str:
    with create_engine(database["admin_url"]).connect() as conn:
        return str(conn.execute(text("SELECT org_id FROM users WHERE id = :u"), {"u": user_id}).scalar_one())
