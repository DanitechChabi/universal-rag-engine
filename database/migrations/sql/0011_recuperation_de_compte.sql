-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Récupération de compte (cahier des charges §10.2) : code à usage unique émis par un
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
ALTER TABLE password_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_resets FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON password_resets USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON password_resets TO urag_app;
GRANT SELECT ON password_resets TO urag_maintenance;

-- Écran de connexion (§10.2) : nom de l'organisation et réglage de la récupération, quand
-- l'installation n'en sert qu'une (décision Q2) ; rien sinon.
CREATE FUNCTION urag_login_page() RETURNS TABLE (organization text, recovery jsonb)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT o.name, (SELECT s.value FROM settings s WHERE s.org_id = o.id AND s.key = 'auth.recovery')
    FROM organizations o WHERE (SELECT count(*) FROM organizations) = 1
$$;
ALTER FUNCTION urag_login_page() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_login_page() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_login_page() TO urag_app;
