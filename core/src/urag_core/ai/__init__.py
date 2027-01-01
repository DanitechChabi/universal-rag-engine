# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Model Router (ADR-0014, docs/AI_MODELS.md §2).

Adaptateurs : Ollama (local), Gemini et Anthropic/Claude (externes), compatible OpenAI
(vLLM, LM Studio, llama.cpp en local ; OpenAI en externe). La politique de confidentialité de
l'organisation est appliquée avant tout appel ; jamais de bascule vers l'externe si
elle est interdite. Les modèles de chaque organisation sont décrits en base
(``catalog.load_router``).
"""

from __future__ import annotations

import dataclasses
import json
import math
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Literal, Protocol

import httpx

from .masking import Cover, Mark, Masker

Locality = Literal["local", "external"]


class DataKind(Enum):
    QUESTION = "question"
    DOCUMENTS = "documents"
    HISTORY = "history"


@dataclass(frozen=True)
class Policy:
    mode: Literal["local_only", "hybrid", "cloud_allowed"] = "local_only"
    allow_external_questions: bool = False
    allow_external_documents: bool = False
    allow_fallback_to_external: bool = False
    notify_user_on_external: bool = True

    def allows_external(self, kinds: set[DataKind]) -> bool:
        if self.mode == "local_only":
            return False
        if DataKind.DOCUMENTS in kinds and not self.allow_external_documents:
            return False
        sends_text = DataKind.QUESTION in kinds or DataKind.HISTORY in kinds
        return not sends_text or self.allow_external_questions or self.mode == "cloud_allowed"


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str
    local: str | None = None  # texte donné à la place de ``content`` à un modèle local (consigne plus courte)


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    provider: str
    locality: Locality
    temperature: float = 0.1
    max_output_tokens: int = 800
    context_window: int = 8192
    timeout_s: float = 300.0
    max_concurrency: int = 2
    priority: int = 100
    db_id: str | None = None  # identifiant dans ai_models (modèles configurés par l'organisation)
    input_cost_per_mtok: float | None = None  # prix saisi par l'administrateur (estimation)
    output_cost_per_mtok: float | None = None

    def cost(self, tokens_in: int, tokens_out: int) -> float | None:
        """Coût estimé d'un appel, si les prix ont été saisis."""
        if self.input_cost_per_mtok is None and self.output_cost_per_mtok is None:
            return None
        return (tokens_in * (self.input_cost_per_mtok or 0) + tokens_out * (self.output_cost_per_mtok or 0)) / 1e6


@dataclass(frozen=True)
class Requester:
    """Auteur d'une demande, pour les quotas par personne de la passerelle Archivexa (ADR-0059).

    ``person`` est une empreinte (ni identifiant ni nom) ; rien n'est transmis aux autres fournisseurs.
    """

    person: str
    admin: bool = False


@dataclass
class ChatResult:
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    model: ModelSpec | None = None
    finish_reason: str | None = None  # ex. STOP, MAX_TOKENS, RECITATION, SAFETY (fournisseur)
    requester: Requester | None = None
    # Passerelle Archivexa : questions restantes aujourd'hui pour cette personne ({restant, quota, recharge}).
    quota: dict | None = None
    # Atelier de code (ADR-0100) : « code » choisit le modèle de code ; ``suite`` désigne une autre étape de la
    # même demande (reprise d'un code coupé, correction), que la passerelle ne compte pas comme une question.
    usage: str | None = None
    suite: bool = False
    # Données personnelles remplacées par des repères avant l'envoi à l'IA en ligne (ADR-0117).
    masked: list[Mark] = field(default_factory=list)

    @property
    def incomplete(self) -> bool:
        return self.finish_reason not in (None, "STOP", "stop", "end_turn")

    @property
    def cut(self) -> bool:
        """Réponse arrêtée parce que la longueur permise est atteinte : la suite peut être demandée."""
        return self.finish_reason in ("length", "max_tokens", "MAX_TOKENS", "model_length")


