-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0025 — entreprise (ADR-0064, docs/ENTREPRISE.md) : connexion unique OpenID Connect et
-- provisionnement SCIM 2.0. Fermé par défaut : rien ne change tant que l'administrateur n'a rien configuré.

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

ALTER TABLE user_identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_identities FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON user_identities USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE scim_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE scim_tokens FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON scim_tokens USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON user_identities, scim_tokens TO urag_app;
GRANT SELECT ON user_identities, scim_tokens TO urag_maintenance;

-- Organisation d'un jeton SCIM présenté (avant d'en connaître l'organisation) : identifiants seulement.
CREATE FUNCTION urag_scim_org(p_hash bytea) RETURNS TABLE (org_id uuid, token_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT t.org_id, t.id FROM scim_tokens t WHERE t.token_hash = p_hash AND t.revoked_at IS NULL
$$;
GRANT SELECT ON scim_tokens TO urag_auth;
ALTER FUNCTION urag_scim_org(bytea) OWNER TO urag_auth;
REVOKE EXECUTE ON FUNCTION urag_scim_org(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_scim_org(bytea) TO urag_app;
