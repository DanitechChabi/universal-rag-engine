-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Connecteur Slack : canaux où l'application est invitée (ADR-0076).
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'slack';

-- Sources à synchroniser : 15 minutes pour Google Drive et Microsoft 365 (journaux de changements),
-- 60 minutes pour Notion et Slack (pas de journal : comparaison complète, débit limité par la source) ;
-- contrôle complet une fois par jour.
CREATE OR REPLACE FUNCTION urag_sources_due() RETURNS TABLE (org_id uuid, source_id uuid, full_sync boolean)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT s.org_id, s.id, (s.last_full_sync_at IS NULL OR s.last_full_sync_at < now() - interval '24 hours')
    FROM sources s
    WHERE s.enabled AND s.status <> 'error'
      AND coalesce((s.config->>'sync_minutes')::integer,
                   CASE WHEN s.kind::text IN ('google_drive', 'microsoft365') THEN 15
                        WHEN s.kind::text IN ('notion', 'slack') THEN 60 END) > 0
      AND (s.last_sync_at IS NULL OR s.last_sync_at < now() - make_interval(
            mins => coalesce((s.config->>'sync_minutes')::integer,
                             CASE WHEN s.kind::text IN ('google_drive', 'microsoft365') THEN 15
                                  WHEN s.kind::text IN ('notion', 'slack') THEN 60 END)))
$$;
