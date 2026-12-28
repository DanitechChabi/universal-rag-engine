# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Dropbox d'une personne, relié en un clic, lecture seule (ADR-0096).

Points d'accès (documentation Dropbox API v2) : ``files/list_folder``, ``files/list_folder/continue``,
``files/get_metadata``, ``files/download``, avec les seules autorisations ``files.metadata.read`` et
``files.content.read``. Dropbox tient un journal des changements : tant que rien n'a bougé, une seule demande suffit.

Un fichier est désigné par son identifiant (``id:…``), qui ne change pas quand on le déplace ou le renomme. Les
photos sont laissées de côté : un Dropbox contient souvent toute la galerie du téléphone. Les documents ne sont
montrés qu'à la personne qui a relié son compte.
"""

from __future__ import annotations

import json
import mimetypes
import time
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

import httpx
from urag_connectors_base import (
    AccessDeniedError,
    AccessEntry,
    AuthenticationError,
    BaseConnector,
    Capabilities,
    ConnectionReport,
    ConnectorError,
    DocumentAccess,
    DocumentRef,
    ExternalPrincipalRef,
    FetchedFile,
    NotFoundError,
    PrincipalInfo,
    PrincipalSnapshot,
    SourceDocument,
    TransientError,
    UnsupportedError,
    relais,
)

API = "https://api.dropboxapi.com/2"
CONTENT = "https://content.dropboxapi.com/2"
EXTENSIONS = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".txt", ".csv", ".rtf", ".html",
              ".htm", ".md", ".eml", ".msg", ".ods", ".odp")  # fmt: skip
MAX_WAIT = 30
TRANSPORT: httpx.BaseTransport | None = None  # tests : faux Dropbox (httpx.MockTransport)
SLEEP: Any = time.sleep


class _Reset(ConnectorError):
    """Journal périmé chez Dropbox : la liste complète est reprise."""


def _time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class DropboxConnector(BaseConnector):
    kind: ClassVar[str] = "dropbox"
    capabilities: ClassVar[Capabilities] = Capabilities(incremental=False, access=True)
    economical: ClassVar[bool] = True

    def __init__(self, config, secrets=None) -> None:
        super().__init__(config, secrets)
        self.account = str(config.get("account") or "").strip().lower()
        if not self.account:
            raise UnsupportedError("compte Dropbox manquant")
        self.extensions = tuple(e.lower() for e in config.get("include_extensions") or EXTENSIONS)
        self.max_bytes = int(config.get("max_bytes") or 100 * 1024 * 1024)
        self._client: httpx.Client | None = None

    def open(self) -> None:
        if self._client is None:
            self._client = httpx.Client(timeout=90, transport=TRANSPORT, follow_redirects=False)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    # ------------------------------------------------------------------ demandes

    def _post(self, url: str, *, body: dict | None = None, arg: dict | None = None, to: Path | None = None) -> Any:
        self.open()
        assert self._client is not None
        token, renewed, waited = relais.token(self), False, 0
        while True:
            headers = {"Authorization": f"Bearer {token}"}
            if arg is not None:
                headers["Dropbox-API-Arg"] = json.dumps(arg)  # caractères non ASCII échappés, comme demandé
            try:
                with self._client.stream("POST", url, json=body, headers=headers) as r:
                    if r.status_code == 200 and to is not None:
                        return self._write(r, to)
                    r.read()
            except httpx.HTTPError as e:
                raise TransientError(f"Dropbox injoignable ({type(e).__name__})") from e
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    raise TransientError("réponse incomplète de Dropbox") from None
            if r.status_code == 401 and not renewed:
                renewed, token = True, relais.token(self, stale=token)
                continue
            asked = r.headers.get("Retry-After", "")
            if r.status_code == 429 and waited < 3 and asked.isdigit() and int(asked) <= MAX_WAIT:
                waited += 1
                SLEEP(int(asked))
                continue
            self._fail(r)

    def _write(self, r: httpx.Response, to: Path) -> int:
        written = 0
        with to.open("wb") as out:
            for chunk in r.iter_bytes():
                written += len(chunk)
                if written > self.max_bytes:
                    raise UnsupportedError("fichier trop volumineux")
                out.write(chunk)
        return written

    @staticmethod
    def _fail(r: httpx.Response) -> None:
        try:
            summary = str(r.json().get("error_summary") or "")
        except (ValueError, AttributeError):
            summary = ""
        if r.status_code == 401:
            raise AuthenticationError("accord retiré : reconnectez Dropbox")
        if r.status_code == 403:
            raise AccessDeniedError("Dropbox n'autorise pas cette lecture")
        if r.status_code == 429 or r.status_code >= 500:
            raise TransientError("Dropbox est occupé : la lecture reprendra toute seule")
        if r.status_code == 409:
            if summary.startswith("reset"):
                raise _Reset("journal Dropbox périmé")
            if "not_found" in summary:
                raise NotFoundError("fichier introuvable dans Dropbox")
            if "unsupported_file" in summary:
                raise UnsupportedError("document en ligne de Dropbox, sans fichier à télécharger")
            if "restricted_content" in summary:
                raise AccessDeniedError("fichier bloqué par Dropbox")
        raise ConnectorError(f"réponse inattendue de Dropbox ({r.status_code} {summary[:80]})".strip())

    # ------------------------------------------------------------------ documents

    ROOT: ClassVar[dict[str, Any]] = {"path": "", "recursive": True, "include_non_downloadable_files": False}

    def _wanted(self, entry: dict[str, Any]) -> bool:
        return (
            entry.get(".tag") == "file"
            and entry.get("is_downloadable", True)
            and Path(str(entry.get("name") or "")).suffix.lower() in self.extensions
        )

    @staticmethod
    def _document(entry: dict[str, Any]) -> SourceDocument:
        name, path = str(entry["name"]), str(entry.get("path_display") or "")
        folder = path.rsplit("/", 1)[0].strip("/").replace("/", " › ")
        return SourceDocument(
            ref=DocumentRef(str(entry["id"]), str(entry.get("content_hash") or entry.get("rev") or "0")),
            title=Path(name).stem,
            filename=name,
            extension=Path(name).suffix.lstrip(".").lower() or None,
            mime_type=mimetypes.guess_type(name)[0],
            size_bytes=int(entry["size"]) if entry.get("size") is not None else None,
            modified_at=_time(entry.get("client_modified") or entry.get("server_modified")),
            location=f"Dropbox › {folder}" if folder else "Dropbox",
            source_metadata={"id": entry["id"], "path": path},
        )

    def _untouched(self) -> bool:
        """Rien n'a changé depuis le dernier passage, d'après le journal de Dropbox : une seule demande suffit."""
        cursor = self.memory.get("cursor")
        if not cursor or not self.known or not all(k.healthy for k in self.known.values()):
            return False
        try:
            page = self._post(f"{API}/files/list_folder/continue", body={"cursor": cursor})
        except _Reset:
            return False
        if page.get("entries") or page.get("has_more"):
            return False
        self.memory = {"cursor": page["cursor"]}
        return True

    def list_documents(self) -> Iterator[SourceDocument]:
        if self._untouched():
            for external_id, k in self.known.items():
                yield SourceDocument(DocumentRef(external_id, k.version), "", same=True)
            return
        # Un changement, même un seul : la liste entière est reprise (2 000 fichiers par demande), car Dropbox
        # annonce une suppression par son chemin, sans dire quel fichier a disparu.
        page = self._post(f"{API}/files/list_folder", body=self.ROOT)
        while True:
            for entry in page.get("entries") or []:
                if self._wanted(entry):
                    yield self._document(entry)
            if not page.get("has_more"):
                self.memory = {"cursor": page["cursor"]}
                return
            try:
                page = self._post(f"{API}/files/list_folder/continue", body={"cursor": page["cursor"]})
            except _Reset as e:
                raise TransientError("liste Dropbox interrompue : elle sera reprise") from e

    def fetch_content(self, ref: DocumentRef, dest_dir: Path) -> FetchedFile:
        if not ref.external_id.startswith("id:"):
            raise NotFoundError(ref.external_id)
        about = self._post(f"{API}/files/get_metadata", body={"path": ref.external_id})
        if about.get(".tag") != "file":
            raise NotFoundError(ref.external_id)
        if int(about.get("size") or 0) > self.max_bytes:
            raise UnsupportedError("fichier trop volumineux")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"content{Path(str(about['name'])).suffix.lower()}"
        size = self._post(f"{CONTENT}/files/download", arg={"path": ref.external_id}, to=dest)
        return FetchedFile(dest, mimetypes.guess_type(dest.name)[0], size)

    # ------------------------------------------------------------------ essai et droits

    def test_connection(self) -> ConnectionReport:
        try:
            self._post(f"{API}/files/list_folder", body={"path": "", "limit": 1})
        except ConnectorError as e:
            return ConnectionReport(False, str(e))
        return ConnectionReport(True, f"Dropbox relié ({self.account}). Lecture seule.")

    def _me(self) -> ExternalPrincipalRef:
        return ExternalPrincipalRef("user", self.account)

    def list_principals(self) -> PrincipalSnapshot:
        return PrincipalSnapshot(
            (self._me(),), (), {self._me(): PrincipalInfo(self.account, self.account, self.account)}
        )

    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]:
        return [DocumentAccess(r, (AccessEntry(self._me()),), True, None, {"compte": self.account}) for r in refs]


__all__ = ["DropboxConnector"]
