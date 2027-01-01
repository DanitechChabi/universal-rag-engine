-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Photos et logo envoyés par une personne pour ses sites (ADR-0111) : redimensionnés, sans leurs métadonnées
-- (position GPS, appareil). Visibles de leur seul auteur ; elles ne partent qu'avec le site téléchargé ou partagé.
CREATE TABLE site_images (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    user_id     uuid NOT NULL,
    ref         text NOT NULL CHECK (ref ~ '^p-[0-9a-f]{12}$'),   -- nom du fichier dans le site : images/<ref>.webp
    kind        text NOT NULL CHECK (kind IN ('photo', 'logo')),
    content     bytea NOT NULL CHECK (length(content) BETWEEN 1 AND 3000000),   -- WebP
    width       integer NOT NULL CHECK (width > 0),
    height      integer NOT NULL CHECK (height > 0),
    tint        text NOT NULL,                                    -- couleur moyenne, montrée pendant le chargement
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, user_id, ref),
    FOREIGN KEY (org_id, user_id) REFERENCES users(org_id, id) ON DELETE RESTRICT
);

ALTER TABLE site_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE site_images FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON site_images USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON site_images TO urag_app;
GRANT SELECT ON site_images TO urag_maintenance;
