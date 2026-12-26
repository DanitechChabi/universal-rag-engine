# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""OneDrive et SharePoint d'une personne, reliés en un clic, lecture seule (ADR-0096).

Même lecture des bibliothèques que le connecteur Microsoft 365 (ADR-0066), avec deux différences : l'accès est
**délégué** (Ragoria ne voit que ce que cette personne voit déjà) et les documents ne sont montrés qu'à elle.

- ``service = onedrive`` : son OneDrive, professionnel ou personnel (``GET /me/drive``, ``Files.Read``) ;
- ``service = sharepoint`` : les sites qu'elle suit, ceux marqués d'une étoile (``GET /me/followedSites``,
  ``Sites.Read.All`` déléguée) ; comptes professionnels seulement.

Photos et images laissées de côté : un OneDrive contient souvent toute la galerie du téléphone.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar
from urllib.parse import quote

import httpx
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    BaseConnector,
    ConnectionReport,
    ConnectorError,
    DocumentAccess,
    DocumentRef,
    ExternalPrincipalRef,
    NotFoundError,
    PrincipalInfo,
    PrincipalSnapshot,
    UnsupportedError,
    relais,
)

from . import DEFAULT_EXTENSIONS, GRAPH, Microsoft365Connector

IMAGES = (".png", ".jpg", ".jpeg")
MAX_SITES = 50


class OneDriveConnector(Microsoft365Connector):
    kind: ClassVar[str] = "onedrive"

    def __init__(self, config, secrets=None) -> None:
        BaseConnector.__init__(self, config, secrets)
        self.service = str(config.get("service") or "onedrive")
        if self.service not in ("onedrive", "sharepoint"):
            raise UnsupportedError("service inconnu (onedrive ou sharepoint)")
        self.account = str(config.get("account") or "").strip().lower()
        if not self.account:
            raise UnsupportedError("compte Microsoft manquant")
        self.extensions = tuple(
            e.lower() for e in config.get("include_extensions") or [e for e in DEFAULT_EXTENSIONS if e not in IMAGES]
        )
        self.max_bytes = int(config.get("max_bytes") or 100 * 1024 * 1024)
        self._client = None
        self._token = None
        self._drives = None

    def _access_token(self) -> str:
        return relais.token(self)

    def _request(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        r = super()._request(url, params)
        if r.status_code != 401:
            return r
        relais.token(self, stale=str(self.secrets.get("access_token")))  # révoqué avant l'heure : un seul essai
        return super()._request(url, params)

    def drives(self) -> dict[str, str]:
        if self._drives is not None:
            return self._drives
        found: dict[str, str] = {}
        if self.service == "onedrive":
            found[str(self._get(f"{GRAPH}/me/drive", {"$select": "id"})["id"])] = "OneDrive"
        else:
            for i, site in enumerate(self._pages(f"{GRAPH}/me/followedSites")):
                if i >= MAX_SITES:
                    break
                name = site.get("displayName") or site.get("name") or "Site"
                try:
                    site_drives = list(self._pages(f"{GRAPH}/sites/{quote(site['id'], safe=',')}/drives"))
                except (AccessDeniedError, NotFoundError):
                    continue  # site suivi autrefois, fermé depuis à cette personne
                for d in site_drives:
                    found[str(d["id"])] = f"{name} · {d.get('name') or 'Documents'}"
        self._drives = found
        return found

    def test_connection(self) -> ConnectionReport:
        name = "OneDrive" if self.service == "onedrive" else "SharePoint"
        try:
            drives = self.drives()
        except NotFoundError:
            return ConnectionReport(False, f"Ce compte Microsoft n'a pas de {name}", {"motif": "sans_fichiers"})
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        if not drives:
            return ConnectionReport(
                False,
                "Vous ne suivez encore aucun site : dans SharePoint, touchez l'étoile « Suivre » des sites à relier, "
                "puis recommencez",
                {"motif": "aucun_site"},
            )
        return ConnectionReport(True, f"{name} relié ({self.account}). Lecture seule.", {"bibliotheques": len(drives)})

    # ------------------------------------------------------------------ droits : cette personne, et elle seule

    def _me(self) -> ExternalPrincipalRef:
        return ExternalPrincipalRef("user", self.account)

    def list_principals(self) -> PrincipalSnapshot:
        return PrincipalSnapshot(
            (self._me(),), (), {self._me(): PrincipalInfo(self.account, self.account, self.account)}
        )

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        return [DocumentAccess(r, (AccessEntry(self._me()),), True, None, {"compte": self.account}) for r in refs]


__all__ = ["OneDriveConnector"]
