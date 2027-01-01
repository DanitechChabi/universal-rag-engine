# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Autorités de Windows reprises au démarrage (ADR-0114) : une racine posée par l'entreprise suffit, une racine
bannie ou réservée à un autre usage n'est jamais reprise."""

from __future__ import annotations

import os
import ssl
import sys

import httpx
import pytest
from urag_desktop import certificats

from tests.fixtures.serveur_https import HttpsServer, certificate


@pytest.fixture
def windows(monkeypatch):
    for name in certificats.VARIABLES:
        monkeypatch.setenv(name, "à effacer")  # rétabli après l'essai, même posé par install()
        monkeypatch.delenv(name)
    stores: dict[str, list] = {"ROOT": [], "Disallowed": []}
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ssl, "enum_certificates", lambda name: stores[name], raising=False)
    return stores


def _der(pair) -> bytes:
    return ssl.PEM_cert_to_DER_cert(pair[0].decode())


def test_racine_de_l_entreprise_reprise(windows, tmp_path):
    ours, banned, mail_only = certificate(), certificate(), certificate()
    windows["ROOT"] = [
        (_der(ours), "x509_asn", True),
        (_der(banned), "x509_asn", True),
        (_der(mail_only), "x509_asn", {"1.3.6.1.5.5.7.3.4"}),
        (b"liste", "pkcs_7_asn", True),
    ]
    windows["Disallowed"] = [(_der(banned), "x509_asn", True)]

    def reaches(pair) -> bool:
        with HttpsServer(lambda r: httpx.Response(200), pair) as server:
            try:
                return httpx.get(server.url).status_code == 200
            except httpx.ConnectError:
                return False

    assert reaches(ours) is False
    assert certificats.install(tmp_path) == 1
    target = str(tmp_path / "autorites.pem")
    assert [os.environ[n] for n in certificats.VARIABLES] == [target, target]
    assert (reaches(ours), reaches(banned), reaches(mail_only)) == (True, False, False)
    assert ssl.create_default_context(cafile=target).cert_store_stats()["x509_ca"] > 100  # liste publique gardée


def test_reglage_de_l_informaticien_respecte(windows, tmp_path, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "C:\\entreprise\\ca.pem")
    assert certificats.install(tmp_path) == 0
    assert os.environ["SSL_CERT_FILE"] == "C:\\entreprise\\ca.pem" and not list(tmp_path.iterdir())


def test_echec_sans_consequence(windows, tmp_path):
    windows["ROOT"] = [(_der(certificate()), "x509_asn", True)]
    assert certificats.install(tmp_path / "absent") == 0
    assert "SSL_CERT_FILE" not in os.environ
