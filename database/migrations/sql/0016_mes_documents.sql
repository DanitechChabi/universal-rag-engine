-- « Mes documents » : sources de dépôt personnel, créées par l'API seulement (ADR-0038).
ALTER TYPE source_kind ADD VALUE IF NOT EXISTS 'user_upload';
