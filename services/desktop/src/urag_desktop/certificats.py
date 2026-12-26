# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Autorités de confiance de l'ordinateur (ADR-0114).

Une entreprise signe souvent elle-même les certificats de ses serveurs, ou fait passer le trafic par un filtre de
sécurité. Windows connaît alors son autorité, posée par l'informaticien ; le navigateur aussi. Les bibliothèques
Python et gRPC, elles, ne connaissent que leur liste publique : la GED de l'entreprise et parfois l'IA en ligne
paraissaient injoignables.

Au démarrage, Ragoria réunit dans un fichier la liste publique livrée et les autorités **racines** de Windows, moins
celles que Windows a bannies. Tous les services le lisent (``SSL_CERT_FILE``, et l'équivalent de gRPC). La
vérification reste entière : on fait confiance à ce que l'ordinateur accepte déjà, à rien de plus.
"""

from __future__ import annotations

import logging
import os
import ssl
import sys
from pathlib import Path
from typing import Any

import certifi

log = logging.getLogger("urag.desktop.certificats")

SERVER_AUTH = "1.3.6.1.5.5.7.3.1"
VARIABLES = ("SSL_CERT_FILE", "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH")


def _store(name: str) -> dict[bytes, Any]:
    """Certificats d'un magasin de Windows (ordinateur, stratégie de groupe et personne réunis)."""
    try:
        found = ssl.enum_certificates(name)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return {}
    return {der: usage for der, encoding, usage in found if encoding == "x509_asn"}


def windows_roots() -> list[bytes]:
    """Racines que Windows accepte pour reconnaître un serveur."""
    banned = _store("Disallowed")
    roots = _store("ROOT").items()
    return [der for der, usage in roots if der not in banned and (usage is True or SERVER_AUTH in usage)]


def install(folder: Path) -> int:
    """Écrit le fichier et le fait lire par tous les services. Renvoie le nombre de racines ajoutées. Un réglage
    déjà posé par l'informaticien (``SSL_CERT_FILE``) est respecté ; un échec laisse la liste publique."""
    if sys.platform != "win32" or os.environ.get("SSL_CERT_FILE"):
        return 0
    try:
        roots = windows_roots()
        text = Path(certifi.where()).read_text(encoding="ascii", errors="ignore")
        text += "\n" + "".join(ssl.DER_cert_to_PEM_cert(der) for der in roots)
        target = folder / "autorites.pem"
        draft = target.with_suffix(".tmp")
        draft.write_text(text, encoding="ascii")
        ssl.create_default_context(cafile=str(draft))  # illisible : on garde la liste publique
        os.replace(draft, target)
    except (OSError, ValueError) as e:  # ssl.SSLError est une OSError
        log.warning("autorités de Windows non reprises", extra={"cause": type(e).__name__})
        return 0
    for name in VARIABLES:
        os.environ.setdefault(name, str(target))
    log.info("autorités de Windows reprises", extra={"nombre": len(roots)})
    return len(roots)
