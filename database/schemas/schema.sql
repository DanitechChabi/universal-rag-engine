-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- =============================================================================
-- Universal RAG Engine — schéma de référence PostgreSQL (phase 0)
--
-- Source de vérité pour la conception. À partir de la phase 1, le schéma est
-- appliqué par des migrations Alembic qui doivent produire exactement ce schéma
-- (test de cohérence prévu dans docs/TESTING.md).
--
-- Principes (docs/DATABASE.md, docs/SECURITY.md) :
--   * org_id sur toutes les tables métier ; clés étrangères composites
--     (org_id, id) pour interdire tout lien entre deux organisations ;
--   * Row Level Security forcée : sans organisation courante
--     (SET urag.org_id), aucune ligne n'est visible ni modifiable ;
--   * fermé par défaut : un document dont les droits sont incertains
--     n'a aucune clé d'accès ;
--   * journal d'audit en ajout seul.
--
-- Testé avec PostgreSQL 16 : database/tests/test_schema.sh
-- =============================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Configuration plein texte française insensible aux accents.
CREATE TEXT SEARCH CONFIGURATION urag_fr (COPY = french);
ALTER TEXT SEARCH CONFIGURATION urag_fr
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;

-- Organisation courante, fixée par l'application à chaque transaction :
--   SET LOCAL urag.org_id = '<uuid>';
-- Absente ou vide ⇒ NULL ⇒ aucune ligne visible.
CREATE FUNCTION urag_current_org() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('urag.org_id', true), '')::uuid $$;

-- Format des clés d'accès : u:, g:, sp:, xu:, xg: suivis d'un UUID.
CREATE FUNCTION urag_valid_access_keys(keys text[]) RETURNS boolean
    LANGUAGE sql IMMUTABLE
    AS $$ SELECT coalesce(bool_and(k ~ '^(u|g|sp|xu|xg):[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'), true)
          FROM unnest(keys) AS k $$;

-- Visibilité d'un document pour un utilisateur (ADR-0020) : au moins une clé d'accès commune
-- et aucune clé de refus commune. Seule règle utilisée par la recherche, l'ouverture et les citations.
CREATE FUNCTION urag_doc_visible(access_keys text[], deny_keys text[], user_keys text[]) RETURNS boolean
    LANGUAGE sql IMMUTABLE
    AS $$ SELECT access_keys && user_keys AND NOT (deny_keys && user_keys) $$;

-- -----------------------------------------------------------------------------
-- Types
-- -----------------------------------------------------------------------------
CREATE TYPE user_role       AS ENUM ('super_admin', 'org_admin', 'doc_admin', 'user', 'auditor');
CREATE TYPE account_status  AS ENUM ('active', 'disabled');
CREATE TYPE principal_kind  AS ENUM ('user', 'group');
CREATE TYPE source_kind     AS ENUM ('local_files', 'mfiles', 'simulator', 'google_drive', 'user_upload', 'microsoft365', 'notion', 'slack', 'imap', 'webdav', 'outlook', 'gmail', 'onedrive', 'dropbox', 'alfresco');  -- user_upload : migration 0016 (ADR-0038) ; microsoft365 : 0026 (ADR-0066) ; notion : 0027 (ADR-0068) ; slack : 0028 (ADR-0076)
CREATE TYPE source_status   AS ENUM ('active', 'disabled', 'error');
CREATE TYPE index_status    AS ENUM ('pending', 'processing', 'indexed', 'indexed_with_warning',
                                     'failed', 'excluded', 'deleted');
CREATE TYPE acl_status      AS ENUM ('complete', 'uncertain');
CREATE TYPE job_status      AS ENUM ('queued', 'running', 'succeeded', 'failed', 'cancelled');
CREATE TYPE message_role    AS ENUM ('user', 'assistant');
CREATE TYPE model_purpose   AS ENUM ('chat', 'embedding', 'rerank');
CREATE TYPE model_locality  AS ENUM ('local', 'external');
CREATE TYPE provider_kind   AS ENUM ('ollama', 'openai_compatible', 'anthropic', 'gemini', 'openai',
                                     'openrouter', 'groq', 'mistral', 'bedrock');
CREATE TYPE ai_policy_mode  AS ENUM ('local_only', 'hybrid', 'cloud_allowed');
CREATE TYPE embedding_state AS ENUM ('building', 'active', 'retired');
CREATE TYPE rename_status   AS ENUM ('pending', 'proposed', 'incomplete', 'unchanged', 'applied', 'refused',
                                     'failed', 'stale', 'reverted');  -- migration 0018 (ADR-0040)
CREATE TYPE space_kind      AS ENUM ('general', 'equipe', 'client', 'projet', 'personnel');  -- 0022 (ADR-0060)
CREATE TYPE agent_visibility AS ENUM ('private', 'shared', 'organization');               -- 0022 (ADR-0060)

-- -----------------------------------------------------------------------------
-- Organisations, utilisateurs, groupes, rôles
-- -----------------------------------------------------------------------------
CREATE TABLE organizations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    slug        text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id           uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    login            text NOT NULL CHECK (length(login) BETWEEN 2 AND 120),
    display_name     text NOT NULL,
    email            text,
    password_hash    text,                 -- Argon2id ; NULL si authentification externe (LDAP, plus tard)
    status           account_status NOT NULL DEFAULT 'active',
    failed_logins    integer NOT NULL DEFAULT 0 CHECK (failed_logins >= 0),
    locked_until     timestamptz,
    last_login_at    timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id)
);
-- Préférences de réponse (ADR-0042, migration 0019) : colonne ajoutée en fin de table.
ALTER TABLE users ADD COLUMN preferences jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(preferences) = 'object');
-- Identifiant de connexion unique sur l'installation (insensible à la casse).
CREATE UNIQUE INDEX users_login_uq ON users (lower(login));

CREATE TABLE user_roles (
    org_id   uuid NOT NULL,
    user_id  uuid NOT NULL,
    role     user_role NOT NULL,
    PRIMARY KEY (user_id, role),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);

CREATE TABLE groups (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    UNIQUE (org_id, name)
);

CREATE TABLE group_members (
    org_id    uuid NOT NULL,
    group_id  uuid NOT NULL,
    user_id   uuid NOT NULL,
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (org_id, group_id) REFERENCES groups(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, user_id)  REFERENCES users(org_id, id)  ON DELETE CASCADE
);

-- Sessions : seul le hachage du jeton de rafraîchissement est stocké.
CREATE TABLE sessions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL,
    user_id             uuid NOT NULL,
    refresh_token_hash  bytea NOT NULL UNIQUE,
    family_id           uuid NOT NULL,        -- rotation : réutilisation détectée ⇒ famille révoquée
    created_at          timestamptz NOT NULL DEFAULT now(),
    expires_at          timestamptz NOT NULL,
    revoked_at          timestamptz,
    ip                  inet,
    user_agent          text,
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);
CREATE INDEX sessions_user_idx ON sessions (user_id) WHERE revoked_at IS NULL;

-- Récupération de compte (§10.2, migration 0011) : code à usage unique émis par un
-- administrateur ; seul son hachage est stocké.
CREATE TABLE password_resets (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL,
    user_id     uuid NOT NULL,
    code_hash   text NOT NULL,
    expires_at  timestamptz NOT NULL,
    used_at     timestamptz,
    created_by  uuid,
    created_at  timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);
CREATE INDEX password_resets_user_idx ON password_resets (user_id) WHERE used_at IS NULL;

-- -----------------------------------------------------------------------------
-- Secrets chiffrés (AES-256-GCM, clé maîtresse hors base) — ADR-0012
-- -----------------------------------------------------------------------------
CREATE TABLE secrets (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id       uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    purpose      text NOT NULL,                 -- ex. 'source:mfiles', 'provider:anthropic'
    key_version  integer NOT NULL CHECK (key_version > 0),
    nonce        bytea NOT NULL CHECK (length(nonce) = 12),
    ciphertext   bytea NOT NULL,                -- inclut l'étiquette GCM
    created_at   timestamptz NOT NULL DEFAULT now(),
    rotated_at   timestamptz,
    UNIQUE (org_id, id)
);

-- -----------------------------------------------------------------------------
-- Espaces documentaires et sources
-- -----------------------------------------------------------------------------
CREATE TABLE spaces (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    name        text NOT NULL,
    description text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    UNIQUE (org_id, name)
);
-- Type d'espace (ADR-0060, migration 0022) : équipe, client, projet ; « personnel » = Mes documents.
ALTER TABLE spaces ADD COLUMN kind space_kind NOT NULL DEFAULT 'general';