class PolicyError(Exception):
    """L'appel violerait la politique de confidentialité de l'organisation."""


class ProviderError(Exception):
    """Échec d'un fournisseur. ``public`` : message destiné à l'utilisateur, fourni par la
    passerelle Archivexa (ex. « Quota du jour atteint… ») ; jamais un détail technique.
    ``retry_after`` : secondes à attendre, annoncées par le fournisseur (limite par minute)."""

    def __init__(
        self,
        message: str = "",
        public: str | None = None,
        quota: dict | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.public = public
        self.quota = quota  # questions restantes données par la passerelle avec le refus (quota du jour)


class ProviderAdapter(Protocol):
    def health(self) -> bool: ...
    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]: ...


class OllamaAdapter:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def health(self) -> bool:
        try:
            return httpx.get(f"{self.base_url}/api/version", timeout=5).status_code == 200
        except httpx.HTTPError:
            return False

    def available_models(self) -> set[str]:
        r = httpx.get(f"{self.base_url}/api/tags", timeout=10)
        r.raise_for_status()
        return {m["name"] for m in r.json().get("models", [])}

    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]:
        body = {
            "model": model.name,
            "stream": True,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "options": {
                "temperature": model.temperature,
                "num_predict": model.max_output_tokens,
                "num_ctx": model.context_window,
            },
        }
        try:
            with httpx.stream("POST", f"{self.base_url}/api/chat", json=body, timeout=model.timeout_s) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise ProviderError(chunk["error"])
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if chunk.get("done"):
                        result.finish_reason = chunk.get("done_reason") or "stop"
                        result.tokens_in = chunk.get("prompt_eval_count", 0)
                        result.tokens_out = chunk.get("eval_count", 0)
        except httpx.HTTPError as e:
            raise ProviderError(f"Ollama : {e}") from e


class GeminiAdapter:
    """API Gemini (externe). La clé n'est jamais journalisée ni renvoyée au frontend.

    Reprises automatiques sur 429 / 5xx (quota ou forte demande) avant le premier jeton.
    """

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    RETRYABLE = {429, 500, 502, 503, 504}

    def __init__(
        self,
        api_key: str,
        base_url: str = BASE_URL,
        max_attempts: int = 5,
        backoff_s: float = 4.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("clé d'API Gemini manquante")
        self._key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_attempts = max_attempts
        self.backoff_s = backoff_s
        self._client = httpx.Client(transport=transport, timeout=300.0)

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._key, "content-type": "application/json"}

    def health(self) -> bool:
        try:
            return self._client.get(f"{self.base_url}/models?pageSize=1", headers=self._headers()).status_code == 200
        except httpx.HTTPError:
            return False

    def available_models(self) -> set[str] | None:
        """Modèles de rédaction ouverts à cette clé (documentation « models.list » de l'API Gemini)."""
        names: set[str] = set()
        token = ""
        try:
            for _ in range(10):  # pages de 200 : borne de sûreté
                params = {"pageSize": 200} | ({"pageToken": token} if token else {})
                r = self._client.get(f"{self.base_url}/models", params=params, headers=self._headers(), timeout=30)
                if r.status_code != 200:
                    return None
                data = r.json()
                for m in data.get("models", []):
                    if "generateContent" in (m.get("supportedGenerationMethods") or []):
                        names.add(str(m["name"]).removeprefix("models/"))
                token = data.get("nextPageToken") or ""
                if not token:
                    break
            return names
        except (httpx.HTTPError, ValueError, KeyError, AttributeError):
            return None

    @staticmethod
    def body(model: ModelSpec, messages: list[ChatMessage]) -> dict:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
            if m.role != "system"
        ]
        body: dict = {
            "contents": contents,
            "generationConfig": {"temperature": model.temperature, "maxOutputTokens": model.max_output_tokens},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]:
        url = f"{self.base_url}/models/{model.name}:streamGenerateContent?alt=sse"
        payload = self.body(model, messages)
        for attempt in range(1, self.max_attempts + 1):
            try:
                with self._client.stream(
                    "POST", url, headers=self._headers(), json=payload, timeout=model.timeout_s
                ) as r:
                    if r.status_code in self.RETRYABLE and attempt < self.max_attempts:
                        r.read()
                        time.sleep(self.backoff_s * attempt)
                        continue
                    if r.status_code != 200:
                        r.read()
                        raise ProviderError(f"Gemini : HTTP {r.status_code}")
                    for line in r.iter_lines():
                        if not line.startswith("data: "):
                            continue
                        chunk = json.loads(line[6:])
                        usage = chunk.get("usageMetadata") or {}
                        result.tokens_in = usage.get("promptTokenCount", result.tokens_in)
                        result.tokens_out = usage.get("candidatesTokenCount", result.tokens_out)
                        for cand in chunk.get("candidates", [])[:1]:
                            if cand.get("finishReason"):
                                result.finish_reason = cand["finishReason"]
                            for part in cand.get("content", {}).get("parts", []):
                                if part.get("text") and not part.get("thought"):
                                    yield part["text"]
                    if result.finish_reason is None:
                        # Flux coupé sans signal de fin : la réponse est partielle, jamais présentée comme complète.
                        raise ProviderError("Gemini : flux interrompu avant la fin de la réponse")
                    return
            except httpx.HTTPError as e:
                if attempt == self.max_attempts:
                    raise ProviderError(f"Gemini : {type(e).__name__}") from e
                time.sleep(self.backoff_s * attempt)
        raise ProviderError("Gemini : indisponible après plusieurs tentatives")


