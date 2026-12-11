# ADR-0068 — Connecteur Notion : pages nommées, lecture seule, droits de l'espace, bloc synchronisé indexé une fois

Statut : acceptée — décembre 2026.

## Contexte

Deuxième connecteur de la phase « Connecteurs » (après Microsoft 365, ADR-0066). Notion est très
utilisé comme wiki interne. Tout ce qui suit a été vérifié dans la documentation officielle de
l'API Notion (developers.notion.com), version `2026-12-01` :

- Authentification par jeton d'**intégration interne** (`Authorization: Bearer …`), en-tête
  `Notion-Version` obligatoire. Une intégration ne voit que les pages **partagées avec elle** ;
  une page non partagée répond 404.
- `GET /v1/pages/{id}` (titre = propriété de type `title`, `in_trash`, `url`),
  `GET /v1/blocks/{id}/children` (un seul niveau, pagination `start_cursor` / `next_cursor` /
  `has_more`, récursion sur `has_children`), `POST /v1/search` (filtre `page`, tri par date de
  modification seulement) — la recherche **n'est pas** un inventaire complet.
- Bloc synchronisé : `synced_block.synced_from` vaut `null` pour l'original, `{block_id}` pour une
  copie.
- Limitation : 429 `rate_limited` et 529 avec `Retry-After` en secondes (≈ 3 requêtes/s).
- **Aucun point d'accès n'expose les partages ni les droits d'une page.**

Non documenté (donc non utilisé) : l'égalité entre l'identifiant d'un bloc `child_page` et celui
de la page, la propagation de `last_edited_time` d'une page quand son contenu change, le format
d'un lien vers un bloc.

## Décision

1. **Périmètre nommé** : l'administrateur indique les pages racines (lien ou identifiant).
   Ragoria parcourt ces pages et toutes leurs sous-pages par les blocs enfants (jamais par la
   recherche). Plafonds : `max_pages` (5 000) et `max_depth` (25) ; dépassement signalé.
2. **Lecture seule**, capacité « Lire le contenu » suffisante ; jeton chiffré, jamais renvoyé,
   jamais envoyé ailleurs qu'à `api.notion.com`.
3. **Chaque page devient un document Markdown** (titres `#`, listes, citations, code, cases à
   cocher, sous-pages citées par leur titre). Version = empreinte du texte rendu : aucune
   dépendance à un horodatage non garanti. Synchronisation complète toutes les 60 minutes.
4. **Droits** : faute d'API de droits, un document Notion porte seulement « l'espace » ; il ne
   s'ouvre qu'aux personnes autorisées sur l'espace **et** seulement si l'administrateur coche
   « Les personnes autorisées sur l'espace voient les documents ». Décochée par défaut : fermé par
   défaut. Le formulaire le dit en clair.
5. **Touche propre à Ragoria : un bloc synchronisé n'est indexé qu'une fois.** Le texte d'un bloc
   répété dans plusieurs pages vit dans sa page d'origine ; chaque copie renvoie vers elle
   (« Contenu synchronisé : indexé une seule fois, dans « Charte informatique » »). La recherche
   ne remonte plus trois fois la même règle et la réponse cite la source de vérité. Si l'original
   est hors du périmètre, le texte est lu une fois, dans la première copie rencontrée.
6. **Radiographie** (ADR-0067) : nouvelle cause « l'espace n'a aucune personne autorisée »,
   distincte d'un « compte non relié », avec le lien vers les accès aux espaces.

## Alternatives écartées

- Inventaire par `POST /v1/search` : non exhaustif d'après la documentation.
- Lire les membres de l'espace de travail Notion (`GET /v1/users`) pour en déduire des droits :
  appartenir à l'espace de travail ne dit pas qui peut lire une page ; ce serait ouvrir à tort.
- Indexer chaque copie d'un bloc synchronisé : doublons dans les réponses, citations ambiguës.
- Bases de données (sources de données) : reportées ; elles sont signalées, pas lues.

## Conséquences

- Choisir un espace réservé aux bonnes personnes est la responsabilité de l'administrateur ; la
  radiographie montre l'effet de ce choix.
- Les bases de données et les tableaux (`table_row`) ne sont pas encore rendus.
- Statut : développé et testé contre un faux Notion conforme à la documentation ; non déclaré
  opérationnel avant un essai sur un vrai espace de travail Notion.