-- Qui peut interroger un espace (en plus des droits propres à chaque document).
CREATE TABLE space_grants (
    org_id          uuid NOT NULL,
    space_id        uuid NOT NULL,
    principal_type  principal_kind NOT NULL,
    principal_id    uuid NOT NULL,      -- users.id ou groups.id (vérifié par l'application)
    PRIMARY KEY (space_id, principal_type, principal_id),
    FOREIGN KEY (org_id, space_id) REFERENCES spaces(org_id, id) ON DELETE CASCADE
);

-- Règles de nommage des documents (ADR-0040).
CREATE TABLE naming_rules (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name        text NOT NULL,
    definition  jsonb NOT NULL,              -- modèle et champs, validés par l'application
    is_default  boolean NOT NULL DEFAULT false,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    updated_by  uuid,
    UNIQUE (org_id, id),
    UNIQUE (org_id, name)
);
CREATE UNIQUE INDEX naming_rules_one_default ON naming_rules (org_id) WHERE is_default;

CREATE TABLE sources (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id             uuid NOT NULL,
    space_id           uuid NOT NULL,
    kind               source_kind NOT NULL,
    name               text NOT NULL,
    config             jsonb NOT NULL DEFAULT '{}'::jsonb,   -- paramètres non secrets uniquement
    secret_id          uuid,                                 -- identifiants de connexion chiffrés
    status             source_status NOT NULL DEFAULT 'active',
    enabled            boolean NOT NULL DEFAULT true,
    -- Fermé par défaut : sans droits propres aux documents (fichiers locaux),
    -- les documents héritent des membres de l'espace seulement si l'administrateur l'a voulu.
    inherit_space_access boolean NOT NULL DEFAULT false,
    supports_late_check  boolean NOT NULL DEFAULT false,     -- revérification des droits à la question
    sync_cursor        jsonb,                                -- curseur de synchronisation incrémentale
    last_sync_at       timestamptz,
    last_sync_status   text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    last_full_sync_at  timestamptz,                          -- dernier contrôle complet (migration 0015)
    rename_enabled     boolean NOT NULL DEFAULT false,       -- renommage autorisé (ADR-0040, migration 0018)
    naming_rule_id     uuid,                                 -- règle de nommage ; défaut de l'organisation sinon
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, space_id)  REFERENCES spaces(org_id, id)  ON DELETE RESTRICT,
    FOREIGN KEY (org_id, secret_id) REFERENCES secrets(org_id, id) ON DELETE RESTRICT,
    CHECK (NOT (config ?| ARRAY['password', 'api_key', 'token', 'secret'])),
    CONSTRAINT sources_naming_rule_fk FOREIGN KEY (org_id, naming_rule_id)
        REFERENCES naming_rules(org_id, id) ON DELETE SET NULL (naming_rule_id)
);

-- -----------------------------------------------------------------------------
-- Identités externes (ex. utilisateurs et groupes M-Files) — ADR-0016
-- -----------------------------------------------------------------------------
CREATE TABLE external_principals (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL,
    source_id     uuid NOT NULL,
    kind          principal_kind NOT NULL,
    external_id   text NOT NULL,
    display_name  text,
    synced_at     timestamptz NOT NULL DEFAULT now(),
    login         text,                    -- identifiant dans la source (proposition de correspondance)
    email         text,                    -- courriel dans la source (proposition de correspondance)
    UNIQUE (org_id, id),
    UNIQUE (source_id, kind, external_id),
    FOREIGN KEY (org_id, source_id) REFERENCES sources(org_id, id) ON DELETE CASCADE
);

-- Appartenance des utilisateurs externes aux groupes externes (synchronisée depuis la source).
CREATE TABLE external_group_members (
    org_id                 uuid NOT NULL,
    external_group_id      uuid NOT NULL,
    external_user_id       uuid NOT NULL,
    PRIMARY KEY (external_group_id, external_user_id),
    FOREIGN KEY (org_id, external_group_id) REFERENCES external_principals(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, external_user_id)  REFERENCES external_principals(org_id, id) ON DELETE CASCADE
);

-- Correspondance compte local ↔ utilisateur externe (saisie, import, ou LDAP plus tard).
CREATE TABLE principal_links (
    org_id                 uuid NOT NULL,
    user_id                uuid NOT NULL,
    external_principal_id  uuid NOT NULL,
    verified               boolean NOT NULL DEFAULT false,
    created_at             timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, external_principal_id),
    UNIQUE (external_principal_id),       -- une identité externe ⇒ un seul compte local
    FOREIGN KEY (org_id, user_id)               REFERENCES users(org_id, id)               ON DELETE CASCADE,
    FOREIGN KEY (org_id, external_principal_id) REFERENCES external_principals(org_id, id) ON DELETE CASCADE
);

-- -----------------------------------------------------------------------------
-- Profils d'embedding (dimension et version enregistrées) — section 9.6
-- -----------------------------------------------------------------------------
CREATE TABLE embedding_profiles (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    model_name       text NOT NULL,
    model_revision   text NOT NULL,
    dimension        integer NOT NULL CHECK (dimension > 0),
    has_sparse       boolean NOT NULL DEFAULT false,
    collection_name  text NOT NULL UNIQUE CHECK (collection_name ~ '^[a-z0-9_]{1,64}$'),
    state            embedding_state NOT NULL DEFAULT 'building',
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (model_name, model_revision)
);
-- Un seul profil actif à la fois (réindexation : nouveau profil « building », puis bascule).
CREATE UNIQUE INDEX embedding_profiles_one_active ON embedding_profiles ((true)) WHERE state = 'active';

-- -----------------------------------------------------------------------------
-- Documents, versions, fragments
-- -----------------------------------------------------------------------------
CREATE TABLE documents (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              uuid NOT NULL,
    source_id           uuid NOT NULL,
    external_id         text NOT NULL,
    title               text NOT NULL,
    filename            text,
    extension           text,
    mime_type           text,
    size_bytes          bigint CHECK (size_bytes >= 0),
    source_created_at   timestamptz,
    source_modified_at  timestamptz,
    source_version      text,                  -- version telle que connue de la source
    author              text,
    doc_class           text,
    location            text,                  -- chemin ou emplacement dans la source
    metadata            jsonb NOT NULL DEFAULT '{}'::jsonb,   -- métadonnées métier normalisées
    source_metadata     jsonb NOT NULL DEFAULT '{}'::jsonb,   -- champ extensible propre à la GED
    sha256              bytea CHECK (sha256 IS NULL OR length(sha256) = 32),
    -- Droits : clés d'accès effectives (docs/SECURITY.md). Vide ⇒ personne.
    access_keys         text[] NOT NULL DEFAULT '{}',
    acl_status          acl_status NOT NULL DEFAULT 'uncertain',
    acl_snapshot        jsonb,                 -- droits bruts de la source, pour l'audit
    acl_synced_at       timestamptz,
    status              index_status NOT NULL DEFAULT 'pending',
    status_detail       text,
    current_version_id  uuid,
    excluded            boolean NOT NULL DEFAULT false,
    deleted_at          timestamptz,           -- supprimé de la source ou retiré de l'index
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    -- Refus explicites de la source (ADR-0020) : une clé commune avec l'utilisateur l'emporte sur tout accès.
    deny_keys           text[] NOT NULL DEFAULT '{}',
    UNIQUE (org_id, id),
    UNIQUE (source_id, external_id),           -- idempotence de la synchronisation
    FOREIGN KEY (org_id, source_id) REFERENCES sources(org_id, id) ON DELETE CASCADE,
    CHECK (acl_status = 'complete' OR access_keys = '{}'),        -- fermé par défaut
    CHECK (urag_valid_access_keys(access_keys)),
    CONSTRAINT documents_deny_keys_valid CHECK (urag_valid_access_keys(deny_keys)),
    CONSTRAINT documents_deny_keys_closed CHECK (acl_status = 'complete' OR deny_keys = '{}')
);
CREATE INDEX documents_access_keys_gin ON documents USING gin (access_keys);
CREATE INDEX documents_source_status_idx ON documents (source_id, status);
CREATE INDEX documents_title_trgm ON documents USING gin (title gin_trgm_ops);

