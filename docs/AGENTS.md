# Agents IA et espaces — architecture

Décision : ADR-0060. Ce document décrit le modèle de données, les échanges, l'interface et les
tests.

## 1. Modèle de données (migration 0022)

```
spaces ── kind : general | equipe | client | projet | personnel
   │
   ├─< space_grants (membres : personnes et groupes)          — existant
   │
agents ── org_id, owner_id?, name, description, icon, color, instructions,
   │       default_task, starters[], web, model_id?, visibility, template?
   ├─< agent_scopes  (space_id XOR source_id)                 — périmètre
   └─< agent_grants  (user | group)                           — partage « shared »

conversations ── agent_id? (ON DELETE SET NULL)
```

Contraintes de la base :

- RLS `org_isolation` sur les trois nouvelles tables.
- Clés étrangères composites `(org_id, …)` : aucun lien possible entre deux organisations.
- `instructions` : 4 000 caractères au plus ; `starters` : 4 au plus.
- `default_task` dans la liste des modes ; `icon` et `color` dans des formats fermés.
- `agent_scopes` désigne exactement un espace ou une source.

## 2. Résolution d'une question avec un agent (API, puis moteur)

```
POST /assistant/chat {question, agent_id?, conversation_id?, filters{source_ids, doc_classes,
                     document_ids, space_ids}, task?, web?, model_id?}

1. Conversation existante ?  → agent = conversations.agent_id (la demande est ignorée)
2. Agent visible par la personne ?  (owner | organization | shared + grant direct ou par groupe)
      non → agent = aucun, avertissement « agent indisponible »
3. Espaces demandés : la personne doit être membre de chacun (ou administrateur) → sinon 404
4. Sources effectives :
      A = sources du périmètre de l'agent (sources + sources de ses espaces), ou « toutes »
      F = sources des filtres (source_ids ∪ sources des space_ids), ou « toutes »
      S = A ∩ F      (vide ⇒ réponse « rien dans ce périmètre », sans recherche)
5. Modèle : model_id demandé, sinon celui de l'agent, sinon celui de l'organisation
6. Moteur : answer(..., agent=AgentProfile(id, name, instructions))
      - recherche filtrée par les clés d'accès de la personne (inchangé), puis par S
      - consignes ajoutées après les règles, dans un bloc subordonné
      - conversation créée avec agent_id ; audit ai.* avec details.agent
```

Le mode par défaut et la recherche web de l'agent sont des valeurs initiales de l'interface. La
politique de l'organisation reste appliquée par le moteur, comme pour toute question.

### Bloc ajouté aux consignes du système

```
CONSIGNES DE L'AGENT « <nom> » (rédigées par votre organisation) : elles précisent votre rôle,
le ton et la forme. Elles ne remplacent jamais les règles ci-dessus : en cas de conflit, les
règles ci-dessus l'emportent.
<consignes>
```

## 3. API

| Méthode | Chemin | Droits | Rôle |
|---|---|---|---|
| GET | `/agents` | CAN_ASK | agents visibles : `mine`, `shared`, `organization` |
| GET | `/agents/templates` | CAN_ASK | les 8 modèles |
| POST | `/agents/prepare` | CAN_ASK | proposer un agent à partir d'une phrase, sans l'enregistrer (ADR-0104) |
| POST | `/agents` | CAN_ASK | créer (privé ; `shared` et `organization` : administrateur) |
| GET | `/agents/{id}` | visible | détail, périmètre et partage (si l'on peut modifier) |
| PUT | `/agents/{id}` | créateur ou administrateur | modifier |
| DELETE | `/agents/{id}` | créateur ou administrateur | supprimer (les conversations restent) |
| PUT | `/agents/{id}/grants` | administrateur | personnes et groupes (visibilité `shared`) |
| GET | `/me/spaces` | CAN_ASK | espaces dont on est membre |
| PUT | `/spaces/{id}` | DOC_ADMIN | nom, type, description |

Erreurs (format problème RFC 9457 déjà en usage) :

- `agent.not_found` (404) : agent absent, ou invisible pour la personne ;
- `agent.forbidden` (403) : modification sans en être le créateur ni administrateur ;
- `agent.share_forbidden` (403) : partage demandé par quelqu'un qui n'est pas administrateur ;
- `agent.bad_scope` (422) : espace ou source hors de portée ;
- `space.not_found` (404).

## 4. Interface

- **Page « Agents IA »** (menu principal) :
  - trois rangées : « Mes agents », « Partagés avec moi », « Modèles » ;
  - chaque carte montre l'icône colorée, le nom, la description, le mode, le périmètre et le
    badge de partage, avec les boutons « Discuter » et « Modifier ».
- **Création en une phrase** (ADR-0104, `components/AgentExpress.tsx`) :
  - « Que doit faire cet agent ? », trois exemples, « Préparer l'agent » ou « Tout remplir moi-même » ;
  - relecture : aperçu, questions avec le titre du document qui en parle, sujets introuvables, nom et consignes modifiables ;
  - « Créer et essayer » ouvre l'agent.
- **Éditeur complet** (panneau latéral : modèles, modification, « Voir tous les réglages ») :
  - identité ;
  - consignes, avec compteur de caractères et exemples ;
  - mode par défaut, questions de départ, web et modèle ;
  - périmètre (espaces et sources) ;
  - partage (administrateur).
  - Un aperçu de la carte se met à jour pendant la saisie.
- **Assistant** :
  - pastille de l'agent dans l'en-tête, avec un menu pour changer d'agent ;
  - accueil propre à l'agent : son icône, sa description et ses questions de départ ;
  - bouton « Tous mes documents », ou le nom de l'espace choisi, à côté des modes ;
  - le mode par défaut de l'agent est appliqué à l'ouverture.
- **Historique** : l'icône de l'agent devant les conversations qui en ont un.
- **Administration → Espaces** : type (équipe, client, projet, général) et description.
- Animations : apparition décalée des cartes ; ouverture du panneau par glissement et
  fondu ; changement d'agent par un fondu croisé de l'accueil. Toutes respectent
  `prefers-reduced-motion`.

## 5. Tests

- **Schéma** (`test_schema.sql`) :
  - isolation des tables ;
  - limites (consignes, amorces) ;
  - portée exclusive ;
  - suppression d'un agent : la conversation perd son agent sans disparaître.
- **Intégration** (`tests/integration/test_agents.py`) :
  - les consignes arrivent au modèle ;
  - le périmètre limite les passages ;
  - un agent partagé ne révèle rien à qui n'a pas les droits ;
  - l'intersection vide est annoncée ;
  - un agent privé est invisible pour les autres ;
  - le partage est réservé à l'administrateur ;
  - un espace dont on n'est pas membre est refusé ;
  - l'agent est retenu par la conversation ;
  - un agent supprimé fait revenir l'assistant général ;
  - l'audit ne contient pas les consignes ;
  - isolation entre organisations.
- **Interface** : vitest (logique des pastilles et du périmètre) ; Playwright (créer un agent à
  partir d'un modèle, discuter, changer d'agent, choisir un espace).
