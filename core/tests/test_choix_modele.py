# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Choix guidé d'un modèle (ADR-0094) : seulement des modèles qui rédigent, annoncés par le fournisseur."""

import httpx
from urag_core.ai import GeminiAdapter
from urag_core.ai.catalog import advised, writers


def test_les_modeles_qui_ne_redigent_pas_sont_ecartes():
    names = {"gpt-5", "gpt-5-mini", "text-embedding-3-large", "whisper-1", "tts-1", "gpt-image-1", "omni-moderation"}
    assert writers(names) == ["gpt-5", "gpt-5-mini"]


def test_conseil_pris_dans_la_liste_du_fournisseur():
    assert advised("openai", ["gpt-4", "gpt-5", "gpt-5-mini", "gpt-5.2"]) == "gpt-5.2"
    assert (
        advised("mistral", ["ministral-8b", "mistral-large-latest", "mistral-medium-latest"]) == "mistral-medium-latest"
    )
    assert advised("gemini", ["gemini-2.5-flash", "gemini-3.1-flash", "gemini-3-pro"]) == "gemini-3.1-flash"
    assert advised("groq", ["inconnu-a", "inconnu-b"]) == "inconnu-a"  # rien de connu : le premier annoncé
    assert advised("openai", []) is None


def test_liste_gemini_par_pages():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "cle"
        if request.url.params.get("pageToken") == "2":
            return httpx.Response(200, json={"models": [_model("b-flash")]})
        return httpx.Response(
            200, json={"models": [_model("a-flash"), _model("vecteurs", "embedContent")], "nextPageToken": "2"}
        )

    adapter = GeminiAdapter("cle", transport=httpx.MockTransport(handler))
    assert adapter.available_models() == {"a-flash", "b-flash"}
    refused = GeminiAdapter("cle", transport=httpx.MockTransport(lambda r: httpx.Response(400)))
    assert refused.available_models() is None


def _model(name: str, method: str = "generateContent") -> dict:
    return {"name": f"models/{name}", "supportedGenerationMethods": [method]}