CREATE TABLE document_versions (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id                uuid NOT NULL,
    document_id           uuid NOT NULL,
    source_version        text,
    sha256                bytea NOT NULL CHECK (length(sha256) = 32),
    embedding_profile_id  uuid REFERENCES embedding_profiles(id),
    extractor             text,                -- ex. 'pypdfium2/4.x', pour réindexer si l'outil évolue
    ocr_engine            text,                -- NULL si pas d'OCR
    ocr_min_confidence    real CHECK (ocr_min_confidence BETWEEN 0 AND 1),
    page_count            integer CHECK (page_count >= 0),
    chunk_count           integer NOT NULL DEFAULT 0 CHECK (chunk_count >= 0),
    language              text,
    status                index_status NOT NULL DEFAULT 'processing',
    warnings              jsonb NOT NULL DEFAULT '[]'::jsonb,
    error                 text,
    created_at            timestamptz NOT NULL DEFAULT now(),
    indexed_at            timestamptz,
    superseded_at         timestamptz,         -- remplacée par une version plus récente (traçabilité)
    context               text,                -- titre et date du document, rappelés en tête des passages
    pipeline_version      integer NOT NULL DEFAULT 1,  -- version du traitement d'indexation (réindexation)
    -- Questions auxquelles le document répond, trouvées sans IA (ADR-0148) : {"v": version des règles, "q": [...]}
    questions             jsonb CONSTRAINT document_versions_questions_ck
                              CHECK (questions IS NULL OR coalesce(jsonb_typeof(questions -> 'q'), '') = 'array'),
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE
);
-- Idempotence : une version par contenu, profil d'embedding, moteur OCR, version du traitement et lecteur : un fichier
-- inchangé mais mieux lu a une nouvelle version, l'ancienne répond jusqu'à la bascule (migration 0043, ADR-0142).
CREATE UNIQUE INDEX document_versions_content_uq
    ON document_versions (document_id, sha256, embedding_profile_id, coalesce(ocr_engine, ''), pipeline_version,
                          coalesce(extractor, ''));

ALTER TABLE documents
    ADD CONSTRAINT documents_current_version_fk
    FOREIGN KEY (org_id, current_version_id) REFERENCES document_versions(org_id, id)
    ON DELETE SET NULL (current_version_id) DEFERRABLE INITIALLY DEFERRED;

-- Le texte des fragments est stocké ici (source unique) ; Qdrant ne garde que
-- les vecteurs et les champs de filtre. ADR-0005.
CREATE TABLE chunks (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),   -- = identifiant du point Qdrant
    org_id        uuid NOT NULL,
    document_id   uuid NOT NULL,
    version_id    uuid NOT NULL,
    ordinal       integer NOT NULL CHECK (ordinal >= 0),
    text          text NOT NULL,
    page_start    integer CHECK (page_start >= 1),
    page_end      integer CHECK (page_end >= page_start),
    section_path  text[],                     -- titres englobants
    kind          text NOT NULL DEFAULT 'text' CHECK (kind IN ('text', 'table', 'list', 'ocr', 'navigation')),
    language      text,
    token_count   integer CHECK (token_count >= 0),
    tsv           tsvector GENERATED ALWAYS AS (
                      to_tsvector(CASE WHEN language = 'en' THEN 'english'::regconfig
                                       ELSE 'urag_fr'::regconfig END, text)) STORED,
    -- Consignes adressées à une IA détectées dans le passage : écarté du contexte (docs/SECURITY.md §6).
    suspicious        boolean NOT NULL DEFAULT false,
    suspicious_reason text,
    UNIQUE (org_id, id),
    UNIQUE (version_id, ordinal),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, version_id)  REFERENCES document_versions(org_id, id) ON DELETE CASCADE
);
CREATE INDEX chunks_tsv_gin  ON chunks USING gin (tsv);
CREATE INDEX chunks_trgm_gin ON chunks USING gin (text gin_trgm_ops);   -- références exactes
CREATE INDEX chunks_document_idx ON chunks (document_id);

-- Fragments interrogeables : version courante, document non supprimé, non exclu, droits complets.
CREATE VIEW searchable_chunks WITH (security_barrier = true, security_invoker = true) AS
SELECT c.*, d.source_id, d.access_keys, d.doc_class, d.title, d.source_modified_at, d.deny_keys
FROM chunks c
JOIN documents d ON d.org_id = c.org_id AND d.id = c.document_id
WHERE c.version_id = d.current_version_id
  AND d.deleted_at IS NULL
  AND NOT d.excluded
  AND d.acl_status = 'complete'
  AND d.status IN ('indexed', 'indexed_with_warning');

-- Renommage assisté : lots et propositions (ADR-0040).
CREATE TABLE rename_batches (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id         uuid NOT NULL,
    source_id      uuid NOT NULL,
    rule_name      text NOT NULL,
    rule_snapshot  jsonb NOT NULL,           -- règle appliquée, conservée pour l'audit
    created_by     uuid NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, source_id)  REFERENCES sources(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, created_by) REFERENCES users(org_id, id)   ON DELETE CASCADE
);

CREATE TABLE rename_proposals (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id         uuid NOT NULL,
    batch_id       uuid NOT NULL,
    document_id    uuid NOT NULL,
    old_name       text NOT NULL,
    proposed_name  text,
    final_name     text,
    fields         jsonb NOT NULL DEFAULT '[]'::jsonb,   -- valeurs et passages justificatifs
    fingerprint    text,                     -- version du fichier quand la proposition a été faite
    status         rename_status NOT NULL DEFAULT 'pending',
    detail         text,
    decided_by     uuid,
    decided_at     timestamptz,
    applied_at     timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    UNIQUE (batch_id, document_id),
    FOREIGN KEY (org_id, batch_id)    REFERENCES rename_batches(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id)      ON DELETE CASCADE,
    CHECK (status NOT IN ('applied', 'reverted') OR (final_name IS NOT NULL AND decided_by IS NOT NULL))
);
CREATE INDEX rename_proposals_document_idx ON rename_proposals (document_id);

-- -----------------------------------------------------------------------------
-- Conversations, messages, citations
-- -----------------------------------------------------------------------------
CREATE TABLE conversations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL,
    user_id     uuid NOT NULL,
    title       text NOT NULL DEFAULT 'Nouvelle conversation',
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);
CREATE INDEX conversations_user_idx ON conversations (user_id, updated_at DESC) WHERE deleted_at IS NULL;

CREATE TABLE messages (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id           uuid NOT NULL,
    conversation_id  uuid NOT NULL,
    role             message_role NOT NULL,
    content          text NOT NULL,
    model_id         uuid,
    locality         model_locality,
    tokens_in        integer CHECK (tokens_in >= 0),
    tokens_out       integer CHECK (tokens_out >= 0),
    latency_ms       integer CHECK (latency_ms >= 0),
    insufficient     boolean NOT NULL DEFAULT false,   -- « les documents ne permettent pas de répondre »
    feedback         smallint CHECK (feedback IN (-1, 1)),
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, conversation_id) REFERENCES conversations(org_id, id) ON DELETE CASCADE
);
CREATE INDEX messages_conversation_idx ON messages (conversation_id, created_at);
-- Documents joints à la question (ADR-0041, migration 0020) : colonne ajoutée en fin de table.
ALTER TABLE messages ADD COLUMN attached_documents uuid[] NOT NULL DEFAULT '{}'
    CHECK (cardinality(attached_documents) <= 5);
-- Sources web d'une réponse (ADR-0056, migration 0021) : copie figée des pages citées.
ALTER TABLE messages ADD COLUMN web_sources jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(web_sources) = 'array' AND jsonb_array_length(web_sources) <= 5);
-- Démarche d'une analyse avancée (ADR-0061, migration 0023) : sous-questions de la recherche
-- approfondie, versions comparées. Copie figée, rejouée à l'ouverture de la conversation.
ALTER TABLE messages ADD COLUMN analysis jsonb
    CHECK (analysis IS NULL OR (jsonb_typeof(analysis) = 'object' AND pg_column_size(analysis) <= 16384));

-- Une citation garde une copie de l'extrait : la conversation reste lisible si le
-- document change, mais l'accès au document est revérifié à chaque consultation.
CREATE TABLE citations (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id       uuid NOT NULL,
    message_id   uuid NOT NULL,
    rank         integer NOT NULL CHECK (rank >= 1),
    chunk_id     uuid,                     -- NULL si le fragment a depuis été supprimé
    document_id  uuid NOT NULL,
    version_id   uuid,
    page_start   integer,
    page_end     integer,
    excerpt      text NOT NULL,
    also_in      uuid[] NOT NULL DEFAULT '{}',  -- autres documents contenant le même passage (ADR-0083)
    UNIQUE (message_id, rank),
    FOREIGN KEY (org_id, message_id)  REFERENCES messages(org_id, id)  ON DELETE CASCADE,
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, chunk_id)    REFERENCES chunks(org_id, id)    ON DELETE SET NULL (chunk_id)
);

