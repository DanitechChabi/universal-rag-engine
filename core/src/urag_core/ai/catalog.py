# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Modèles configurés par chaque organisation (docs/AI_MODELS.md §2, tables ai_providers et ai_models).

Les clés d'API sont stockées chiffrées (table ``secrets``, ADR-0012) et ne sont déchiffrées qu'en
mémoire, au moment de construire l'adaptateur ; elles ne sont jamais renvoyées par l'API.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections.abc import Callable

from sqlalchemy import Connection, text

from . import (
    AnthropicAdapter,
    BedrockAdapter,
    GeminiAdapter,
    ModelRouter,
    ModelSpec,
    OllamaAdapter,
    OpenAICompatibleAdapter,
    ProviderAdapter,
)
from .masking import Masker

# Réglage de l'organisation : {"id": "<ai_models.id>", "reserve": true|false} (réservée au code, ou non).
CODE_MODEL_KEY = "ai.code_model"

DEFAULT_ENDPOINTS = {
    "openai": "https://api.openai.com/v1",
    "gemini": GeminiAdapter.BASE_URL,
    "anthropic": AnthropicAdapter.BASE_URL,
    # Services compatibles OpenAI (adresses officielles, vérifiées le 25 novembre 2026).
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    # Amazon Bedrock, point d'accès Chat Completions d'une région (fiche AWS d'Amazon Ergo-1.0,
    # vérifiée le 8 décembre 2026) ; l'administrateur peut choisir une autre région.
    "bedrock": "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1",
}
OPENAI_COMPATIBLE_KINDS = ("openai", "openai_compatible", "openrouter", "groq", "mistral")


# Un compte d'IA donne accès à des dizaines de modèles, dont beaucoup ne rédigent pas de texte.
_NOT_WRITERS = re.compile(
    r"embed|whisper|tts|audio|speech|voice|transcri|moderat|guard|safety|ocr|image|imagen|dall|veo|video|"
    r"realtime|live|search|rerank|vision-only|robotics|computer-use|codex|instruct-0914|babbage|davinci",
    re.IGNORECASE,
)
# Modèle conseillé : premier motif présent dans la liste **annoncée par le fournisseur** pour cette clé ;
# à égalité, la version la plus récente. Aucun nom n'est supposé exister.
_ADVISED = {
    "mistral": (r"mistral-medium-latest", r"mistral-large-latest", r"mistral-small-latest"),
    "gemini": (r"gemini-flash-latest", r"gemini-[\d.]+-flash", r"gemini-[\d.]+-pro"),
    "openai": (r"gpt-[\d.]+", r"gpt-[\d.]+-mini", r"gpt-.*"),
    "anthropic": (r"claude-sonnet-.*", r"claude-.*"),
    "groq": (r"openai/gpt-oss-.*", r"llama.*versatile", r"llama.*"),
    "openrouter": (r"openrouter/auto",),
}


# IA pour écrire du code (ADR-0100) : les modèles les plus capables de chaque fournisseur, toujours choisis dans la
# liste qu'il annonce pour cette clé.
_ADVISED_CODE = {
    "mistral": (r"mistral-large-latest", r"mistral-medium-latest", r"mistral-small-latest"),
    "gemini": (r"gemini-pro-latest", r"gemini-[\d.]+-pro", r"gemini-flash-latest", r"gemini-[\d.]+-flash"),
    "openai": (r"gpt-[\d.]+", r"gpt-[\d.]+-mini", r"gpt-.*"),
    "anthropic": (r"claude-opus-.*", r"claude-sonnet-.*", r"claude-.*"),
    "groq": (r"openai/gpt-oss-120b", r"qwen/qwen.*", r"openai/gpt-oss-.*", r"llama.*versatile"),
    "openrouter": (r"openrouter/auto",),
}


