-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Tests du schéma de référence. Exécuté par test_schema.sh sur une base neuve.
\set ON_ERROR_STOP on
SET client_min_messages = warning;

-- Outils de test --------------------------------------------------------------
CREATE FUNCTION pg_temp.expect_error(q text, expected_sqlstate text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE q;
    RAISE EXCEPTION 'ÉCHEC : la requête aurait dû échouer (%): %', expected_sqlstate, q;
EXCEPTION WHEN OTHERS THEN
    IF SQLSTATE = 'P0001' AND SQLERRM LIKE 'ÉCHEC%' THEN RAISE; END IF;
    IF expected_sqlstate IS NOT NULL AND SQLSTATE <> expected_sqlstate THEN
        RAISE EXCEPTION 'ÉCHEC : sqlstate % attendu, % obtenu (%) pour : %', expected_sqlstate, SQLSTATE, SQLERRM, q;
    END IF;
    RAISE NOTICE 'ok  refus attendu [%] %', SQLSTATE, regexp_replace(left(q, 70), '\s+', ' ', 'g');
END $$;

CREATE FUNCTION pg_temp.check(cond boolean, label text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF cond IS NOT TRUE THEN RAISE EXCEPTION 'ÉCHEC : %', label; END IF;
    RAISE NOTICE 'ok  %', label;
END $$;
SET client_min_messages = notice;

-- Données de test (superutilisateur : la RLS ne s'applique pas ici) -------------
-- Organisation A : a000…   Organisation B : b000…
INSERT INTO organizations (id, name, slug) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'Banque A', 'banque-a'),
  ('b0000000-0000-0000-0000-000000000001', 'Assurance B', 'assurance-b');

INSERT INTO users (id, org_id, login, display_name, password_hash) VALUES
  ('a1000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'alice', 'Alice', 'argon2id$test'),
  ('a1000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-000000000001', 'arnaud', 'Arnaud', 'argon2id$test'),
  ('b1000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'bruno', 'Bruno', 'argon2id$test');

INSERT INTO groups (id, org_id, name) VALUES
  ('a2000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'Juridique');
INSERT INTO group_members (org_id, group_id, user_id) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a2000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001');

INSERT INTO spaces (id, org_id, name) VALUES
  ('a3000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'Contrats'),
  ('b3000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'Sinistres');
INSERT INTO space_grants VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'group', 'a2000000-0000-0000-0000-000000000001');

INSERT INTO sources (id, org_id, space_id, kind, name) VALUES
  ('a4000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'mfiles', 'Coffre M-Files'),
  ('b4000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'b3000000-0000-0000-0000-000000000001', 'local_files', 'Partage sinistres');

-- Identités M-Files : utilisateur externe lié à Alice, membre d'un groupe externe.
INSERT INTO external_principals (id, org_id, source_id, kind, external_id) VALUES
  ('a5000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'user', '42'),
  ('a5000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'group', '7');
INSERT INTO external_group_members VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a5000000-0000-0000-0000-000000000002', 'a5000000-0000-0000-0000-000000000001');
INSERT INTO principal_links (org_id, user_id, external_principal_id, verified) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'a5000000-0000-0000-0000-000000000001', true);

INSERT INTO embedding_profiles (id, model_name, model_revision, dimension, collection_name, state) VALUES
  ('e0000000-0000-0000-0000-000000000001', 'BAAI/bge-m3', 'r1', 1024, 'chunks_bge_m3_r1', 'active');

-- Documents de A : D1 visible par le groupe externe 7, D2 droits incertains,
-- D3 supprimé, D4 visible seulement par Arnaud. Document de B : DB1.
INSERT INTO documents (id, org_id, source_id, external_id, title, access_keys, acl_status, status) VALUES
  ('a6000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'doc-1',
   'Contrat de bail 2024', ARRAY['xg:a5000000-0000-0000-0000-000000000002'], 'complete', 'indexed'),
  ('a6000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'doc-2',
   'Note confidentielle', '{}', 'uncertain', 'indexed'),
  ('a6000000-0000-0000-0000-000000000003', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'doc-3',
   'Ancien contrat supprimé', ARRAY['u:a1000000-0000-0000-0000-000000000001'], 'complete', 'indexed'),
  ('a6000000-0000-0000-0000-000000000004', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001', 'doc-4',
   'Contrat de travail Arnaud', ARRAY['u:a1000000-0000-0000-0000-000000000002'], 'complete', 'indexed'),
  ('b6000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'b4000000-0000-0000-0000-000000000001', 'sin-1',
   'Déclaration de sinistre', ARRAY['sp:b3000000-0000-0000-0000-000000000001'], 'complete', 'indexed');

INSERT INTO document_versions (id, org_id, document_id, sha256, embedding_profile_id, status)
SELECT md5('v' || d.id)::uuid, d.org_id, d.id, sha256(d.id::text::bytea), 'e0000000-0000-0000-0000-000000000001', 'indexed'
FROM documents d;
-- Version obsolète de D1 (ne doit jamais ressortir).
INSERT INTO document_versions (id, org_id, document_id, sha256, embedding_profile_id, status, superseded_at) VALUES
  ('a8000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a6000000-0000-0000-0000-000000000001',
   sha256('ancienne'::bytea), 'e0000000-0000-0000-0000-000000000001', 'indexed', now());
UPDATE documents SET current_version_id = md5('v' || id)::uuid;
UPDATE documents SET deleted_at = now() WHERE id = 'a6000000-0000-0000-0000-000000000003';

INSERT INTO chunks (org_id, document_id, version_id, ordinal, text, page_start, page_end, language)
SELECT d.org_id, d.id, d.current_version_id, 0,
       'Le loyer mensuel est fixé à 450 000 FCFA. Échéance du contrat : 31/12/2026. Référence CTR-2024-0153. ' || d.title,
       1, 1, 'fr'
FROM documents d;
INSERT INTO chunks (org_id, document_id, version_id, ordinal, text, page_start, page_end, language) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a6000000-0000-0000-0000-000000000001', 'a8000000-0000-0000-0000-000000000001', 0,
   'ANCIENNE VERSION : loyer 300 000 FCFA', 1, 1, 'fr');

INSERT INTO audit_log (org_id, action, created_at) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'test.ancien', now() - interval '400 days'),
  ('a0000000-0000-0000-0000-000000000001', 'test.recent', now());

-- =============================================================================
-- À partir d'ici : rôle applicatif, soumis à la RLS.
-- =============================================================================
SET ROLE urag_app;

-- 1. Sans organisation courante : rien n'est visible, rien n'est modifiable.
SELECT pg_temp.check((SELECT count(*) FROM documents) = 0, 'sans organisation courante, aucun document visible');
SELECT pg_temp.check((SELECT count(*) FROM users) = 0, 'sans organisation courante, aucun utilisateur visible');
SELECT pg_temp.expect_error($$INSERT INTO spaces (org_id, name) VALUES ('a0000000-0000-0000-0000-000000000001', 'x')$$, '42501');

-- 2. La connexion fonctionne sans organisation (seule exception, limitée).
SELECT pg_temp.check((SELECT org_id FROM urag_auth_lookup('ALICE')) = 'a0000000-0000-0000-0000-000000000001',
                     'recherche du compte à la connexion, insensible à la casse');
SELECT pg_temp.check((SELECT count(*) FROM urag_auth_lookup('inconnu')) = 0, 'compte inconnu : aucun résultat');

-- 3. Organisation A : ne voit que ses données.
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM documents) = 4, 'A voit ses 4 documents');
SELECT pg_temp.check((SELECT count(*) FROM documents WHERE org_id = 'b0000000-0000-0000-0000-000000000001') = 0, 'A ne voit aucun document de B');
SELECT pg_temp.check((SELECT count(*) FROM organizations) = 1, 'A ne voit que sa propre organisation');
SELECT pg_temp.expect_error($$INSERT INTO spaces (org_id, name) VALUES ('b0000000-0000-0000-0000-000000000001', 'intrus')$$, '42501');
WITH u AS (UPDATE documents SET title = 'piraté' WHERE org_id = 'b0000000-0000-0000-0000-000000000001' RETURNING 1)
SELECT pg_temp.check(count(*) = 0, 'A ne peut pas modifier un document de B') FROM u;

-- 4. Liens entre organisations impossibles (clés étrangères composites).
SELECT pg_temp.expect_error($$INSERT INTO sources (org_id, space_id, kind, name)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'b3000000-0000-0000-0000-000000000001', 'local_files', 'x')$$, '23503');

-- 5. Fermé par défaut et format des clés.
SELECT pg_temp.expect_error($$UPDATE documents SET access_keys = ARRAY['u:a1000000-0000-0000-0000-000000000001']
    WHERE id = 'a6000000-0000-0000-0000-000000000002'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE documents SET access_keys = ARRAY['tout_le_monde']
    WHERE id = 'a6000000-0000-0000-0000-000000000001'$$, '23514');

-- 6. Pas de secret dans la configuration d'une source.
SELECT pg_temp.expect_error($$INSERT INTO sources (org_id, space_id, kind, name, config)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'mfiles', 'x', '{"password": "abc"}')$$, '23514');

-- 7. Clés d'accès calculées pour Alice : elle-même, son groupe, l'espace accordé
--    à son groupe, son identité M-Files et le groupe M-Files de cette identité.
SELECT pg_temp.check(
    (SELECT urag_user_access_keys('a1000000-0000-0000-0000-000000000001')) @> ARRAY[
        'u:a1000000-0000-0000-0000-000000000001', 'g:a2000000-0000-0000-0000-000000000001',
        'sp:a3000000-0000-0000-0000-000000000001', 'xu:a5000000-0000-0000-0000-000000000001',
        'xg:a5000000-0000-0000-0000-000000000002']
    AND cardinality(urag_user_access_keys('a1000000-0000-0000-0000-000000000001')) = 5,
    'clés d''accès d''Alice (u, g, sp, xu, xg)');
SELECT pg_temp.check(cardinality(urag_user_access_keys('b1000000-0000-0000-0000-000000000001')) = 0,
    'aucune clé pour un utilisateur d''une autre organisation');

-- 7 bis. Correspondance proposée automatiquement, non confirmée : aucun droit (ADR-0016).
INSERT INTO external_principals (id, org_id, source_id, kind, external_id, login, email) VALUES
  ('a5000000-0000-0000-0000-000000000003', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001',
   'user', '43', 'arnaud', 'arnaud@exemple.test');
INSERT INTO principal_links (org_id, user_id, external_principal_id, verified) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000002', 'a5000000-0000-0000-0000-000000000003', false);
SELECT pg_temp.check(NOT urag_user_access_keys('a1000000-0000-0000-0000-000000000002')
    @> ARRAY['xu:a5000000-0000-0000-0000-000000000003'],
    'correspondance non confirmée : pas de clé xu');
UPDATE principal_links SET verified = true WHERE external_principal_id = 'a5000000-0000-0000-0000-000000000003';
SELECT pg_temp.check(urag_user_access_keys('a1000000-0000-0000-0000-000000000002')
    @> ARRAY['xu:a5000000-0000-0000-0000-000000000003'],
    'correspondance confirmée : clé xu');
DELETE FROM principal_links WHERE external_principal_id = 'a5000000-0000-0000-0000-000000000003';

-- 8. Fragments interrogeables par Alice : seulement D1, version courante.
CREATE TEMP TABLE alice_hits AS
SELECT document_id, text FROM searchable_chunks
WHERE access_keys && urag_user_access_keys('a1000000-0000-0000-0000-000000000001');
SELECT pg_temp.check((SELECT array_agg(DISTINCT document_id) FROM alice_hits) = ARRAY['a6000000-0000-0000-0000-000000000001'::uuid],
    'Alice ne voit que D1 (pas D2 incertain, D3 supprimé, D4 d''Arnaud)');
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM alice_hits WHERE text LIKE 'ANCIENNE VERSION%'), 'l''ancienne version de D1 ne ressort jamais');

-- 8 bis. Refus explicite (ADR-0020) : il l'emporte sur l'accès accordé par le groupe.
UPDATE documents SET deny_keys = ARRAY['xu:a5000000-0000-0000-0000-000000000001']
    WHERE id = 'a6000000-0000-0000-0000-000000000001';
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM searchable_chunks
    WHERE urag_doc_visible(access_keys, deny_keys, urag_user_access_keys('a1000000-0000-0000-0000-000000000001'))),
    'refus explicite : Alice ne voit plus D1 malgré son groupe');
