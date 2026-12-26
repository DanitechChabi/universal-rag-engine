-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Connecteur Google Drive et synchronisation planifiée (ADR-0032).
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'google_drive';
ALTER TABLE sources ADD COLUMN last_full_sync_at timestamptz;

-- Sources à synchroniser maintenant, toutes organisations confondues (identifiants seulement) :
-- intervalle propre à la source (config.sync_minutes) ou 15 min pour Google Drive ; contrôle complet
-- une fois par jour (les changements de partage ne figurent pas de façon garantie dans le journal Drive).
CREATE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer, CASE WHEN s.kind::text = 'google_drive' THEN 15 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer, CASE WHEN s.kind::text = 'google_drive' THEN 15 END)))
$$;
ALTER FUNCTION urag_sources_due() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_sources_due() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_sources_due() TO urag_app;
