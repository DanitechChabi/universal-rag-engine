# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Configuration externalisée (variables d'environnement préfixées URAG_)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="URAG_", env_file=".env", extra="ignore")

    mode: str = "server"
    # Démonstration publique (ADR-0047) : sources, renommage, sauvegardes et licence réservés à
    # l'administrateur de l'organisation ; grisés pour les autres (« application de bureau »).
    demo: bool = False
    # Démonstration publique (ADR-0077) : clé publique Ed25519 du site vitrine (base64, 32 octets) ;
    # le site se connecte au compte de service par une signature, sans mot de passe partagé.
    demo_site_key: str | None = None
    demo_service_login: str = "site-demo"
    env: str = "development"
    # Boutique Archivexa (ADR-0079) : adresse du site qui vend les licences (ex. https://ragoria.vercel.app).
    # Vide par défaut : aucun achat en ligne depuis l'application, rien n'est jamais envoyé.
    # Boutique Archivexa (ADR-0079) : renouvellement depuis l'onglet Licence, actif par défaut sur
    # décision du porteur ; URAG_BOUTIQUE_URL= (vide) le désactive. Jamais en démonstration.
    boutique_url: str | None = "https://ragoria.vercel.app"

    database_url: str = "postgresql+psycopg://urag_app@localhost:5432/urag"

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None

    ollama_url: str = "http://localhost:11434"
    embedding_backend: str = "ollama"  # onnx (recommandé, ADR-0018) | ollama
    embedding_model_dir: Path | None = None  # dossier du modèle ONNX (model_int8.onnx + tokenizer.json)
    embedding_model: str = "bge-m3"
    embedding_dimension: int = 1024
    chat_model: str = "qwen2.5:1.5b"
    # Réponses demandées en même temps au modèle de l'installation, par processus de l'API.
    # En production, suit URAG_OLLAMA_NUM_PARALLEL (infrastructure/compose.yml, DEPLOYMENT.md §2.4).
    chat_max_concurrency: int = Field(default=2, ge=1, le=64)

    master_key_file: Path | None = None
    # Clé de signature des jetons d'accès : dérivée de la clé maîtresse si absente.
    token_secret: SecretStr | None = None
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_hours: int = 12

    ocr_engine: str = "tesseract"  # tesseract | rapidocr | none (ADR-0017)
    # Tableaux des PDF gardés en colonnes (ADR-0116) : actif dès que le modèle est dans ce dossier.
    pdf_tables: bool = True
    pdf_tables_model_dir: Path | None = None  # dossier du modèle docling-layout-heron-onnx
    tmp_dir: Path = Path("/tmp/urag")  # noqa: S108 - surchargé en production

    chunk_max_chars: int = 1200
    chunk_overlap_chars: int = 150
    retrieval_candidates: int = 30
    late_access_check: bool = True  # droits revérifiés auprès des sources qui le permettent
    rerank_backend: str = "none"  # none | onnx (ADR-0021)
    rerank_model_dir: Path = Path.home() / "urag-models" / "bge-reranker-v2-m3-onnx"
    rerank_candidates: int = 10  # même qualité que 20, deux fois plus rapide (ADR-0021, mesure phase 7)
    search_concurrency: int = 4  # recherches simultanées par processus de l'API ; les autres attendent
    search_queue_timeout_s: float = 60.0  # au-delà : refus « service occupé » (503)
    tika_url: str | None = None  # ex. http://tika:9998 ; absent : formats anciens exclus
    context_passages: int = 6

    cookie_secure: bool = True
    # Adresse publique de l'installation (ex. https://urag.exemple.org) : adresse de retour déclarée chez
    # les fournisseurs d'identité externes (ADR-0031). Absente : déduite de la requête (relais de confiance).
    public_url: str | None = None
    api_host: str = "127.0.0.1"  # 0.0.0.0 dans le conteneur (réseau interne seulement)
    api_port: int = 8000
    api_workers: int = 1
    api_docs: bool = False  # page de test /api/v1/docs et schéma OpenAPI : développement seulement (fermé par défaut)
    onnx_threads: int = 0  # fils de calcul ONNX par processus ; 0 : cœurs / processus de l'API (tous pour le worker)
    forwarded_allow_ips: str = "127.0.0.1"  # adresse du relais HTTPS autorisé à transmettre l'IP cliente
    login_max_failures: int = 5
    password_reset_ttl_minutes: int = 60  # validité d'un code de récupération de compte (§10.2)
    login_max_failures_per_ip: int = 20  # échecs par adresse en 15 min, tous comptes confondus ; puis 429

    # Mode Desktop (ADR-0033) : secret de démarrage partagé avec la fenêtre Tauri, compte local ouvert
    # par ce secret, interface web servie par l'API. Absents en Server : routes inexistantes.
    desktop_secret: SecretStr | None = None
    desktop_login: str = "admin"
    web_dir: Path | None = None

    extra_ollama_options: dict[str, float] = Field(default_factory=dict)

    # Connexion des connecteurs par un lien (ADR-0071) : applications déclarées une fois pour toute
    # l'installation chez Notion, Microsoft et Google. Absentes : l'administrateur de chaque
    # organisation peut les déclarer dans l'administration ; sinon le formulaire manuel reste proposé.
    connect_notion_client_id: str | None = None
    connect_notion_client_secret: SecretStr | None = None
    connect_slack_client_id: str | None = None
    connect_slack_client_secret: SecretStr | None = None
    connect_microsoft365_client_id: str | None = None
    connect_microsoft365_client_secret: SecretStr | None = None
    connect_google_drive_client_id: str | None = None
    connect_google_drive_client_secret: SecretStr | None = None
    # Connexion en un clic (ADR-0096) : relais où Archivexa a déclaré ses applications chez Microsoft, Google,
    # Dropbox, Notion et Slack. Vide : fonction éteinte, aucun appel ne part.
    connect_relay: str = "https://ragoria.vercel.app"
    # Pages partagées par un lien (ADR-0101) : adresse de la page de lecture d'Archivexa. Vide : fonction éteinte.
    share_site: str = "https://ragoria-partage.vercel.app"
    # Assistance depuis l'application (ADR-0136) : rien ne part sans l'accord de l'administrateur. ``URAG_ASSISTANCE=0``
    # retire la proposition elle-même de toute l'installation.
    assistance: bool = True
    # Nouvelles versions de l'application Windows (ADR-0141) : site interrogé au plus une fois par jour. Vide : jamais.
    # ``store`` : édition du Microsoft Store, que Windows met à jour lui-même.
    update_site: str = "https://ragoria.vercel.app"
    store: bool = False

    # Courriels automatiques (ADR-0075) : serveur SMTP de l'installation, utilisé quand l'organisation
    # n'a pas déclaré le sien. Absent : aucun courriel n'est envoyé (fermé par défaut).
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_security: str = "starttls"  # starttls | ssl | none (réseau interne) | brevo_api (HTTPS)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None  # adresse d'expédition, ex. ragoria@exemple.org
    smtp_from_name: str = "Ragoria"
    welcome_link_ttl_hours: int = 72  # lien « Choisir mon mot de passe » du courriel de bienvenue


@lru_cache
def get_settings() -> Settings:
    return Settings()
