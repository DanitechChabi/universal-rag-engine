-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0023 — analyses avancées (ADR-0061, docs/ANALYSES.md) : recherche approfondie,
-- détection de contradictions, comparaison de versions d'un document.
-- Démarche d'une analyse : sous-questions, versions comparées. Copie figée, 16 Kio au plus.
ALTER TABLE messages ADD COLUMN analysis jsonb
    CHECK (analysis IS NULL OR (jsonb_typeof(analysis) = 'object' AND pg_column_size(analysis) <= 16384));

-- Un agent peut proposer ces analyses comme mode par défaut.
ALTER TABLE agents DROP CONSTRAINT agents_default_task_check;
ALTER TABLE agents ADD CONSTRAINT agents_default_task_check
    CHECK (default_task IN ('question', 'discussion', 'synthese', 'comparaison', 'chronologie',
                            'extraction', 'approfondie', 'contradictions', 'versions'));
