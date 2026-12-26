# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Connexion M-Files en un clic (ADR-0085), sans base de données : découverte de l'extension OAuth du
coffre, échange du code avec PKCE, vérification par LogIn, puis refus attendus."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "connectors" / "mfiles"))
from fake_mfiles import IDP, VAULT, FakeMFiles  # noqa: E402

BACK = "https://ragoria.test/api/v1/sources/connect/mfiles/callback"


@pytest.fixture
def fake(monkeypatch):
    import urag_connector_mfiles as mf
    from mfiles_grpc import Config, MFilesClient

    server = FakeMFiles()
    monkeypatch.setattr(mf, "TRANSPORT", server.idp.transport())
    # Le faux serveur n'a pas de certificat : canal en clair pour le test seulement (TLS exigé ailleurs).
    monkeypatch.setattr(
        mf, "CLIENT_FACTORY", lambda cfg: MFilesClient(Config(**{**cfg.__dict__, "tls": False}), client_name="test")
    )
    yield server
    server.stop()


def test_decouverte_sans_session(fake):
    from urag_api.routes.connect import _mfiles_discover

    address, vault, settings = _mfiles_discover(fake.address, "")  # coffre trouvé par l'extension elle-même
    assert address == fake.address and vault == VAULT
    assert settings.token_endpoint == f"{IDP}/token" and "offline_access" in settings.scopes


def test_connexion_complete(fake):
    from mfiles_grpc import sso
    from urag_api.routes.connect import _challenge, _mfiles_connect

    verifier = "v" * 64
    code = fake.idp.authorize(_challenge(verifier), BACK)
    found = _mfiles_connect(fake.address, VAULT, code, BACK, verifier)
    assert found["name"] == "M-Files · Archives générales" and found["config"]["auth"] == "oauth"
    assert found["secrets"]["refresh_token"] in fake.idp.refresh_tokens
    assert "refresh_token" not in str(found["config"]) and found["config"]["username"] == "alice"
    assert sso.OAuthConfig  # réglages relus par le connecteur
    import urag_connector_mfiles as mf

    connector = mf.MFilesConnector(found["config"], found["secrets"])
    with connector:
        assert connector.test_connection().ok


def test_refus_expliques(fake):
    from urag_api.routes.connect import Refused, _challenge, _mfiles_connect, _mfiles_discover

    with pytest.raises(Refused, match="vault"):
        _mfiles_discover(fake.address, "pas-un-guid")
    with pytest.raises(Refused, match="address"):
        _mfiles_discover("adresse mal écrite", "")
    with pytest.raises(Refused, match="unreachable"):
        _mfiles_discover("127.0.0.1:1", VAULT)
    with pytest.raises(Refused, match="refused"):  # code inventé ou vérificateur PKCE faux
        _mfiles_connect(fake.address, VAULT, fake.idp.authorize(_challenge("a" * 64), BACK), BACK, "b" * 64)
    fake.idp.with_refresh_token = False
    with pytest.raises(Refused, match="offline"):
        _mfiles_connect(fake.address, VAULT, fake.idp.authorize(_challenge("c" * 64), BACK), BACK, "c" * 64)
    fake.oauth_enabled = False
    with pytest.raises(Refused, match="nooauth"):
        _mfiles_discover(fake.address, VAULT)
