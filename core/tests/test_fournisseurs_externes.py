# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Adaptateur Anthropic (Claude) testé contre un faux serveur au format de l'API Messages.

Aucun appel réseau : le transport HTTP du SDK est remplacé par un gestionnaire local.
"""

from __future__ import annotations

import json

import httpx2
import pytest
from anthropic import DefaultHttpxClient
from urag_core.ai import AnthropicAdapter, ChatMessage, ChatResult, ModelSpec, ProviderError

KEY = "cle-de-test-anthropic"
SPEC = ModelSpec("c", "claude-test", "anthropic", "external", max_output_tokens=300)


def sse(*events: dict) -> bytes:
    return b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events)


def answer(stop_reason: str = "end_turn") -> bytes:
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-test",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 900, "output_tokens": 1, "cache_read_input_tokens": 100},
    }
    return sse(
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Le loyer est "}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "de 450 000 FCFA [1]."}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 50},
        },
        {"type": "message_stop"},
    )


class Fake:
    def __init__(self, status: int = 200, stop_reason: str = "end_turn") -> None:
        self.requests: list[httpx2.Request] = []
        self.status, self.stop_reason = status, stop_reason

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.status != 200:
            err = {"type": "error", "error": {"type": "authentication_error", "message": "clé refusée"}}
            return httpx2.Response(self.status, json=err)
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [], "has_more": False, "first_id": None, "last_id": None})
        if request.url.path.startswith("/v1/models/"):
            name = request.url.path.rsplit("/", 1)[1]
            if name != "claude-test":
                return httpx2.Response(
                    404, json={"type": "error", "error": {"type": "not_found_error", "message": "?"}}
                )
            return httpx2.Response(
                200, json={"type": "model", "id": name, "display_name": name, "created_at": "2026-01-01T00:00:00Z"}
            )
        if request.url.path == "/v1/messages":
            return httpx2.Response(200, content=answer(self.stop_reason), headers={"content-type": "text/event-stream"})
        return httpx2.Response(404)


def adapter(fake: Fake, key: str | None = KEY) -> AnthropicAdapter:
    return AnthropicAdapter(
        key, "http://faux-anthropic", http_client=DefaultHttpxClient(transport=httpx2.MockTransport(fake))
    )


MESSAGES = [ChatMessage("system", "Réponds avec des citations."), ChatMessage("user", "Quel est le loyer ?")]


def test_reponse_progressive_jetons_et_requete_conforme():
    fake = Fake()
    result = ChatResult()
    text = "".join(adapter(fake).chat(SPEC, MESSAGES, result))
    assert text == "Le loyer est de 450 000 FCFA [1]."
    assert (result.tokens_in, result.tokens_out) == (1000, 50) and not result.incomplete
    req = fake.requests[-1]
    body = json.loads(req.content)
    assert req.headers["authorization"] == f"Bearer {KEY}"  # forme envoyée par le SDK officiel
    assert AnthropicAdapter.FALLBACK_BETA in req.headers["anthropic-beta"]
    assert body["system"] == "Réponds avec des citations." and body["fallbacks"] == "default"
    assert body["messages"] == [{"role": "user", "content": "Quel est le loyer ?"}]  # consigne hors des messages
    assert "temperature" not in body and body["max_tokens"] == 300 and body["stream"] is True


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refus_ou_coupure_jamais_presentes_comme_complets(stop):
    result = ChatResult()
    list(adapter(Fake(stop_reason=stop)).chat(SPEC, MESSAGES, result))
    assert result.incomplete and result.finish_reason == stop


def test_cle_refusee_et_sante():
    with pytest.raises(ProviderError, match="HTTP 401"):
        list(adapter(Fake(status=401)).chat(SPEC, MESSAGES, ChatResult()))
    assert adapter(Fake(status=401)).health() is False
    ok = adapter(Fake())
    assert ok.health() and ok.has_model("claude-test") and not ok.has_model("claude-inconnu")


def test_sans_cle_aucun_appel_et_aucun_identifiant_de_l_environnement(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-du-serveur-a-ne-jamais-utiliser")
    fake = Fake()
    a = adapter(fake, key=None)
    assert a.health() is False and a.has_model("claude-test") is False
    with pytest.raises(ProviderError, match="clé"):
        list(a.chat(SPEC, MESSAGES, ChatResult()))
    assert fake.requests == []
    configured = adapter(fake)
    list(configured.chat(SPEC, MESSAGES, ChatResult()))
    sent = fake.requests[-1].headers
    assert sent["authorization"] == f"Bearer {KEY}" and "cle-du-serveur" not in str(sent)  # clé de l'organisation


def test_services_compatibles_openai_adresses_officielles_et_cle_verifiee():
    import httpx
    from urag_core.ai.catalog import DEFAULT_ENDPOINTS, build_adapter

    assert DEFAULT_ENDPOINTS["openrouter"] == "https://openrouter.ai/api/v1"
    assert DEFAULT_ENDPOINTS["groq"] == "https://api.groq.com/openai/v1"
    assert DEFAULT_ENDPOINTS["mistral"] == "https://api.mistral.ai/v1"
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.headers.get("authorization") != "Bearer bonne":
            return httpx.Response(401)
        return httpx.Response(200, json={"data": [{"id": "google/gemma-4-31b-it:free"}]})

    router = build_adapter("openrouter", None, "bonne")
    router._client = httpx.Client(transport=httpx.MockTransport(handler))
    assert router.health() and seen[-1] == "/api/v1/key"  # liste publique : la clé est vérifiée ailleurs
    assert router.available_models() == {"google/gemma-4-31b-it:free"}
    groq = build_adapter("groq", None, "mauvaise")
    groq._client = httpx.Client(transport=httpx.MockTransport(handler))
    assert groq.health() is False and seen[-1] == "/openai/v1/models"
    assert groq.available_models() is None


def test_raison_de_la_passerelle_transmise_a_l_utilisateur():
    """Quota du jour, essai terminé : la raison rédigée par la passerelle Archivexa arrive jusqu'à
    l'interface ; une erreur brute d'un autre service, elle, n'est jamais montrée."""
    import httpx
    from urag_core.ai import DataKind, ModelRouter, OpenAICompatibleAdapter, Policy
    from urag_core.rag import unavailable

    quota = "Quota du jour atteint (10 questions). L'IA en ligne revient demain."

    def passerelle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": quota, "type": "ragoria_passerelle", "code": "quota"}})

    def autre(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "trace interne", "type": "server_error"}})

    for handler, attendu in ((passerelle, quota), (autre, None)):
        adapter = OpenAICompatibleAdapter("http://passerelle/v1", "jeton")
        adapter._client = httpx.Client(transport=httpx.MockTransport(handler))
        router = ModelRouter({"archivexa": adapter}, [ModelSpec("a", "IA en ligne Archivexa", "archivexa", "external")])
        policy = Policy(mode="cloud_allowed", allow_external_questions=True, allow_external_documents=True)
        _, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")])
        with pytest.raises(ProviderError) as e:
            list(stream)
        assert e.value.public == attendu
        event = unavailable(e.value)
        assert event["code"] == "ai.unavailable" and event.get("message") == attendu


