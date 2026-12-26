-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0021 — sources web d'une réponse (ADR-0056) : titre, adresse, extrait et date des pages
-- citées quand la recherche en ligne a complété les documents. Copie figée, comme l'extrait d'une
-- citation ; 5 sources au plus.
ALTER TABLE messages ADD COLUMN web_sources jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(web_sources) = 'array' AND jsonb_array_length(web_sources) <= 5);
