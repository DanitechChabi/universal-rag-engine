# ADR-0032 — Connecteur Google Drive, identifiants chiffrés des sources, synchronisation planifiée

- Statut : **acceptée** (décembre 2026)
- Complète : ADR-0012 (secrets), ADR-0016 (identités externes), ADR-0031 (connexion Google)
- Références : cahier des charges §5.5 (Google Drive parmi les connecteurs futurs), §5.2, §11, §12 ;
  `connectors/google_drive`, `services/api/src/urag_api/routes/drive_personal.py`, migration 0015

## Contexte

Le porteur du projet demande de connecter Google Drive, pour les organisations (Google Workspace)
comme pour les comptes personnels. Aucun connecteur ne recevait jusqu'ici d'identifiants : la
colonne `sources.secret_id` existait sans être utilisée.

## Décision

1. **Identifiants des sources chiffrés** (`urag_core.sources`) : stockés dans `secrets`
   (but `source:<id>`, clé maîtresse), déchiffrés en mémoire à l'ouverture du connecteur
   (synchronisation, lecture, ouverture d'un document, test). Jamais dans la configuration, jamais
   renvoyés ni journalisés ; effacés avec la source. Le worker charge la clé maîtresse.
2. **Mode Google Workspace** : compte de service Google Cloud avec délégation au niveau du domaine,
   au nom d'un administrateur (`delegated_user`), portées en lecture seule : `drive.readonly`,
   `admin.directory.user.readonly`, `admin.directory.group.readonly`,
   `admin.directory.group.member.readonly`. Lecture des Drive partagés choisis (ou de tout ce que voit
   le compte délégué). Identités : utilisateurs, groupes et appartenances de l'annuaire Google, plus un
   groupe implicite « tout le domaine ». Droits : permissions Drive (`permissions.list`) — utilisateur,
   groupe, domaine ; lien public ignoré par défaut (option : membres de l'espace). Drive n'a pas de
   refus explicite : une identité hors annuaire (collaborateur externe) ne donne aucun accès, sans
   rendre le document invisible aux autres ; droits illisibles ⇒ document invisible.
3. **Mode Drive personnel** : fermé par défaut, activé par un administrateur d'organisation ; réutilise
   l'application Google de la connexion externe (ADR-0031). L'utilisateur autorise la lecture seule de
   son Drive (code d'autorisation + PKCE, `access_type=offline`) ; le jeton de rafraîchissement est
   chiffré. Le Drive devient une source dans un espace propre ; son identité Google lui est reliée
   d'office (il vient de prouver qu'il contrôle ce compte) ; ses documents ne sont visibles que de lui.
   Déconnexion : source, documents et identifiants retirés. Ces sources ne comptent pas dans la
   limite de sources de la licence.
4. **Contenu** : téléchargement des fichiers ; Google Docs, Sheets et Slides exportés en DOCX, XLSX,
   PPTX (limite d'export de 10 Mo fixée par Google) ; autres types natifs ignorés ; taille maximale
   réglable. Une liste incomplète (`incompleteSearch`) n'est jamais appliquée : elle ferait retirer des
   documents présents.
5. **Changements** : journal des changements de Drive (`changes.list`, jetons par Drive partagé).
   La documentation de Google ne garantit pas qu'un changement de partage y figure : **contrôle
   complet quotidien**. Le worker planifie désormais les synchronisations (`urag_sources_due()`) :
   incrémentale toutes les 15 min pour Google Drive (`config.sync_minutes` pour toute source),
   complète toutes les 24 h, jamais pour une source en erreur.
6. Erreurs : 401 ⇒ authentification (pas de nouvel essai) ; 429, 5xx, `rateLimitExceeded`,
   `userRateLimitExceeded` ⇒ nouvel essai ; 403 ⇒ accès refusé ; 404 ⇒ document disparu.

Points d'accès, paramètres et formats : documentation officielle Google (Drive API v3 : files, changes,
permissions, export ; OAuth 2.0 pour comptes de service et applications web ; Admin SDK Directory :
users, groups, members ; gestion des erreurs), relevée en décembre 2026.

## Alternatives écartées

- **Bibliothèques clientes Google** : dépendances lourdes pour une dizaine d'appels ; `httpx` et
  `cryptography` (déjà présents) suffisent et restent lisibles pour la revue de sécurité.
- **Portée `drive.file`** (non restreinte) : ne donne accès qu'aux fichiers ouverts ou créés par
  l'application, inutilisable pour indexer un Drive.
- **Lire les Drive de chaque utilisateur Workspace par délégation** : beaucoup d'appels et de droits ;
  les Drive partagés sont le cas d'usage d'une organisation. Possible plus tard.

## Conséquences

- `drive.readonly` est une portée **restreinte** pour Google : pour le Drive personnel ouvert au
  public, l'application doit être validée par Google (et une évaluation de sécurité peut être exigée) ;
  en attendant, seuls des comptes de test déclarés peuvent l'utiliser. Le mode Workspace (autorisation
  par l'administrateur du domaine) n'est pas concerné.
- Les administrateurs documentaires voient la liste (titres) des documents des Drive personnels, jamais
  leur contenu ; l'utilisateur en est informé avant de connecter son Drive.
- Essais : faux Google vérifiant signature et revendications du compte de service (tests du
  connecteur, suite de conformité, parcours de bout en bout). **L'essai sur un vrai Google Workspace et
  un vrai compte reste à faire** avant de déclarer le connecteur validé.