def test_attente_annoncee_par_le_fournisseur():
    """Limite par minute : la durée à patienter remonte jusqu'à l'appelant ; une attente en heures, non."""
    import httpx
    from urag_core.ai import DataKind, ModelRouter, OpenAICompatibleAdapter, Policy

    policy = Policy(mode="cloud_allowed", allow_external_questions=True, allow_external_documents=True)
    for status, said, attendu in (
        (503, "7", 7), (429, "6.2", 7), (429, "3600", None), (503, None, None), (500, "7", None),
        (429, "Wed, 21 Oct 2026 07:28:00 GMT", None), (429, "nan", None),
    ):  # fmt: skip
        adapter = OpenAICompatibleAdapter("http://passerelle/v1", "jeton")
        reply = httpx.Response(status, headers={"retry-after": said} if said else {}, json={})
        adapter._client = httpx.Client(transport=httpx.MockTransport(lambda _, reply=reply: reply))
        router = ModelRouter({"archivexa": adapter}, [ModelSpec("a", "IA en ligne Archivexa", "archivexa", "external")])
        _, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")])
        with pytest.raises(ProviderError) as e:
            list(stream)
        assert e.value.retry_after == attendu, (status, said)


def test_personne_et_role_envoyes_a_la_seule_passerelle_archivexa(monkeypatch):
    """ADR-0059 : la passerelle Archivexa reçoit une empreinte de la personne et son rôle (quotas par
    personne) ; un autre service compatible OpenAI ne reçoit rien de tel, même pour la même demande."""
    import httpx
    from urag_core.ai import DataKind, ModelRouter, Policy, Requester
    from urag_core.ai.catalog import build_adapter

    monkeypatch.setenv("URAG_ONLINE_AI_URL", "https://passerelle.exemple/v1")
    vus: list[httpx.Headers] = []

    def service(request: httpx.Request) -> httpx.Response:
        vus.append(request.headers)
        chunk = '{"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}'
        return httpx.Response(200, text=f"data: {chunk}\n\ndata: [DONE]\n\n")

    policy = Policy(mode="cloud_allowed", allow_external_questions=True, allow_external_documents=True)
    qui = Requester(person="ab" * 16, admin=True)
    for adresse in ("https://passerelle.exemple/v1/", "https://autre.exemple/v1"):
        adapter = build_adapter("openai_compatible", adresse, "jeton")
        adapter._client = httpx.Client(transport=httpx.MockTransport(service))
        router = ModelRouter({"p": adapter}, [ModelSpec("a", "IA", "p", "external")])
        _, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")], requester=qui)
        assert "".join(stream) == "ok"
    passerelle, autre = vus
    assert passerelle["x-ragoria-personne"] == "ab" * 16 and passerelle["x-ragoria-role"] == "admin"
    assert "x-ragoria-personne" not in autre and "x-ragoria-role" not in autre

    # Sans auteur connu (tâches de fond) : aucun en-tête, la passerelle compte pour l'installation.
    adapter = build_adapter("openai_compatible", "https://passerelle.exemple/v1", "jeton")
    adapter._client = httpx.Client(transport=httpx.MockTransport(service))
    router = ModelRouter({"p": adapter}, [ModelSpec("a", "IA", "p", "external")])
    _, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")])
    "".join(stream)
    assert "x-ragoria-personne" not in vus[-1] and "x-ragoria-suite" not in vus[-1]