SELECT pg_temp.check(urag_doc_visible(ARRAY['xg:a5000000-0000-0000-0000-000000000002'], '{}',
    urag_user_access_keys('a1000000-0000-0000-0000-000000000001')), 'sans refus : D1 visible');
SELECT pg_temp.expect_error($$UPDATE documents SET deny_keys = ARRAY['refus']
    WHERE id = 'a6000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE documents SET deny_keys = ARRAY['xu:a5000000-0000-0000-0000-000000000001']
    WHERE id = 'a6000000-0000-0000-0000-000000000002'$$, '23514');
UPDATE documents SET deny_keys = '{}' WHERE id = 'a6000000-0000-0000-0000-000000000001';

-- 9. Révocation immédiate : Alice quitte le groupe externe ⇒ plus rien.
DELETE FROM external_group_members WHERE external_user_id = 'a5000000-0000-0000-0000-000000000001';
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM searchable_chunks
    WHERE access_keys && urag_user_access_keys('a1000000-0000-0000-0000-000000000001')), 'révocation effective à la question suivante');
UPDATE users SET status = 'disabled' WHERE id = 'a1000000-0000-0000-0000-000000000002';
SELECT pg_temp.check(cardinality(urag_user_access_keys('a1000000-0000-0000-0000-000000000002')) = 0, 'compte désactivé : aucune clé');