def _version(name: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", name))


def writers(names: set[str]) -> list[str]:
    """Modèles capables de rédiger une réponse, dans l'ordre alphabétique."""
    return sorted(n for n in names if not _NOT_WRITERS.search(n))


def advised(kind: str, names: list[str], usage: str | None = None) -> str | None:
    for pattern in (_ADVISED_CODE if usage == "code" else _ADVISED).get(kind, ()):
        found = [n for n in names if re.fullmatch(pattern, n)]
        if found:
            return max(found, key=_version)
    return names[0] if names else None


def provider_secret_purpose(provider_id: uuid.UUID | str) -> str:
    return f"provider:{provider_id}"


def read_secret(conn: Connection, box, org_id: uuid.UUID, secret_id, purpose: str) -> str | None:
    if secret_id is None or box is None:
        return None
    row = conn.execute(text("SELECT nonce, ciphertext FROM secrets WHERE id = :i"), {"i": secret_id}).first()
    return box.decrypt(org_id, purpose, row.nonce, row.ciphertext).decode() if row else None


def provider_key(
    conn: Connection, box, org_id: uuid.UUID, provider_id: uuid.UUID, endpoint: str | None, secret_id: uuid.UUID | None
) -> str | None:
    """Clé présentée à un fournisseur. À la passerelle d'Archivexa, et à elle seule : la licence de l'organisation si
    elle en a une (ADR-0140) ; sinon le jeton d'essai enregistré."""
    from .online import gateway_url, licence_token  # import local : online importe ce module

    if (endpoint or "").rstrip("/") == gateway_url() and (licence := licence_token(conn, org_id)):
        return licence
    return read_secret(conn, box, org_id, secret_id, provider_secret_purpose(provider_id))


def build_adapter(kind: str, endpoint: str | None, api_key: str | None) -> ProviderAdapter:
    if kind == "ollama":
        if not endpoint:
            raise ValueError("adresse du serveur Ollama requise")
        return OllamaAdapter(endpoint)
    if kind == "gemini":
        return GeminiAdapter(api_key or "", endpoint or DEFAULT_ENDPOINTS["gemini"])
    if kind == "anthropic":
        return AnthropicAdapter(api_key, endpoint or DEFAULT_ENDPOINTS["anthropic"])
    if kind == "bedrock":
        return BedrockAdapter(endpoint or DEFAULT_ENDPOINTS["bedrock"], api_key)
    if kind in OPENAI_COMPATIBLE_KINDS:
        base = endpoint or DEFAULT_ENDPOINTS.get(kind)
        if not base:
            raise ValueError("adresse de l'API requise")
        from .local import ENDPOINT as THIS_COMPUTER
        from .local import LocalAdapter
        from .online import gateway_url  # import local : online importe ce module

        if base.rstrip("/") == THIS_COMPUTER:
            return LocalAdapter()

        return OpenAICompatibleAdapter(
            base,
            api_key,
            key_check_path="/key" if kind == "openrouter" else "/models",
            identify=base.rstrip("/") == gateway_url(),
        )
    raise ValueError(f"fournisseur non pris en charge : {kind}")


def load_router(conn: Connection, org_id: uuid.UUID, box) -> ModelRouter | None:
    """Routeur des modèles de conversation activés (fournisseur activé, modèle activé et disponible).

    ``None`` si l'organisation n'a configuré aucun modèle : le routeur par défaut de l'installation
    (modèle local) s'applique alors.
    """
    rows = conn.execute(
        text("""
        SELECT m.id, m.name, m.temperature, m.max_output_tokens, m.context_window, m.timeout_s,
               m.max_concurrency, m.priority, m.input_cost_per_mtok, m.output_cost_per_mtok,
               p.id AS provider_id, p.kind::text AS kind, p.endpoint, p.locality::text AS locality, p.secret_id
        FROM ai_models m JOIN ai_providers p ON p.id = m.provider_id
        WHERE m.purpose = 'chat' AND m.enabled AND m.available AND p.enabled
        ORDER BY m.priority, m.name""")
    ).all()
    if not rows:
        return None
    adapters: dict[str, ProviderAdapter] = {}
    models: list[ModelSpec] = []
    for r in rows:
        key = str(r.provider_id)
        if key not in adapters:
            secret = provider_key(conn, box, org_id, r.provider_id, r.endpoint, r.secret_id)
            try:
                adapters[key] = build_adapter(r.kind, r.endpoint, secret)
            except ValueError:
                continue  # fournisseur mal configuré : ignoré (le test de disponibilité le signale)
        models.append(
            ModelSpec(
                id=str(r.id),
                name=r.name,
                provider=key,
                locality=r.locality,
                temperature=r.temperature if r.temperature is not None else 0.1,
                max_output_tokens=r.max_output_tokens or 800,
                context_window=r.context_window or 8192,
                timeout_s=float(r.timeout_s),
                max_concurrency=r.max_concurrency,
                priority=r.priority,
                db_id=str(r.id),
                input_cost_per_mtok=float(r.input_cost_per_mtok) if r.input_cost_per_mtok is not None else None,
                output_cost_per_mtok=float(r.output_cost_per_mtok) if r.output_cost_per_mtok is not None else None,
            )
        )
    if not models:
        return None
    code_id, code_only = code_model(conn, org_id)
    masker = load_masker(conn, org_id) if any(m.locality == "external" for m in models) else None
    return ModelRouter(adapters, models, code_model=code_id, code_only=code_only, masker=masker)


MASKING_KEY = "ai.masking"  # {"enabled": bool, "terms": [mots propres à l'organisation]}


def masking_setting(conn: Connection, org_id: uuid.UUID) -> dict:
    """Réglage du masquage (ADR-0117) : actif tant que l'administrateur ne l'a pas désactivé."""
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": MASKING_KEY}
    ).scalar_one_or_none()
    value = value if isinstance(value, dict) else {}
    return {"enabled": value.get("enabled", True) is not False, "terms": [str(t) for t in value.get("terms") or []]}


