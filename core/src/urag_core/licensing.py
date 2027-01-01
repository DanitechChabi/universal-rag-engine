# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Licences signées et activation hors ligne (cahier des charges §17, ADR-0029).

Un fichier de licence est un JSON ``{"payload": {...}, "signature": "<base64>"}`` : la signature
Ed25519 de l'éditeur porte sur le contenu canonique (clés triées, sans espaces, UTF-8). Il est
vérifié **localement** avec la clé publique de l'éditeur, livrée avec le produit : aucun serveur
de licence n'est contacté, une installation isolée s'active donc hors ligne, et une coupure réseau
ne peut jamais la rendre inutilisable (§17.2).

Sans licence, l'installation est signalée « non activée » aux administrateurs, sans limite
technique (développement, essai, ou licence pas encore reçue). Avec une licence, ses limites
(utilisateurs actifs, sources) s'appliquent aux **ajouts** ; une licence expirée est signalée et
garde ses limites. Rien ne coupe jamais les réponses (§17.2).
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

PUBLIC_KEY_FILE = Path(__file__).with_name("licence_editeur.pub")
# Clé de la boutique Archivexa (ADR-0079) : ne signe que des licences bornées (type server, échéance et
# nombre d'utilisateurs obligatoires, issuer « boutique »), vendues en ligne.
SHOP_KEY_FILE = Path(__file__).with_name("licence_boutique.pub")
REQUIRED = ("license_id", "organization", "license_type", "issued_at")
TYPES = ("desktop", "server", "entreprise", "evaluation")


class LicenseError(ValueError):
    pass


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def vendor_public_key() -> bytes | None:
    """Clé publique de l'éditeur (PEM) livrée avec le produit ; absente : aucune licence acceptée."""
    return PUBLIC_KEY_FILE.read_bytes() if PUBLIC_KEY_FILE.is_file() else None


def shop_public_key() -> bytes | None:
    return SHOP_KEY_FILE.read_bytes() if SHOP_KEY_FILE.is_file() else None


def verify(document: bytes | str, public_key_pem: bytes | None, shop_key_pem: bytes | None = None) -> dict:
    """Contenu de la licence si la signature est valide et les champs cohérents ; sinon LicenseError.

    Signée par l'éditeur : tout type de licence. Signée par la boutique (ADR-0079) : licence bornée
    seulement, pour qu'une fuite de cette clé ne permette pas de fabriquer une licence illimitée.
    """
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    if not public_key_pem and not shop_key_pem:
        raise LicenseError("clé publique de l'éditeur absente de cette installation : licence invérifiable")
    try:
        data = json.loads(document)
        payload, signature = data["payload"], base64.b64decode(data["signature"], validate=True)
    except (ValueError, KeyError, TypeError) as e:
        raise LicenseError("fichier de licence illisible") from e
    if not isinstance(payload, dict):
        raise LicenseError("fichier de licence illisible")
    signer = None
    for name, key in (("editeur", public_key_pem), ("boutique", shop_key_pem)):
        if not key:
            continue
        try:
            load_pem_public_key(key).verify(signature, canonical(payload))
            signer = name
            break
        except InvalidSignature:
            continue
    if signer is None:
        raise LicenseError("signature invalide : fichier modifié ou non émis par l'éditeur")
    if signer == "boutique" and not (
        payload.get("issuer") == "boutique"
        and payload.get("license_type") == "server"
        and isinstance(payload.get("max_users"), int)
        and payload.get("expires_at")
    ):
        raise LicenseError("licence de la boutique hors des limites permises (échéance et utilisateurs obligatoires)")
    missing = [k for k in REQUIRED if not payload.get(k)]
    if missing:
        raise LicenseError(f"champs manquants : {', '.join(missing)}")
    if payload["license_type"] not in TYPES:
        raise LicenseError(f"type de licence inconnu : {payload['license_type']}")
    for key in ("max_users", "max_sources"):
        if payload.get(key) is not None and (not isinstance(payload[key], int) or payload[key] < 1):
            raise LicenseError(f"{key} invalide")
    if payload.get("expires_at"):
        date.fromisoformat(payload["expires_at"])
    return payload


@dataclass(frozen=True)
class LicenseState:
    status: str  # active | expired | unlicensed
    max_users: int | None
    max_sources: int | None
    license_id: str | None = None
    license_type: str | None = None
    organization: str | None = None
    expires_at: str | None = None
    features: list[str] = field(default_factory=list)


def state_from(row) -> LicenseState:
    """État à partir de la licence active enregistrée (ou de son absence)."""
    if row is None:
        return LicenseState("unlicensed", None, None)
    payload = row.payload
    expires = payload.get("expires_at")
    expired = bool(expires and date.fromisoformat(expires) < datetime.now(UTC).date())
    return LicenseState(
        "expired" if expired else "active",
        payload.get("max_users"),
        payload.get("max_sources"),
        payload["license_id"],
        payload["license_type"],
        payload["organization"],
        expires,
        list(payload.get("features") or []),
    )


def sign(payload: dict, private_key_pem: bytes) -> dict:
    """Outil de l'éditeur (tools/licences_editeur.py) et tests : jamais utilisé par le produit."""
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    key = load_pem_private_key(private_key_pem, password=None)
    return {"payload": payload, "signature": base64.b64encode(key.sign(canonical(payload))).decode()}