-- 10. Recherche plein texte française, insensible aux accents et au pluriel ;
--     référence exacte par trigrammes.
SELECT pg_temp.check((SELECT count(*) FROM chunks WHERE tsv @@ websearch_to_tsquery('urag_fr', 'echeance des contrats')) >= 1,
    'plein texte : « echeance des contrats » trouve « Échéance du contrat »');
SELECT pg_temp.check((SELECT count(*) FROM chunks WHERE text ILIKE '%CTR-2024-0153%') >= 1, 'référence exacte retrouvée');
SELECT pg_temp.check((SELECT max(word_similarity('CTR-2024-0153', text)) FROM chunks) = 1, 'similarité pg_trgm : référence exacte au score maximal');
SELECT pg_temp.check((SELECT max(word_similarity('CTR-2024-0135', text)) FROM chunks) < 1, 'similarité pg_trgm : référence voisine classée plus bas');

-- 11. Journal d'audit : ajout seul.
INSERT INTO audit_log (org_id, action) VALUES ('a0000000-0000-0000-0000-000000000001', 'auth.login');
SELECT pg_temp.expect_error($$UPDATE audit_log SET action = 'falsifié'$$, '42501');
SELECT pg_temp.expect_error($$DELETE FROM audit_log$$, '42501');
SELECT pg_temp.expect_error($$SELECT urag_audit_purge(interval '365 days')$$, '42501');
INSERT INTO audit_log (org_id, action, outcome, ip)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'auth.login', 'failure', '192.0.2.7');
SET urag.org_id = '';  -- compté sans organisation (avant d'identifier le compte), sans lire le journal
SELECT pg_temp.check(urag_login_failures_from('192.0.2.7', 900) = 1
    AND urag_login_failures_from('192.0.2.8', 900) = 0, 'échecs de connexion comptés par adresse');
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';

-- 12. Politique IA : « local uniquement » interdit tout envoi externe.
INSERT INTO ai_policies (org_id) VALUES ('a0000000-0000-0000-0000-000000000001');
SELECT pg_temp.check((SELECT mode FROM ai_policies) = 'local_only', 'politique par défaut : local uniquement');
SELECT pg_temp.expect_error($$UPDATE ai_policies SET allow_external_documents = true$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO ai_providers (org_id, kind, name, locality)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'anthropic', 'Claude', 'local')$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO ai_providers (org_id, kind, name, locality)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'openrouter', 'OpenRouter', 'local')$$, '23514');
WITH p AS (INSERT INTO ai_providers (org_id, kind, name, locality)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'anthropic', 'Claude', 'external') RETURNING enabled)
SELECT pg_temp.check(NOT enabled, 'un fournisseur ajouté est désactivé par défaut') FROM p;

-- 12 bis. Métriques : des nombres seulement, accessibles à l'application.
SELECT pg_temp.check((SELECT count(*) FROM urag_metrics() WHERE metric = 'organizations') = 1,
    'métriques de supervision disponibles');

-- 13. File de tâches : une seule tâche active par clé, prise sans blocage.
INSERT INTO jobs (org_id, kind, dedup_key) VALUES ('a0000000-0000-0000-0000-000000000001', 'sync_source', 'sync:a4');
SELECT pg_temp.expect_error($$INSERT INTO jobs (org_id, kind, dedup_key) VALUES ('a0000000-0000-0000-0000-000000000001', 'sync_source', 'sync:a4')$$, '23505');
WITH next AS (
        SELECT id FROM jobs WHERE status = 'queued' AND run_after <= now()
        ORDER BY priority, run_after, id FOR UPDATE SKIP LOCKED LIMIT 1),
     taken AS (
        UPDATE jobs SET status = 'running', locked_by = 'w1', locked_at = now(), attempts = attempts + 1
        FROM next WHERE jobs.id = next.id RETURNING jobs.status)
SELECT pg_temp.check(count(*) = 1 AND bool_and(status = 'running'), 'prise d''une tâche avec SKIP LOCKED') FROM taken;

SET urag.org_id = '';
SELECT pg_temp.check((SELECT count(*) FROM jobs) = 0, 'worker sans organisation : aucune tâche visible');
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM urag_orgs_with_ready_jobs()),
    'aucune organisation listée quand aucune tâche n''est prête');
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
INSERT INTO jobs (org_id, kind) VALUES ('a0000000-0000-0000-0000-000000000001', 'ingest_document');
SET urag.org_id = '';
SELECT pg_temp.check((SELECT array_agg(o) FROM urag_orgs_with_ready_jobs() o) = ARRAY['a0000000-0000-0000-0000-000000000001'::uuid],
    'le worker trouve l''organisation qui a une tâche prête');
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM urag_orgs_with_stale_jobs(600)),
    'aucune tâche abandonnée tant que le worker donne signe de vie');
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
UPDATE jobs SET heartbeat_at = now() - interval '1 hour' WHERE status = 'running';
SET urag.org_id = '';
SELECT pg_temp.check((SELECT array_agg(o) FROM urag_orgs_with_stale_jobs(600) o) = ARRAY['a0000000-0000-0000-0000-000000000001'::uuid],
    'le worker trouve l''organisation qui a une tâche abandonnée');

