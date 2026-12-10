# Workflows — architecture détaillée

Décision : [ADR-0062](DECISIONS/ADR-0062-workflows.md). Code : `core/src/urag_core/workflows.py`,
`services/api/src/urag_api/routes/workflows.py`, `apps/web/src/pages/Tasks.tsx`,
`apps/web/src/components/ActionsCard.tsx`, `apps/web/src/tasks.ts`. Migration 0024.

## 1. Objets

| Table | Rôle |
|---|---|
| `tasks` | une tâche : titre, description, genre (`tache` ou `validation`), état, priorité, échéance, auteur, personne affectée, document lié, réponse d'origine, décision |
| `workflows` | un circuit : titre, description, modèle, état (`en_cours`, `termine`, `refuse`, `annule`), auteur, document, réponse d'origine |
| `task_events` | fil d'activité (tâche ou circuit) : création, commentaire, affectation, état, échéance, décision, modification, circuit |
| `messages.actions` | copie gardée des actions suggérées sous une réponse (tableau JSON, 8 Kio au plus) |

Toutes ces tables ont `org_id` et la politique RLS `org_isolation`. Les contraintes du schéma
garantissent la cohérence : une étape `bloquee` appartient forcément à un circuit ; `completed_at`
est renseigné si et seulement si la tâche est close ; une décision n'existe que pour une
validation ; une validation ne se termine que par une décision ; une position n'est prise qu'une
fois par circuit ; la personne affectée est de la même organisation (clé étrangère composite).

Départ d'une personne : ses tâches restent (`created_by` ou `assignee_id` à `NULL`), affichées
« Non affectée » pour être réaffectées par l'auteur ou un administrateur.

## 2. États et transitions

Tâche de travail : `a_faire` ⇄ `en_cours` → `terminee` ; hors circuit, aussi `annulee`, et
réouverture (`terminee`/`annulee` → `a_faire`).

Validation : `a_faire` ⇄ `en_cours`, puis **décision** de la personne affectée seulement :

```
approuve     → validation terminée ; étape suivante ouverte (ou circuit terminé)
corrections  → validation remise « en attente », étape précédente rouverte (commentaire obligatoire)
refuse       → validation terminée ; étapes restantes annulées ; circuit refusé (commentaire obligatoire)
```

Circuit : à la création, l'étape 1 est `a_faire`, les autres `bloquee`. Terminer une étape ouvre la
suivante ; la dernière termine le circuit. Annuler le circuit (auteur ou administrateur) annule les
étapes non closes. Une étape ne s'annule ni ne se rouvre seule, et ne se supprime pas.

Chaque transition verrouille d'abord le circuit (`SELECT … FROM workflows … FOR UPDATE`) puis relit
la tâche : deux décisions simultanées ne peuvent pas ouvrir deux fois la même étape.

## 3. Droits

| Action | Qui |
|---|---|
| voir | auteur, personne affectée, participant du même circuit, administrateur de l'organisation |
| modifier (titre, description, priorité, échéance, personne) | auteur ou administrateur |
| changer l'état d'une tâche de travail | personne affectée, auteur, administrateur |
| décider d'une validation | personne affectée **seulement** |
| commenter | quiconque voit la tâche |
| supprimer (hors circuit) | auteur ou administrateur |
| annuler un circuit | auteur ou administrateur |

Peut recevoir une tâche : un compte actif ayant le rôle utilisateur, administrateur des documents
ou administrateur (pas un auditeur). L'annuaire (`GET /tasks/people`) ne donne que le nom affiché.

