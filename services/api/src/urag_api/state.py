# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Assemblage des services partagés par l'API (une instance par processus)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from functools import cached_property
from typing import Any

from urag_core.ai import ModelRouter, ModelSpec, OllamaAdapter
from urag_core.ai.catalog import RouterCache, load_router
from urag_core.config import Settings
from urag_core.embeddings import Encoder, api_onnx_threads, build_encoder
from urag_core.ingestion import IngestionService
from urag_core.rag import RagOrchestrator
from urag_core.retrieval import Retriever
from urag_core.security import PasswordHasher, SecretBox, TokenService, load_master_key
from urag_core.storage import Database, VectorStore


@dataclass
class AppState:
    settings: Settings
    db: Database
    vectors: VectorStore
    tokens: TokenService
    hasher: PasswordHasher = field(default_factory=PasswordHasher)
    encoder_override: Encoder | None = None
    router_override: ModelRouter | None = None
    secrets: SecretBox | None = None  # chiffre les clés d'API des fournisseurs (ADR-0012)
    license_public_key: bytes | None = None  # tests seulement ; sinon la clé de l'éditeur livrée (ADR-0029)
    license_shop_key: bytes | None = None  # tests seulement ; sinon la clé de la boutique livrée (ADR-0079)
    oauth_transport: Any = None  # tests seulement : faux fournisseur d'identité (httpx.MockTransport)
    share_transport: Any = None  # tests seulement : faux hébergement des pages partagées (ADR-0101)
    assistance_transport: Any = None  # tests seulement : fausse équipe (ADR-0136)
    update_transport: Any = None  # tests seulement : faux site des versions (ADR-0141)

    # IA de cet ordinateur (ADR-0094) : gestionnaire du lanceur (``urag_desktop.local_ai.LocalAI``), poste seulement.
    local_ai: Any = None
    # L'ordinateur de la personne (ADR-0095, ``urag_desktop.poste.Poste``) : ses dossiers, son disque.
    poste: Any = None
    # Sur secteur ou sur batterie (ADR-0151, ``urag_desktop.courant.Courant``) ; ``None`` : un serveur, branché.
    courant: Any = None

    @cached_property
    def encoder(self) -> Encoder:
        return self.encoder_override or build_encoder(self.settings, api_onnx_threads(self.settings))

    def __post_init__(self) -> None:
        from urag_connectors_base import relais

        relais.configure(self.settings.connect_relay)  # connexion en un clic (ADR-0096)
        if self.secrets is not None:
            from urag_core.sources import configure_secrets

            configure_secrets(self.secrets)  # identifiants chiffrés des sources (ADR-0032)

    @cached_property
    def ingestion(self) -> IngestionService:
        from urag_core.ai.online import vision_reader
        from urag_core.ocr import build_engine

        return IngestionService(
            self.db,
            self.vectors,
            self.encoder,
            self.settings.tmp_dir,
            ocr=build_engine(self.settings.ocr_engine),
            tika_url=self.settings.tika_url,
            vision_for=lambda conn, org_id: vision_reader(conn, org_id, self.secrets),
        )

    def warm_up(self) -> None:
        """Charge et exerce une fois les modèles (sessions ONNX, connexions) avant la première question."""
        import logging
        import time

        log = logging.getLogger("urag.api")
        start = time.perf_counter()
        self.encoder.encode(["préchauffage du modèle d'encodage"])
        if self.reranker is not None:
            self.reranker.scores("préchauffage", ["passage de préchauffage"])
        try:
            _ = self.retriever  # profil d'encodage lu en base
        except Exception:  # noqa: BLE001 - base pas encore prête : lu à la première question
            log.warning("préchauffage : base indisponible, profil lu à la première question")
        log.info("modèles préchargés", extra={"ms": round((time.perf_counter() - start) * 1000)})

    @cached_property
    def reranker(self):
        from urag_core.rerank import build_reranker

        return build_reranker(self.settings, api_onnx_threads(self.settings))

    @cached_property
    def retriever(self) -> Retriever:
        with self.db.anonymous() as conn:
            profile = self.ingestion.profile(conn)
        return Retriever(
            self.vectors,
            self.encoder,
            profile.collection,
            self.settings.late_access_check,
            self.reranker,
            self.settings.rerank_candidates,
            self.settings.search_concurrency,
            self.settings.search_queue_timeout_s,
        )

    @cached_property
    def router(self) -> ModelRouter:
        if self.router_override is not None:
            return self.router_override
        model = ModelSpec(
            id="local-default",
            name=self.settings.chat_model,
            provider="ollama",
            locality="local",
            max_concurrency=self.settings.chat_max_concurrency,
        )
        return ModelRouter({"ollama": OllamaAdapter(self.settings.ollama_url)}, [model])

    @cached_property
    def routers(self) -> RouterCache:
        """Modèles configurés par chaque organisation ; à défaut, le routeur de l'installation."""

        def factory(org_id):
            with self.db.org(org_id) as conn:
                return load_router(conn, org_id, self.secrets)

        return RouterCache(factory)

    @cached_property
    def rag(self) -> RagOrchestrator:
        return RagOrchestrator(
            self.db,
            self.retriever,
            self.router,
            self.settings.retrieval_candidates,
            self.settings.context_passages,
            router_for=self.routers.get,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> AppState:
        if settings.master_key_file is None:
            raise RuntimeError("URAG_MASTER_KEY_FILE est obligatoire")
        box = SecretBox(load_master_key(settings.master_key_file))
        secret = (
            settings.token_secret.get_secret_value().encode()
            if settings.token_secret
            else box.derive("access-token-signing")
        )
        tokens = TokenService(
            secret,
            timedelta(minutes=settings.access_token_ttl_minutes),
            timedelta(hours=settings.refresh_token_ttl_hours),
        )
        api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        return cls(
            settings, Database(settings.database_url), VectorStore(settings.qdrant_url, api_key), tokens, secrets=box
        )