-- 13 bis. Récupération de compte (§10.2) : codes isolés par organisation ; écran de connexion.
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
INSERT INTO password_resets (org_id, user_id, code_hash, expires_at)
    VALUES ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'hachage', now() + interval '30 minutes');
SELECT pg_temp.check((SELECT count(*) FROM password_resets) = 1, 'code de récupération visible dans son organisation');
SET urag.org_id = 'b0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM password_resets) = 0, 'codes de récupération invisibles pour une autre organisation');
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM urag_login_page()),
    'écran de connexion : aucun nom d''organisation quand l''installation en sert plusieurs');

-- 14. Organisation B : isolée de A.
SET urag.org_id = 'b0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM documents) = 1, 'B ne voit que son document');
SELECT pg_temp.check((SELECT count(*) FROM audit_log) = 0, 'B ne voit pas le journal de A');
SELECT pg_temp.check((SELECT count(*) FROM jobs) = 0, 'B ne voit pas les tâches de A');

RESET ROLE;

-- 15. Maintenance : purge de l'audit au-delà de la durée de conservation.
SELECT pg_temp.check(urag_audit_purge(interval '365 days') = 1, 'purge de l''audit (> 365 jours) par la maintenance');
SELECT pg_temp.expect_error($$SELECT urag_audit_purge(interval '1 day')$$, 'P0001');

-- 16. Un seul profil d'embedding actif.
SELECT pg_temp.expect_error($$INSERT INTO embedding_profiles (model_name, model_revision, dimension, collection_name, state)
    VALUES ('autre', 'r1', 768, 'chunks_autre', 'active')$$, '23505');

-- 17. Conservation (Q3, Q4) : purge quotidienne appelée par l'application, réglable par organisation.
SET ROLE urag_app;
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
INSERT INTO conversations (id, org_id, user_id, title, updated_at) VALUES
  ('a9000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'ancienne', now() - interval '400 days'),
  ('a9000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'récente', now() - interval '10 days');
INSERT INTO audit_log (org_id, action, created_at) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'test.tres_ancien', now() - interval '40 days'),
  ('a0000000-0000-0000-0000-000000000001', 'test.vingt_jours', now() - interval '20 days');
INSERT INTO settings (org_id, key, value) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'retention.audit_days', '5');
SELECT pg_temp.check((SELECT sum(purged_conversations) FROM urag_retention_purge()) = 1,
    'conservation : conversation de plus de 12 mois purgée');
SELECT pg_temp.check((SELECT array_agg(title) FROM conversations) = ARRAY['récente'],
    'conservation : conversation récente conservée');
SELECT pg_temp.check(NOT EXISTS (SELECT 1 FROM audit_log WHERE action = 'test.tres_ancien'),
    'conservation : audit purgé selon le réglage, jamais sous 30 jours (5 demandés)');
SELECT pg_temp.check(EXISTS (SELECT 1 FROM audit_log WHERE action = 'test.recent')
    AND EXISTS (SELECT 1 FROM audit_log WHERE action = 'test.vingt_jours'),
    'conservation : audit de moins de 30 jours toujours conservé');
RESET ROLE;

-- 18. Renommage assisté (ADR-0040) : fermé par défaut, isolé par organisation, une règle par défaut.
SELECT pg_temp.check(NOT (SELECT rename_enabled FROM sources WHERE id = 'b4000000-0000-0000-0000-000000000001'),
    'renommage : désactivé par défaut sur une source');
INSERT INTO naming_rules (id, org_id, name, definition, is_default) VALUES
  ('a7000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'Règle A', '{"template": "{date}"}', true),
  ('b7000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'Règle B', '{"template": "{date}"}', true);
SELECT pg_temp.expect_error($$INSERT INTO naming_rules (org_id, name, definition, is_default) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'Autre', '{}', true)$$, '23505');
SELECT pg_temp.expect_error($$UPDATE sources SET naming_rule_id = 'b7000000-0000-0000-0000-000000000001'
    WHERE id = 'a4000000-0000-0000-0000-000000000001'$$, '23503');
INSERT INTO rename_batches (id, org_id, source_id, rule_name, rule_snapshot, created_by) VALUES
  ('a8000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001',
   'Règle A', '{}', 'a1000000-0000-0000-0000-000000000001');
INSERT INTO rename_proposals (org_id, batch_id, document_id, old_name, proposed_name) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a8000000-0000-0000-0000-000000000001', 'a6000000-0000-0000-0000-000000000001',
   'scan0034.pdf', '2026-11-14_PV.pdf');
SELECT pg_temp.expect_error($$UPDATE rename_proposals SET status = 'applied'$$, '23514');
SET ROLE urag_app;
SET urag.org_id = 'b0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM naming_rules) = 1 AND (SELECT count(*) FROM rename_proposals) = 0
    AND (SELECT count(*) FROM rename_batches) = 0, 'renommage : règles et propositions isolées par organisation');
SELECT pg_temp.expect_error($$INSERT INTO naming_rules (org_id, name, definition) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'Intrusion', '{}')$$, '42501');
RESET ROLE;

-- 19. Préférences de réponse (ADR-0042) : objet JSON vide par défaut, jamais une autre forme.
SELECT pg_temp.check((SELECT preferences = '{}'::jsonb FROM users WHERE id = 'a1000000-0000-0000-0000-000000000001'),
    'préférences : vides par défaut');
SELECT pg_temp.expect_error($$UPDATE users SET preferences = '"court"' WHERE id = 'a1000000-0000-0000-0000-000000000001'$$,
    '23514');

-- 20. Pièces jointes d'une question (ADR-0041) : aucune par défaut, 5 au plus.
INSERT INTO messages (id, org_id, conversation_id, role, content) VALUES
  ('a9100000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001',
   'a9000000-0000-0000-0000-000000000002', 'user', 'question');
SELECT pg_temp.check((SELECT attached_documents = '{}' FROM messages WHERE id = 'a9100000-0000-0000-0000-000000000001'),
    'pièces jointes : aucune par défaut');