def test_etapes_d_une_meme_question_annoncees_a_la_seule_passerelle(monkeypatch):
    """ADR-0103 : une question posée compte une fois ; seules ses autres étapes portent l'en-tête « suite »."""
    import httpx
    from urag_core.ai import DataKind, ModelRouter, Policy, Requester
    from urag_core.ai.catalog import build_adapter
    from urag_core.rag import _ForPerson

    monkeypatch.setenv("URAG_ONLINE_AI_URL", "https://passerelle.exemple/v1")
    vus: list[str | None] = []

    def service(request: httpx.Request) -> httpx.Response:
        vus.append(request.headers.get("x-ragoria-suite"))
        chunk = '{"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}'
        return httpx.Response(200, text=f"data: {chunk}\n\ndata: [DONE]\n\n")

    policy = Policy(mode="cloud_allowed", allow_external_questions=True, allow_external_documents=True)
    cases = {"https://passerelle.exemple/v1": [None, "1", "1"], "https://autre.exemple/v1": [None] * 3}
    for adresse, attendu in cases.items():
        vus.clear()
        adapter = build_adapter("openai_compatible", adresse, "jeton")
        adapter._client = httpx.Client(transport=httpx.MockTransport(service))
        inner = ModelRouter({"p": adapter}, [ModelSpec("a", "IA", "p", "external")])
        router = _ForPerson(inner, Requester(person="ab" * 16, admin=False), [])
        for _ in range(3):
            _, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")])
            assert "".join(stream) == "ok"
        assert vus == attendu


