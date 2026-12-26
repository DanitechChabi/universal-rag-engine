-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0018 — renommage assisté selon les règles de nommage de l'organisation (ADR-0040).
-- Règles de nommage, lots de propositions et propositions ; écriture activée source par source
-- (fermée par défaut).
CREATE TYPE rename_status AS ENUM ('pending', 'proposed', 'incomplete', 'unchanged', 'applied', 'refused',
                                   'failed', 'stale', 'reverted');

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

ALTER TABLE sources ADD COLUMN rename_enabled boolean NOT NULL DEFAULT false;
ALTER TABLE sources ADD COLUMN naming_rule_id uuid;
ALTER TABLE sources ADD CONSTRAINT sources_naming_rule_fk FOREIGN KEY (org_id, naming_rule_id)
    REFERENCES naming_rules(org_id, id) ON DELETE SET NULL (naming_rule_id);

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

ALTER TABLE naming_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE naming_rules FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON naming_rules USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE rename_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE rename_batches FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON rename_batches USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE rename_proposals ENABLE ROW LEVEL SECURITY;
ALTER TABLE rename_proposals FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON rename_proposals USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON naming_rules, rename_batches, rename_proposals TO urag_app;
GRANT SELECT ON naming_rules, rename_batches, rename_proposals TO urag_maintenance;