SELECT pg_temp.expect_error($$UPDATE messages SET attached_documents = ARRAY[gen_random_uuid(), gen_random_uuid(),
    gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid()]$$, '23514');

-- Sources web d'une réponse (ADR-0056) : tableau, 5 au plus.
SELECT pg_temp.check((SELECT web_sources = '[]'::jsonb FROM messages WHERE id = 'a9100000-0000-0000-0000-000000000001'),
    'sources web : aucune par défaut');
SELECT pg_temp.expect_error($$UPDATE messages SET web_sources = '{"url": "x"}'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE messages SET web_sources = '[1,2,3,4,5,6]'$$, '23514');

-- 21. Agents (ADR-0060) : isolés par organisation, limites, périmètre exclusif ; un agent supprimé
--     laisse ses conversations en place ; un agent privé a toujours un propriétaire.
SELECT pg_temp.check((SELECT kind = 'general' FROM spaces WHERE id = 'a3000000-0000-0000-0000-000000000001'),
    'espaces : type « général » par défaut');
INSERT INTO agents (id, org_id, owner_id, name, instructions, starters, visibility) VALUES
  ('aa000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001',
   'a1000000-0000-0000-0000-000000000001', 'Juriste', 'Réponds en juriste.', ARRAY['Quelles clauses ?'], 'private'),
  ('ba000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001',
   'b1000000-0000-0000-0000-000000000001', 'Sinistres', '', '{}', 'organization');
INSERT INTO agent_scopes (org_id, agent_id, space_id) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001');
SELECT pg_temp.expect_error($$INSERT INTO agent_scopes (org_id, agent_id, space_id, source_id) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001',
     'a3000000-0000-0000-0000-000000000001', 'a4000000-0000-0000-0000-000000000001')$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO agent_scopes (org_id, agent_id) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001')$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO agent_scopes (org_id, agent_id, space_id) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001',
     'a3000000-0000-0000-0000-000000000001')$$, '23505');
SELECT pg_temp.expect_error($$INSERT INTO agent_scopes (org_id, agent_id, space_id) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'aa000000-0000-0000-0000-000000000001',
     'b3000000-0000-0000-0000-000000000001')$$, '23503');
SELECT pg_temp.expect_error($$UPDATE agents SET instructions = repeat('x', 4001)
    WHERE id = 'aa000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE agents SET starters = ARRAY['a', 'b', 'c', 'd', 'e']
    WHERE id = 'aa000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE agents SET default_task = 'pirater'
    WHERE id = 'aa000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE agents SET owner_id = NULL
    WHERE id = 'aa000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE agents SET owner_id = 'b1000000-0000-0000-0000-000000000001'
    WHERE id = 'aa000000-0000-0000-0000-000000000001'$$, '23503');
UPDATE conversations SET agent_id = 'aa000000-0000-0000-0000-000000000001'
    WHERE id = 'a9000000-0000-0000-0000-000000000002';
SET ROLE urag_app;
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM agents) = 1 AND (SELECT count(*) FROM agent_scopes) = 1,
    'agents : seulement ceux de l''organisation A');
SELECT pg_temp.expect_error($$INSERT INTO agents (org_id, owner_id, name) VALUES
    ('b0000000-0000-0000-0000-000000000001', 'b1000000-0000-0000-0000-000000000001', 'Intrus')$$, '42501');
SELECT pg_temp.expect_error($$INSERT INTO agent_grants VALUES ('b0000000-0000-0000-0000-000000000001',
    'ba000000-0000-0000-0000-000000000001', 'user', 'a1000000-0000-0000-0000-000000000001')$$, '42501');
DELETE FROM agents WHERE id = 'aa000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT agent_id IS NULL FROM conversations WHERE id = 'a9000000-0000-0000-0000-000000000002')
    AND (SELECT count(*) FROM agent_scopes) = 0, 'agent supprimé : conversation conservée, périmètre retiré');
RESET ROLE;
-- Départ du créateur : un agent partagé reste, géré par les administrateurs.
INSERT INTO users (id, org_id, login, display_name, password_hash) VALUES
  ('b1000000-0000-0000-0000-000000000009', 'b0000000-0000-0000-0000-000000000001', 'temp', 'Temp', 'argon2id$test');
UPDATE agents SET owner_id = 'b1000000-0000-0000-0000-000000000009' WHERE id = 'ba000000-0000-0000-0000-000000000001';
DELETE FROM users WHERE id = 'b1000000-0000-0000-0000-000000000009';
SELECT pg_temp.check((SELECT owner_id IS NULL FROM agents WHERE id = 'ba000000-0000-0000-0000-000000000001'),
    'créateur parti : agent partagé conservé, sans propriétaire');

-- 22. Analyses avancées (ADR-0061) : nouveaux modes d'agent, démarche d'une réponse bornée.
UPDATE agents SET default_task = 'approfondie' WHERE id = 'ba000000-0000-0000-0000-000000000001';
UPDATE agents SET default_task = 'versions' WHERE id = 'ba000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM messages WHERE analysis IS NOT NULL) = 0,
    'démarche : aucune par défaut');
UPDATE messages SET analysis = '{"plan": ["a", "b"]}';
SELECT pg_temp.expect_error($$UPDATE messages SET analysis = '["a"]'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE messages SET analysis = jsonb_build_object('x', repeat(md5(random()::text), 1000))$$, '23514');

-- 23. Workflows (ADR-0062) : tâches, circuits, fil d'activité ; isolation et cohérence des états.
INSERT INTO workflows (id, org_id, title, created_by) VALUES
  ('ab000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'Relecture du bail',
   'a1000000-0000-0000-0000-000000000001'),
  ('bb000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'Circuit B',
   'b1000000-0000-0000-0000-000000000001');
INSERT INTO tasks (id, org_id, workflow_id, position, kind, title, status, created_by, assignee_id, document_id) VALUES
  ('ac000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'ab000000-0000-0000-0000-000000000001',
   1, 'tache', 'Relire le bail', 'a_faire', 'a1000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000002',
   'a6000000-0000-0000-0000-000000000001'),
  ('ac000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-000000000001', 'ab000000-0000-0000-0000-000000000001',
   2, 'validation', 'Approuver le bail', 'bloquee', 'a1000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001',
   NULL);
