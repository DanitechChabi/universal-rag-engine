-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0022 — agents IA personnalisés et espaces typés (ADR-0060, docs/AGENTS.md).
-- Un agent restreint le périmètre, il n'élargit jamais les droits : les passages restent filtrés par
-- les clés d'accès de la personne qui pose la question.
CREATE TYPE space_kind       AS ENUM ('general', 'equipe', 'client', 'projet', 'personnel');
CREATE TYPE agent_visibility AS ENUM ('private', 'shared', 'organization');

ALTER TABLE spaces ADD COLUMN kind space_kind NOT NULL DEFAULT 'general';
-- Espaces de « Mes documents » (ADR-0038) : type personnel. Comparaison en texte : la valeur
-- 'user_upload' est ajoutée par la migration 0016, dans la même transaction.
UPDATE spaces SET kind = 'personnel' WHERE id IN (SELECT space_id FROM sources WHERE kind::text = 'user_upload');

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
                  CHECK (default_task IN ('question', 'discussion', 'synthese', 'comparaison',
                                          'chronologie', 'extraction')),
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

ALTER TABLE agents ENABLE ROW LEVEL SECURITY;
ALTER TABLE agents FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON agents USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE agent_scopes ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_scopes FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON agent_scopes USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE agent_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON agent_grants USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON agents, agent_scopes, agent_grants TO urag_app;
GRANT SELECT ON agents, agent_scopes, agent_grants TO urag_maintenance;
