# ADR-0084 — API publique : clés par organisation, quotas des offres, réponses citées

- Statut : proposée (en attente de la validation du porteur du projet)
- Date : 19 décembre 2026
- Complète : ADR-0007 (recherche filtrée par les droits), ADR-0060 (périmètres qui restreignent),
  ADR-0064 (jeton SCIM haché), ADR-0081 (revue de sécurité)

## Contexte

La vitrine annonce depuis le 14 décembre une « API Ragoria, en développement » pour brancher Ragoria
sur les logiciels des clients (intranet, CRM, application métier), avec les conventions de l'API
actuelle. Les tarifs prévoient trois offres : **Gratuit** (quota limité), **Particulier** (20 $ par
mois, environ 12 000 FCFA) et **Entreprise** (sur devis). L'API de l'application (`/api/v1`) ne
convient pas telle quelle : elle s'authentifie par session (cookie ou jeton de 15 minutes), décrit
toute l'administration, et son schéma OpenAPI n'est publié qu'en développement.

## Décision

1. **Une application à part, `/api/public/v1`**, montée dans le serveur. Son schéma OpenAPI ne décrit
   que les routes publiques et il est **toujours publié** (`/api/public/v1/openapi.json`, page de test
   `/api/public/v1/docs` servie sans ressource externe). Mêmes conventions que l'API de l'application :
   JSON, dates ISO 8601 en UTC, erreurs RFC 9457 avec un `code` stable, 404 pour ce que la clé ne peut
   pas voir, 429 avec `Retry-After`.
2. **Clé d'API par organisation** : `rgr_` suivi de 40 caractères aléatoires. Seule l'empreinte SHA-256
   est gardée (`api_keys`, migration 0032), avec un préfixe de 12 caractères pour la reconnaître. La
   clé est montrée **une seule fois**, à sa création, par un administrateur de l'organisation. Elle
   peut expirer (30, 90 ou 365 jours) et se révoque d'un geste, avec effet à l'appel suivant.
3. **Les droits d'un compte, jamais plus** : chaque clé agit avec les droits d'un compte de
   l'organisation (par défaut, la personne qui la crée), **relus à chaque appel** comme pour une
   question posée dans l'application. Un compte désactivé, un rôle ou un accès retiré s'appliquent à
   l'appel suivant. La clé peut seulement **restreindre** : à des espaces choisis, et à des permissions
   (`questions`, `search`, `documents:read`). Un espace « Mes documents » (`kind = personnel`) n'est
   **jamais** lu par une clé, même au nom de son propriétaire : une clé sert un logiciel, pas une
   personne.
   **Pas de contournement** : une clé au nom d'un autre compte est refusée (`403 api.account_wider`) si ce
   compte lit, dans le périmètre de la clé, un seul document que la personne qui la crée ne peut pas lire
   elle-même ; la portée affichée avant création le signale (`beyond_yours`). Vérifié à la création et à
   chaque changement d'espaces.
4. **Routes** : `GET /me`, `GET /usage`, `GET /spaces`, `GET /documents` (pagination par curseur),
   `GET /documents/{id}`, `GET /documents/{id}/content` (même ouverture que l'application : droits
   revérifiés, journal `document.open`), `POST /search` (passages sans réponse rédigée),
   `POST /questions` (réponse citée, en JSON ou en flux SSE, questions de suite), `GET
   /conversations/{id}`. Les conversations ouvertes par une clé portent `api_key_id` : absentes de
   l'historique web du compte, reprises et relues par cette clé seule.