def load_masker(conn: Connection, org_id: uuid.UUID, always: bool = False) -> Masker | None:
    """Masquage de l'organisation : ses mots confidentiels et les noms de son annuaire (comptes et sources reliées)."""
    setting = masking_setting(conn, org_id)
    if not (setting["enabled"] or always):
        return None
    names = conn.execute(
        text("""SELECT display_name FROM users WHERE org_id = :o AND display_name IS NOT NULL
                UNION SELECT display_name FROM external_principals
                WHERE org_id = :o AND kind = 'user' AND display_name IS NOT NULL LIMIT 50000"""),
        {"o": org_id},
    ).scalars()
    return Masker(names, setting["terms"])


def code_model(conn: Connection, org_id: uuid.UUID) -> tuple[str | None, bool]:
    """IA choisie pour le code (ADR-0100) : ``(identifiant du modèle, réservée au code)``."""
    value = conn.execute(
        text("SELECT value FROM settings WHERE org_id = :o AND key = :k"), {"o": org_id, "k": CODE_MODEL_KEY}
    ).scalar_one_or_none()
    if not isinstance(value, dict) or not value.get("id"):
        return None, False
    return str(value["id"]), bool(value.get("reserve"))


class RouterCache:
    """Un routeur par organisation, reconstruit après une modification ou au plus tard après ``ttl_s``
    (plusieurs processus : la modification faite dans l'un est vue par les autres sous ``ttl_s``)."""

    def __init__(self, factory: Callable[[uuid.UUID], ModelRouter | None], ttl_s: float = 30.0) -> None:
        self._factory = factory
        self._ttl = ttl_s
        self._lock = threading.Lock()
        self._cache: dict[uuid.UUID, tuple[float, ModelRouter | None]] = {}
        self._changes: dict[uuid.UUID, int] = {}

    def get(self, org_id: uuid.UUID) -> ModelRouter | None:
        with self._lock:
            hit = self._cache.get(org_id)
            if hit and time.monotonic() - hit[0] < self._ttl:
                return hit[1]
            change = self._changes.get(org_id, 0)
        router = self._factory(org_id)
        with self._lock:
            # Réglages changés pendant la lecture : ce routeur est déjà d'avant, il ne sert qu'à cette question. Gardé,
            # il continuerait d'envoyer à une IA que l'administrateur vient de couper.
            if self._changes.get(org_id, 0) == change:
                self._cache[org_id] = (time.monotonic(), router)
        return router

    def invalidate(self, org_id: uuid.UUID) -> None:
        with self._lock:
            self._changes[org_id] = self._changes.get(org_id, 0) + 1
            self._cache.pop(org_id, None)
