# Compte rendu — Workflows (ADR-0062)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : troisième phase de la liste « Fonctionnalités de Ragoria AI » : workflows collaboratifs,
validation humaine des actions, suggestions d'actions automatiques, création et affectation de
tâches. Principe directeur : **l'IA propose, une personne décide** ; rien n'est créé sans
vérification humaine, et une tâche ne révèle jamais un document à qui ne peut pas le lire.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| Tâches : titre, description, priorité, échéance, personne affectée, document lié, réponse d'origine ; états à faire, en cours, terminée, annulée ; réouverture | `test_workflows.py` (intégration), Playwright |
| Affectation : seulement aux comptes actifs de l'organisation pouvant travailler (pas d'auditeur) ; réaffectation par l'auteur ou un administrateur ; tâche « non vue » signalée jusqu'à son ouverture | intégration, Playwright |
| Validation humaine : approuver, demander des corrections, refuser ; **seule la personne affectée décide** (un administrateur peut réaffecter, pas décider) ; commentaire obligatoire pour corrections et refus | `core/tests/test_workflows.py`, intégration |
| Circuits de 2 à 8 étapes, trois modèles (relecture, demande, procédure) ; étape terminée → suivante ouverte ; corrections → étape précédente rouverte ; refus → circuit arrêté ; annulation par l'auteur ou un administrateur ; verrou sur le circuit contre les décisions simultanées | intégration, Playwright (corrections puis approbation) |
| Actions suggérées sous une réponse : 4 au plus, chaque ligne contrôlée par le serveur, consignes suspectes écartées ; **échéance gardée seulement si la date figure dans la réponse** ; calcul unique puis gardé sur le message ; réponse masquée refusée ; politique d'IA, usage et audit appliqués | unitaires `parse_suggestions`, intégration, Playwright |
| Droits : visibilité (auteur, personne affectée, participants du circuit, administrateur), document lié revérifié à chaque lecture pour la personne qui regarde, conversation d'origine privée ; RLS `org_id` sur les trois tables | `test_schema.sh` (section 23), intégration (Bob ne voit ni la tâche d'Alice ni son document) |
| Fil d'activité et commentaires ; audit `task.*`, `workflow.*`, `actions.suggest` **sans aucun texte** | intégration |
| Interface : menu « Tâches » avec pastille, écran à onglets (À faire, Confiées, Circuits, Toutes), regroupement par échéance, case ronde animée, panneau de détail (feuille du bas sur téléphone), carte de décision, frise des étapes, éditeurs de tâche et de circuit, carte « Actions » sous les réponses | vitest (`tasks.test.ts`), Playwright, captures ordinateur, téléphone, thème sombre |
| Aide intégrée : fiche « Tâches et circuits de validation » | `help.test.ts` |

## 2. Fichiers

- Décision et architecture : `docs/DECISIONS/ADR-0062-workflows.md`, `docs/WORKFLOWS.md`.
- Base : `database/schemas/schema.sql` (types `task_status`, `task_kind`, `workflow_status` ;
  tables `workflows`, `tasks`, `task_events` ; colonne `messages.actions`),
  `database/migrations/sql/0024_workflows.sql`, `database/migrations/versions/0024_workflows.py`,
  `database/tests/test_schema.sql` (section 23).
- Moteur : `core/src/urag_core/workflows.py` ; `core/src/urag_core/rag/__init__.py`
  (`suggest_actions`).
- API : `services/api/src/urag_api/routes/workflows.py` (nouveau), `routes/chat.py` (`actions`
  dans la vue de conversation), `main.py`.
- Web : `src/tasks.ts`, `src/pages/Tasks.tsx`, `src/components/ActionsCard.tsx`,
  `src/components/Panel.tsx` (nouveaux) ; `App.tsx`, `Layout.tsx`, `Assistant.tsx`, `icons.tsx`,
  `i18n.ts`, `help.ts`, `styles.css`.
