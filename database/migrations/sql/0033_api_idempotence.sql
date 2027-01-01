-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- API publique (ADR-0084) : une question ou une recherche renvoyée avec le même en-tête Idempotency-Key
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

ALTER TABLE api_idempotency ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_idempotency FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON api_idempotency USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON api_idempotency TO urag_app;
GRANT SELECT ON api_idempotency TO urag_maintenance;
