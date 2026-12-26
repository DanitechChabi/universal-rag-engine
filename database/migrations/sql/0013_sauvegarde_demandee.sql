-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Sauvegarde manuelle demandée depuis l'administration (§16) : l'API dépose une demande
-- (« requested »), exécutée par le serveur (backup.sh --if-requested, planifié chaque minute).
ALTER TABLE backups DROP CONSTRAINT backups_status_check;
ALTER TABLE backups ADD CONSTRAINT backups_status_check
    CHECK (status IN ('requested', 'running', 'succeeded', 'failed', 'verified'));
