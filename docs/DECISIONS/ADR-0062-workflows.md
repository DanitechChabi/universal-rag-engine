# ADR-0062 — Workflows : tâches, affectation, validation humaine, actions suggérées

- Statut : **acceptée** (10 décembre 2026 ; liste « Fonctionnalités de Ragoria AI » du porteur du
  projet, phase 3 « Workflows », choix délégué : « Décide, mais je veux que tout soit très bien
  réalisé »)
- Références : §8 (assistant), §11 (droits), §12.5 (audit), ADR-0035 (IA en ligne), ADR-0060
  (agents et espaces), ADR-0061 (analyses avancées), `docs/WORKFLOWS.md` (architecture détaillée)

## Contexte

La liste demande des **workflows collaboratifs**, la **validation humaine des actions**, des
**suggestions d'actions automatiques**, la **création** et l'**affectation de tâches**. Aujourd'hui
une réponse de Ragoria s'arrête à la lecture : « le contrat doit être renouvelé avant le 31 mars »
ne devient rien de concret. Il manque un moyen de transformer une réponse en travail suivi, de le
confier à quelqu'un et de faire valider un résultat par une personne désignée.

Contraintes : rien ne doit s'exécuter sans qu'une personne l'ait décidé ; une tâche ne doit jamais
ouvrir un document à quelqu'un qui n'y a pas droit ; tout est tracé ; isolation par organisation.

## Décision

### 1. Un seul objet : la tâche

Une **tâche** a un titre, une description, une priorité (basse, normale, haute), une échéance
facultative, une personne affectée, et un état : `a_faire`, `en_cours`, `terminee`, `annulee`
(plus `bloquee` pour une étape de circuit qui attend la précédente). Elle peut être liée à un
document et à la réponse dont elle est issue.

Une tâche de genre **validation** attend une **décision** de la personne affectée : *approuvé*,
*corrections demandées* ou *refusé* ; les deux dernières exigent un commentaire.

### 2. Circuit (workflow) = suite ordonnée d'étapes

Un **circuit** est une suite de 2 à 8 étapes, chacune étant une tâche (travail ou validation)
avec sa personne. Seule l'étape courante est ouverte ; les suivantes sont `bloquee`.

- étape terminée ou approuvée → l'étape suivante s'ouvre ; dernière étape → circuit **terminé** ;
- *corrections demandées* → l'étape précédente se rouvre, la validation attend de nouveau ;
- *refusé* → circuit **refusé**, étapes restantes annulées ;
- l'auteur du circuit ou un administrateur peut l'**annuler**.

Trois modèles prêts à l'emploi : « Relecture puis approbation », « Traitement d'une demande »,
« Mise à jour d'une procédure ». Le moteur de progression est dans le cœur
(`urag_core.workflows`), testé seul, et verrouille le circuit pendant chaque transition
(`SELECT … FOR UPDATE`) pour que deux décisions simultanées ne fassent pas sauter une étape.

### 3. Qui voit et qui fait quoi

| Action | Qui |
|---|---|
| voir une tâche | son auteur, la personne affectée, tout participant du même circuit, un administrateur |
| modifier titre, description, échéance, priorité, personne | l'auteur ou un administrateur |
| changer l'état d'une tâche de travail | la personne affectée, l'auteur, un administrateur |
| **décider** d'une validation | **la personne affectée seulement** (un administrateur peut réaffecter, pas décider à sa place) |
| commenter | toute personne qui voit la tâche |
| annuler un circuit, supprimer une tâche hors circuit | l'auteur ou un administrateur |

Peut être affecté : un compte actif de l'organisation pouvant poser des questions. Le lien vers un
document n'est montré qu'à qui peut lire ce document (droits vérifiés à chaque lecture, contrôle
tardif compris) ; sinon la tâche indique « document non accessible ». La conversation d'origine
reste privée : seul son auteur voit le lien. Le texte de la tâche est écrit (ou accepté) par une
personne : l'interface rappelle que la personne affectée le lira.

### 4. Actions suggérées, jamais exécutées seules

Sous une réponse, **« Suggérer des actions »** demande au modèle, à partir de la question et de la
réponse affichée (pas de nouveaux extraits), au plus 4 actions : tâche, demande de validation ou
circuit, avec échéance quand la réponse en donne une. Le format de sortie est une ligne par action,
contrôlé par le serveur (titres de 3 à 200 caractères, dates réelles et non passées, modèle de
circuit connu, lignes suspectes écartées). La politique d'IA s'applique comme pour la réponse
(données `QUESTION` + `DOCUMENTS`), l'usage est compté et l'appel externe audité.

Chaque suggestion ouvre un formulaire **prérempli** : la personne choisit qui, quand, corrige, puis
crée — ou ignore. Les suggestions sont conservées sur le message (`messages.actions`, 8 Kio au plus)
pour être revues à la réouverture de la conversation sans nouvel appel au modèle.

Sans modèle disponible, le bouton répond « aucune suggestion » ; la création manuelle reste possible.

### 5. Suivi et traces

Chaque tâche a un **fil d'activité** (`task_events`) : création, affectation, changement d'état,
d'échéance, décision, commentaire. L'audit reçoit `task.create`, `task.update`, `task.assign`,
`task.status`, `task.decision`, `task.comment`, `task.delete`, `workflow.create`,
`workflow.cancel`, `actions.suggest` — sans le texte des tâches ni des commentaires.

L'écran **Tâches** regroupe « À faire par moi », « Confiées par moi », « Circuits » ; le menu montre
le nombre de tâches ouvertes qui m'attendent, et un point pour celles que je n'ai pas encore vues.
Pas de courriel dans cette phase (Ragoria n'envoie aucun courriel aujourd'hui ; ce sera une
fonctionnalité désactivable à part).

## Alternatives écartées

- **Exécution automatique des actions proposées par l'IA** : contraire à la demande « validation
  humaine » et dangereux (une phrase d'un document pourrait déclencher une affectation).
- **Moteur BPMN ou graphe libre** : surdimensionné pour des circuits de quelques étapes, difficile à
  comprendre sur téléphone ; une suite ordonnée avec retour pour corrections couvre les cas
  demandés (relecture, approbation, traitement).
- **Réponse du modèle en JSON** : plus fragile avec les petits modèles locaux qu'une ligne à champs
  séparés ; le serveur valide chaque champ.
- **Connecteurs vers un outil de tâches externe (Linear…)** : prévu dans la phase « Connecteurs » ;
  l'objet tâche interne reste la référence.

## Conséquences

- Migration 0024 : types `task_status`, `task_kind`, `workflow_status`, tables `workflows`, `tasks`,
  `task_events` (RLS par organisation), colonne `messages.actions`.
- Nouvelles routes `/tasks`, `/workflows`, `/messages/{id}/actions` (`docs/API.md`).
- Un compte supprimé : ses tâches restent (auteur ou personne à `NULL`), un administrateur les
  réaffecte ; « non affectée » apparaît dans l'écran.
