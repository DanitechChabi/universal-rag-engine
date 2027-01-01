# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Client Python de l'API publique de Ragoria (ADR-0084).

Un seul fichier, une seule dépendance (``httpx``). Exemple ::

    from ragoria import Ragoria

    rg = Ragoria("https://mon-ragoria.example", "rgr_…")
    reponse = rg.ask("Quelle est la procédure pour une demande d'achat ?")
    print(reponse["answer"])
    for c in reponse["citations"]:
        print(c["rank"], c["title"], c["pages"])

Les questions et les recherches portent une ``Idempotency-Key`` : si la connexion coupe, le client renvoie
la même requête sans qu'elle soit comptée deux fois. Sur ``429``, il attend ``Retry-After`` (débit par
minute) avant un nouvel essai, jamais pour un quota du mois épuisé.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx

__all__ = ["Ragoria", "RagoriaError"]
__version__ = "1.0.0"


class RagoriaError(Exception):
    """Erreur renvoyée par l'API : ``status`` HTTP, ``code`` stable (ex. ``api.quota_exceeded``), ``title``."""

    def __init__(self, status: int, code: str, title: str, retry_after: int | None = None) -> None:
        super().__init__(f"{status} {code} : {title}")
        self.status, self.code, self.title, self.retry_after = status, code, title, retry_after


class Ragoria:
    """Client de l'API publique. ``base_url`` : adresse de l'installation (sans ``/api/public/v1``)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 120.0,
        retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key.startswith("rgr_"):
            raise ValueError("clé d'API invalide : elle commence par rgr_")
        self._root = base_url.rstrip("/") + "/api/public/v1"
        self._headers = {"Authorization": f"Bearer {api_key}", "User-Agent": f"ragoria-python/{__version__}"}
        self._http = http_client or httpx.Client(timeout=timeout)
        self._retries = max(0, retries)
        self.last_quota: dict[str, str] = {}

    # — requêtes —

    def _url(self, path: str) -> str:
        return path if path.startswith("http") else self._root + path

    def _send(self, method: str, path: str, *, json_body: Any = None, params: dict | None = None,
              idempotent: bool = False) -> httpx.Response:  # fmt: skip
        headers = dict(self._headers)
        if idempotent:  # même valeur pour chaque nouvel essai : jamais compté deux fois
            headers["Idempotency-Key"] = str(uuid.uuid4())
        for attempt in range(self._retries + 1):
            try:
                r = self._http.request(method, self._url(path), json=json_body, params=params, headers=headers)
            except httpx.TransportError:
                if attempt < self._retries and (idempotent or method == "GET"):
                    time.sleep(min(2**attempt, 8))
                    continue
                raise
            self.last_quota = {k: v for k, v in r.headers.items() if k.lower().startswith(("x-quota", "ratelimit"))}
            if r.status_code == 429 and attempt < self._retries and _code(r) == "api.rate_limited":
                time.sleep(min(int(r.headers.get("Retry-After", "1")), 60))
                continue
            if r.status_code == 409 and attempt < self._retries and _code(r) == "idempotency.in_progress":
                time.sleep(1 + attempt)
                continue
            if r.status_code >= 400:
                raise _error(r)
            return r
        raise RuntimeError("inaccessible")  # pragma: no cover

    # — clé et quota —

    def me(self) -> dict:
        """La clé, le compte dont elle porte les droits, l'offre et le quota du mois."""
        return self._send("GET", "/me").json()

    def usage(self) -> dict:
        return self._send("GET", "/usage").json()

    # — questions —

    def ask(
        self,
        question: str,
        *,
        conversation_id: str | None = None,
        space_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        task: str | None = None,
        web: bool = False,
    ) -> dict:
        """Réponse citée : ``answer``, ``insufficient``, ``citations``, ``conversation_id``, ``usage``."""
        body = _clean(
            question=question, conversation_id=conversation_id, space_ids=space_ids, document_ids=document_ids,
            task=task, web=web or None,
        )  # fmt: skip
        return self._send("POST", "/questions", json_body=body, idempotent=True).json()

    def ask_stream(self, question: str, **options: Any) -> Iterator[tuple[str, dict]]:
        """Réponse au fil de l'eau : couples (évènement, données) — ``progression``, ``meta``, ``token``,
        ``citations``, ``done`` ou ``error``. Sans nouvel essai automatique (un flux ne se rejoue pas)."""
        body = _clean(question=question, stream=True, **options)
        with self._http.stream("POST", self._url("/questions"), json=body, headers=self._headers) as r:
            if r.status_code >= 400:
                r.read()
                raise _error(r)
            self.last_quota = {k: v for k, v in r.headers.items() if k.lower().startswith(("x-quota", "ratelimit"))}
            event, data = None, []
            for line in r.iter_lines():
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    data.append(line[6:])
                elif not line and event:
                    yield event, json.loads("\n".join(data) or "{}")
                    event, data = None, []
            if event:
                yield event, json.loads("\n".join(data) or "{}")

    def search(
        self, query: str, *, limit: int = 10, space_ids: list[str] | None = None, document_ids: list[str] | None = None
    ) -> list[dict]:
        """Passages pertinents (document, pages, extrait, score), sans réponse rédigée."""
        body = _clean(query=query, limit=limit, space_ids=space_ids, document_ids=document_ids)
        return self._send("POST", "/search", json_body=body, idempotent=True).json()["items"]

    def conversation(self, conversation_id: str) -> dict:
        return self._send("GET", f"/conversations/{conversation_id}").json()

    # — documents —

    def spaces(self) -> list[dict]:
        return self._send("GET", "/spaces").json()

    def documents(self, *, q: str | None = None, space_id: str | None = None, ready: bool | None = None,
                  page_size: int = 100) -> Iterator[dict]:  # fmt: skip
        """Tous les documents lisibles par la clé, page après page."""
        cursor = None
        while True:
            params = _clean(q=q, space_id=space_id, ready=None if ready is None else str(ready).lower(),
                            limit=page_size, cursor=cursor)  # fmt: skip
            page = self._send("GET", "/documents", params=params).json()
            yield from page["items"]
            cursor = page.get("next_cursor")
            if not cursor:
                return

    def document(self, document_id: str) -> dict:
        return self._send("GET", f"/documents/{document_id}").json()

    def download(self, document_id: str) -> tuple[bytes | None, str | None]:
        """Contenu d'un document : ``(octets, None)``, ou ``(None, lien)`` quand la source donne un lien."""
        r = self._http.get(
            self._url(f"/documents/{document_id}/content"), headers=self._headers, follow_redirects=False
        )
        if r.status_code in (301, 302, 303, 307, 308):
            return None, r.headers.get("location")
        if r.status_code >= 400:
            raise _error(r)
        return r.content, None

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Ragoria:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def _clean(**values: Any) -> dict:
    return {k: v for k, v in values.items() if v is not None and v != []}


def _code(r: httpx.Response) -> str:
    try:
        return r.json().get("code", "")
    except ValueError:
        return ""


def _error(r: httpx.Response) -> RagoriaError:
    try:
        body = r.json()
    except ValueError:
        body = {}
    retry = r.headers.get("Retry-After")
    return RagoriaError(
        r.status_code,
        body.get("code", "error"),
        body.get("title") or f"erreur {r.status_code}",
        int(retry) if retry and retry.isdigit() else None,
    )
