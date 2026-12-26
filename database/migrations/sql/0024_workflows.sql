-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Migration 0024 — workflows (ADR-0062, docs/WORKFLOWS.md) : tâches, affectation, validation humaine, circuits à étapes.
-- Rien ne s'exécute sans une personne ; le lien vers un document est revérifié à chaque lecture.
CREATE TYPE task_status     AS ENUM ('bloquee', 'a_faire', 'en_cours', 'terminee', 'annulee');
CREATE TYPE task_kind       AS ENUM ('tache', 'validation');
CREATE TYPE workflow_status AS ENUM ('en_cours', 'termine', 'refuse', 'annule');

CREATE TABLE workflows (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    title         text NOT NULL CHECK (length(btrim(title)) BETWEEN 3 AND 200),
    description   text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),
    template      text CHECK (template ~ '^[a-z][a-z-]{1,31}$'),
    status        workflow_status NOT NULL DEFAULT 'en_cours',
    created_by    uuid,                       -- NULL : auteur parti, circuit géré par les administrateurs
    document_id   uuid,
    message_id    uuid,                       -- réponse d'origine (visible de l'auteur de la conversation seul)
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz,
    UNIQUE (org_id, id),
    FOREIGN KEY (org_id, created_by)  REFERENCES users(org_id, id)     ON DELETE SET NULL (created_by),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE SET NULL (document_id),
    FOREIGN KEY (org_id, message_id)  REFERENCES messages(org_id, id)  ON DELETE SET NULL (message_id),
    CHECK ((status = 'en_cours') = (completed_at IS NULL))
);
CREATE INDEX workflows_created_by_idx ON workflows (created_by, status);

CREATE TABLE tasks (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    workflow_id   uuid,
    position      smallint CHECK (position BETWEEN 1 AND 8),
    kind          task_kind NOT NULL DEFAULT 'tache',
    title         text NOT NULL CHECK (length(btrim(title)) BETWEEN 3 AND 200),
    description   text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),
    status        task_status NOT NULL DEFAULT 'a_faire',
    priority      text NOT NULL DEFAULT 'normale' CHECK (priority IN ('basse', 'normale', 'haute')),
    due_date      date,
    origin        text NOT NULL DEFAULT 'manuelle' CHECK (origin IN ('manuelle', 'suggestion', 'circuit')),
    created_by    uuid,
    assignee_id   uuid,
    assignee_seen boolean NOT NULL DEFAULT false,  -- la personne affectée a ouvert la tâche
    document_id   uuid,
    message_id    uuid,
    decision      text CHECK (decision IN ('approuve', 'corrections', 'refuse')),
    decided_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz,
    UNIQUE (org_id, id),
    UNIQUE (workflow_id, position),
    FOREIGN KEY (org_id, workflow_id) REFERENCES workflows(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, created_by)  REFERENCES users(org_id, id)     ON DELETE SET NULL (created_by),
    FOREIGN KEY (org_id, assignee_id) REFERENCES users(org_id, id)     ON DELETE SET NULL (assignee_id),
    FOREIGN KEY (org_id, document_id) REFERENCES documents(org_id, id) ON DELETE SET NULL (document_id),
    FOREIGN KEY (org_id, message_id)  REFERENCES messages(org_id, id)  ON DELETE SET NULL (message_id),
    CHECK ((workflow_id IS NULL) = (position IS NULL)),
    CHECK (status <> 'bloquee' OR workflow_id IS NOT NULL),
    CHECK ((status IN ('terminee', 'annulee')) = (completed_at IS NOT NULL)),
    CHECK (decision IS NULL OR kind = 'validation'),
    CHECK ((decision IS NULL) = (decided_at IS NULL)),
    CHECK (kind = 'tache' OR status <> 'terminee' OR decision IS NOT NULL)  -- une validation se clôt par une décision
);
CREATE INDEX tasks_assignee_idx ON tasks (assignee_id, status);
CREATE INDEX tasks_created_by_idx ON tasks (created_by, status);
CREATE INDEX tasks_message_idx ON tasks (message_id) WHERE message_id IS NOT NULL;

-- Fil d'activité d'une tâche ou d'un circuit : commentaires et changements (texte des personnes).
CREATE TABLE task_events (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id       uuid NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    task_id      uuid,
    workflow_id  uuid,
    actor_id     uuid,
    kind         text NOT NULL CHECK (kind IN ('creation', 'commentaire', 'affectation', 'statut', 'echeance',
                                                'decision', 'modification', 'circuit')),
    body         text NOT NULL DEFAULT '' CHECK (length(body) <= 2000),
    data         jsonb NOT NULL DEFAULT '{}'::jsonb
                 CHECK (jsonb_typeof(data) = 'object' AND pg_column_size(data) <= 2048),
    created_at   timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, task_id)     REFERENCES tasks(org_id, id)     ON DELETE CASCADE,
    FOREIGN KEY (org_id, workflow_id) REFERENCES workflows(org_id, id) ON DELETE CASCADE,
    FOREIGN KEY (org_id, actor_id)    REFERENCES users(org_id, id)     ON DELETE SET NULL (actor_id),
    CHECK (num_nonnulls(task_id, workflow_id) >= 1),
    CHECK (kind <> 'commentaire' OR length(btrim(body)) >= 1)
);
CREATE INDEX task_events_task_idx ON task_events (task_id, id);
CREATE INDEX task_events_workflow_idx ON task_events (workflow_id, id);

-- Actions suggérées sous une réponse : copie figée, revue sans nouvel appel au modèle.
ALTER TABLE messages ADD COLUMN actions jsonb
    CHECK (actions IS NULL OR (jsonb_typeof(actions) = 'array' AND pg_column_size(actions) <= 8192));

ALTER TABLE workflows ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflows FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON workflows USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON tasks USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
ALTER TABLE task_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_events FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON task_events USING (org_id = urag_current_org())
    WITH CHECK (org_id = urag_current_org());
GRANT SELECT, INSERT, UPDATE, DELETE ON workflows, tasks, task_events TO urag_app;
GRANT USAGE ON SEQUENCE task_events_id_seq TO urag_app;
GRANT SELECT ON workflows, tasks, task_events TO urag_maintenance;