-- -----------------------------------------------------------------------------
-- Fournisseurs et modèles IA, politique, consommation
-- -----------------------------------------------------------------------------
CREATE TABLE ai_providers (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL,
    kind        provider_kind NOT NULL,
    name        text NOT NULL,
    endpoint    text,
    locality    model_locality NOT NULL,
    secret_id   uuid,
    enabled     boolean NOT NULL DEFAULT false,   -- désactivé tant que non configuré
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    UNIQUE (org_id, name),
    FOREIGN KEY (org_id, secret_id) REFERENCES secrets(org_id, id) ON DELETE RESTRICT,
    CHECK (kind <> 'ollama' OR locality = 'local'),
    CHECK (kind::text NOT IN ('anthropic', 'gemini', 'openai', 'openrouter', 'groq', 'mistral', 'bedrock')
           OR locality = 'external')
);

CREATE TABLE ai_models (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id            uuid NOT NULL,
    provider_id       uuid NOT NULL,
    name              text NOT NULL,
    purpose           model_purpose NOT NULL,
    context_window    integer CHECK (context_window > 0),
    max_output_tokens integer CHECK (max_output_tokens > 0),
    temperature       real CHECK (temperature BETWEEN 0 AND 2),
    timeout_s         integer NOT NULL DEFAULT 120 CHECK (timeout_s > 0),
    max_concurrency   integer NOT NULL DEFAULT 1 CHECK (max_concurrency > 0),
    priority          integer NOT NULL DEFAULT 100,
    enabled           boolean NOT NULL DEFAULT false,
    available         boolean NOT NULL DEFAULT false,   -- dernier test de disponibilité
    last_checked_at   timestamptz,
    input_cost_per_mtok   numeric(12, 6),               -- estimation des coûts (API externes)
    output_cost_per_mtok  numeric(12, 6),
    UNIQUE (org_id, id),
    UNIQUE (provider_id, name, purpose),
    FOREIGN KEY (org_id, provider_id) REFERENCES ai_providers(org_id, id) ON DELETE CASCADE
);

ALTER TABLE messages
    ADD CONSTRAINT messages_model_fk FOREIGN KEY (org_id, model_id)
    REFERENCES ai_models(org_id, id) ON DELETE SET NULL (model_id);

-- Une politique par organisation. Par défaut : local uniquement.
CREATE TABLE ai_policies (
    org_id                        uuid PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
    mode                          ai_policy_mode NOT NULL DEFAULT 'local_only',
    allow_external_questions      boolean NOT NULL DEFAULT false,
    allow_external_documents      boolean NOT NULL DEFAULT false,
    notify_user_on_external       boolean NOT NULL DEFAULT true,
    allow_fallback_to_external    boolean NOT NULL DEFAULT false,
    updated_at                    timestamptz NOT NULL DEFAULT now(),
    CHECK (mode <> 'local_only' OR NOT (allow_external_questions OR allow_external_documents
                                         OR allow_fallback_to_external)),
    CHECK (mode = 'cloud_allowed' OR NOT allow_external_documents OR mode = 'hybrid')
);

-- -----------------------------------------------------------------------------
-- Agents IA personnalisés (ADR-0060, migration 0022). Un agent restreint, il n'élargit jamais :
-- les passages restent filtrés par les clés d'accès de la personne qui pose la question.
-- -----------------------------------------------------------------------------
CREATE TABLE agents (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    owner_id      uuid,                       -- NULL : créateur parti, agent géré par les administrateurs
    name          text NOT NULL CHECK (length(btrim(name)) BETWEEN 2 AND 80),
    description   text NOT NULL DEFAULT '' CHECK (length(description) <= 300),
    icon          text NOT NULL DEFAULT 'sparkle' CHECK (icon ~ '^[a-z][a-z-]{1,23}$'),
    color         text NOT NULL DEFAULT 'or' CHECK (color ~ '^[a-z]{2,12}$'),
    instructions  text NOT NULL DEFAULT '' CHECK (length(instructions) <= 4000),
    default_task  text NOT NULL DEFAULT 'question'
                  CONSTRAINT agents_default_task_check
                  CHECK (default_task IN ('question', 'discussion', 'synthese', 'comparaison',
                                          'chronologie', 'extraction',
                                          'approfondie', 'contradictions', 'versions')),  -- 0023
    starters      text[] NOT NULL DEFAULT '{}'
                  CHECK (cardinality(starters) <= 4 AND array_position(starters, NULL) IS NULL),
    web           boolean NOT NULL DEFAULT false,  -- proposé à l'ouverture ; politique toujours appliquée
    model_id      uuid,
    visibility    agent_visibility NOT NULL DEFAULT 'private',
    template      text CHECK (template ~ '^[a-z][a-z-]{1,31}$'),
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, owner_id) REFERENCES users(org_id, id) ON DELETE SET NULL (owner_id),
    FOREIGN KEY (org_id, model_id) REFERENCES ai_models(org_id, id) ON DELETE SET NULL (model_id),
    CHECK (owner_id IS NOT NULL OR visibility <> 'private')
);
CREATE INDEX agents_owner_idx ON agents (owner_id);

-- Périmètre : des espaces ou des sources, jamais les deux sur une même ligne.
CREATE TABLE agent_scopes (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id     uuid NOT NULL,
    agent_id   uuid NOT NULL,
    space_id   uuid,
    source_id  uuid,
    FOREIGN KEY (org_id, agent_id)  REFERENCES agents(org_id, id)  ON DELETE CASCADE,
    FOREIGN KEY (org_id, space_id)  REFERENCES spaces(org_id, id)  ON DELETE CASCADE,
    FOREIGN KEY (org_id, source_id) REFERENCES sources(org_id, id) ON DELETE CASCADE,
    CHECK (num_nonnulls(space_id, source_id) = 1)
);
CREATE UNIQUE INDEX agent_scopes_uq ON agent_scopes (agent_id, coalesce(space_id, source_id));

-- Partage d'un agent « shared » : personnes et groupes (vérifiés par l'application).
CREATE TABLE agent_grants (
    org_id          uuid NOT NULL,
    agent_id        uuid NOT NULL,
    principal_type  principal_kind NOT NULL,
    principal_id    uuid NOT NULL,
    PRIMARY KEY (agent_id, principal_type, principal_id),
    FOREIGN KEY (org_id, agent_id) REFERENCES agents(org_id, id) ON DELETE CASCADE
);

-- Une conversation retient son agent ; si l'agent est supprimé, la conversation reste.
ALTER TABLE conversations ADD COLUMN agent_id uuid;
ALTER TABLE conversations
    ADD CONSTRAINT conversations_agent_fk FOREIGN KEY (org_id, agent_id)
    REFERENCES agents(org_id, id) ON DELETE SET NULL (agent_id);

-- -----------------------------------------------------------------------------
-- Workflows (ADR-0062, migration 0024) : tâches, affectation, validation humaine, circuits à étapes.
-- Rien ne s'exécute sans une personne ; le lien vers un document est revérifié à chaque lecture.
-- -----------------------------------------------------------------------------
CREATE TYPE task_status     AS ENUM ('bloquee', 'a_faire', 'en_cours', 'terminee', 'annulee');
CREATE TYPE task_kind       AS ENUM ('tache', 'validation');
CREATE TYPE workflow_status AS ENUM ('en_cours', 'termine', 'refuse', 'annule');

CREATE TABLE workflows (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    title         text NOT NULL CHECK (length(btrim(title)) BETWEEN 3 AND 200),
    description   text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),
    template      text CHECK (template ~ '^[a-z][a-z-]{1,31}$'),
    status        workflow_status NOT NULL DEFAULT 'en_cours',
    created_by    uuid,                       -- NULL : auteur parti, circuit géré par les administrateurs
    document_id   uuid,
    message_id    uuid,                       -- réponse d'origine (visible de l'auteur de la conversation seul)
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz,
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, created_by)  REFERENCES users(org_id, id)     ON DELETE SET NULL (created_by),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE SET NULL (document_id),
    FOREIGN KEY (org_id, message_id)  REFERENCES messages(org_id, id)  ON DELETE SET NULL (message_id),
    CHECK ((status = 'en_cours') = (completed_at IS NULL))
);
CREATE INDEX workflows_created_by_idx ON workflows (created_by, status);

