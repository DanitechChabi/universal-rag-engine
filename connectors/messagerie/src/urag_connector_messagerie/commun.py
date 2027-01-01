# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Demandes HTTP et liste économe, communes à Outlook et à Gmail."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, ClassVar

import httpx
from urag_connector_imap.mails import MAX_ATTACHMENT, MailConnector
from urag_connectors_base import (
    AccessDeniedError,
    AuthenticationError,
    Capabilities,
    ChangeBatch,
    ConnectionReport,
    ConnectorError,
    DocumentRef,
    NotFoundError,
    SourceDocument,
    TransientError,
    UnsupportedError,
    relais,
)

TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Microsoft Graph et faux Gmail (httpx.MockTransport)
SLEEP: Any = time.sleep
WAITS = (2, 8, 20)  # demandes trop rapprochées : attentes croissantes, puis reprise à la synchronisation suivante
MAX_WAIT = 30


class OnlineMailConnector(MailConnector):
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True)
    economical: ClassVar[bool] = True
    service: ClassVar[str]  # nom montré à la personne
    origin: ClassVar[str]  # le jeton n'est jamais envoyé ailleurs

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self._client: httpx.Client | None = None

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=60, transport=TRANSPORT, follow_redirects=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    # ------------------------------------------------------------------ demandes

    def _headers(self) -> dict[str, str]:
        return {}

    def _busy(self, r: httpx.Response) -> bool:
        return r.status_code == 429

    def _send(self, url: str, params: Any = None, headers: dict[str, str] | None = None) -> httpx.Response:
        if not url.startswith(f"{self.origin}/"):
            raise ConnectorError(f"adresse hors de {self.service} refusée")
        self.open()
        assert self._client is not None
        token = relais.token(self)
        renewed = False
        waits = list(WAITS)
        while True:
            sent = {
                "Accept": "application/json",
                **self._headers(),
                **(headers or {}),
                "Authorization": f"Bearer {token}",
            }
            try:
                r = self._client.get(url, params=params, headers=sent)
            except httpx.HTTPError as e:
                raise TransientError(f"{self.service} injoignable ({type(e).__name__})") from e
            if r.status_code == 401 and not renewed:
                renewed, token = (
                    True,
                    relais.token(self, stale=token),
                )  # révoqué ou expiré avant l'heure : un seul essai
                continue
            if self._busy(r) and waits:
                asked = r.headers.get("Retry-After", "")
                pause = int(asked) if asked.isdigit() else waits[0]
                waits.pop(0)
                if pause <= MAX_WAIT:
                    SLEEP(pause)
                    continue
            return r

    def _get(self, url: str, params: Any = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
        r = self._send(url, params, headers)
        if r.status_code != 200:
            self._fail(r)
        try:
            return r.json()
        except ValueError as e:
            raise TransientError(f"réponse incomplète de {self.service}") from e

    def _fail(self, r: httpx.Response) -> None:
        if r.status_code == 401:
            raise AuthenticationError(f"accord retiré : reconnectez {self.service}")
        if r.status_code == 404:
            raise NotFoundError("message introuvable")
        if self._busy(r) or r.status_code >= 500:
            raise TransientError(f"{self.service} est occupé : la lecture reprendra toute seule")
        if r.status_code == 403:
            raise AccessDeniedError(f"{self.service} n'autorise pas la lecture de cette boîte")
        raise ConnectorError(f"réponse inattendue de {self.service} ({r.status_code})")

    @staticmethod
    def _save(content: bytes, dest: Path) -> int:
        if not content:
            raise NotFoundError("pièce jointe vide")
        if len(content) > MAX_ATTACHMENT:
            raise UnsupportedError("pièce jointe trop volumineuse")
        dest.write_bytes(content)
        return len(content)

    # ------------------------------------------------------------------ documents déjà connus

    def _index_known(self) -> dict[str, list[str]]:
        """Pièces jointes connues, rangées par conversation (``p:<conversation>:…``)."""
        index: dict[str, list[str]] = {}
        for external_id in self.known:
            if external_id.startswith("p:"):
                index.setdefault(external_id.split(":", 2)[1], []).append(external_id)
        return index

    def _healthy(self, thread_id: str, files: dict[str, list[str]]) -> bool:
        """Conversation et pièces jointes toutes lues : rien à reprendre."""
        return all(self.known[i].healthy for i in (f"c:{thread_id}", *files.get(thread_id, [])) if i in self.known)

    def _unchanged(self, thread_id: str, files: dict[str, list[str]]) -> Iterator[SourceDocument]:
        for external_id in (f"c:{thread_id}", *files.get(thread_id, [])):
            if external_id in self.known:
                yield SourceDocument(DocumentRef(external_id, self.known[external_id].version), "", same=True)

    # ------------------------------------------------------------------ essai

    def _probe(self) -> None:
        raise NotImplementedError

    def test_connection(self) -> ConnectionReport:
        try:
            self._probe()
        except NotFoundError:
            return ConnectionReport(False, f"Ce compte n'a pas de boîte {self.service}", {"motif": "sans_boite"})
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        return ConnectionReport(
            True,
            f"{self.service} relié ({self.address}), sur {self.days} jours. "
            "Lecture seule : rien n'est marqué lu, déplacé ni supprimé.",
        )

    def list_changes(self, cursor) -> ChangeBatch:
        raise UnsupportedError("liste économe : pas de journal de changements")