def test_questions_restantes_lues_de_la_seule_passerelle_archivexa(monkeypatch):
    """Indicateur de quota : la passerelle Archivexa donne les questions restantes à chaque réponse et à
    chaque refus, et sur demande (GET /quota) ; un chiffre absent ou faux n'est jamais repris."""
    import httpx
    from urag_core.ai import DataKind, ModelRouter, Policy, Requester
    from urag_core.ai.catalog import build_adapter

    monkeypatch.setenv("URAG_ONLINE_AI_URL", "https://passerelle.exemple/v1")
    quota_h = {"x-ragoria-restant": "7", "x-ragoria-quota": "30", "x-ragoria-recharge": "2026-12-22T00:00:00.000Z"}
    reponses = {"chat": (200, quota_h), "quota": (200, None)}

    def service(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/quota"):
            statut, _ = reponses["quota"]
            corps = {"restant": 7, "quota": 30, "recharge": "2026-12-22T00:00:00.000Z"}
            return httpx.Response(statut, json=corps if statut == 200 else {"error": {}})
        statut, entetes = reponses["chat"]
        if statut != 200:
            return httpx.Response(
                statut,
                headers=entetes,
                json={"error": {"message": "Quota du jour atteint (30 questions).", "type": "ragoria_passerelle"}},
            )
        chunk = '{"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}'
        return httpx.Response(200, headers=entetes, text=f"data: {chunk}\n\ndata: [DONE]\n\n")

    policy = Policy(mode="cloud_allowed", allow_external_questions=True, allow_external_documents=True)
    qui = Requester(person="ab" * 16)
    attendu = {"restant": 7, "quota": 30, "recharge": "2026-12-22T00:00:00.000Z"}

    def poser(adresse="https://passerelle.exemple/v1"):
        adapter = build_adapter("openai_compatible", adresse, "jeton")
        adapter._client = httpx.Client(transport=httpx.MockTransport(service))
        router = ModelRouter({"p": adapter}, [ModelSpec("a", "IA", "p", "external")])
        result, stream = router.chat(policy, {DataKind.QUESTION}, [ChatMessage("user", "cc")], requester=qui)
        return adapter, result, stream

    adapter, result, stream = poser()
    assert "".join(stream) == "ok" and result.quota == attendu
    assert adapter.question_quota(qui) == attendu

    # Refus pour quota : le chiffre (0) accompagne l'erreur.
    reponses["chat"] = (429, {**quota_h, "x-ragoria-restant": "0"})
    _, _, stream = poser()
    with pytest.raises(ProviderError) as refus:
        "".join(stream)
    assert refus.value.quota["restant"] == 0 and "Quota du jour" in refus.value.public

    # Passerelle plus ancienne (sans en-têtes ni /quota) ou chiffre incohérent : rien d'affiché.
    reponses["chat"], reponses["quota"] = (200, {}), (404, None)
    adapter, result, stream = poser()
    "".join(stream)
    assert result.quota is None and adapter.question_quota(qui) is None
    reponses["chat"] = (200, {"x-ragoria-restant": "beaucoup", "x-ragoria-quota": "30"})
    _, result, stream = poser()
    "".join(stream)
    assert result.quota is None

    # Autre service compatible OpenAI : en-têtes ignorés, pas de demande de quota.
    reponses["chat"] = (200, quota_h)
    adapter, result, stream = poser("https://autre.exemple/v1")
    "".join(stream)
    assert result.quota is None and adapter.question_quota(qui) is None