CREATE TABLE tasks (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    workflow_id   uuid,
    position      smallint CHECK (position BETWEEN 1 AND 8),
    kind          task_kind NOT NULL DEFAULT 'tache',
    title         text NOT NULL CHECK (length(btrim(title)) BETWEEN 3 AND 200),
    description   text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),
    status        task_status NOT NULL DEFAULT 'a_faire',
    priority      text NOT NULL DEFAULT 'normale' CHECK (priority IN ('basse', 'normale', 'haute')),
    due_date      date,
    origin        text NOT NULL DEFAULT 'manuelle' CHECK (origin IN ('manuelle', 'suggestion', 'circuit')),
    created_by    uuid,
    assignee_id   uuid,
    assignee_seen boolean NOT NULL DEFAULT false,  -- la personne affectée a ouvert la tâche
    document_id   uuid,
    message_id    uuid,
    decision      text CHECK (decision IN ('approuve', 'corrections', 'refuse')),
    decided_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz,
    UNIQUE (org_id, id),
    UNIQUE (workflow_id, position),
    FOREIGN KEY (org_id, workflow_id) REFERENCES workflows(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, created_by)  REFERENCES users(org_id, id)     ON DELETE SET NULL (created_by),
    FOREIGN KEY (org_id, assignee_id) REFERENCES users(org_id, id)     ON DELETE SET NULL (assignee_id),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE SET NULL (document_id),
    FOREIGN KEY (org_id, message_id)  REFERENCES messages(org_id, id)  ON DELETE SET NULL (message_id),
    CHECK ((workflow_id IS NULL) = (position IS NULL)),
    CHECK (status <> 'bloquee' OR workflow_id IS NOT NULL),
    CHECK ((status IN ('terminee', 'annulee')) = (completed_at IS NOT NULL)),
    CHECK (decision IS NULL OR kind = 'validation'),
    CHECK ((decision IS NULL) = (decided_at IS NULL)),
    CHECK (kind = 'tache' OR status <> 'terminee' OR decision IS NOT NULL)  -- une validation se clôt par une décision
);
CREATE INDEX tasks_assignee_idx ON tasks (assignee_id, status);
CREATE INDEX tasks_created_by_idx ON tasks (created_by, status);
CREATE INDEX tasks_message_idx ON tasks (message_id) WHERE message_id IS NOT NULL;

-- Fil d'activité d'une tâche ou d'un circuit : commentaires et changements (texte des personnes).
CREATE TABLE task_events (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id       uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    task_id      uuid,
    workflow_id  uuid,
    actor_id     uuid,
    kind         text NOT NULL CHECK (kind IN ('creation', 'commentaire', 'affectation', 'statut', 'echeance',
                                                'decision', 'modification', 'circuit')),
    body         text NOT NULL DEFAULT '' CHECK (length(body) <= 2000),
    data         jsonb NOT NULL DEFAULT '{}'::jsonb
                 CHECK (jsonb_typeof(data) = 'object' AND pg_column_size(data) <= 2048),
    created_at   timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, task_id)     REFERENCES tasks(org_id, id)     ON DELETE CASCADE,
    FOREIGN KEY (org_id, workflow_id) REFERENCES workflows(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, actor_id)    REFERENCES users(org_id, id)     ON DELETE SET NULL (actor_id),
    CHECK (num_nonnulls(task_id, workflow_id) >= 1),
    CHECK (kind <> 'commentaire' OR length(btrim(body)) >= 1)
);
CREATE INDEX task_events_task_idx ON task_events (task_id, id);
CREATE INDEX task_events_workflow_idx ON task_events (workflow_id, id);

-- Actions suggérées sous une réponse : copie figée, revue sans nouvel appel au modèle.
ALTER TABLE messages ADD COLUMN actions jsonb
    CHECK (actions IS NULL OR (jsonb_typeof(actions) = 'array' AND pg_column_size(actions) <= 8192));
-- Données masquées avant l'IA en ligne (ADR-0117, migration 0041) : nombre par nature, jamais les valeurs.
ALTER TABLE messages ADD COLUMN ai_masking jsonb
    CHECK (ai_masking IS NULL OR (jsonb_typeof(ai_masking) = 'object' AND pg_column_size(ai_masking) <= 1024));

-- -----------------------------------------------------------------------------
-- Entreprise (ADR-0064, migration 0025)
-- -----------------------------------------------------------------------------

-- Identités de l'annuaire rattachées à un compte : la paire (émetteur, sub) désigne une personne.
CREATE TABLE user_identities (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id         uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    user_id        uuid NOT NULL,
    issuer         text NOT NULL CHECK (issuer ~ '^https://' AND length(issuer) <= 500),
    subject        text NOT NULL CHECK (length(subject) BETWEEN 1 AND 255),
    created_at     timestamptz NOT NULL DEFAULT now(),
    last_login_at  timestamptz,
    UNIQUE (org_id, issuer, subject),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);
CREATE INDEX user_identities_user_idx ON user_identities (user_id);

-- Pages partagées par un lien (ADR-0101) : la page est hébergée chiffrée par Archivexa ; la clé du lien et la clé de
-- gestion restent ici, dans « secrets ». Le lien survit à la conversation, pas aux droits qui l'ont permis.
CREATE TABLE shared_pages (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    user_id         uuid NOT NULL,
    conversation_id uuid,                         -- réponse montrée ; peut avoir été supprimée depuis
    message_id      uuid,
    title           text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    remote_id       text NOT NULL UNIQUE CHECK (remote_id ~ '^[A-Za-z0-9_-]{22}$'),
    secret_id       uuid,                         -- NULL une fois le lien arrêté
    fingerprint     bytea NOT NULL CHECK (length(fingerprint) = 32),
    documents       jsonb NOT NULL DEFAULT '[]'::jsonb,   -- [{"document": uuid, "version": uuid}]
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    expires_at      timestamptz NOT NULL,
    stop_reason     text CHECK (stop_reason IN ('auteur', 'admin', 'document', 'compte', 'regle', 'fin')),
    stopped_at      timestamptz,                  -- arrêt confirmé par l'hébergement
    CHECK (stopped_at IS NULL OR stop_reason IS NOT NULL),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (org_id, secret_id) REFERENCES secrets(org_id, id) ON DELETE RESTRICT
);
CREATE INDEX shared_pages_user_idx ON shared_pages (user_id, created_at DESC);
CREATE INDEX shared_pages_open_idx ON shared_pages (org_id) WHERE stopped_at IS NULL;

-- Photos et logo envoyés par une personne pour ses sites (ADR-0111) : redimensionnés, sans leurs métadonnées
-- (position GPS, appareil). Visibles de leur seul auteur ; elles ne partent qu'avec le site téléchargé ou partagé.
CREATE TABLE site_images (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    user_id     uuid NOT NULL,
    ref         text NOT NULL CHECK (ref ~ '^p-[0-9a-f]{12}$'),   -- nom du fichier dans le site : images/<ref>.webp
    kind        text NOT NULL CHECK (kind IN ('photo', 'logo')),
    content     bytea NOT NULL CHECK (length(content) BETWEEN 1 AND 3000000),   -- WebP
    width       integer NOT NULL CHECK (width > 0),
    height      integer NOT NULL CHECK (height > 0),
    tint        text NOT NULL,                                    -- couleur moyenne, montrée pendant le chargement
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, user_id, ref),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE RESTRICT
);


-- Tickets d'entrée (ADR-0082) : connexion en un geste au compte de démonstration que le site vient de créer.
-- Seul le hachage SHA-256 est gardé ; usage unique ; 30 minutes au plus.
CREATE TABLE sign_in_tickets (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL,
    user_id       uuid NOT NULL,
    token_hash    bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    expires_at    timestamptz NOT NULL,
    used_at       timestamptz,
    created_by    uuid,
    created_at    timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE CASCADE
);

-- Jetons SCIM : seul le hachage SHA-256 est gardé ; un seul jeton actif par organisation.
CREATE TABLE scim_tokens (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    token_hash    bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    prefix        text NOT NULL CHECK (prefix ~ '^[A-Za-z0-9_-]{4,16}$'),
    created_by    uuid,
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_used_at  timestamptz,
    revoked_at    timestamptz,
    FOREIGN KEY (org_id, created_by) REFERENCES users(org_id, id) ON DELETE SET NULL (created_by)
);
CREATE UNIQUE INDEX scim_tokens_active_uq ON scim_tokens (org_id) WHERE revoked_at IS NULL;

