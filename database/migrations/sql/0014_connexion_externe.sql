-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Connexion par un fournisseur d'identité externe (Google, GitHub) : réglages dans `settings`
-- (clés 'auth.oauth.<fournisseur>', secret chiffré dans `secrets`). L'écran de connexion apprend
-- quels fournisseurs sont activés ; l'identifiant de l'organisation sert à la suite de l'échange.
DROP FUNCTION urag_login_page();
CREATE FUNCTION urag_login_page() RETURNS TABLE (org_id uuid, organization text, recovery jsonb, oauth jsonb)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT o.id, o.name,
           (SELECT s.value FROM settings s WHERE s.org_id = o.id AND s.key = 'auth.recovery'),
           (SELECT coalesce(jsonb_agg(substr(s.key, 12) ORDER BY s.key), '[]'::jsonb) FROM settings s
            WHERE s.org_id = o.id AND s.key LIKE 'auth.oauth.%' AND coalesce((s.value->>'enabled')::boolean, false))
    FROM organizations o WHERE (SELECT count(*) FROM organizations) = 1
$$;
ALTER FUNCTION urag_login_page() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_login_page() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_login_page() TO urag_app;