- Tests : `core/tests/test_workflows.py`, `tests/integration/test_workflows.py`,
  `apps/web/src/tasks.test.ts`, `apps/web/src/help.test.ts`, `apps/web/tests/e2e/parcours.spec.ts`,
  `tests/e2e/serveur_de_test.py` (suggestions de démonstration).
- Documentation : `docs/API.md`, `docs/GUIDE-UTILISATEUR.md` (§4 et §5, sections suivantes
  renumérotées), `docs/ROADMAP.md` (ligne 12), `docs/DECISIONS/README.md`.

## 3. Tests exécutés et résultats

| Vérification | Résultat |
|---|---|
| `database/tests/test_schema.sh` | tout réussi (contraintes d'états, positions, décisions, RLS entre organisations) |
| `ruff check .`, `ruff format --check .` | aucun écart |
| pytest (`core/tests services tests`) | **325 réussis**, 3 ignorés (modèles réels absents) |
| vitest | **66 réussis** (10 fichiers) |
| `tsc --noEmit`, `vite build` | sans erreur |
| Playwright « workflows : actions suggérées, tâche confiée, circuit avec corrections puis approbation » | réussi |
| Playwright, suite complète | voir §6 |

## 4. Interface : choix de conception

- Une seule notion pour la personne : la **tâche**. Un circuit n'est qu'une suite de tâches ; la
  personne n'a pas à apprendre deux objets.
- Décision en deux temps (choix puis confirmation) avec commentaire exigé avant d'activer le bouton
  pour corrections et refus : une validation ne part jamais par erreur d'un toucher.
- Suggestions en squelettes puis apparition décalée ; aucune n'est créée sans « Vérifier et créer ».
- Échéances en langage courant (« demain », « dans 3 jours », « en retard de 2 jours ») et en
  couleur ; point doré pour ce qui n'a pas été vu ; étape courante qui respire doucement.
- Téléphone : panneaux en feuille du bas, modèles de circuit en bande défilante, barre d'outils en
  colonne ; cibles tactiles de 44 px. Mouvement réduit respecté.

## 5. Anomalies et décisions en cours de route

- Une classe `.activity` existait déjà (tableau de bord) : le fil des tâches devenait une colonne
  sur téléphone. Renommée `task-activity`.
- La pastille du menu était coupée (`margin-left: auto` dans une zone tronquée) : corrigé.
- Le halo de l'étape courante était rogné dans la frise compacte (`overflow: hidden`) : retiré.
- Un effet React renvoyait une valeur (« destroy is not a function ») : corps de fonction explicite.
- Une réponse masquée (document cité devenu inaccessible) pouvait encore être soumise aux
  suggestions : refusée (409 `message.masked`) et `actions` masqué dans la vue de conversation.
- Les circuits nés d'une réponse n'apparaissaient pas dans ses liens : la liste filtrée par réponse
  inclut désormais la première étape des circuits liés.
- Navigation différée du routeur pouvant effacer une question tapée juste après « Nouvelle
  conversation » : corrigée (voir §6).
- Décision : pas de courriel ni de rappel dans cette phase (Ragoria n'en envoie aucun) ; la pastille
  et le point « non vue » en tiennent lieu.

## 6. Suite complète Playwright

**50 réussis sur 50**, deux passages consécutifs (≈ 4 min chacun).

Un premier passage avait échoué une fois sur le nouveau scénario : la conversation était créée mais
l'écran revenait à l'accueil. Cause : le routeur applique par défaut chaque navigation en
transition React, différable ; « Nouvelle conversation » suivie aussitôt d'une question pouvait donc
s'appliquer **après** l'envoi et effacer la question en cours (défaut réel, rare, pas seulement du
test). Correction : `BrowserRouter useTransitions={false}` (l'application n'a aucun Suspense à
ménager) ; les navigations s'appliquent immédiatement.

## 7. Suite proposée

Phase 4 de la liste : **entreprise** (SSO SAML/OIDC, provisionnement SCIM), puis connecteurs, puis
exécution de code. Possibles compléments des workflows : notifications par courriel (avec serveur
d'envoi configuré par l'organisation), affectation à un groupe, étapes en parallèle.
