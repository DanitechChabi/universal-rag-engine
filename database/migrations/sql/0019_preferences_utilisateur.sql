-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0019 — préférences de réponse de chaque utilisateur (longueur, présentation ; ADR-0042).
-- Valeurs contrôlées par l'API (listes fermées) ; la base garantit seulement un objet JSON.
ALTER TABLE users ADD COLUMN preferences jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(preferences) = 'object');