5. **Offres et quotas** (`core/api_plans.py`). Chaque question ou recherche compte pour une requête du
   mois, toutes clés de l'organisation confondues ; le débit compte tous les appels de l'organisation
   par minute (fenêtre fixe). Valeurs par défaut, à confirmer par le porteur du projet :

   | Offre | Requêtes par mois | Appels par minute | Clés actives |
   |---|---|---|---|
   | Gratuit | 100 | 5 | 2 |
   | Particulier | 2 000 | 30 | 5 |
   | Entreprise | 50 000 (sur devis) | 120 (sur devis) | 50 (sur devis) |

   L'offre vient, dans l'ordre : du réglage `api.plan` posé par le **super-administrateur** de
   l'installation (Archivexa pour l'hébergement ; seules les valeurs de l'offre Entreprise sont
   réglables), de la **licence signée** (fonction `api:particulier` ou `api:entreprise`), sinon
   Gratuit. L'exploitant pose l'offre d'une organisation par la commande
   `urag-admin offre-api <organisation> <offre> [--requetes-par-mois N --appels-par-minute N --cles N]`
   (ou `aucune` pour revenir à la licence). Le décompte est sérialisé par organisation (verrou consultatif) : deux appels simultanés
   ne dépassent jamais le quota.
6. **Une question qui n'aboutit pas est rendue** : modèle indisponible, erreur interne ou coupure du
   client avant la fin de la réponse, la requête est retirée du quota. On ne paie que les réponses
   reçues.
6 bis. **Renvoi sans double décompte** : l'en-tête `Idempotency-Key` sur `POST /questions` et `POST /search`
   (réponses JSON) rejoue pendant 24 heures la réponse déjà donnée, sans la recompter
   (`api_idempotency`, migration 0033). Une valeur réservée par une requête qui échoue est libérée.
   À partir de 80 % du quota, `X-Quota-Warning: 80` et `usage.warning` préviennent avant le refus. Une clé
   se **renouvelle** (`POST /admin/api-keys/{id}/rotate`) sans perdre ses réglages ni sa consommation.
7. **Touche propre à Ragoria : la portée avant de confier une clé**. Avant de créer une clé, l'écran
   montre ce qu'elle pourra lire : nombre de documents et espaces, avec les droits du compte choisi
   (`POST /admin/api-keys/reach`). Des nombres et des noms d'espaces seulement, jamais un titre de
   document. L'administrateur voit qu'une clé « au nom de la direction » lirait 4 000 documents, et
   choisit un compte dédié ou des espaces avant qu'elle ne quitte la maison.
8. **Audit** : `api.key.create`, `api.key.update`, `api.key.revoke`, `api.plan`, `api.question`,
   `api.search` (sans texte de question ni clé) ; `document.open` porte l'identifiant de la clé. Le
   journal `ai.query` suit le réglage de l'organisation (décision Q5), comme dans l'application.
9. **Administration** (`/api/v1`) : `GET /admin/api-keys` (offre, quota, clés), `POST
   /admin/api-keys/reach`, `POST /admin/api-keys`, `PATCH /admin/api-keys/{id}` (nom, espaces,
   permissions), `DELETE /admin/api-keys/{id}`, `GET /admin/api/plan`, `PUT /admin/api/plan`
   (super-administrateur). Onglet « API » de l'administration (famille Système).

## Alternatives écartées

- **Accepter les clés sur toute l'API de l'application** : une clé aurait ouvert l'administration, et
  le schéma public aurait décrit des routes internes. Écartée.
- **Clé sans compte, avec ses propres droits** : il aurait fallu un second modèle de permissions à
  tenir à jour à côté des espaces et des droits des sources. Écartée : le compte de la clé porte les
  droits, la clé ne fait que restreindre.
- **Compteurs en mémoire** : faux dès que le serveur tourne en plusieurs processus. Écartée au profit
  de compteurs en base (`api_usage`, `api_rate`).
- **Dépôt de documents par l'API** (`documents:write`) : Ragoria lit les documents là où ils vivent
  (connecteurs) ; le seul dépôt existant est personnel (« Mes documents »), qu'une clé ne lit pas.
  Différé jusqu'à un vrai besoin client.

## Conséquences

- Les intégrateurs disposent d'une API documentée, testée (`tests/integration/test_api_publique.py`),
  sans accès à l'administration.
- La facturation de l'offre Particulier et Entreprise reste à brancher sur le réglage `api.plan` (ou
  sur la licence) ; d'ici là, le super-administrateur pose l'offre à la main.
- Le relais HTTPS doit transmettre `/api/public/v1/*` au serveur, comme `/api/v1/*`.