GATEWAY_CALL_TOKENS = 8000


class OpenAICompatibleAdapter:
    """API « chat completions » compatible OpenAI : vLLM, LM Studio, llama.cpp server (local) ou
    OpenAI et services équivalents (externe). Clé facultative, jamais journalisée."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        key_check_path: str = "/models",
        identify: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._key = api_key
        # Passerelle Archivexa seulement : empreinte de la personne et rôle, pour ses quotas (ADR-0059).
        self._identify = identify
        self._client = httpx.Client(transport=transport, timeout=300.0)
        # Chemin qui exige une clé valide (la liste des modèles d'OpenRouter est publique : « /key »).
        self._key_check = key_check_path

    def _headers(self) -> dict[str, str]:
        return {"authorization": f"Bearer {self._key}"} if self._key else {}

    def _chat_headers(self, result: ChatResult) -> dict[str, str]:
        h = self._headers()
        if self._identify and result.requester is not None:
            h["x-ragoria-personne"] = result.requester.person
            h["x-ragoria-role"] = "admin" if result.requester.admin else "membre"
        if self._identify and result.usage:
            h["x-ragoria-usage"] = result.usage
        if self._identify and result.suite:  # autre étape d'une question déjà comptée
            h["x-ragoria-suite"] = "1"
        return h

    @property
    def call_window(self) -> int | None:
        """Place d'un appel (demande et réponse) quand elle est plus petite que la fenêtre du modèle : la
        passerelle Archivexa relaie des offres limitées par minute."""
        return GATEWAY_CALL_TOKENS if self._identify else None

    def health(self) -> bool:
        try:
            r = self._client.get(f"{self.base_url}{self._key_check}", headers=self._headers(), timeout=10)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    def available_models(self) -> set[str] | None:
        """Identifiants annoncés par ``/models`` ; ``None`` si le serveur ne les donne pas."""
        try:
            r = self._client.get(f"{self.base_url}/models", headers=self._headers(), timeout=30)
            return {m["id"] for m in r.json().get("data", []) if "id" in m} if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return None

    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]:
        body = {
            "model": model.name,
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": model.temperature,
            "max_tokens": model.max_output_tokens,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        try:
            with self._client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._chat_headers(result),
                json=body,
                timeout=model.timeout_s,
            ) as r:
                if self._identify:
                    result.quota = _quota_headers(r) or result.quota
                if r.status_code != 200:
                    r.read()
                    raise ProviderError(
                        f"{model.name} : {_error_message(r)}", public=_gateway_notice(r), retry_after=_retry_after(r)
                    )
                for line in r.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    chunk = json.loads(line[6:])
                    if chunk.get("usage"):
                        result.tokens_in = chunk["usage"].get("prompt_tokens", result.tokens_in)
                        result.tokens_out = chunk["usage"].get("completion_tokens", result.tokens_out)
                    for choice in chunk.get("choices", [])[:1]:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            yield piece
                        if choice.get("finish_reason"):
                            result.finish_reason = choice["finish_reason"]
                if result.finish_reason is None:
                    raise ProviderError(f"{model.name} : flux interrompu avant la fin de la réponse")
        except httpx.HTTPError as e:
            raise ProviderError(f"{model.name} : {type(e).__name__}") from e

    def question_quota(self, requester: Requester) -> dict | None:
        """Questions restantes aujourd'hui pour cette personne (passerelle Archivexa, ``GET /quota``) ;
        ``None`` si la passerelle ne le dit pas (version plus ancienne, jeton refusé, réseau)."""
        if not self._identify:
            return None
        h = self._headers()
        h["x-ragoria-personne"] = requester.person
        h["x-ragoria-role"] = "admin" if requester.admin else "membre"
        try:
            r = self._client.get(f"{self.base_url}/quota", headers=h, timeout=10)
            if r.status_code != 200:
                return None
            data = r.json()
            return _quota_value(data.get("restant"), data.get("quota"), data.get("recharge"))
        except (httpx.HTTPError, ValueError, AttributeError):
            return None

    def transcribe(self, audio: bytes, content_type: str, language: str, model: str) -> str:
        """Voix → texte, ``POST /audio/transcriptions`` au format OpenAI (multipart). Utilisé avec la
        passerelle Archivexa (ADR-0036), qui choisit elle-même le modèle de transcription."""
        extension = content_type.split("/", 1)[-1].split(";", 1)[0].removeprefix("x-") or "webm"
        try:
            r = self._client.post(
                f"{self.base_url}/audio/transcriptions",
                headers=self._headers(),
                files={"file": (f"voix.{extension}", audio, content_type)},
                data={"model": model, "language": language, "response_format": "json"},
                timeout=60.0,
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"dictée : {type(e).__name__}") from e
        if r.status_code != 200:
            # Quota ou refus rédigé par le service (« Quota du jour atteint ») : lisible, transmis tel quel.
            notice = _gateway_notice(r) or (_error_message(r) if r.status_code == 429 else None)
            raise ProviderError(_error_message(r), public=notice)
        try:
            text_ = r.json()["text"]
        except (ValueError, KeyError, TypeError) as e:
            raise ProviderError("dictée : réponse invalide") from e
        if not isinstance(text_, str):
            raise ProviderError("dictée : réponse invalide")
        return text_.strip()

    def read_page(self, image: bytes, content_type: str, language: str = "fr") -> str:
        """Page (manuscrit) → texte, ``POST /vision/transcription`` de la passerelle Archivexa (ADR-0046),
        qui choisit elle-même le modèle de vision. Ni image ni texte conservés par la passerelle."""
        import base64

        body = {"image": base64.b64encode(image).decode("ascii"), "type": content_type, "langue": language}
        try:
            r = self._client.post(
                f"{self.base_url}/vision/transcription", headers=self._headers(), json=body, timeout=120.0
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"lecture du manuscrit : {type(e).__name__}") from e
        if r.status_code != 200:
            # Quota ou refus rédigé par le service (« Quota du jour atteint ») : lisible, transmis tel quel.
            notice = _gateway_notice(r) or (_error_message(r) if r.status_code == 429 else None)
            raise ProviderError(_error_message(r), public=notice)
        try:
            text_ = r.json()["text"]
        except (ValueError, KeyError, TypeError) as e:
            raise ProviderError("lecture du manuscrit : réponse invalide") from e
        if not isinstance(text_, str):
            raise ProviderError("lecture du manuscrit : réponse invalide")
        return text_.strip()

    def web_search(self, question: str, language: str = "fr", usage: str | None = None) -> list[dict]:
        """Recherche web, ``POST /recherche`` de la passerelle Archivexa (ADR-0056) :
        ``[{titre, url, extrait, date?}]``. Ni question ni résultat conservés par la passerelle.
        ``usage="code"`` (ADR-0100) : exemples de code, sites techniques d'abord."""
        try:
            r = self._client.post(
                f"{self.base_url}/recherche",
                headers=self._headers(),
                json={"question": question[:400], "langue": language, **({"usage": usage} if usage else {})},
                timeout=30.0,
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"recherche web : {type(e).__name__}") from e
        if r.status_code != 200:
            # Quota ou refus rédigé par le service (« Quota du jour atteint ») : lisible, transmis tel quel.
            notice = _gateway_notice(r) or (_error_message(r) if r.status_code == 429 else None)
            raise ProviderError(_error_message(r), public=notice)
        try:
            results = r.json()["resultats"]
        except (ValueError, KeyError, TypeError) as e:
            raise ProviderError("recherche web : réponse invalide") from e
        if not isinstance(results, list):
            raise ProviderError("recherche web : réponse invalide")
        return [x for x in results if isinstance(x, dict)]