INSERT INTO tasks (id, org_id, title, created_by, assignee_id, message_id) VALUES
  ('ac000000-0000-0000-0000-000000000003', 'a0000000-0000-0000-0000-000000000001', 'Renouveler le contrat',
   'a1000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000002', 'a9100000-0000-0000-0000-000000000001'),
  ('bc000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'Tâche B',
   'b1000000-0000-0000-0000-000000000001', 'b1000000-0000-0000-0000-000000000001', NULL);
INSERT INTO task_events (org_id, task_id, actor_id, kind, body) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'ac000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001',
   'commentaire', 'Merci de vérifier la clause 4');
SELECT pg_temp.expect_error($$INSERT INTO tasks (org_id, title, status) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'Hors circuit', 'bloquee')$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO tasks (org_id, title) VALUES ('a0000000-0000-0000-0000-000000000001', 'x')$$, '23514');
SELECT pg_temp.expect_error($$UPDATE tasks SET status = 'terminee' WHERE id = 'ac000000-0000-0000-0000-000000000003'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE tasks SET status = 'terminee', completed_at = now()
    WHERE id = 'ac000000-0000-0000-0000-000000000002'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE tasks SET decision = 'approuve', decided_at = now()
    WHERE id = 'ac000000-0000-0000-0000-000000000001'$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO tasks (org_id, workflow_id, position, title) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'ab000000-0000-0000-0000-000000000001', 1, 'Doublon')$$, '23505');
SELECT pg_temp.expect_error($$INSERT INTO tasks (org_id, title, assignee_id) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'Personne d''une autre organisation', 'b1000000-0000-0000-0000-000000000001')$$, '23503');
SELECT pg_temp.expect_error($$INSERT INTO task_events (org_id, task_id, kind, body) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'ac000000-0000-0000-0000-000000000001', 'commentaire', '  ')$$, '23514');
SELECT pg_temp.expect_error($$UPDATE workflows SET status = 'termine' WHERE id = 'ab000000-0000-0000-0000-000000000001'$$, '23514');
UPDATE tasks SET status = 'terminee', completed_at = now(), decision = 'approuve', decided_at = now()
    WHERE id = 'ac000000-0000-0000-0000-000000000002';
UPDATE messages SET actions = '[{"kind": "tache", "title": "Renouveler"}]'
    WHERE id = 'a9100000-0000-0000-0000-000000000001';
SELECT pg_temp.expect_error($$UPDATE messages SET actions = '{"kind": "tache"}'$$, '23514');
SET ROLE urag_app;
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM tasks) = 3 AND (SELECT count(*) FROM workflows) = 1
    AND (SELECT count(*) FROM task_events) = 1, 'tâches et circuits : seulement ceux de l''organisation A');
SELECT pg_temp.expect_error($$INSERT INTO tasks (org_id, title) VALUES
    ('b0000000-0000-0000-0000-000000000001', 'Intrus')$$, '42501');
SELECT pg_temp.expect_error($$INSERT INTO task_events (org_id, task_id, kind, body) VALUES
    ('b0000000-0000-0000-0000-000000000001', 'bc000000-0000-0000-0000-000000000001', 'commentaire', 'x')$$, '42501');
SELECT pg_temp.check((SELECT count(*) FROM tasks WHERE id = 'bc000000-0000-0000-0000-000000000001') = 0,
    'tâche d''une autre organisation invisible');
RESET ROLE;
-- Départ de la personne affectée et suppression du document : la tâche reste, à réaffecter.
DELETE FROM users WHERE id = 'a1000000-0000-0000-0000-000000000002';
SELECT pg_temp.check((SELECT assignee_id IS NULL AND document_id IS NOT NULL FROM tasks
    WHERE id = 'ac000000-0000-0000-0000-000000000001'), 'personne partie : tâche conservée, non affectée');
DELETE FROM workflows WHERE id = 'ab000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM tasks WHERE workflow_id IS NOT NULL AND org_id = 'a0000000-0000-0000-0000-000000000001') = 0
    AND (SELECT count(*) FROM task_events WHERE org_id = 'a0000000-0000-0000-0000-000000000001') = 0,
    'circuit supprimé : étapes et fil d''activité retirés');

-- 24. Entreprise (ADR-0064) : identités de l'annuaire, jetons SCIM hachés, comptes retirés désactivés.
INSERT INTO user_identities (org_id, user_id, issuer, subject) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'https://idp.exemple', 'sub-a'),
  ('b0000000-0000-0000-0000-000000000001', 'b1000000-0000-0000-0000-000000000001', 'https://idp.exemple', 'sub-b');
SELECT pg_temp.expect_error($$INSERT INTO user_identities (org_id, user_id, issuer, subject) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'http://idp.exemple', 'x')$$, '23514');
SELECT pg_temp.expect_error($$INSERT INTO user_identities (org_id, user_id, issuer, subject) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'a1000000-0000-0000-0000-000000000001', 'https://idp.exemple', 'sub-a')$$, '23505');
SELECT pg_temp.expect_error($$INSERT INTO user_identities (org_id, user_id, issuer, subject) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'b1000000-0000-0000-0000-000000000001', 'https://idp.exemple', 'y')$$, '23503');
INSERT INTO scim_tokens (org_id, token_hash, prefix) VALUES
  ('a0000000-0000-0000-0000-000000000001', sha256('jeton-a'::bytea), 'scim_aaaa'),
  ('b0000000-0000-0000-0000-000000000001', sha256('jeton-b'::bytea), 'scim_bbbb');
SELECT pg_temp.expect_error($$INSERT INTO scim_tokens (org_id, token_hash, prefix) VALUES
    ('a0000000-0000-0000-0000-000000000001', sha256('autre'::bytea), 'scim_cccc')$$, '23505');
SELECT pg_temp.expect_error($$INSERT INTO scim_tokens (org_id, token_hash, prefix) VALUES
    ('a0000000-0000-0000-0000-000000000001', 'court'::bytea, 'scim_dddd')$$, '23514');
SELECT pg_temp.expect_error($$UPDATE users SET deprovisioned_at = now()
    WHERE id = 'a1000000-0000-0000-0000-000000000001'$$, '23514');
UPDATE users SET external_id = 'ext-1', managed_by = 'scim' WHERE id = 'a1000000-0000-0000-0000-000000000001';
SELECT pg_temp.expect_error($$UPDATE users SET managed_by = 'ldap'
    WHERE id = 'a1000000-0000-0000-0000-000000000001'$$, '23514');
