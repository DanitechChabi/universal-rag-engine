# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connexion unique OpenID Connect (ADR-0064) : contrôles sans réseau ni base."""

import base64
import json

import pytest
from urag_core.sso import (
    SsoError,
    check_claims,
    check_discovery,
    id_token_claims,
    normalize_issuer,
    person_from,
)

ISSUER = "https://login.exemple/tenant/v2.0"


def _token(claims: dict) -> str:
    part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"e30.{part}.sig"


def _code(fn, *args) -> str:
    with pytest.raises(SsoError) as e:
        fn(*args)
    return e.value.code


def test_emetteur():
    assert normalize_issuer(" https://login.exemple/tenant/v2.0/ ") == ISSUER
    for bad in ("http://login.exemple", "https://", "https://x.exemple/?a=1", "login.exemple"):
        assert _code(normalize_issuer, bad) == "bad_issuer"


def test_decouverte():
    doc = {"issuer": ISSUER, "authorization_endpoint": "https://login.exemple/a",
           "token_endpoint": "https://login.exemple/t", "userinfo_endpoint": "http://login.exemple/u"}  # fmt: skip
    assert check_discovery(ISSUER, doc) == {
        "authorization": "https://login.exemple/a",
        "token": "https://login.exemple/t",
    }
    assert _code(check_discovery, ISSUER, {**doc, "issuer": "https://autre.exemple"}) == "issuer_mismatch"
    assert _code(check_discovery, ISSUER, {**doc, "token_endpoint": "http://login.exemple/t"}) == "bad_discovery"


def test_jeton_d_identite():
    now = 1_800_000_000
    ok = {"iss": ISSUER, "aud": "app", "exp": now + 60, "nonce": "n", "sub": "s"}
    assert id_token_claims(_token(ok)) == ok
    check_claims(ok, ISSUER, "app", "n", now)
    check_claims({**ok, "aud": ["app", "autre"], "azp": "app"}, ISSUER, "app", "n", now)
    for bad in ({"iss": "https://pirate"}, {"aud": "autre"}, {"aud": ["app", "autre"]}, {"exp": now - 600},
                {"nonce": "x"}, {"sub": ""}):  # fmt: skip
        assert _code(check_claims, {**ok, **bad}, ISSUER, "app", "n", now) == "bad_token"
    assert _code(id_token_claims, "pas-un-jwt") == "bad_token"


def test_personne():
    claims = {"sub": "s", "email": "Dana@Exemple.org", "given_name": "Dana", "family_name": "K"}
    assert person_from(claims) == person_from(claims)
    p = person_from(claims)
    assert (p.subject, p.email, p.name) == ("s", "dana@exemple.org", "Dana K")
    assert _code(person_from, {**claims, "email_verified": "false"}) == "unverified"
    assert person_from({"sub": "s"}, {"sub": "s", "email": "a@b.org"}).email == "a@b.org"
    assert _code(person_from, {"sub": "s"}, {"sub": "autre", "email": "a@b.org"}) == "bad_token"
