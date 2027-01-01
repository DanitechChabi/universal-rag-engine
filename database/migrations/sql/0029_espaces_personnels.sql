-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Revue de sécurité de décembre 2026.
-- 1. Les espaces des Drive personnels deviennent « personnels » (comme Mes documents) : ils ne se partagent pas.
--    Leurs fichiers restent visibles par les droits Google de leur propriétaire (héritage désactivé).
UPDATE spaces sp SET kind = 'personnel'
WHERE sp.kind <> 'personnel' AND EXISTS (
    SELECT 1 FROM sources s
    WHERE s.space_id = sp.id AND s.kind::text = 'google_drive' AND s.config->>'mode' = 'personal')
  AND NOT EXISTS (
    SELECT 1 FROM sources s
    WHERE s.space_id = sp.id AND NOT (s.kind::text = 'google_drive' AND s.config->>'mode' = 'personal'));
DELETE FROM space_grants g USING spaces sp
WHERE g.space_id = sp.id AND sp.kind = 'personnel' AND EXISTS (
    SELECT 1 FROM sources s
    WHERE s.space_id = sp.id AND s.kind::text = 'google_drive' AND s.config->>'mode' = 'personal');

-- 2. Deux organisations n'indexent jamais le même dossier local.
-- Dossiers indexés par les sources « fichiers locaux » des AUTRES organisations : la RLS les masque, or deux
-- organisations ne doivent jamais indexer le même dossier (revue de sécurité, décembre 2026).
CREATE FUNCTION urag_local_roots_elsewhere(p_org uuid) RETURNS SETOF text
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT DISTINCT r.value FROM sources s, jsonb_array_elements_text(coalesce(s.config->'roots', '[]'::jsonb)) r
    WHERE s.kind = 'local_files' AND s.org_id <> p_org
$$;

ALTER FUNCTION urag_local_roots_elsewhere(uuid) OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_local_roots_elsewhere(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_local_roots_elsewhere(uuid) TO urag_app;