UPDATE groups SET external_id = 'grp-1', managed_by = 'scim'
    WHERE org_id = 'a0000000-0000-0000-0000-000000000001' AND id = (SELECT id FROM groups
    WHERE org_id = 'a0000000-0000-0000-0000-000000000001' LIMIT 1);
SET ROLE urag_app;
SET urag.org_id = 'a0000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM user_identities) = 1 AND (SELECT count(*) FROM scim_tokens) = 1,
    'identités et jetons SCIM : seulement ceux de l''organisation A');
SELECT pg_temp.check((SELECT org_id FROM urag_scim_org(sha256('jeton-b'::bytea))) = 'b0000000-0000-0000-0000-000000000001',
    'jeton SCIM : son organisation retrouvée avant toute session');
SELECT pg_temp.expect_error($$INSERT INTO scim_tokens (org_id, token_hash, prefix) VALUES
    ('b0000000-0000-0000-0000-000000000001', sha256('intrus'::bytea), 'scim_eeee')$$, '42501');
RESET ROLE;
UPDATE scim_tokens SET revoked_at = now() WHERE prefix = 'scim_bbbb';
SELECT pg_temp.check((SELECT count(*) FROM urag_scim_org(sha256('jeton-b'::bytea))) = 0, 'jeton SCIM révoqué : refusé');
DELETE FROM users WHERE id = 'b1000000-0000-0000-0000-000000000001';
SELECT pg_temp.check((SELECT count(*) FROM user_identities WHERE subject = 'sub-b') = 0, 'compte supprimé : identité retirée');

-- §23 Connecteur Microsoft 365 (ADR-0066)
INSERT INTO sources (org_id, space_id, name, kind, config) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'SharePoint Juridique', 'microsoft365',
   '{"tenant_id": "contoso.onmicrosoft.com"}');
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'microsoft365' AND d.full_sync) = 1,
    'Microsoft 365 : synchronisée par défaut, contrôle complet attendu');
UPDATE sources SET last_sync_at = now(), last_full_sync_at = now() WHERE kind = 'microsoft365';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'microsoft365') = 0, 'Microsoft 365 : pas avant 15 minutes');
UPDATE sources SET last_sync_at = now() - interval '16 minutes' WHERE kind = 'microsoft365';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'microsoft365' AND NOT d.full_sync) = 1, 'Microsoft 365 : 15 minutes après, changements seuls');

-- §24 Connecteur Notion (ADR-0068)
INSERT INTO sources (org_id, space_id, name, kind, config) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'Wiki Notion', 'notion',
   '{"root_pages": ["d093f1d2-0046-4ce7-8b36-e58a3f0d8043"]}');
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'notion') = 1, 'Notion : synchronisée par défaut');
UPDATE sources SET last_sync_at = now() - interval '30 minutes', last_full_sync_at = now() WHERE kind = 'notion';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'notion') = 0, 'Notion : pas avant 60 minutes');
UPDATE sources SET last_sync_at = now() - interval '61 minutes' WHERE kind = 'notion';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'notion') = 1, 'Notion : de nouveau après 60 minutes');

-- §25 Connecteur Slack (ADR-0076)
INSERT INTO sources (org_id, space_id, name, kind, config) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'Slack équipe', 'slack',
   '{"channels": ["general"]}');
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'slack') = 1, 'Slack : synchronisée par défaut');
UPDATE sources SET last_sync_at = now() - interval '30 minutes', last_full_sync_at = now() WHERE kind = 'slack';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind = 'slack') = 0, 'Slack : pas avant 60 minutes');

-- §26 Connecteur M-Files (ADR-0085)
INSERT INTO sources (org_id, space_id, name, kind, config) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'Coffre M-Files synchronisé', 'mfiles',
   '{"address": "archives.exemple.test:7766", "vault_guid": "{0A1B2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D}"}');
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.name = 'Coffre M-Files synchronisé') = 1, 'M-Files : synchronisée par défaut');
UPDATE sources SET last_sync_at = now() - interval '10 minutes', last_full_sync_at = now() WHERE name = 'Coffre M-Files synchronisé';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.name = 'Coffre M-Files synchronisé') = 0, 'M-Files : pas avant 15 minutes');
UPDATE sources SET last_sync_at = now() - interval '16 minutes' WHERE name = 'Coffre M-Files synchronisé';
SELECT pg_temp.check((SELECT d.full_sync FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.name = 'Coffre M-Files synchronisé') IS FALSE, 'M-Files : incrémentale après 15 minutes, contrôle complet quotidien');

-- §27 Boîte mail et Nextcloud (ADR-0092)
INSERT INTO sources (org_id, space_id, name, kind, config) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'Boîte du secrétariat', 'imap',
   '{"address": "secretariat@exemple.test"}'),
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'Nuage de l''équipe', 'webdav',
   '{"url": "https://cloud.exemple.test", "login": "equipe"}');
CREATE TEMP VIEW dues_27 AS SELECT s.name FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
  WHERE s.kind::text IN ('imap', 'webdav');
SELECT pg_temp.check((SELECT count(*) FROM dues_27) = 2, 'boîte mail et Nextcloud : synchronisés par défaut');
UPDATE sources SET last_sync_at = now() - interval '10 minutes', last_full_sync_at = now() WHERE kind::text IN ('imap', 'webdav');
SELECT pg_temp.check((SELECT count(*) FROM dues_27) = 0, 'boîte mail : pas avant 15 minutes ; Nextcloud : pas avant 30');
UPDATE sources SET last_sync_at = now() - interval '16 minutes' WHERE kind::text IN ('imap', 'webdav');
SELECT pg_temp.check((SELECT string_agg(name, ',') FROM dues_27) = 'Boîte du secrétariat', 'boîte mail relue après 15 minutes, Nextcloud pas encore');
UPDATE sources SET last_sync_at = now() - interval '31 minutes' WHERE kind::text IN ('imap', 'webdav');
SELECT pg_temp.check((SELECT count(*) FROM dues_27) = 2, 'Nextcloud relu après 30 minutes');
UPDATE sources SET status = 'error' WHERE name = 'Boîte du secrétariat';
SELECT pg_temp.check((SELECT string_agg(name, ',') FROM dues_27) = 'Nuage de l''équipe', 'mot de passe refusé : plus aucun essai avant de nouveaux identifiants');

