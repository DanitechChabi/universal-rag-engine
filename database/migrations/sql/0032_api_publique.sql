-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- API publique (ADR-0084) : clés d'API par organisation, consommation comptée par mois et par minute.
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

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['api_keys', 'api_usage', 'api_rate'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY org_isolation ON %I USING (org_id = urag_current_org()) '
            'WITH CHECK (org_id = urag_current_org())', t);
    END LOOP;
END $$;
GRANT SELECT, INSERT, UPDATE, DELETE ON api_keys, api_usage, api_rate TO urag_app;
GRANT SELECT ON api_keys, api_usage, api_rate TO urag_maintenance;

-- Organisation d'une clé présentée : identifiants seulement, clé active et non expirée.
CREATE FUNCTION urag_api_key_org(p_hash bytea) RETURNS TABLE (org_id uuid, key_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT k.org_id, k.id FROM api_keys k
    WHERE k.token_hash = p_hash AND k.revoked_at IS NULL AND (k.expires_at IS NULL OR k.expires_at > now())
$$;
GRANT SELECT ON api_keys TO urag_auth;
ALTER FUNCTION urag_api_key_org(bytea) OWNER TO urag_auth;
REVOKE EXECUTE ON FUNCTION urag_api_key_org(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_api_key_org(bytea) TO urag_app;
