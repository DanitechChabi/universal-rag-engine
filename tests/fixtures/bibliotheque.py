# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Petite bibliothèque d'essai (ADR-0106) : trois textes courts, un catalogue et un dépôt simulé. Rien ne sort."""

from __future__ import annotations

import hashlib
from urllib.parse import unquote

import httpx

FILES = {
    "Guide des congés.txt": "Le salarié a droit à deux jours ouvrables de congé par mois de service effectif.".encode(),
    "Coopératives.txt": "La société coopérative simplifiée est constituée entre cinq personnes au minimum.".encode(),
    "Étude longue.txt": "\n\n".join(
        f"Paragraphe {i} : la monnaie commune circule partout." for i in range(60)
    ).encode(),
}


def catalogue(version: int = 1, **replaced) -> dict:
    return {
        "version": version,
        "depot": "https://depot.exemple/documents/",
        "themes": [{"id": "travail", "nom": "Travail"}, {"id": "entreprise", "nom": "Entreprise"}],
        "documents": [
            {
                "fichier": name, "theme": "travail" if "congés" in name else "entreprise", "editeur": "Éditeur public",
                "source": "https://exemple.bj/texte", "annee": "2020", "licence": "Texte officiel", "modification": "",
                "pages": 1, "octets": len(body), "sha256": replaced.get(name, hashlib.sha256(body).hexdigest()),
                "questions": [{"texte": f"Question sur {name} ?", "lieu": "page 1"}],
            }
            for name, body in FILES.items()
        ],
    }  # fmt: skip


def depot(state: dict) -> httpx.MockTransport:
    """Dépôt public simulé. ``state`` : ``files`` servis, ``down`` (noms coupés), ``asked`` (demandes dans l'ordre)."""

    def serve(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "depot.exemple" and request.headers["user-agent"] == "Ragoria"
        name = unquote(request.url.path).removeprefix("/documents/")
        state["asked"].append(name)
        if name in state["down"]:
            raise httpx.ConnectError("réseau coupé")
        return httpx.Response(200, content=state["files"][name]) if name in state["files"] else httpx.Response(404)

    return httpx.MockTransport(serve)
