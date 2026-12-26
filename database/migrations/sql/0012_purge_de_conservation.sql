-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Durées de conservation (décisions Q3 et Q4) : conversations et journal d'audit, 12 mois par
-- défaut, réglables par organisation (réglages « retention.conversations_days » et
-- « retention.audit_days ») ; audit jamais moins de 30 jours. Appelée chaque jour par le worker.
GRANT DELETE ON conversations TO urag_maintenance;

CREATE FUNCTION urag_retention_purge()
    RETURNS TABLE (org uuid, purged_conversations bigint, purged_audit bigint)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    o record;
    c_days integer;
    a_days integer;
BEGIN
    FOR o IN SELECT id FROM organizations LOOP
        c_days := coalesce((SELECT (s.value #>> '{}')::integer FROM settings s
                            WHERE s.org_id = o.id AND s.key = 'retention.conversations_days'), 365);
        a_days := greatest(30, coalesce((SELECT (s.value #>> '{}')::integer FROM settings s
                                         WHERE s.org_id = o.id AND s.key = 'retention.audit_days'), 365));
        DELETE FROM conversations c WHERE c.org_id = o.id AND c.updated_at < now() - make_interval(days => c_days);
        GET DIAGNOSTICS purged_conversations = ROW_COUNT;
        DELETE FROM audit_log a WHERE a.org_id = o.id AND a.created_at < now() - make_interval(days => a_days);
        GET DIAGNOSTICS purged_audit = ROW_COUNT;
        org := o.id;
        RETURN NEXT;
    END LOOP;
END $$;
ALTER FUNCTION urag_retention_purge() OWNER TO urag_maintenance;
REVOKE EXECUTE ON FUNCTION urag_retention_purge() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION urag_retention_purge() TO urag_app;
