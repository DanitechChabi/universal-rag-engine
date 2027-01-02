-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Relecture (ADR-0142) : un fichier inchangé, mieux lu qu'avant, donne une nouvelle version à côté de l'ancienne, qui
-- répond jusque-là. Le lecteur entier distingue les deux : la règle d'avant ne connaissait que les tableaux des PDF.
DROP INDEX document_versions_content_uq;
CREATE UNIQUE INDEX document_versions_content_uq
    ON document_versions (document_id, sha256, embedding_profile_id, coalesce(ocr_engine, ''), pipeline_version,
                          coalesce(extractor, ''));