-- Comptes et groupes tenus par l'annuaire.
ALTER TABLE users ADD COLUMN external_id text CHECK (length(external_id) BETWEEN 1 AND 255);
ALTER TABLE users ADD COLUMN managed_by text CHECK (managed_by IN ('scim'));
ALTER TABLE users ADD COLUMN deprovisioned_at timestamptz;
ALTER TABLE users ADD CONSTRAINT users_deprovisioned_disabled
    CHECK (deprovisioned_at IS NULL OR status = 'disabled');
CREATE UNIQUE INDEX users_external_id_uq ON users (org_id, external_id) WHERE external_id IS NOT NULL;
ALTER TABLE groups ADD COLUMN external_id text CHECK (length(external_id) BETWEEN 1 AND 255);
ALTER TABLE groups ADD COLUMN managed_by text CHECK (managed_by IN ('scim'));
CREATE UNIQUE INDEX groups_external_id_uq ON groups (org_id, external_id) WHERE external_id IS NOT NULL;

-- API publique (ADR-0084, migration 0032) : clés d'API par organisation, consommation comptée par mois et par minute.
-- Seul le hachage SHA-256 d'une clé est gardé ; la clé n'est montrée qu'une fois, à sa création.
-- Une clé agit avec les droits d'un compte de l'organisation, recalculés à chaque appel, et peut
-- seulement les restreindre (espaces, permissions) : elle ne voit jamais plus que ce compte.
CREATE TABLE api_keys (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    name          text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    token_hash    bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    prefix        text NOT NULL CHECK (prefix ~ '^[A-Za-z0-9_-]{8,16}$'),
    account_id    uuid NOT NULL,
    space_ids     uuid[] NOT NULL DEFAULT '{}',
    scopes        text[] NOT NULL CHECK (
        cardinality(scopes) >= 1
        AND scopes <@ ARRAY['questions', 'search', 'documents:read']::text[]),
    created_by    uuid,
    created_at    timestamptz NOT NULL DEFAULT now(),
    expires_at    timestamptz,
    last_used_at  timestamptz,
    revoked_at    timestamptz,
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, account_id) REFERENCES users(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, created_by) REFERENCES users(org_id, id) ON DELETE SET NULL (created_by)
);
CREATE INDEX api_keys_org_idx ON api_keys (org_id, created_at DESC);

