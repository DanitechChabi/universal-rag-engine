# Compte rendu — Agents IA personnalisés et espaces (ADR-0060)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet, à la demande du porteur du projet : première phase de l'intégration de la liste
« Fonctionnalités de Ragoria AI » : agents IA personnalisés, partagés, avec leurs propres sources
et consignes, et espaces par équipe, client et projet. Principe directeur : **un agent restreint,
il n'élargit jamais** ; les droits de la personne qui pose la question s'appliquent toujours.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| Agents : nom, description, icône et couleur (listes fermées), consignes (4 000 caractères), mode par défaut, 4 questions d'amorce, recherche web, modèle | test du schéma §21, `test_agents.py`, Playwright |
| Consignes ajoutées **après** les règles du système, dans un bloc subordonné ; jamais dans le journal d'audit | `test_agents.py` (consignes reçues par le modèle, audit sans consignes) |
| Périmètre par espaces et sources, croisé avec les droits et les filtres demandés ; intersection vide annoncée (`scope.empty`) | `test_agents.py` |
| Visibilité privée, partagée (personnes, groupes), toute l'organisation ; partage réservé aux administrateurs | `test_agents.py`, Playwright « un administrateur partage un agent » |
| Conversation qui retient son agent ; agent devenu invisible : avis `agent.unavailable` ; agent supprimé : la conversation reste, sans agent | `test_agents.py`, Playwright (suppression) |
| 8 modèles prêts à l'emploi (juriste, ressources humaines, conformité, marchés publics, archiviste, banque et finance, rédacteur, analyste) | Playwright (création depuis « Juriste ») |
| Espaces typés (général, équipe, client, projet, personnel) ; nom, type et description modifiables | migration 0022, `test_migrations`, Playwright « type et description d'un espace » |
| Limite « Dans » de l'assistant : un espace dont on est membre ; refus d'un espace étranger (404) | `test_agents.py`, Playwright |
| Interface : page Agents (rangées, cartes à apparition décalée, modèles), éditeur en panneau avec aperçu en direct, choix de l'agent sur l'accueil, accueil propre à l'agent, pastille dans la conversation et l'historique, avis avant la réponse | `agents.test.ts`, Playwright, captures ordinateur et téléphone |
| Aide intégrée : fiches « Créer et utiliser un agent » et « Limiter une question à un espace » | `help.test.ts` |

## 2. Fichiers

- Décision et architecture : `docs/DECISIONS/ADR-0060-agents-et-espaces.md`, `docs/AGENTS.md`.
- Base : `database/schemas/schema.sql` (types `space_kind`, `agent_visibility`, tables `agents`,
  `agent_scopes`, `agent_grants`, `conversations.agent_id`, RLS), migration
  `0022_agents_espaces`, `database/tests/test_schema.sql` §21.
- Moteur : `core/src/urag_core/agents.py` (modèles, visibilité, périmètre),
  `core/src/urag_core/rag/__init__.py` (`AgentProfile`, `agent_rules`).
- API : `routes/agents.py` (nouveau), `routes/chat.py` (`agent_id`, `space_ids`, avis `notice`),
  `routes/admin.py` (`PUT /spaces/{id}`), `routes/dashboard.py`, `routes/me_documents.py`.
- Interface : `apps/web/src/agents.ts`, `pages/Agents.tsx`, `components/AgentAvatar.tsx`,
  `components/modes.tsx` (nouveaux) ; `pages/Assistant.tsx`, `components/Layout.tsx`,
  `pages/Admin.tsx`, `chat.ts`, `help.ts`, `i18n.ts`, `styles.css`, `components/icons.tsx`.
- Documentation : `docs/API.md`, `docs/GUIDE-UTILISATEUR.md`, `docs/GUIDE-ADMINISTRATEUR.md`,
  `docs/ROADMAP.md`, `docs/DECISIONS/README.md`.

## 3. Tests exécutés

- `pytest core/tests services tests` : 308 réussis, 3 sautés (dont `test_agents.py`, 11 étapes).
- `database/tests/test_schema.sh` : au vert (§21 agents) ; `test_migrations` : au vert (0022).
- `vitest` : 54 réussis (dont `agents.test.ts`, 7 tests, et 2 cas d'aide nouveaux).
- `tsc` et `vite build` : sans erreur.
- Playwright : « agents : créer un agent depuis un modèle, discuter avec lui, choisir un espace, le
  supprimer » et « agents : un administrateur partage un agent ; type et description d'un
  espace » réussis. Suite complète : 47 réussis sur 48. L'échec (« modifier une question
  antérieure retire les échanges suivants ») ne touche pas les agents et ne s'est pas reproduit :
  le test seul a réussi deux fois, puis le groupe « assistant » et « connexion » a été relancé
  trois fois, 30 réussites sur 30. Il s'agit d'un test instable (course entre le retour à l'accueil
  et la nouvelle question), pas d'une régression.
- Captures vérifiées à 1366 × 860 et 393 × 851 (galerie, éditeur, accueil de l'agent, menus).

## 4. Interface : choix de conception

- Les choix d'icône, de couleur et de mode sont de vrais boutons radio (clavier, lecteur d'écran),
  habillés ; les teintes viennent d'une liste fermée et se mélangent à la surface, donc suivent
  le thème clair ou sombre.
- L'éditeur est une boîte de dialogue modale (focus piégé, Échap) : panneau latéral sur
  ordinateur, feuille du bas sur téléphone ; fermeture animée ; confirmation si des modifications
  seraient perdues.
- Animations : apparition décalée des cartes, avatar qui « se pose », fondu de l'accueil au
  changement d'agent, geste propre à l'icône « Agents » de la navigation. Toutes coupées par
  `prefers-reduced-motion`.
- « Nouvelle conversation » repart de l'assistant général ; le bouton **+** de l'en-tête d'une
  conversation en ouvre une nouvelle avec le même agent.
- Un agent limité à un seul espace ne montre pas la puce « Dans » : il n'y aurait rien à choisir.

## 5. Anomalies et limites

- Le périmètre d'un agent se choisit par espaces dans l'interface ; des sources isolées peuvent
  être désignées par l'API, et l'éditeur les conserve sans permettre d'en ajouter.
- Les espaces « Mes documents » ne sont proposés qu'aux agents privés : partagés, ils ne
  donneraient rien aux autres.
- Le choix « Dans » n'est pas retenu par la conversation : il vaut pour la question posée.

## 6. Décisions

ADR-0060 (une seule fiche pour la phase). Prochaine fiche : ADR-0061.

## 7. Suite proposée

Analyses avancées (Deep Research, comparaison de versions, contradictions), workflows avec
validation humaine, entreprise (SSO, SCIM), connecteurs (Slack, Notion, etc., sur documentation
officielle uniquement), exécution de code isolée.
