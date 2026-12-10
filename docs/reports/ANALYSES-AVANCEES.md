# Compte rendu — Analyses avancées (ADR-0061)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : deuxième phase de la liste « Fonctionnalités de Ragoria AI » : recherche approfondie
(« Deep Research »), détection des contradictions entre documents, comparaison de deux versions
d'un document. Principe directeur : **tout ce qui peut être calculé l'est, sans IA** (relevé des
changements, contrôle du plan) ; l'IA rédige et explique, toujours citée, toujours dans les droits
de la personne.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| Recherche approfondie : plan de 2 à 4 sous-questions proposé par le modèle à partir de la **seule question** (aucun extrait envoyé), contrôlé par le serveur (numéros et puces retirés, doublons, phrases d'accompagnement et consignes suspectes écartés) | `test_analyses.py` (unitaire et intégration) |
| Une recherche par angle, avec les droits, les filtres et le périmètre d'agent ; 6 passages nouveaux au plus par recherche, 18 au total ; plan inutilisable → question seule, sans erreur | `test_analyses.py` (la sous-question sur un budget confidentiel ne trouve rien pour Bob) |
| Progression en direct (`etape` : plan, recherche n/N avec passages trouvés, rédaction), rapport structuré cité ; démarche gardée (`messages.analysis`) et réaffichée | intégration, Playwright |
| Contradictions : 14 passages, documents **alternés** avant la coupe, tableau « Point, une source, l'autre source, nature de l'écart » ; sans écart, la réponse le dit en citant les documents consultés | `test_analyses.py`, Playwright |
| Versions : relevé exact (ajouts, retraits, modifications) calculé phrase à phrase (`difflib`), chevauchement des passages neutralisé, 12 changements expliqués au plus, tous comptés | unitaires `diff_versions`, intégration (1 ajout, 1 retrait, 1 modification) |
| Versions : droits du document **actuel** (une ancienne version n'est jamais lisible sans droit sur le document), périmètre d'agent respecté, passages suspects retirés des deux côtés, réindexation du même contenu ignorée, version unique → réponse sans appel au modèle | `test_analyses.py` |
| Citations : nombre de versions du document ; pour une comparaison, extrait « version antérieure » ou « version actuelle » | intégration, Playwright |
| Route `GET /documents/{id}/versions` | intégration (2 versions, 404 sans droit) |
| Agents : les nouveaux modes peuvent être le mode par défaut d'un agent | migration 0023, `test_analyses.py` |
| Interface : deux nouveaux types d'analyse ; carte de démarche animée (barre de progression, coches, passages par recherche) repliée ensuite en « Démarche : n recherches · m passages » ; carte « Ce qui a changé » (versions datées, compteurs, ancien texte barré, nouveau souligné) ; « Comparer avec la version précédente » dans les sources ; suggestions « Ce qui a changé dans… » et « Contradictions entre… » | vitest, Playwright, captures ordinateur, téléphone et thème sombre |
| Aide intégrée : fiche « Recherche approfondie, contradictions, ce qui a changé » | `help.test.ts` |

## 2. Fichiers

- Décision et architecture : `docs/DECISIONS/ADR-0061-analyses-avancees.md`, `docs/ANALYSES.md`.
- Base : `database/schemas/schema.sql` (`messages.analysis`, contrainte nommée
  `agents_default_task_check`), migration `0023_analyses_avancees`, `database/tests/test_schema.sql`
  §22.
- Moteur : `core/src/urag_core/versions.py` (nouveau : versions, relevé, passages étiquetés),
  `core/src/urag_core/rag/__init__.py` (`PLAN_PROMPT`, `parse_plan`, `diversify`, consignes des trois
  analyses, branches de `answer()`, `_plan()`, évènements `etape` et `versions`, `analysis` gardée).
- API : `routes/chat.py` (`task` étendu, `base_version_id`, `analysis` et `versions` dans la
  conversation relue), `routes/documents.py` (`/documents/{id}/versions`), `routes/agents.py`.
- Interface : `components/modes.tsx`, `components/icons.tsx`, `chat.ts`, `pages/Assistant.tsx`
  (`DeepProgress`, `VersionsCard`, sources), `suggestions.ts`, `help.ts`, `i18n.ts`, `styles.css`.
- Tests : `core/tests/test_analyses.py`, `tests/integration/test_analyses.py`,
  `apps/web/src/{chat,suggestions,help}.test.ts`, `apps/web/tests/e2e/parcours.spec.ts` (test
  « analyses avancées »), `tests/e2e/serveur_de_test.py` (utilisatrice Esi, politique en deux
  versions, règlement).
- Documentation : `docs/API.md`, `docs/GUIDE-UTILISATEUR.md`, `docs/ROADMAP.md`,
  `docs/DECISIONS/README.md`.

## 3. Tests exécutés et résultats

- Schéma : `database/tests/test_schema.sh` — tous les tests passés (dont §22 : nouveaux modes
  d'agent, démarche objet JSON de 16 Kio au plus).
- `ruff check` et `ruff format --check` : sans remarque.
- pytest (cœur, services, intégration) : **317 réussis**, 3 ignorés (Tika, initdb en root, Ollama
  absents de cet environnement) ; dont 5 unitaires et 4 d'intégration nouveaux.
- vitest : **58 réussis** ; `tsc` et `vite build` : sans erreur.
- Playwright : test « analyses avancées » réussi du premier coup ; suite complète : **49 réussis sur 49** (4,2 min).
- Captures vérifiées à 1366 × 860 (clair et sombre) et 393 × 851 : menu des analyses, démarche en
  direct et repliée, sources avec « Comparer », relevé des versions, éditeur d'agent.

## 4. Interface : choix de conception

- La démarche se déroule sous les yeux : chaque recherche apparaît avec un léger décalage, sa coche
  « éclot », le nombre de passages apparaît en pastille verte (« rien de nouveau » en gris : un
  angle qui n'apporte rien est une information, pas un échec). La barre de progression avance par
  étapes réelles (plan, chaque recherche, rédaction), jamais par minuterie.
- Une fois le rapport écrit, la carte se replie en une ligne : la réponse reste au premier plan, la
  démarche se consulte d'un clic (élément `<details>`, clavier et lecteur d'écran).
- Le relevé des versions emploie les conventions de relecture : ancien texte barré sur fond rouge
  pâle, nouveau souligné sur fond vert pâle, liseré de couleur par type de changement ; les
  lecteurs d'écran entendent « Avant : … », « Maintenant : … ». Les versions sont désignées par leur
  date et leur heure, ou par le numéro lisible donné par la source, jamais par un identifiant
  technique.
- Animations désactivées si l'utilisateur a demandé moins de mouvement ; disposition adaptée au
  téléphone (versions côte à côte, changements sur une colonne).

## 5. Anomalies et décisions en cours de route

- Premier essai : une question « Qu'est-ce qui a changé… ? » était reformulée comme une question
  de suite (« ce » pris pour un pronom). Corrigé : la comparaison de versions n'est jamais
  reformulée, le document étant désigné.
- Les libellés de version affichaient l'identifiant interne d'un fichier local (taille et date en
  nanosecondes). Corrigé : seul un numéro lisible (« 3 », « v2.1 ») est montré, sinon la date.
- Le plan d'un modèle qui refuse (« Je ne peux pas. ») passait le contrôle : les phrases
  d'accompagnement sont désormais écartées ; la recherche se fait alors sur la question seule.

## 6. Suite complète Playwright

49 tests réussis sur 49, sans relance : aucune régression sur les phases précédentes (assistant,
agents, téléphone, Android, recherche web, discussion…). Le test instable signalé dans le compte
rendu des agents a réussi cette fois aussi.

## 7. Suite proposée

Phase 3 de la liste : **workflows** (enchaînements déclenchés par un document ou une date :
extraire, contrôler, notifier, avec validation humaine), puis entreprise (SSO, SCIM), connecteurs
et exécution de code.
