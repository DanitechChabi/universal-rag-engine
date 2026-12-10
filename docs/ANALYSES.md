# Analyses avancées — architecture (ADR-0061)

## 1. Vue d'ensemble

| Analyse | `task` | Appels au modèle | Évènements propres |
|---|---|---|---|
| Recherche approfondie | `approfondie` | 2 (plan, rapport) | `etape` |
| Contradictions | `contradictions` | 1 | — |
| Comparaison de versions | `versions` | 1 (0 si rien à comparer) | `versions` |

Toutes passent par `RagOrchestrator.answer()` : mêmes droits (`AccessScope` recalculé), mêmes
filtres (pièces jointes, espaces, périmètre d'agent), même validation des citations, même audit.

## 2. Recherche approfondie

```
question ─► plan (modèle, question seule) ─► contrôle du plan ─► [question, sq1…sq4]
        ─► recherche × n (droits, filtres) ─► fusion, 6 par sous-question, 18 au plus
        ─► rapport (extraits numérotés + liste des sous-questions) ─► validation des citations
```

- Invite du plan (`PLAN_PROMPT`) : « Décompose la QUESTION en 2 à 4 sous-questions de recherche…,
  une par ligne, sans numéro ni commentaire. » Réponse lue ligne par ligne (`parse_plan`) : puces et
  numéros retirés, 8 à 200 caractères, dédoublonnée (sans accents ni casse, question d'origine
  comprise), phrases d'accompagnement (« Voici… », « Je ne peux pas ») et lignes contenant des
  consignes suspectes (`urag_core.injection`) écartées ; 4 sous-questions au plus.
- Événements :
  - `etape {phase: "plan", questions: [...]}` ;
  - `etape {phase: "recherche", index, total, question, trouves}` pour chaque recherche ;
  - `etape {phase: "redaction"}` ;
  - puis le flux habituel (`meta`, `sources`, `token`, `citations`, `done`).
- `messages.analysis` = `{"type": "approfondie", "questions": [{"question", "trouves"}]}`.

## 3. Contradictions

- 14 passages au plus, puis `diversify()` : tri stable qui alterne les documents (le meilleur
  passage de chaque document d'abord, puis le deuxième de chacun…).
- Consigne : tableau Markdown `Point | Une source | L'autre source | Nature de l'écart`, chaque
  cellule citée ; sinon « Aucune contradiction relevée entre les extraits consultés », suivi des
  documents consultés, cités.

## 4. Comparaison de versions

- Versions comparables : `document_versions` indexées, avec passages, `sha256` différent de la
  version courante ; la plus récente d'entre elles par défaut, ou `base_version_id`.
- Libellé d'une version : « version N » si la source donne un numéro lisible (`3`, `v2.1`), sinon
  « du JJ/MM/AAAA à HH:MM » (date d'indexation) ; jamais d'identifiant technique.
- Pas de reformulation de la question (`standalone_question`) pour cette analyse.
- Droits : `urag_doc_visible(documents.access_keys, documents.deny_keys, clés)` sur le document
  actuel, document non supprimé ni exclu.
- Relevé (`urag_core.versions.diff_versions`) :
  - texte de chaque version découpé en phrases (passages dans l'ordre, espaces normalisés) ;
  - `difflib.SequenceMatcher` sur les phrases (comparaison sans casse ni espaces superflus) ;
  - chaque bloc `insert`, `delete`, `replace` devient une modification : `ajout`, `retrait`,
    `modification`, avec le texte ancien et nouveau et les passages d'où il vient ;
  - au plus 12 modifications transmises au modèle (les plus longues), toutes comptées.
- Passages envoyés : ceux des modifications retenues, des deux versions (16 au plus) ; le contexte
  de chacun porte « VERSION ANTÉRIEURE (date) » ou « VERSION ACTUELLE (date) ».
- Évènement `versions {document, ancienne: {id, label, date}, actuelle: {…}, ajouts, retraits,
  modifications, changements: [{type, avant, apres}]}` (texte tronqué à 300 caractères).
- `messages.analysis` = le même relevé, réaffiché à la réouverture.
- Route `GET /documents/{id}/versions` : versions de contenu de ce document (droits vérifiés).

## 5. Interface

- Choix du type d'analyse : « Recherche approfondie » et « Contradictions » s'ajoutent.
- Recherche approfondie : carte de progression dans la réponse (plan, recherche par recherche avec
  coche et nombre de passages, rédaction), qui se replie en « Démarche : n recherches » une fois la
  réponse écrite.
- Versions : carte du relevé (versions comparées, compteurs, liste des changements avec l'ancien
  texte barré et le nouveau souligné) au-dessus de l'explication citée.
- Sources : « Comparer avec la version précédente » quand le document en a une ; « Pour aller plus
  loin » propose « Ce qui a changé » dans le même cas.

## 6. Tests

- Unitaires : `diff_versions` (ajout, retrait, modification, identique), contrôle du plan,
  `diversify`.
- Intégration (`tests/integration/test_analyses.py`) : plan exécuté et démarche gardée ; plan
  inutilisable → question seule ; droits appliqués à chaque sous-question ; contradictions
  alternant les documents ; versions : relevé exact, citations des deux versions, droits du
  document actuel, réindexation identique ignorée, version unique sans appel au modèle.
- Schéma : `messages.analysis`, `agents.default_task`.
- Interface : vitest (évènements `etape` et `versions` lus dans le flux ; suggestions « Ce qui a
  changé » et « Contradictions » ; aide intégrée) ; Playwright (recherche approfondie avec démarche
  repliée, contradictions, versions depuis une source avec relevé exact, réouverture).
