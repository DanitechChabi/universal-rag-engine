# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Fichiers de licence signés (§17, ADR-0029) : vérification locale, refus de toute altération."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from urag_core.licensing import LicenseError, sign, state_from, verify


def _keys():
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return private, public


PAYLOAD = {
    "license_id": "URAG-TEST-1",
    "organization": "Banque A",
    "license_type": "server",
    "issued_at": "2026-11-30",
    "expires_at": "2099-12-31",
    "max_users": 30,
    "max_sources": 5,
    "features": [],
}


def test_licence_valide_et_alterations_refusees():
    private, public = _keys()
    doc = sign(PAYLOAD, private)
    assert verify(json.dumps(doc), public)["max_users"] == 30
    tampered = {**doc, "payload": {**PAYLOAD, "max_users": 3000}}
    with pytest.raises(LicenseError, match="signature invalide"):
        verify(json.dumps(tampered), public)
    with pytest.raises(LicenseError, match="signature invalide"):
        verify(json.dumps(doc), _keys()[1])  # autre éditeur
    with pytest.raises(LicenseError, match="clé publique"):
        verify(json.dumps(doc), None)
    with pytest.raises(LicenseError, match="illisible"):
        verify("pas du json", public)
    incomplete = sign({**PAYLOAD, "organization": ""}, private)
    with pytest.raises(LicenseError, match="organization"):
        verify(json.dumps(incomplete), public)


def test_etats_de_licence():
    class Row:
        def __init__(self, payload):
            self.payload = payload

    assert state_from(None).status == "unlicensed" and state_from(None).max_users is None
    assert state_from(Row(PAYLOAD)).status == "active"
    past = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    expired = state_from(Row({**PAYLOAD, "expires_at": past}))
    assert expired.status == "expired" and expired.max_users == 30  # limites gardées, rien n'est coupé
