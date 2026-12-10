# ADR-0060 — Agents IA personnalisés et espaces par équipe, client ou projet

- Statut : **acceptée** (10 décembre 2026). Le porteur du projet a fourni la liste des
  fonctionnalités visées, puis a laissé le choix de l'ordre : « décide, mais je veux que tout
  soit très bien réalisé ». Première phase retenue : agents et espaces.
- Références : cahier des charges §26 C (« agents documentaires spécialisés : juridique,
  archivistique, RH, conformité, marchés publics, bancaire ») ; ADR-0006 (clés d'accès) ;
  ADR-0015 (RLS) ; ADR-0030 (types d'analyse) ; ADR-0038 (Mes documents) ; ADR-0041 (documents
  joints) ; ADR-0056 (recherche web) ; ADR-0058 (mode Discussion).
- Architecture détaillée : `docs/AGENTS.md`.

## Contexte

Ragoria n'a qu'un seul assistant, le même pour tous. Une organisation veut pourtant :

- un assistant juridique qui ne cherche que dans les contrats, un assistant RH qui répond avec le
  ton des ressources humaines, un rédacteur de courriers ;
- les partager avec une équipe sans que chacun les réécrive ;
- ranger ses connaissances par équipe, par client ou par projet, et interroger un seul de ces
  ensembles.

Les **espaces** existent déjà dans la base (`spaces`, `space_grants`) : des conteneurs de sources
avec leurs membres. Mais ils n'ont pas de type, et un utilisateur ne peut ni les voir ni s'en
servir pour limiter une question.

Le cahier des charges exclut du MVP l'« agent autonome capable d'exécuter des actions dans les
systèmes métiers ». Les agents de cette phase **n'agissent pas** : ils répondent, rédigent et
analysent, comme l'assistant.

## Décision

### 1. Un agent est un assistant configuré, jamais un détenteur de droits

Un agent est défini par :

- un nom, une description, une icône et une couleur ;
- des **consignes** (4 000 caractères au plus) : rôle, ton, forme et domaine ;
- un **mode par défaut** (Question, Discussion, Synthèse, Comparaison, Chronologie ou Extraction),
  jusqu'à 4 **questions d'amorce**, la recherche web proposée ou non, et un modèle préféré
  facultatif ;
- un **périmètre** facultatif : des espaces et des sources.

Règles de sécurité, qui ne souffrent aucune exception :

1. **Le périmètre restreint, il n'élargit jamais.** Les passages restent filtrés par les clés
   d'accès de la personne qui pose la question, recalculées à chaque question. Un agent partagé
   ne montre à chacun que ce que cette personne voyait déjà.
2. **Périmètre et filtres se croisent.** Les sources effectives sont l'intersection du
   périmètre de l'agent et des filtres de la question. Si l'intersection est vide, la réponse le
   dit, et rien n'est cherché ailleurs.
3. **Les consignes ne remplacent jamais les règles de Ragoria.** Elles sont placées après les
   règles du système, dans un bloc qui les déclare subordonnées. En mode Question, l'agent reste
   tenu aux documents, aux citations vérifiées et à « les documents ne permettent pas de
   répondre ».
4. **Le modèle préféré et la recherche web restent soumis à la politique** de l'organisation et
   au plafond de consommation. Un agent ne contourne ni l'un ni l'autre.

### 2. Visibilité et partage

| Visibilité | Qui voit l'agent | Qui peut la choisir |
|---|---|---|
| `private` (par défaut) | sa créatrice ou son créateur | toute personne qui peut poser des questions |
| `shared` | sa créatrice ou son créateur, plus les personnes et groupes désignés | administrateur de l'organisation |
| `organization` | toute l'organisation | administrateur de l'organisation |

- Modifier ou supprimer un agent : sa créatrice ou son créateur, ou un administrateur de
  l'organisation.
- Un administrateur des documents (`doc_admin`) crée des agents privés comme tout le monde. Le
  partage, qui engage toute l'organisation, revient à l'administrateur de l'organisation.
- Quand la personne qui a créé l'agent quitte l'organisation, un agent partagé reste en place
  (propriétaire vide, géré par les administrateurs). Un agent privé disparaît avec elle.
- Un utilisateur ne peut mettre dans le périmètre que les espaces dont il est membre (dont
  « Mes documents »). Un administrateur peut choisir tout espace et toute source.

### 3. Modèles d'agents

Ragoria propose 8 modèles prêts à l'emploi, que l'on copie pour créer un agent puis que l'on
adapte. Ce sont des textes livrés avec le produit, sans aucun lien avec un service externe :

- juriste ;
- ressources humaines ;
- conformité ;
- marchés publics ;
- archiviste ;
- banque et finance ;
- rédacteur de courriers et de rapports ;
- analyste.

### 4. Espaces typés, visibles par leurs membres

- `spaces.kind` vaut `general`, `equipe`, `client`, `projet` ou `personnel`. `personnel` est
  l'espace de « Mes documents » (ADR-0038), créé automatiquement.
- Chaque utilisateur voit les espaces dont il est membre, directement ou par un groupe, et peut
  limiter une question à l'un d'eux. Sans appartenance, l'espace est refusé (404), même si un
  document de cet espace lui est accessible par ailleurs : on ne révèle pas l'existence d'un
  espace à qui n'en est pas membre.
- L'administration de l'espace (nom, type, description, membres) reste réservée aux
  administrateurs.

### 5. Conversations et traçabilité

- Une conversation retient son agent (`conversations.agent_id`). Les questions suivantes
  utilisent cet agent, quoi que demande l'interface.
- Si l'agent est supprimé, la conversation perd son agent (`agent_id` remis à NULL) et
  reprend avec l'assistant général.
- S'il existe encore mais n'est plus visible par la personne (partage retiré), l'assistant
  général répond et la réponse le signale (avis `agent.unavailable`).
- Le journal d'audit enregistre `agent.create`, `agent.update`, `agent.delete` et `agent.share`,
  sans le texte des consignes. Chaque appel à l'IA (`ai.answer`, `ai.discussion`, etc.) porte
  l'identifiant de l'agent.

## Alternatives écartées

- **Un agent avec ses propres droits** (compte de service) : il montrerait à chacun ce que
  l'agent voit. Cela contredit la règle fondatrice : chaque passage est filtré par les droits de
  la personne qui pose la question.
- **Des consignes qui remplacent l'invite du système** : un agent pourrait supprimer
  l'obligation de citer ou autoriser l'invention.
- **Créer des « collections » à côté des espaces** : on aurait deux notions presque identiques.
  Les espaces existants portent déjà les sources et leurs membres.
- **Laisser tout le monde partager avec toute l'organisation** : n'importe qui pourrait
  publier un agent trompeur pour tous.

## Conséquences

- Migration 0022 :
  - types `space_kind` et `agent_visibility` ;
  - colonne `spaces.kind` ;
  - tables `agents`, `agent_scopes` et `agent_grants` (RLS par organisation) ;
  - colonne `conversations.agent_id`.
- Le moteur reçoit un profil d'agent (nom et consignes). Le périmètre est traduit en sources par
  l'API, avant la recherche.
- L'interface ajoute :
  - une page **Agents** : galerie, modèles, éditeur, partage ;
  - un sélecteur d'agent et d'espace dans l'assistant ;
  - le type d'espace dans l'administration.
- Hors de cette phase, et prévus ensuite :
  - les workflows (tâches, validation humaine, suggestions d'actions) ;
  - les agents qui agissent dans d'autres systèmes ;
  - Deep Research et les connecteurs supplémentaires.
