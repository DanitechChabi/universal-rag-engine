-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- La place des mots d'une page scannée, gardée à la lecture (ADR-0147) : la phrase qui prouve la réponse se surligne tout de
-- suite, sans relire la page. Suit le document : retiré ou modifié, ses mots partent.
CREATE TABLE page_words (
    org_id       uuid NOT NULL,
    document_id  uuid NOT NULL,
    sha256       bytea NOT NULL CHECK (length(sha256) = 32),   -- contenu lu : un fichier modifié ne se surligne pas d'après l'ancien
    page         integer NOT NULL CHECK (page >= 1),
    words        bytea NOT NULL CHECK (length(words) > 0),     -- JSON compressé : [mot, gauche, haut, droite, bas], en dix-millièmes
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, sha256, page),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE
);

ALTER TABLE page_words ENABLE ROW LEVEL SECURITY;
ALTER TABLE page_words FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON page_words USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON page_words TO urag_app;
GRANT SELECT ON page_words TO urag_maintenance;