-- Requêtes décomptées : une ligne par clé et par mois (le quota de l'organisation est la somme).
CREATE TABLE api_usage (
    org_id     uuid NOT NULL,
    key_id     uuid NOT NULL,
    month      date NOT NULL CHECK (extract(day FROM month) = 1),
    questions  integer NOT NULL DEFAULT 0 CHECK (questions >= 0),
    searches   integer NOT NULL DEFAULT 0 CHECK (searches >= 0),
    PRIMARY KEY (key_id, month),
    FOREIGN KEY (org_id, key_id) REFERENCES api_keys(org_id, id) ON DELETE CASCADE
);
CREATE INDEX api_usage_org_idx ON api_usage (org_id, month);

-- Débit : appels de l'organisation par minute (fenêtre fixe), lignes de plus d'une heure effacées.
CREATE TABLE api_rate (
    org_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    minute  timestamptz NOT NULL,
    calls   integer NOT NULL DEFAULT 0 CHECK (calls >= 0),
    PRIMARY KEY (org_id, minute)
);

-- Conversations ouvertes par une clé : absentes de l'historique web du compte, reprises par cette clé seule.
ALTER TABLE conversations ADD COLUMN api_key_id uuid;
ALTER TABLE conversations
    ADD CONSTRAINT conversations_api_key_fk FOREIGN KEY (org_id, api_key_id)
    REFERENCES api_keys(org_id, id) ON DELETE SET NULL (api_key_id);

-- API publique (ADR-0084, migration 0033) : une question ou une recherche renvoyée avec le même en-tête Idempotency-Key
-- reçoit la même réponse sans être décomptée deux fois. Réponses gardées 24 heures.
CREATE TABLE api_idempotency (
    org_id       uuid NOT NULL,
    key_id       uuid NOT NULL,
    idem_key     text NOT NULL CHECK (length(idem_key) BETWEEN 1 AND 200),
    request_hash bytea NOT NULL CHECK (length(request_hash) = 32),
    status       smallint,
    response     jsonb,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (key_id, idem_key),
    FOREIGN KEY (org_id, key_id) REFERENCES api_keys(org_id, id) ON DELETE CASCADE
);
CREATE INDEX api_idempotency_age_idx ON api_idempotency (created_at);


CREATE TABLE usage_records (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id         uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id        uuid,
    model_id       uuid,
    purpose        model_purpose NOT NULL,
    locality       model_locality NOT NULL,
    tokens_in      integer NOT NULL DEFAULT 0,
    tokens_out     integer NOT NULL DEFAULT 0,
    cost_estimate  numeric(12, 6),
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_records_org_time ON usage_records (org_id, created_at);

CREATE TABLE usage_limits (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         uuid,                      -- NULL = limite de l'organisation
    period          text NOT NULL CHECK (period IN ('day', 'month')),
    max_tokens      bigint CHECK (max_tokens > 0),
    max_cost        numeric(12, 2) CHECK (max_cost > 0),
    alert_ratio     real NOT NULL DEFAULT 0.8 CHECK (alert_ratio > 0 AND alert_ratio <= 1),
    disable_on_exceed boolean NOT NULL DEFAULT true,
    UNIQUE NULLS NOT DISTINCT (org_id, user_id, period)
);

-- -----------------------------------------------------------------------------
-- File de tâches (ADR-0003)
-- -----------------------------------------------------------------------------
CREATE TABLE jobs (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    kind          text NOT NULL,              -- 'sync_source', 'ingest_document', 'backup'…
    payload       jsonb NOT NULL DEFAULT '{}'::jsonb,
    dedup_key     text,                       -- une seule tâche active par clé
    priority      smallint NOT NULL DEFAULT 100,   -- plus petit = plus prioritaire
    status        job_status NOT NULL DEFAULT 'queued',
    attempts      integer NOT NULL DEFAULT 0,
    max_attempts  integer NOT NULL DEFAULT 5 CHECK (max_attempts > 0),
    run_after     timestamptz NOT NULL DEFAULT now(),
    locked_by     text,
    locked_at     timestamptz,
    heartbeat_at  timestamptz,
    cancel_requested boolean NOT NULL DEFAULT false,
    progress      real CHECK (progress BETWEEN 0 AND 1),
    last_error    text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz
);
CREATE INDEX jobs_ready_idx ON jobs (priority, run_after, id) WHERE status = 'queued';
CREATE UNIQUE INDEX jobs_dedup_active ON jobs (org_id, dedup_key)
    WHERE dedup_key IS NOT NULL AND status IN ('queued', 'running');

-- -----------------------------------------------------------------------------
-- Audit (ajout seul), licences, paramètres, sauvegardes
-- -----------------------------------------------------------------------------
CREATE TABLE audit_log (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    actor_user_id uuid,
    action        text NOT NULL,              -- ex. 'auth.login', 'source.create', 'ai.external_call'
    outcome       text NOT NULL DEFAULT 'success' CHECK (outcome IN ('success', 'failure', 'denied')),
    target_type   text,
    target_id     text,
    ip            inet,
    details       jsonb NOT NULL DEFAULT '{}'::jsonb,   -- jamais de contenu documentaire ni de secret
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_org_time ON audit_log (org_id, created_at DESC);
CREATE INDEX audit_log_login_failures ON audit_log (ip, created_at)
    WHERE action = 'auth.login' AND outcome = 'failure';  -- limite par adresse (migration 0010)

CREATE FUNCTION urag_audit_append_only() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    -- Seule la purge selon la durée de conservation (urag_audit_purge, exécutée
    -- avec les droits de urag_maintenance) peut supprimer des lignes.
    IF TG_OP = 'DELETE' AND current_user = 'urag_maintenance' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'audit_log est en ajout seul (%)', TG_OP;
END $$;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION urag_audit_append_only();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION urag_audit_append_only();

CREATE FUNCTION urag_audit_purge(p_older_than interval) RETURNS bigint
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE n bigint;
BEGIN
    IF p_older_than < interval '30 days' THEN
        RAISE EXCEPTION 'durée de conservation trop courte : %', p_older_than;
    END IF;
    DELETE FROM audit_log WHERE created_at < now() - p_older_than;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END $$;

-- Durées de conservation (décisions Q3 et Q4, migration 0012) : conversations et journal d'audit,
-- 12 mois par défaut, réglables par organisation ; audit jamais moins de 30 jours. Appelée chaque
-- jour par le worker.
CREATE FUNCTION urag_retention_purge()
    RETURNS TABLE (org uuid, purged_conversations bigint, purged_audit bigint)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    o record;
    c_days integer;
    a_days integer;
BEGIN
    FOR o IN SELECT id FROM organizations LOOP
        c_days := coalesce((SELECT (s.value #>> '{}')::integer FROM settings s
                            WHERE s.org_id = o.id AND s.key = 'retention.conversations_days'), 365);
        a_days := greatest(30, coalesce((SELECT (s.value #>> '{}')::integer FROM settings s
                                         WHERE s.org_id = o.id AND s.key = 'retention.audit_days'), 365));
        DELETE FROM conversations c WHERE c.org_id = o.id AND c.updated_at < now() - make_interval(days => c_days);
        GET DIAGNOSTICS purged_conversations = ROW_COUNT;
        DELETE FROM audit_log a WHERE a.org_id = o.id AND a.created_at < now() - make_interval(days => a_days);
        GET DIAGNOSTICS purged_audit = ROW_COUNT;
        org := o.id;
        RETURN NEXT;
    END LOOP;
END $$;

CREATE TABLE licenses (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id         uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    license_id     text NOT NULL UNIQUE,
    license_type   text NOT NULL,
    payload        jsonb NOT NULL,            -- contenu signé tel que reçu
    signature      bytea NOT NULL,            -- Ed25519
    activated_at   timestamptz NOT NULL DEFAULT now(),
    expires_at     timestamptz,
    max_users      integer CHECK (max_users > 0),
    max_sources    integer CHECK (max_sources > 0),
    features       text[] NOT NULL DEFAULT '{}',
    status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'revoked', 'superseded'))
);

CREATE TABLE settings (
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    key         text NOT NULL,
    value       jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    updated_by  uuid,
    PRIMARY KEY (org_id, key)
);

CREATE TABLE backups (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id       uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    kind         text NOT NULL CHECK (kind IN ('manual', 'scheduled')),
    status       text NOT NULL CHECK (status IN ('requested', 'running', 'succeeded', 'failed', 'verified')),  -- requested : migration 0013
    location     text NOT NULL,
    sha256       bytea,
    size_bytes   bigint,
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    error        text
);

-- -----------------------------------------------------------------------------
-- Clés d'accès d'un utilisateur (docs/SECURITY.md §2)
--   u:<user>, g:<groupe>, sp:<espace accordé>, xu:<identité externe liée>,
--   xg:<groupe externe de cette identité>
-- Recalculées à chaque question : un retrait de droit prend effet immédiatement.
-- -----------------------------------------------------------------------------
CREATE FUNCTION urag_user_access_keys(p_user uuid) RETURNS text[]
    LANGUAGE sql STABLE SECURITY INVOKER AS $$
    WITH me AS (
        SELECT id, org_id FROM users
        WHERE id = p_user AND status = 'active' AND org_id = urag_current_org()
    ),
    my_groups AS (
        SELECT gm.group_id FROM group_members gm JOIN me ON gm.user_id = me.id
    ),
    my_spaces AS (
        SELECT sg.space_id FROM space_grants sg, me
        WHERE (sg.principal_type = 'user' AND sg.principal_id = me.id)
           OR (sg.principal_type = 'group' AND sg.principal_id IN (SELECT group_id FROM my_groups))
    ),
    my_external AS (
        -- Seules les correspondances confirmées donnent des droits (ADR-0016).
        SELECT pl.external_principal_id AS id FROM principal_links pl JOIN me ON pl.user_id = me.id
        WHERE pl.verified
    ),
    my_external_groups AS (
        SELECT egm.external_group_id AS id FROM external_group_members egm
        WHERE egm.external_user_id IN (SELECT id FROM my_external)
    )
    SELECT coalesce(array_agg(k), '{}') FROM (
        SELECT 'u:'  || id FROM me
        UNION SELECT 'g:'  || group_id FROM my_groups
        UNION SELECT 'sp:' || space_id FROM my_spaces
        UNION SELECT 'xu:' || id FROM my_external
        UNION SELECT 'xg:' || id FROM my_external_groups
    ) AS keys(k)
$$;

-- -----------------------------------------------------------------------------
-- Connexion : recherche du compte avant de connaître l'organisation.
-- Seule exception à la RLS, limitée aux champs nécessaires à l'authentification.
-- -----------------------------------------------------------------------------
CREATE FUNCTION urag_auth_lookup(p_login text)
    RETURNS TABLE (user_id uuid, org_id uuid, password_hash text, status account_status,
                   failed_logins integer, locked_until timestamptz)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT id, org_id, password_hash, status, failed_logins, locked_until
    FROM users WHERE lower(login) = lower(p_login)
$$;

-- -----------------------------------------------------------------------------
-- Worker : organisations ayant des tâches prêtes (identifiants seulement).
-- Le worker traite ensuite chaque organisation dans sa propre transaction (RLS).
-- -----------------------------------------------------------------------------
CREATE FUNCTION urag_orgs_with_ready_jobs() RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT org_id FROM jobs WHERE status = 'queued' AND run_after <= now()
$$;

-- Organisations ayant une tâche « en cours » abandonnée (worker arrêté) : parcourues pour la
-- remettre en file, même quand aucune autre tâche n'est prête (migration 0009).
CREATE FUNCTION urag_orgs_with_stale_jobs(stale_after_seconds integer) RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT org_id FROM jobs
    WHERE status = 'running' AND heartbeat_at < now() - make_interval(secs => stale_after_seconds)
$$;

-- Organisations qui ont des liens ouverts : leurs droits sont revus régulièrement par le worker.
CREATE FUNCTION urag_orgs_with_shared_pages() RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT org_id FROM shared_pages WHERE stopped_at IS NULL
$$;

-- Organisations dont l'administrateur partage l'état technique avec l'équipe Ragoria, ou dont le retrait reste à
-- transmettre (ADR-0136, migration 0042) : identifiants seulement, parcourues régulièrement par le worker.
CREATE FUNCTION urag_orgs_with_assistance() RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT org_id FROM settings
    WHERE key = 'assistance' AND (value->'accord' = 'true'::jsonb OR value->'a_retirer' = 'true'::jsonb)
$$;

-- Sources à synchroniser maintenant, toutes organisations confondues (identifiants seulement) :
-- intervalle propre à la source (config.sync_minutes) ou 15 min pour Google Drive, Microsoft 365,
-- M-Files et la boîte mail, 30 min pour Nextcloud / WebDAV et Alfresco, 60 min pour Notion et Slack ;
-- contrôle complet une fois par jour (migrations 0015, 0026, 0034, 0035 et 0039, ADR-0032, ADR-0066, ADR-0085, ADR-0092, ADR-0113).
CREATE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer,
                   CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap', 'outlook', 'gmail',
                                            'onedrive', 'dropbox') THEN 15
                        WHEN s.kind::text IN ('webdav', 'alfresco') THEN 30
                        WHEN s.kind::text IN ('notion', 'slack') THEN 60 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer,
                             CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap', 'outlook', 'gmail',
                                            'onedrive', 'dropbox') THEN 15
                                  WHEN s.kind::text IN ('webdav', 'alfresco') THEN 30
                                  WHEN s.kind::text IN ('notion', 'slack') THEN 60 END)))
$$;

-- Échecs de connexion récents depuis une adresse, toutes organisations confondues : limite
-- contre l'essai d'un même mot de passe sur de nombreux comptes (migration 0010).
-- Écran de connexion (§10.2, migration 0011) : nom de l'organisation et réglage de la
-- récupération, quand l'installation n'en sert qu'une (décision Q2) ; fournisseurs d'identité externes
-- activés (clés 'auth.oauth.<fournisseur>', migration 0014, ADR-0031) ; rien sinon.
CREATE FUNCTION urag_login_page() RETURNS TABLE (org_id uuid, organization text, recovery jsonb, oauth jsonb)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT o.id, o.name,
           (SELECT s.value FROM settings s WHERE s.org_id = o.id AND s.key = 'auth.recovery'),
           (SELECT coalesce(jsonb_agg(substr(s.key, 12) ORDER BY s.key), '[]'::jsonb) FROM settings s
            WHERE s.org_id = o.id AND s.key LIKE 'auth.oauth.%' AND coalesce((s.value->>'enabled')::boolean, false))
    FROM organizations o WHERE (SELECT count(*) FROM organizations) = 1