class BedrockAdapter(OpenAICompatibleAdapter):
    """Amazon Bedrock par son API Chat Completions compatible OpenAI (point d'accès
    ``bedrock-runtime``), avec une **clé d'API Bedrock** envoyée en ``Authorization: Bearer``
    (documentation AWS « Chat Completions API », fiche du modèle Amazon Ergo-1.0 ; ADR-0039).

    ``bedrock-runtime`` n'offre pas ``GET /models`` (réponse 404 ``UnknownOperationException``) :
    la clé et le modèle sont vérifiés par une requête minimale (« ping », 1 jeton au plus, aucun
    contenu de document), dont le coût est négligeable."""

    def health(self) -> bool:
        return bool(self._key)  # vérification réelle : ``probe`` avec le nom du modèle

    def available_models(self) -> set[str] | None:
        return None

    def probe(self, model_name: str) -> tuple[bool, str]:
        body = {"model": model_name, "max_tokens": 1, "messages": [{"role": "user", "content": "ping"}]}
        try:
            r = self._client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=body, timeout=30)
        except httpx.HTTPError as e:
            return False, f"Bedrock injoignable : {type(e).__name__}"
        if r.status_code == 200:
            return True, "modèle disponible pour cette clé"
        if r.status_code in (401, 403):
            return False, f"clé refusée ou accès au modèle non autorisé : {_error_message(r)}"
        return False, f"modèle refusé par Bedrock : {_error_message(r)}"


