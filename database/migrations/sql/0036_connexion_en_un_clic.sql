-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Comptes reliés en un clic par leur propriétaire (ADR-0096) : Outlook, Gmail, OneDrive ou SharePoint, Dropbox.
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'outlook';
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'gmail';
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'onedrive';
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'dropbox';

-- Sources à synchroniser : ces comptes toutes les 15 minutes, comme Google Drive et la boîte mail.
CREATE OR REPLACE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer,
                   CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap', 'outlook', 'gmail',
                                            'onedrive', 'dropbox') THEN 15
                        WHEN s.kind::text = 'webdav' THEN 30
                        WHEN s.kind::text IN ('notion', 'slack') THEN 60 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer,
                             CASE WHEN s.kind::text IN ('google_drive', 'microsoft365', 'mfiles', 'imap', 'outlook', 'gmail',
                                            'onedrive', 'dropbox') THEN 15
                                  WHEN s.kind::text = 'webdav' THEN 30
                                  WHEN s.kind::text IN ('notion', 'slack') THEN 60 END)))
$$;
