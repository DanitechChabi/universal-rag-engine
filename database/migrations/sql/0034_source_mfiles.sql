-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Connecteur M-Files : API gRPC officielle (ADR-0085). Le type 'mfiles' existe depuis 0001.

-- Sources à synchroniser : 15 minutes pour Google Drive, Microsoft 365 et M-Files (changements lus par
-- date de dernière modification), 60 minutes pour Notion et Slack ; contrôle complet une fois par jour.
CREATE OR REPLACE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer,
                   CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles') THEN 15
                        WHEN s.kind::text IN ('notion', 'slack') THEN 60 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer,
                             CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles') THEN 15
                                  WHEN s.kind::text IN ('notion', 'slack') THEN 60 END)))
$$;