def _quota_value(restant, quota, recharge) -> dict | None:
    """Questions restantes, bornées et vérifiées : jamais un chiffre faux affiché à l'utilisateur."""
    try:
        restant, quota = int(restant), int(quota)
    except (TypeError, ValueError):
        return None
    if quota <= 0 or restant < 0:
        return None
    return {"restant": min(restant, quota), "quota": quota, "recharge": str(recharge)[:40] if recharge else None}


def _quota_headers(r: httpx.Response) -> dict | None:
    """En-têtes ``x-ragoria-restant`` / ``x-ragoria-quota`` / ``x-ragoria-recharge`` de la passerelle."""
    if "x-ragoria-quota" not in r.headers:
        return None
    return _quota_value(
        r.headers.get("x-ragoria-restant"), r.headers.get("x-ragoria-quota"), r.headers.get("x-ragoria-recharge")
    )


def _retry_after(r: httpx.Response) -> int | None:
    """Attente annoncée avec un refus pour cadence ; ``None`` si elle manque ou se compte en heures."""
    try:
        seconds = float(r.headers.get("retry-after", ""))
    except ValueError:  # absente, ou écrite comme une date
        return None
    return math.ceil(seconds) if r.status_code in (429, 503) and 0 < seconds <= 90 else None


def _gateway_notice(r: httpx.Response) -> str | None:
    """Message rédigé pour l'utilisateur par la passerelle Archivexa (type ``ragoria_passerelle``)."""
    try:
        error = r.json().get("error")
        if isinstance(error, dict) and error.get("type") == "ragoria_passerelle":
            message = error.get("message")
            if isinstance(message, str) and message.strip():
                return message.strip()[:300]
    except (ValueError, AttributeError):
        pass
    return None


