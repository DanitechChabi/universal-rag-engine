-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Données personnelles masquées avant l'IA en ligne (ADR-0117) : ce que la réponse affiche à sa réouverture.
-- Des nombres par nature ({"personne": 2, "telephone": 1}) ; les valeurs ne sont enregistrées nulle part.
ALTER TABLE messages ADD COLUMN ai_masking jsonb
    CHECK (ai_masking IS NULL OR (jsonb_typeof(ai_masking) = 'object' AND pg_column_size(ai_masking) <= 1024));
