# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Adresses saisies par une personne : jamais un moyen d'atteindre le réseau interne du serveur (ADR-0092).

Une boîte mail ou un Nextcloud personnel se connecte avec un nom de serveur **tapé par l'utilisateur**.
Sur un serveur partagé, un nom qui désigne ``127.0.0.1``, ``10.0.0.5`` ou l'adresse de métadonnées d'un
hébergeur permettrait de sonder ce qui n'est joignable que de l'intérieur. Règle : le nom est résolu une
fois, **toutes** ses adresses doivent être publiques, et la connexion se fait vers l'adresse contrôlée
(pas de seconde résolution, donc pas de changement d'adresse entre le contrôle et l'usage).

Le contrôle est demandé par le cœur (``public_only`` dans la configuration, posé par l'API pour les
connecteurs personnels d'un serveur). L'application de bureau et un administrateur peuvent, eux, viser
leur propre réseau local.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from typing import Any

import httpx

from . import AccessDeniedError, TransientError

HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
RESOLVE: Any = socket.getaddrinfo  # remplacé dans les tests


def is_hostname(value: str) -> bool:
    return bool(HOSTNAME.match(value))


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address.partition("%")[0])
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return ip.is_global and not ip.is_multicast


# Adresses de métadonnées d'hébergeurs qui ne sont pas de liaison locale (169.254.169.254 l'est déjà).
METADATA = frozenset({"fd00:ec2::254", "100.100.100.200", "168.63.129.16"})


def inside(host: str, port: int) -> bool:
    """Adresse donnée par un **administrateur** : son réseau local est permis, l'adresse de métadonnées d'un
    hébergeur jamais. Vrai si le nom mène au réseau interne, seul cas où l'absence de chiffrement s'accepte."""
    ip = ipaddress.ip_address(resolve(host, port, public_only=False).partition("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified or str(ip) in METADATA:
        raise AccessDeniedError(f"adresse refusée : {host}")
    return not ip.is_global


def resolve(host: str, port: int, *, public_only: bool) -> str:
    """Adresse IP à joindre. ``AccessDeniedError`` si le nom mène au réseau interne."""
    try:
        found = [str(info[4][0]) for info in RESOLVE(host, port, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError) as e:
        raise TransientError(f"serveur introuvable : {host}") from e
    if not found:
        raise TransientError(f"serveur introuvable : {host}")
    if public_only and not all(_public(a) for a in found):
        raise AccessDeniedError(f"adresse interne refusée : {host}")
    return found[0]


# ------------------------------------------------------------------ certificats d'entreprise (ADR-0114)
#
# Un serveur interne présente souvent un certificat signé par l'entreprise elle-même. Vérification jamais
# désactivée : la personne voit ce certificat, et si elle l'accepte, **lui seul** est accepté ensuite, à cette adresse.

NO_CHECK_TIME = 0x200000  # X509_V_FLAG_NO_CHECK_TIME : absent du module ssl
_WHY = {10: "expired", 62: "name", 64: "name"}  # codes X509_V_ERR_* d'OpenSSL ; les autres : autorité inconnue


@dataclass(frozen=True)
class Doubtful:
    """Certificat présenté par un serveur et refusé par la vérification ordinaire."""

    pem: str
    fingerprint: str  # SHA-256, hexadécimal
    why: str  # "unknown" (autorité inconnue), "name" (autre nom), "expired"


def _shake(address: str, host: str, port: int, context: ssl.SSLContext, timeout: float) -> bytes:
    with (
        socket.create_connection((address, port), timeout=timeout) as raw,
        context.wrap_socket(raw, server_hostname=host) as tls,
    ):
        return tls.getpeercert(binary_form=True) or b""


def doubtful(host: str, port: int, timeout: float = 4) -> Doubtful | None:
    """``None`` si le certificat est reconnu, ou si aucun serveur chiffré ne répond. Rien n'est envoyé au serveur."""
    address = resolve(host, port, public_only=False)
    try:
        _shake(address, host, port, httpx.create_ssl_context(), timeout)
        return None
    except ssl.SSLCertVerificationError as e:
        why = _WHY.get(e.verify_code, "unknown")
    except (OSError, ValueError):
        return None
    look = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # sert à lire le certificat, jamais à échanger des données
    look.check_hostname = False
    look.verify_mode = ssl.CERT_NONE
    try:
        der = _shake(address, host, port, look, timeout)
    except (OSError, ValueError):
        return None
    return Doubtful(ssl.DER_cert_to_PEM_cert(der), hashlib.sha256(der).hexdigest(), why) if der else None


def trust(certificate: str = "") -> ssl.SSLContext | bool:
    """Valeur ``verify`` de httpx. Avec un certificat accepté : lui et aucun autre, même d'une autorité connue. Le nom
    et la date ne sont plus regardés, puisque c'est exactement ce certificat que la personne a vu et accepté."""
    if not certificate:
        return True
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.load_verify_locations(cadata=certificate)
    context.verify_flags = ssl.VerifyFlags(ssl.VERIFY_X509_PARTIAL_CHAIN | NO_CHECK_TIME)
    return context


def certificate_refused(e: BaseException) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(e)


CERTIFICATE_CHANGED = (
    "le certificat de {host} n'est pas reconnu, ou il a changé : collez de nouveau son adresse dans "
    "« Connecteurs » pour le vérifier"
)
