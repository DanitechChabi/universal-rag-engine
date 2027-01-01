# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Adaptateur Amazon Bedrock (API Chat Completions compatible OpenAI, clé d'API Bedrock ; ADR-0039).

Aucun appel réseau : faux point d'accès ``bedrock-runtime`` au format décrit par la documentation
AWS (pas de ``GET /models``, erreurs AWS au format ``{"message": …}``).
"""

from __future__ import annotations

import json

import httpx
from urag_core.ai import BedrockAdapter, ChatMessage, ChatResult, ModelSpec, ProviderError
from urag_core.ai.catalog import DEFAULT_ENDPOINTS, build_adapter

KEY = "cle-de-test-bedrock"
ERGO = "global.amazon.ergo-1.0"  # identifiant de la fiche AWS du modèle Amazon Ergo-1.0
SPEC = ModelSpec("e", ERGO, "bedrock", "external", max_output_tokens=300)
MESSAGES = [ChatMessage("system", "Réponds d'après les sources."), ChatMessage("user", "Quel est le loyer ?")]


class FakeBedrock:
    def __init__(self) -> None:
        self.requests: list[tuple[str, dict | None, str | None]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.url.path, body, request.headers.get("authorization")))
        if request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(403, json={"message": "Authentication failed"})
        if request.url.path == "/openai/v1/models":
            return httpx.Response(404, json={"message": "UnknownOperationException"})
        if body["model"] != ERGO:
            return httpx.Response(400, json={"message": "The provided model identifier is invalid."})
        if not body.get("stream"):
            choice = {"index": 0, "message": {"role": "assistant", "content": "p"}, "finish_reason": "length"}
            return httpx.Response(200, json={"choices": [choice], "usage": {"prompt_tokens": 8}})
        chunks = [
            {"choices": [{"index": 0, "delta": {"content": "Le loyer est "}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {"content": "de 450 000 FCFA [1]."}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 1200, "completion_tokens": 40}},
        ]
        data = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, text=data, headers={"content-type": "text/event-stream"})


def adapter(fake: FakeBedrock, key: str | None = KEY) -> BedrockAdapter:
    a = build_adapter("bedrock", None, key)
    assert isinstance(a, BedrockAdapter)
    a._client = httpx.Client(transport=httpx.MockTransport(fake))
    return a


def test_adresse_par_defaut_point_d_acces_chat_completions_d_aws():
    assert DEFAULT_ENDPOINTS["bedrock"] == "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1"
    other = build_adapter("bedrock", "https://bedrock-runtime.eu-west-3.amazonaws.com/openai/v1/", KEY)
    assert other.base_url == "https://bedrock-runtime.eu-west-3.amazonaws.com/openai/v1"


def test_reponse_en_flux_cle_en_bearer_et_jetons_comptes():
    fake = FakeBedrock()
    result = ChatResult()
    text = "".join(adapter(fake).chat(SPEC, MESSAGES, result))
    assert text == "Le loyer est de 450 000 FCFA [1]."
    assert result.finish_reason == "stop" and (result.tokens_in, result.tokens_out) == (1200, 40)
    path, body, auth = fake.requests[-1]
    assert path == "/openai/v1/chat/completions" and auth == f"Bearer {KEY}"
    assert body["model"] == ERGO and body["stream"] is True and body["max_tokens"] == 300


def test_verification_par_requete_minimale_sans_liste_des_modeles():
    fake = FakeBedrock()
    a = adapter(fake)
    assert a.health() is True and a.available_models() is None
    assert fake.requests == []  # bedrock-runtime n'a pas de GET /models : rien n'est appelé
    assert a.probe(ERGO) == (True, "modèle disponible pour cette clé")
    path, body, _ = fake.requests[-1]
    assert path == "/openai/v1/chat/completions"
    assert body == {"model": ERGO, "max_tokens": 1, "messages": [{"role": "user", "content": "ping"}]}
    ok, detail = a.probe("amazon.inconnu")
    assert ok is False and "modèle refusé" in detail and "identifier is invalid" in detail


def test_cle_absente_ou_refusee():
    fake = FakeBedrock()
    assert adapter(fake, key=None).health() is False
    ok, detail = adapter(fake, key="mauvaise").probe(ERGO)
    assert ok is False and "clé refusée" in detail and "Authentication failed" in detail
    try:
        list(adapter(fake, key="mauvaise").chat(SPEC, MESSAGES, ChatResult()))
    except ProviderError as e:
        assert "Authentication failed" in str(e) and "mauvaise" not in str(e)  # message AWS, jamais la clé
    else:
        raise AssertionError("ProviderError attendue")
