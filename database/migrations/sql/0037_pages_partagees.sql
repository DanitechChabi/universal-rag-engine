-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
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

-- Organisations qui ont des liens ouverts : leurs droits sont revus régulièrement par le worker.
CREATE FUNCTION urag_orgs_with_shared_pages() RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT org_id FROM shared_pages WHERE stopped_at IS NULL
$$;

ALTER TABLE shared_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE shared_pages FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON shared_pages USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON shared_pages TO urag_app;
GRANT SELECT ON shared_pages TO urag_maintenance;
ALTER FUNCTION urag_orgs_with_shared_pages() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_orgs_with_shared_pages() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_orgs_with_shared_pages() TO urag_app;
