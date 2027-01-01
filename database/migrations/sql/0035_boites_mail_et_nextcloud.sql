-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Boîte mail (IMAP) et Nextcloud / WebDAV, partagés ou personnels (ADR-0092).
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'imap';
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'webdav';

-- Sources à synchroniser : 15 minutes pour Google Drive, Microsoft 365, M-Files et la boîte mail,
-- 30 minutes pour Nextcloud / WebDAV (liste relue dossier par dossier), 60 minutes pour Notion et Slack ;
-- contrôle complet une fois par jour.
CREATE OR REPLACE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer,
                   CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap') THEN 15
                        WHEN s.kind::text = 'webdav' THEN 30
                        WHEN s.kind::text IN ('notion', 'slack') THEN 60 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer,
                             CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap') THEN 15
                                  WHEN s.kind::text = 'webdav' THEN 30
                                  WHEN s.kind::text IN ('notion', 'slack') THEN 60 END)))
$$;
