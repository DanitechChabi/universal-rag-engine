-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Assistance (ADR-0136) : organisations dont l'administrateur partage l'état technique avec l'équipe Ragoria, ou dont le
-- retrait reste à transmettre. Identifiants seulement ; parcourues régulièrement par le worker.
CREATE FUNCTION urag_orgs_with_assistance() RETURNS SETOF uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT org_id FROM settings
    WHERE key = 'assistance' AND (value->'accord' = 'true'::jsonb OR value->'a_retirer' = 'true'::jsonb)
$$;
ALTER FUNCTION urag_orgs_with_assistance() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_orgs_with_assistance() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_orgs_with_assistance() TO urag_app;
