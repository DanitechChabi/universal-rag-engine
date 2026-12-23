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

import ipaddress
import re
import socket
from typing import Any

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