def _error_message(r: httpx.Response) -> str:
    """Message d'erreur renvoyé par le service (ex. passerelle Archivexa : « Quota du jour atteint »),
    à défaut le code HTTP. Tronqué : jamais de longue réponse recopiée dans l'interface."""
    try:
        data = r.json()
        error = data.get("error")
        # Format OpenAI : {"error": {"message": …}} ; format AWS : {"message": …}.
        message = error.get("message") if isinstance(error, dict) else data.get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()[:300]
    except (ValueError, AttributeError):
        pass
    return f"HTTP {r.status_code}"


class AnthropicAdapter:
    """API Messages d'Anthropic (modèles Claude), toujours externe, par le SDK officiel ``anthropic``.

    - La clé est passée explicitement au client : le SDK ne consulte alors **aucun** identifiant de
      l'environnement du serveur (variables ``ANTHROPIC_*``, profils sur disque). Sans clé, aucun
      client n'est construit et aucun appel n'est fait.
    - Pas de température : les modèles Claude récents la refusent. Les consignes système sont
      envoyées dans le champ ``system`` de l'API.
    - Repli côté serveur (``fallbacks: "default"``) : si le modèle demandé décline une requête pour
      raison de sécurité, Anthropic la reprend sur le modèle de repli qu'il définit (toujours chez
      Anthropic) ; sur un modèle sans repli, la requête s'exécute seule. Le refus final est signalé
      comme réponse incomplète (``refusal``), jamais présenté comme complet.
    """

    BASE_URL = "https://api.anthropic.com"
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, api_key: str | None, base_url: str | None = None, http_client=None) -> None:
        self._client = None
        if api_key:
            import anthropic

            self._errors = anthropic
            self._client = anthropic.Anthropic(
                api_key=api_key,
                base_url=(base_url or self.BASE_URL).rstrip("/"),
                timeout=300.0,
                max_retries=2,
                http_client=http_client,
            )

    def health(self) -> bool:
        if self._client is None:
            return False
        try:
            self._client.models.list(limit=1)
            return True
        except self._errors.APIError:
            return False

    def available_models(self) -> set[str] | None:
        if self._client is None:
            return None
        try:
            return {m.id for m in self._client.models.list(limit=100)}
        except Exception:  # noqa: BLE001 - clé refusée ou réseau : même traitement que les autres fournisseurs
            return None

    def has_model(self, name: str) -> bool:
        """Le modèle existe-t-il pour cette clé ? Aucun contenu n'est envoyé."""
        if self._client is None:
            return False
        try:
            self._client.models.retrieve(name)
            return True
        except self._errors.APIError:
            return False

    def chat(self, model: ModelSpec, messages: list[ChatMessage], result: ChatResult) -> Iterator[str]:
        if self._client is None:
            raise ProviderError(f"{model.name} : clé d'API absente")
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        extra = {"system": system} if system else {}
        try:
            with self._client.with_options(timeout=model.timeout_s).beta.messages.stream(
                model=model.name,
                max_tokens=model.max_output_tokens,
                messages=turns,
                betas=[self.FALLBACK_BETA],
                fallbacks="default",
                **extra,
            ) as stream:
                yield from stream.text_stream
                final = stream.get_final_message()
            usage = final.usage
            result.tokens_in = (
                usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
            )
            result.tokens_out = usage.output_tokens
            result.finish_reason = final.stop_reason or "stop"
        except self._errors.APIStatusError as e:
            raise ProviderError(f"{model.name} : HTTP {e.status_code}") from e
        except self._errors.APIError as e:
            raise ProviderError(f"{model.name} : {type(e).__name__}") from e


