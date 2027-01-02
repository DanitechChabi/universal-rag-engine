-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Pages scannées déjà reconnues d'un document dont la lecture n'est pas finie (ADR-0145) : une coupure de courant, une
-- fermeture ou un document plus pressé n'en font perdre aucune. Effacées dès que le document est lu.
CREATE TABLE page_readings (
    org_id       uuid NOT NULL,
    document_id  uuid NOT NULL,
    sha256       bytea NOT NULL CHECK (length(sha256) = 32),   -- contenu lu : un fichier modifié repart de zéro
    engine       text NOT NULL,                                -- moteur de reconnaissance : jamais deux lectures mêlées
    page         integer NOT NULL CHECK (page >= 1),
    text         text NOT NULL,
    confidence   real NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    read_online  boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, sha256, engine, page),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE CASCADE
);

ALTER TABLE page_readings ENABLE ROW LEVEL SECURITY;
ALTER TABLE page_readings FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON page_readings USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON page_readings TO urag_app;
GRANT SELECT ON page_readings TO urag_maintenance;
