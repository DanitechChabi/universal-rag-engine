-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Passages en double (ADR-0083) : une citation garde les autres documents qui contiennent le même
-- passage. Les titres ne sont jamais copiés : ils sont relus avec les droits du lecteur.
ALTER TABLE citations ADD COLUMN IF NOT EXISTS also_in uuid[] NOT NULL DEFAULT '{}';