_SLOTS: dict[tuple[str, int], threading.BoundedSemaphore] = {}
_SLOTS_LOCK = threading.Lock()


def generation_slots(model: ModelSpec) -> threading.BoundedSemaphore:
    """Places de génération d'un modèle, **partagées par tout le processus**.

    Les routeurs sont reconstruits (modification de l'administration, ou toutes les 30 s) : des
    compteurs propres à chaque routeur laisseraient dépasser la limite pendant les générations en
    cours. La limite s'entend par processus de l'API (voir docs/DEPLOYMENT.md §2.4).
    """
    key = (model.id, model.max_concurrency)
    with _SLOTS_LOCK:
        if key not in _SLOTS:
            _SLOTS[key] = threading.BoundedSemaphore(model.max_concurrency)
        return _SLOTS[key]


_THINK_OPEN, _THINK_CLOSE = "<think>", "</think>"


def strip_reasoning(pieces: Iterator[str]) -> Iterator[str]:
    """Retire du flux le raisonnement que certains modèles écrivent entre <think> et </think> (Qwen3,
    DeepSeek-R1… selon le fournisseur) : il s'affichait dans la réponse et passait pour du contenu à citer.
    Les balises coupées entre deux morceaux du flux sont reconnues."""
    buf, inside, started = "", False, False
    for piece in pieces:
        buf += piece
        out: list[str] = []
        while True:
            if inside:
                end = buf.find(_THINK_CLOSE)
                if end < 0:
                    buf = buf[-(len(_THINK_CLOSE) - 1) :]
                    break
                buf, inside = buf[end + len(_THINK_CLOSE) :], False
                continue
            start = buf.find(_THINK_OPEN)
            if start >= 0:
                out.append(buf[:start])
                buf, inside = buf[start + len(_THINK_OPEN) :], True
                continue
            keep = next((k for k in range(len(_THINK_OPEN) - 1, 0, -1) if buf.endswith(_THINK_OPEN[:k])), 0)
            out.append(buf[: len(buf) - keep])
            buf = buf[len(buf) - keep :]
            break
        text = "".join(out)
        if not started:
            text = text.lstrip()
        if text:
            started = True
            yield text
    if buf and not inside:
        text = buf if started else buf.lstrip()
        if text:
            yield text


def messages_for(model: ModelSpec, messages: list[ChatMessage]) -> list[ChatMessage]:
    """Messages tels que ce modèle les reçoit : une petite IA d'ordinateur peut avoir sa propre consigne."""
    local = model.locality == "local"
    return [ChatMessage(m.role, m.local) if local and m.local is not None else m for m in messages]


def mask_messages(
    masker: Masker, messages: list[ChatMessage], open_question: str | None = None
) -> tuple[list[ChatMessage], Cover]:
    """Messages sans données personnelles, et la table qui permet de les remettre dans la réponse (ADR-0117)."""
    cover = masker.cover([m.content for m in messages], open_question)
    out = [ChatMessage(m.role, content) for m, content in zip(messages, cover.texts, strict=True)]
    if cover.marks:
        at = next((i for i, m in enumerate(out) if m.role == "system"), None)
        if at is None:
            out.insert(0, ChatMessage("system", cover.note.strip()))
        else:
            out[at] = ChatMessage("system", out[at].content + cover.note)
    return out, cover


