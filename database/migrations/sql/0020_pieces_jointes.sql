-- Migration 0020 — documents joints à une question (ADR-0041) : gardés avec le message, pour que la
-- conversation rouverte interroge toujours les mêmes documents. Les droits sont revérifiés à la lecture.
ALTER TABLE messages ADD COLUMN attached_documents uuid[] NOT NULL DEFAULT '{}'
    CHECK (cardinality(attached_documents) <= 5);