$$;

-- Organisation d'un jeton SCIM présenté (ADR-0064) : identifiants seulement.
CREATE FUNCTION urag_scim_org(p_hash bytea) RETURNS TABLE (org_id uuid, token_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT t.org_id, t.id FROM scim_tokens t WHERE t.token_hash = p_hash AND t.revoked_at IS NULL
$$;

-- Organisation d'une clé présentée : identifiants seulement, clé active et non expirée.
CREATE FUNCTION urag_api_key_org(p_hash bytea) RETURNS TABLE (org_id uuid, key_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT k.org_id, k.id FROM api_keys k
    WHERE k.token_hash = p_hash AND k.revoked_at IS NULL AND (k.expires_at IS NULL OR k.expires_at > now())
$$;

-- Dossiers indexés par les sources « fichiers locaux » des AUTRES organisations : la RLS les masque, or deux
-- organisations ne doivent jamais indexer le même dossier (revue de sécurité, décembre 2026).
CREATE FUNCTION urag_local_roots_elsewhere(p_org uuid) RETURNS SETOF text
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT r.value FROM sources s, jsonb_array_elements_text(coalesce(s.config->'roots', '[]'::jsonb)) r
    WHERE s.kind = 'local_files' AND s.org_id <> p_org
$$;

CREATE FUNCTION urag_login_failures_from(client_ip inet, window_seconds integer) RETURNS integer
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT count(*)::integer FROM audit_log
    WHERE action = 'auth.login' AND outcome = 'failure' AND ip = client_ip
      AND created_at > now() - make_interval(secs => window_seconds)
$$;

-- -----------------------------------------------------------------------------
-- Métriques de supervision (docs/DEPLOYMENT.md §5) : agrégats de toute l'installation, sans
-- contenu ni identifiant. Droits de urag_maintenance (lecture seule).
-- -----------------------------------------------------------------------------
CREATE FUNCTION urag_metrics() RETURNS TABLE (metric text, label text, value double precision)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT 'organizations', '', count(*)::float8 FROM organizations
    UNION ALL SELECT 'sources', status::text, count(*) FROM sources GROUP BY status
    UNION ALL SELECT 'documents', status::text, count(*) FROM documents WHERE deleted_at IS NULL GROUP BY status
    UNION ALL SELECT 'chunks', '', count(*) FROM chunks
    UNION ALL SELECT 'jobs', status::text, count(*) FROM jobs GROUP BY status
    UNION ALL SELECT 'oldest_ready_job_seconds', '',
        coalesce(extract(epoch FROM now() - min(run_after)), 0) FROM jobs WHERE status = 'queued' AND run_after <= now()
    UNION ALL SELECT 'tokens_24h', locality::text, sum(tokens_in + tokens_out) FROM usage_records
        WHERE created_at > now() - interval '24 hours' GROUP BY locality
    UNION ALL SELECT 'login_failures_1h', '', count(*) FROM audit_log
        WHERE action = 'auth.login' AND outcome = 'failure' AND created_at > now() - interval '1 hour'
$$;

-- Pages scannées déjà reconnues d'un document dont la lecture n'est pas finie (ADR-0145, migration 0044) : une coupure de
-- courant, une fermeture ou un document plus pressé n'en font perdre aucune. Effacées dès que le document est lu.
CREATE TABLE page_readings (
    org_id       uuid NOT NULL,
    document_id  uuid NOT NULL,
    sha256       bytea NOT NULL CHECK (length(sha256) = 32),   -- contenu lu : un fichier modifié repart de zéro
    engine       text NOT NULL,                                -- moteur de reconnaissance : jamais deux lectures mêlées
    page         integer NOT NULL CHECK (page >= 1),
    text         text NOT NULL,
    confidence   real NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    read_online  boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, sha256, engine, page),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE
);

-- La place des mots d'une page scannée, gardée à la lecture (ADR-0147, migration 0045) : la phrase qui prouve la réponse se
-- surligne tout de suite, sans relire la page. Suit le document : retiré ou modifié, ses mots partent.
CREATE TABLE page_words (
    org_id       uuid NOT NULL,
    document_id  uuid NOT NULL,
    sha256       bytea NOT NULL CHECK (length(sha256) = 32),   -- contenu lu : un fichier modifié ne se surligne pas d'après l'ancien
    page         integer NOT NULL CHECK (page >= 1),
    words        bytea NOT NULL CHECK (length(words) > 0),     -- JSON compressé : [mot, gauche, haut, droite, bas], en dix-millièmes
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, sha256, page),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE
);

-- -----------------------------------------------------------------------------
-- Row Level Security : isolation stricte par organisation
-- -----------------------------------------------------------------------------
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'users', 'user_roles', 'groups', 'group_members', 'sessions', 'secrets',
        'spaces', 'space_grants', 'sources', 'external_principals', 'external_group_members',
        'principal_links', 'documents', 'document_versions', 'chunks', 'conversations',
        'messages', 'citations', 'ai_providers', 'ai_models', 'ai_policies', 'usage_records',
        'usage_limits', 'jobs', 'audit_log', 'licenses', 'settings', 'backups', 'password_resets',
        'naming_rules', 'rename_batches', 'rename_proposals', 'agents', 'agent_scopes', 'agent_grants',
        'workflows', 'tasks', 'task_events', 'user_identities', 'scim_tokens', 'sign_in_tickets',
        'api_keys', 'api_usage', 'api_rate', 'api_idempotency', 'shared_pages',
        'site_images', 'page_readings', 'page_words'
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY org_isolation ON %I USING (org_id = urag_current_org()) '
            'WITH CHECK (org_id = urag_current_org())', t);
    END LOOP;
END $$;

-- organizations : chaque organisation ne voit qu'elle-même.
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
CREATE POLICY org_self ON organizations USING (id = urag_current_org()) WITH CHECK (id = urag_current_org());

-- -----------------------------------------------------------------------------
-- Droits des rôles (roles.sql doit avoir été exécuté)
-- -----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO urag_app, urag_auth, urag_maintenance;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO urag_app;
REVOKE UPDATE, DELETE ON audit_log FROM urag_app;            -- ajout seul
REVOKE INSERT, UPDATE, DELETE ON organizations FROM urag_app; -- création par le super administrateur (maintenance)
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO urag_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO urag_app;

GRANT SELECT ON users TO urag_auth;
ALTER FUNCTION urag_auth_lookup(text) OWNER TO urag_auth;
GRANT SELECT ON scim_tokens TO urag_auth;
ALTER FUNCTION urag_scim_org(bytea) OWNER TO urag_auth;
REVOKE EXECUTE ON FUNCTION urag_scim_org(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_scim_org(bytea) TO urag_app;
GRANT SELECT ON api_keys TO urag_auth;
ALTER FUNCTION urag_api_key_org(bytea) OWNER TO urag_auth;
REVOKE EXECUTE ON FUNCTION urag_api_key_org(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_api_key_org(bytea) TO urag_app;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO urag_maintenance;
GRANT INSERT ON organizations TO urag_maintenance;
GRANT DELETE ON audit_log TO urag_maintenance;
GRANT DELETE ON conversations TO urag_maintenance;
ALTER FUNCTION urag_audit_purge(interval) OWNER TO urag_maintenance;
GRANT SELECT ON jobs TO urag_maintenance;
ALTER FUNCTION urag_orgs_with_ready_jobs() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_audit_purge(interval) FROM PUBLIC, urag_app;
ALTER FUNCTION urag_metrics() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_metrics() FROM PUBLIC;
ALTER FUNCTION urag_orgs_with_stale_jobs(integer) OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_orgs_with_stale_jobs(integer) FROM PUBLIC;
ALTER FUNCTION urag_login_failures_from(inet, integer) OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_login_failures_from(inet, integer) FROM PUBLIC;
ALTER FUNCTION urag_login_page() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_login_page() FROM PUBLIC;
ALTER FUNCTION urag_retention_purge() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_retention_purge() FROM PUBLIC;
ALTER FUNCTION urag_local_roots_elsewhere(uuid) OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_local_roots_elsewhere(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_local_roots_elsewhere(uuid) TO urag_app;
ALTER FUNCTION urag_sources_due() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_sources_due() FROM PUBLIC;
ALTER FUNCTION urag_orgs_with_shared_pages() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_orgs_with_shared_pages() FROM PUBLIC;
ALTER FUNCTION urag_orgs_with_assistance() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_orgs_with_assistance() FROM PUBLIC;

COMMIT;
