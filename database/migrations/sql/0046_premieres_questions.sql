-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Les questions auxquelles un document répond, trouvées à la lecture sans IA (ADR-0148) : { "v": version des règles, "q": [...] }.
-- Vide pour un document lu avant : elles sont trouvées la première fois qu'on l'affiche.
ALTER TABLE document_versions ADD COLUMN questions jsonb
    CONSTRAINT document_versions_questions_ck CHECK (questions IS NULL OR coalesce(jsonb_typeof(questions -> 'q'), '') = 'array');
