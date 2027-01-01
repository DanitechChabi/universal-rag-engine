-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0017 — fournisseur externe Amazon Bedrock (API Chat Completions compatible OpenAI,
-- clé d'API Bedrock ; ADR-0039). Toujours externe. Même remarque que 0007 : la contrainte compare
-- le texte, une valeur d'énumération ajoutée dans la même transaction ne pouvant servir de constante.
ALTER TYPE provider_kind ADD VALUE 'bedrock';
ALTER TABLE ai_providers DROP CONSTRAINT ai_providers_check1;
ALTER TABLE ai_providers ADD CONSTRAINT ai_providers_check1
    CHECK (kind::text NOT IN ('anthropic', 'gemini', 'openai', 'openrouter', 'groq', 'mistral', 'bedrock')
           OR locality = 'external');