@dataclass
class ModelRouter:
    adapters: dict[str, ProviderAdapter]
    models: list[ModelSpec]
    _semaphores: dict[str, threading.BoundedSemaphore] = field(default_factory=dict)
    # IA choisie par l'administrateur pour écrire du code (ADR-0100) ; ``code_only`` : elle ne fait que cela.
    code_model: str | None = None
    code_only: bool = False
    # Masquage des données personnelles avant un modèle externe (ADR-0117) ; ``None`` : désactivé par l'organisation.
    masker: Masker | None = None

    def __post_init__(self) -> None:
        for m in self.models:
            self._semaphores[m.id] = generation_slots(m)

    def candidates(
        self,
        policy: Policy,
        kinds: set[DataKind],
        requested: str | None = None,
        allow_external: bool = True,
        usage: str | None = None,
    ) -> list[ModelSpec]:
        """Modèles autorisés, dans l'ordre où ils sont essayés. Pour du code (``usage="code"``), l'IA dédiée passe
        avant tout autre choix ; si elle est réservée au code, les autres demandes ne l'emploient jamais."""
        models = self.models
        if self.code_model and self.code_only and usage != "code":
            models = [m for m in models if m.id != self.code_model] or models
        allowed = [m for m in models if m.locality == "local" or (allow_external and policy.allows_external(kinds))]
        first = self.code_model if usage == "code" else None
        allowed.sort(key=lambda m: (first is None or m.id != first, m.id != requested, m.priority))
        return allowed

    def chat(
        self,
        policy: Policy,
        kinds: set[DataKind],
        messages: list[ChatMessage],
        requested: str | None = None,
        queue_timeout_s: float = 120.0,
        allow_external: bool = True,
        requester: Requester | None = None,
        min_output_tokens: int | None = None,
        usage: str | None = None,
        suite: bool = False,
        open_question: str | None = None,
    ) -> tuple[ChatResult, Iterator[str]]:
        """Choisit le modèle autorisé et renvoie (résultat, flux de texte).

        ``min_output_tokens`` (productions, ADR-0086) : longueur de sortie minimale pour cet appel seulement,
        bornée par la moitié de la fenêtre de contexte du modèle ; le réglage du modèle n'est pas modifié.

        ``open_question`` : question posée à l'IA hors des documents ; le nom d'un personnage public y reste (ADR-0117).

        Si le modèle préféré échoue avant d'avoir produit du texte, le suivant est
        essayé **uniquement** s'il est autorisé par la politique ; un modèle externe
        n'est jamais utilisé en secours si ``allow_fallback_to_external`` est faux.
        """
        models = self.candidates(policy, kinds, requested, allow_external, usage)
        if not models:
            raise PolicyError("aucun modèle autorisé par la politique de l'organisation")
        first_locality = models[0].locality
        if first_locality == "local" and not policy.allow_fallback_to_external:
            models = [m for m in models if m.locality == "local"]
        result = ChatResult(requester=requester, usage=usage, suite=suite)

        def stream() -> Iterator[str]:
            errors = []
            public = None
            waits: list[int] = []
            for model in models:
                sem = self._semaphores[model.id]
                if not sem.acquire(timeout=queue_timeout_s):
                    errors.append(f"{model.name} : file d'attente pleine")
                    continue
                started = time.monotonic()
                produced = False
                try:
                    if min_output_tokens and model.max_output_tokens < min_output_tokens:
                        room = max(model.max_output_tokens, model.context_window // 2)
                        model = dataclasses.replace(model, max_output_tokens=min(min_output_tokens, room))
                    result.model = model
                    given, cover = messages_for(model, messages), None
                    result.masked = []
                    if model.locality == "external" and self.masker is not None:
                        given, cover = mask_messages(self.masker, given, open_question)
                        result.masked = cover.marks
                    said = strip_reasoning(self.adapters[model.provider].chat(model, given, result))
                    for piece in cover.restore(said) if cover else said:
                        produced = True
                        yield piece
                    result.latency_ms = int((time.monotonic() - started) * 1000)
                    return
                except ProviderError as e:
                    if produced:
                        raise
                    errors.append(f"{model.name} : {e}")
                    public = public or e.public
                    waits += [e.retry_after] if e.retry_after else []
                finally:
                    sem.release()
            raise ProviderError(
                "; ".join(errors) or "aucun modèle disponible",
                public=public,
                quota=result.quota,
                retry_after=min(waits, default=None),
            )

        return result, stream()