INSERT INTO sources (org_id, space_id, name, kind, config, last_sync_at, last_full_sync_at) VALUES
  ('a0000000-0000-0000-0000-000000000001', 'a3000000-0000-0000-0000-000000000001', 'GED Alfresco', 'alfresco',
   '{"url": "https://ged.exemple.test/alfresco"}', now() - interval '20 minutes', now());
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind::text = 'alfresco') = 0, 'Alfresco : pas avant 30 minutes');
UPDATE sources SET last_sync_at = now() - interval '31 minutes' WHERE kind::text = 'alfresco';
SELECT pg_temp.check((SELECT count(*) FROM urag_sources_due() d JOIN sources s ON s.id = d.source_id
    WHERE s.kind::text = 'alfresco') = 1, 'Alfresco relu après 30 minutes');

-- §28 Pages partagées par un lien (ADR-0101)
INSERT INTO shared_pages (org_id, user_id, title, remote_id, fingerprint, expires_at)
  SELECT u.org_id, u.id, 'Nos formations', 'AAAAAAAAAAAAAAAAAAAAAA', sha256('page'), now() + interval '30 days'
  FROM users u WHERE u.org_id = 'a0000000-0000-0000-0000-000000000001' LIMIT 1;
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_shared_pages()) = 1, 'lien ouvert : son organisation est revue');
SELECT pg_temp.check((SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = 'shared_pages'),
    'pages partagées : isolées par organisation');
SELECT pg_temp.expect_error($$UPDATE shared_pages SET stopped_at = now()$$, '23514');
UPDATE shared_pages SET stopped_at = now(), stop_reason = 'auteur';
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_shared_pages()) = 0, 'lien arrêté : plus rien à revoir');

-- §29 Photos des sites (ADR-0111)
INSERT INTO site_images (org_id, user_id, ref, kind, content, width, height, tint)
  SELECT u.org_id, u.id, 'p-0123456789ab', 'photo', 'x', 10, 10, 'rgb(1, 2, 3)'
  FROM users u WHERE u.org_id = 'a0000000-0000-0000-0000-000000000001' LIMIT 1;
SELECT pg_temp.check((SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = 'site_images'),
    'photos des sites : isolées par organisation');
SELECT pg_temp.expect_error($$INSERT INTO site_images (org_id, user_id, ref, kind, content, width, height, tint)
  SELECT org_id, user_id, ref, kind, content, width, height, tint FROM site_images$$, '23505');
SELECT pg_temp.expect_error($$UPDATE site_images SET ref = '../../etc'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE site_images SET content = ''$$, '23514');

-- §30 Assistance (ADR-0136) : éteinte par défaut ; le retrait reste à transmettre tant qu'il n'a pas abouti
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_assistance()) = 0, 'assistance : personne sans accord');
INSERT INTO settings (org_id, key, value)
  VALUES ('a0000000-0000-0000-0000-000000000001', 'assistance', '{"accord": true, "client": "Cabinet"}');
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_assistance()) = 1, 'assistance : accord donné');
UPDATE settings SET value = '{"accord": false, "a_retirer": true}' WHERE key = 'assistance';
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_assistance()) = 1, 'assistance : retrait à transmettre');
UPDATE settings SET value = '{"accord": "true", "a_retirer": false}' WHERE key = 'assistance';
SELECT pg_temp.check((SELECT count(*) FROM urag_orgs_with_assistance()) = 0, 'assistance : un accord mal écrit ne compte pas');

-- §31 Pages déjà reconnues d'un document en cours de lecture (ADR-0145)
INSERT INTO page_readings (org_id, document_id, sha256, engine, page, text, confidence)
  SELECT d.org_id, d.id, sha256('scan'), 'moteur', 1, 'Première page', 0.9
  FROM documents d WHERE d.org_id = 'a0000000-0000-0000-0000-000000000001' LIMIT 1;
SELECT pg_temp.check((SELECT count(*) FROM page_readings) = 1, 'page reconnue : gardée');
SELECT pg_temp.check((SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = 'page_readings'),
    'pages reconnues : isolées par organisation');
SELECT pg_temp.expect_error($$INSERT INTO page_readings SELECT * FROM page_readings$$, '23505');
SELECT pg_temp.expect_error($$UPDATE page_readings SET page = 0$$, '23514');
SELECT pg_temp.expect_error($$UPDATE page_readings SET org_id = gen_random_uuid()$$, '23503');
DELETE FROM documents WHERE id = (SELECT document_id FROM page_readings);
SELECT pg_temp.check((SELECT count(*) FROM page_readings) = 0, 'document supprimé : ses pages aussi');

-- §32 La place des mots d'une page scannée (ADR-0147)
INSERT INTO page_words (org_id, document_id, sha256, page, words)
  SELECT d.org_id, d.id, sha256('scan'), 1, 'x' FROM documents d WHERE d.org_id = 'a0000000-0000-0000-0000-000000000001' LIMIT 1;
SELECT pg_temp.check((SELECT count(*) FROM page_words) = 1, 'place des mots : gardée');
SELECT pg_temp.check((SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = 'page_words'),
    'place des mots : isolée par organisation');
SELECT pg_temp.expect_error($$INSERT INTO page_words SELECT * FROM page_words$$, '23505');
SELECT pg_temp.expect_error($$UPDATE page_words SET sha256 = 'court'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE page_words SET words = ''$$, '23514');
SELECT pg_temp.expect_error($$UPDATE page_words SET org_id = gen_random_uuid()$$, '23503');
DELETE FROM documents WHERE id = (SELECT document_id FROM page_words);
SELECT pg_temp.check((SELECT count(*) FROM page_words) = 0, 'document supprimé : la place de ses mots aussi');

-- §33 Les questions auxquelles un document répond (ADR-0148)
UPDATE document_versions SET questions = '{"v": 1, "q": [{"q": "Quel est le loyer ?", "p": 2}]}';
SELECT pg_temp.expect_error($$UPDATE document_versions SET questions = '[]'$$, '23514');
SELECT pg_temp.expect_error($$UPDATE document_versions SET questions = '{"v": 1}'$$, '23514');

\echo 'TOUS LES TESTS DU SCHÉMA SONT PASSÉS'