**Document lié** : vérifié à la création (l'auteur doit pouvoir le lire), puis à chaque lecture pour
la personne qui regarde (clés d'accès, puis contrôle tardif groupé s'il est actif). Sinon la tâche
affiche « Document non accessible avec vos droits », sans titre ni identifiant.

**Conversation d'origine** : seul son auteur voit le lien « Voir la conversation ». Lier une tâche à
une réponse exige d'être l'auteur de la conversation.

## 4. Actions suggérées

`POST /messages/{id}/actions` (auteur de la conversation seulement ; réponse masquée refusée) :

1. si `messages.actions` existe, elle est renvoyée telle quelle (`cached: true`, aucun appel) ;
2. sinon le modèle reçoit `SUGGEST_PROMPT`, la date du jour, la question et la réponse affichée
   (sans les renvois `[n]`, 6 000 caractères au plus) ; politique d'IA appliquée avec les données
   `QUESTION` et `DOCUMENTS`, usage compté, appel externe audité (`etape: actions`) ;
3. la sortie (une ligne `TYPE | titre | échéance | priorité | détail` par action) est contrôlée par
   `parse_suggestions` : type connu, titre de 3 à 200 caractères, lignes suspectes (consignes
   adressées à une IA) écartées, doublons retirés, 4 au plus ; **l'échéance n'est gardée que si
   cette date figure dans la réponse** (ISO, JJ/MM/AAAA, « 31 mars 2027 », « 1er mars 2027 »),
   qu'elle n'est pas passée et à moins de trois ans ;
4. le résultat est gardé sur le message et audité (`actions.suggest`, nombre seulement).

Modèle indisponible : `{items: [], available: false}`, rien n'est gardé, on peut réessayer.

L'interface ouvre un formulaire prérempli (tâche, validation, ou circuit à partir du modèle
proposé) ; la personne choisit qui et quand, corrige, crée ou ignore. La tâche créée garde
`origin = suggestion` et le lien vers la réponse.

## 5. Interface

- **Menu « Tâches »** : pastille du nombre de tâches ouvertes qui m'attendent ; anneau doré qui
  pulse deux fois quand certaines n'ont pas encore été ouvertes. Interrogée toutes les minutes.
- **Écran Tâches** : onglets « À faire », « Confiées », « Circuits », « Toutes » (administrateur),
  filtre « En cours / Terminées » ; tâches rangées par échéance (en retard, cette semaine, plus
  tard, sans échéance) ; case ronde qui se coche en traçant la coche ; point doré pour une tâche
  non vue ; liens directs `?t=<tâche>` et `?c=<circuit>`.
- **Détail** (panneau latéral, feuille du bas sur téléphone) : faits (personne, échéance, priorité,
  document, origine), sélecteur d'état, carte de décision (trois choix, confirmation, commentaire
  obligatoire pour corrections et refus), étapes du circuit, fil d'activité et commentaires.
- **Circuits** : cartes avec barre d'avancement et étapes en pastilles reliées (étape courante qui
  respire doucement), panneau de détail avec la frise verticale et le fil du circuit.
- **Sous une réponse** : bouton « Actions » → carte des suggestions (squelettes pendant la
  préparation, apparition décalée), « Vérifier et créer » ou « Ignorer », création manuelle,
  liens vers ce qui a déjà été créé depuis cette réponse.
- Mouvement réduit respecté (animations coupées), clavier et lecteurs d'écran : boutons natifs,
  `role="radio"`/`aria-checked` pour les choix, `dialog` modal pour les panneaux.

## 6. Audit

`task.create` (genre, origine, affectée à soi, document lié), `task.update`, `task.assign`
(champs changés), `task.status` (avant, après, état du circuit), `task.decision`, `task.comment`,
`task.delete`, `workflow.create` (étapes, validations, modèle), `workflow.cancel`,
`actions.suggest` (nombre). Jamais le texte des tâches, des commentaires ou des suggestions.

## 7. Limites connues

- Pas de notification par courriel ni de rappel d'échéance (Ragoria n'envoie aucun courriel) ; la
  pastille du menu et le point « non vue » en tiennent lieu.
- Pas d'affectation à un groupe : une étape a une personne.
- Circuits séquentiels seulement (pas d'étapes en parallèle).
