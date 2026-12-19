# Compte rendu — Les caractéristiques d'un RAG dans Ragoria

Date : 19 décembre 2026. Demande du porteur du projet : « Un RAG a des caractéristiques bien
précises qui font de lui un RAG ; si elles ne sont pas présentes, intègre-les. »

## Inventaire

Chaque caractéristique a été vérifiée dans le code, pas seulement dans la documentation.

| # | Caractéristique d'un RAG | Dans Ragoria | Où |
|---|---|---|---|
| 1 | Connexion aux sources et ingestion | Dossiers, Google Drive, Microsoft 365, Notion, Slack, M-Files, dépôt par l'utilisateur | `connectors/`, `core/ingestion` |
| 2 | Extraction du texte, y compris scans | PDF, Word, Excel, PowerPoint ; OCR local, manuscrit par IA en ligne sur option | `core/extraction`, `core/ocr` (ADR-0046) |
| 3 | Découpage en fragments adapté à la structure | Sections et titres gardés, tableaux jamais mélangés au texte, une page par fragment, chevauchement | `core/chunking` |
| 4 | Encodage (embeddings) avec contexte | Titre, date et section encodés avec le passage | `core/embeddings`, `ChunkDraft.embedding_text` (ADR-0021) |
| 5 | Base vectorielle | Qdrant, une collection par modèle et révision | `core/storage` |
| 6 | Indexation incrémentale | Empreinte SHA-256 : document inchangé non réindexé ; versions conservées | `core/ingestion` |
| 7 | Recherche hybride | Vecteurs (Qdrant) + plein texte et références exactes (PostgreSQL) | `core/retrieval` (ADR-0007) |
| 8 | Fusion des résultats | Rang réciproque (RRF) | `retrieval.rrf` |
| 9 | Reclassement (cross-encoder) | bge-reranker-v2-m3 local, après le contrôle des droits | `core/rerank` (ADR-0021) |
| 10 | Transformation de la question | Question de suite reformulée en question autonome ; découpage par période citée ; sous-questions de la recherche approfondie | `RagOrchestrator.standalone_question`, `retrieval/periodes.py` (ADR-0044), ADR-0061 |
| 11 | Filtrage des droits pendant la recherche | Clés d'accès + RLS par organisation, revérification auprès de la source | `core/permissions`, `searchable_chunks` |
| 12 | **Dédoublonnage du contexte** | **Absent → intégré** (voir plus bas) | `retrieval.deduplicate` (ADR-0082) |
| 13 | Diversité des sources | Documents alternés pour comparer et chercher des contradictions | `rag.diversify` |
| 14 | Contexte borné et cloisonné | Extraits numérotés, encadrés comme données, délimiteurs neutralisés | `citations.build_context` |
| 15 | Génération ancrée | Le modèle ne répond qu'à partir des extraits | `rag.SYSTEM_PROMPT` |
| 16 | Citations vérifiées | Chaque citation contrôlée, phrases sans appui retirées, chiffres vérifiés | `citations.validate`, `verify_support` |
| 17 | Abstention | « Je n'ai pas trouvé… » plutôt qu'une invention | `citations.INSUFFICIENT` |
| 18 | Défense contre l'injection | Consignes cachées dans un document détectées et écartées | `core/injection` |
| 19 | Mémoire de conversation | Historique, reprise, réponse retravaillée | `rag`, `routes/chat.py` |
| 20 | Évaluation | 40 questions sur 89 documents publics, abstention attendue, mesure du reclassement | `eval/` |
| 21 | Retour des utilisateurs | 👍/👎 sur chaque réponse | ADR-0028 |
| 22 | Réponse en flux | SSE, annulable | ADR-0023 |

## Ce qui a été intégré : le dédoublonnage du contexte (ADR-0082)

Quand le même texte est indexé dans plusieurs documents (copie d'archives, note diffusée dans deux
espaces, clause reprise d'un contrat à l'autre), les copies occupaient plusieurs des 6 places
transmises au modèle. Désormais :

- le passage le mieux classé est gardé, les copies sont retirées avant le reclassement ;
- **touche propre à Ragoria** : le passage gardé nomme les autres documents. Le modèle le lit dans
  l'en-tête de l'extrait, et la carte de la source affiche « Même passage aussi dans : … » avec un
  lien vers chaque document. C'est une corroboration visible ;
- un lecteur qui n'a pas accès à une copie ne la voit jamais nommée ; dans l'historique, les titres
  sont relus avec les droits du moment ;
- en comparaison de documents désignés, les doubles entre documents sont conservés, parce qu'un
  passage inchangé est alors une information.

Fichiers : `core/src/urag_core/retrieval/__init__.py`, `core/src/urag_core/citations/__init__.py`,
`core/src/urag_core/rag/__init__.py`, `services/api/src/urag_api/routes/chat.py`,
`database/schemas/schema.sql`, `database/migrations/{sql,versions}/0030_*`,
`apps/web/src/{chat.ts,i18n.ts,styles.css,pages/Assistant.tsx}`.

## Tests exécutés

| Test | Résultat |
|---|---|
| `core/tests/test_doublons.py` : copie dans un autre document, mise en forme différente, presque identique, double du même document, passages courts, comparaison de documents désignés, mention dans le contexte | 5/5 |
| `tests/integration/test_doublons.py` : indexation réelle de deux copies dans deux espaces, un seul extrait transmis au modèle, « aussi dans » dans la citation et dans l'historique, copie retirée après perte des droits, lecteur sans accès qui ne voit jamais la copie | 2/2 |
| `database/tests/test_schema.sh` | tous passés |
| `test_migrations.py` | réussi |
| Suites complètes : unitaires `core/tests` 210 passés (1 ignoré : Tika absent), intégration et unitaires après fusion 377 passés, vitest 86/86, Playwright (assistant + « aussi dans ») 2/2, tsc et ruff | réussi |
| Rendu téléphone (393 px) de la carte source | vérifié |

## Écarté, faute de mesure

- **Seuil de pertinence du reclassement** et **ajout des passages voisins** : techniques utiles, mais
  qui peuvent faire perdre des réponses justes si elles ne sont pas réglées sur des données réelles.
  À mesurer d'abord avec `eval/reclassement.py` sur le serveur.
