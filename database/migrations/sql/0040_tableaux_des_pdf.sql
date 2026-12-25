-- Tableaux des PDF (ADR-0116) : un document déjà lu ligne par ligne est relu avec ses colonnes. La nouvelle version
-- prend la suite de l'ancienne, qui répond aux questions jusque-là, comme pour l'OCR.
DROP INDEX document_versions_content_uq;
CREATE UNIQUE INDEX document_versions_content_uq
    ON document_versions (document_id, sha256, embedding_profile_id, coalesce(ocr_engine, ''), pipeline_version,
                          (coalesce(extractor, '') LIKE '%+tableaux'));
