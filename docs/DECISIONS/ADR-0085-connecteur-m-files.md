# ADR-0085 — Connecteur M-Files : API gRPC officielle, droits effectifs donnés par M-Files

- Statut : **acceptée pour le développement** ; connecteur **non déclaré opérationnel** tant qu'il n'a
  pas été validé sur un vrai coffre (directive 27.5, décision Q8).
- Remplace : ADR-0022 (étude proposée en novembre 2026), dont les points 1 à 3 sont levés ci-dessous.
- Règle appliquée : aucune méthode M-Files n'est supposée. Chaque fait vient du paquet officiel
  `mfiles-grpc` 26.11.0 (stubs générés des fichiers .proto, avec la documentation de chaque méthode)
  ou des pages de developer.m-files.com, lues le 20 décembre 2026 (sources en fin de fiche).

## Contexte

L'étude de novembre (ADR-0022) avait retenu l'API gRPC, seule interface documentée pour les droits,
mais bloquait l'implémentation sur trois points : licence du paquet, représentation des refus et
des pseudo-utilisateurs, droits d'un autre utilisateur que le compte technique. Daniel a demandé le
20 décembre de construire le connecteur, avec une connexion en un clic.

## Faits établis

| Besoin | Méthode officielle | Source |
|---|---|---|
| Client Python | paquet PyPI `mfiles-grpc` (auteur M-Files, **licence MIT**, fichier LICENSE lu) : stubs + `MFilesClient` (canal TLS, métadonnées d'appel, erreurs décodées) | [1], [2] |
| Recommandation | gRPC natif : « interface complète » du serveur ; REST et COM n'en exposent qu'une partie | [2] |
| Connexion | `IRPCLogin.LogIn` : identifiants M-Files ou Windows (avec domaine), ou jeton d'une extension (SSO) ; échec = `0x8004001A`, ne jamais réessayer en boucle (protection contre les attaques) | [3], [4] |
| Session | `KeepAlive` toutes les `keep_alive_interval_in_seconds` (450 s par défaut), la session tombe après 15 min ; les autres appels ne la prolongent pas ; `UNAUTHENTICATED` ⇒ nouvelle connexion ; `LogOut` libère la licence | [3] |
| Connexion d'entreprise | `GetAuthenticationConfiguration` sans session : extension `MFiles.AuthenticationProviders.OAuth` (M-Files Login Service, Entra ID) avec `ClientID`, `AuthorizationEndpoint`, `TokenEndpoint`, `Scope`, `RedirectURI` ; code + PKCE ; jeton de rafraîchissement avec `offline_access`, qui peut changer à chaque usage : **l'enregistrer avant d'utiliser le nouveau jeton**, un seul processus à la fois | [3], [1] (`mfiles_grpc.sso`) |
| Recherche | `IRPCSearch.SearchObjects` : **une seule** liste de conditions (ET) ; « non supprimé » recommandé ; classe = propriété 100 ; OU sur une référence = égalité à une valeur à choix multiple ; `page_requests` non implémenté | [5] |
| Pagination | par clé : tri -102 (identifiant croissant) + `STATUS_TYPE_OBJECT_ID` > dernier vu, jusqu'à `has_more_results` faux | [6] |
| Changements | propriété 21 « Dernière modification » (horodatage, `>=`) ; tri descendant sur 21 possible ; **aucun journal de changements documenté** | [5], [7] |
| Lecture | `GetObjectVersionAndPropertiesOfMultipleObjects` (`latest_versions`, `allow_missing_object_versions`) : « la manière préférée » ; la version liste ses fichiers (version, taille, MD5) | [1] |
| Fichiers | `DownloadFile_Begin` (`FILE_FORMAT_NATIVE`, `prepare_file_for_downloading`, `need_checksum`) / `DownloadFile_ReadBlock` (4 Mio au plus) / `DownloadFile_Stop` (toujours appelé) ; `DownloadFile` seul = « Not implemented » en gRPC natif | [1] |
| **Droits** | `GetEffectivePermissions(obj_ver)` : **tous les utilisateurs** qui ont un accès par l'ACL, avec voir / modifier / supprimer / changer les droits ; appelable par un utilisateur normal qui peut lire l'objet ; les droits de coffre (« voir tout ») ne sont pas comptés | [1], [8] |
| ACL brute | `GetSecurityOfMultipleObjects` (liste nommée dans `custom_component.named_acl_id`) | [1], [8] |
| `CheckAccess` | évalue une ACL **pour l'appelant seulement** : inutile pour un autre utilisateur | [1] |
| Identités | `IRPCVault.GetUsersAndUserContainers` (toute session : identifiant, nom, groupes et membres) ; `IRPCUsersAdmin.GetUsers` (droit `manage_users` : nom de connexion) ; `IRPCLoginsAdmin.GetLogins` (adresse électronique des comptes du coffre pour son administrateur) | [1] |
| Objets supprimés / détruits | supprimé : visible seulement avec `see_deleted_objects` ; détruit : « Not found » | [7] |
| Erreurs | `UNKNOWN` + en-têtes de fin (pile `RPCErrorInfoArray`) ; `0x8004000B` introuvable, `0x800407E4` accès refusé ; `0x80040061`, `…178`, `…924`, `…086`, `…044` = réessayer plus tard ; `UNAVAILABLE` réessayable seulement si la connexion a déjà marché ; `UNIMPLEMENTED` = méthode absente du serveur | [4] |
| Versions | un paquet par version du serveur ; avec un serveur plus ancien, les méthodes absentes répondent `UNIMPLEMENTED` | [1], [2] |
| Ports | M-Files Cloud : 443 avec TLS ; sur site : 7766 par défaut | [2] |

## Décision

1. **API gRPC par le paquet officiel** `mfiles-grpc>=26.11.0,<27` (MIT). Les dépendances `grpcio`
   et `protobuf` étaient déjà dans le projet, aux mêmes versions.
2. **Droits : M-Files décide.** Pour chaque objet, `GetEffectivePermissions` sur sa dernière version ;
   chaque utilisateur qui « voit » devient une entrée `xu:`. Les listes nommées, groupes,
   pseudo-utilisateurs, droits automatiques et refus sont donc appliqués par M-Files lui-même :
   Ragoria ne recalcule aucune règle, donc ne peut pas s'en écarter. Les points 2 et 3 d'ADR-0022
   (refus, pseudo-utilisateurs) disparaissent. Liste vide, objet illisible, serveur sans la méthode ⇒
   `complete=False`, document invisible. L'ACL brute (liste nommée) est gardée pour l'audit.
3. **Revérification à chaque question** (`late_check`) : la même méthode, appelée à l'instant sur la
   version actuelle, dit si l'utilisateur relié voit encore le document. Un droit retiré dans M-Files
   écarte le document dès la question suivante, sans attendre la synchronisation.
4. **Un document par fichier** (identifiant `type-objet-fichier`), version = version de l'objet ;
   classe, auteur (propriété 25), création (20) et propriétés nommées dans les métadonnées ; titre
   « objet · fichier » pour un objet à plusieurs fichiers.
5. **Changements** : objets dont la propriété 21 est postérieure au repère, **moins 10 minutes** de
   marge, avec la mémoire des versions déjà vues dans cette marge (aucun doublon) ; repère pris sur
   l'horloge du serveur (dernière modification la plus récente), jamais sur la nôtre. Objets
   supprimés lus si le compte les voit. Objets détruits, fichiers retirés et droits changés sans
   nouvelle version : contrôle complet quotidien (migration 0033 : 15 min, contrôle toutes les 24 h).
6. **Connexion** : compte technique M-Files ou Windows (mot de passe chiffré), ou **connexion en un
   clic** par l'extension OAuth du coffre (TLS obligatoire, jeton de rafraîchissement exigé). Le cœur
   fournit `refresh_secrets` : renouvellement sous verrou propre à la source (`pg_advisory_xact_lock`)
   et enregistrement dans **sa propre transaction avant usage** ; le jeton d'ouverture de session est
   partagé tant qu'il vit plus de 2 minutes.
7. **Intégrité** : l'empreinte MD5 donnée par M-Files est comparée à celle du fichier reçu ; un
   écart refuse le fichier (nouvelle tentative).
8. **Diagnostic honnête** au test de connexion : version du serveur, nom du coffre, et ce que le
   compte peut réellement faire (voir tout le coffre, voir les suppressions, lire les adresses).

## Touche propre à Ragoria

M-Files dit qui voit quoi, et Ragoria le lui redemande à chaque question : aucune autre solution de
recherche documentaire ne peut promettre qu'un droit retiré dans la GED s'applique à la seconde. Le
test de connexion dit ce que le compte technique peut vraiment lire, au lieu d'un simple « connecté ».

## À vérifier sur un vrai coffre (bloquant pour « opérationnel »)

1. `GetEffectivePermissions` sur un coffre réel : refus explicites et pseudo-utilisateurs bien
   reflétés ; coût sur des milliers d'objets (un appel par objet).
2. Un changement de droits crée-t-il une nouvelle version (propriété 21 modifiée) ? Sinon, seul le
   contrôle quotidien le rattrape (la revérification à la question protège entre-temps).
3. Une suppression modifie-t-elle la propriété 21 ? (sinon : contrôle quotidien).
4. Correspondance `UserAccount.login_name` ↔ `Login.user_name` / `domain_name` pour les adresses.
5. Connexion en un clic : l'adresse de retour de Ragoria peut-elle être autorisée chez M-Files Login
   Service (géré par M-Files) ? Chez Entra ID, l'administrateur l'ajoute à son application.
6. Version de M-Files Server du premier client (les méthodes 26.11 absentes répondent
   `UNIMPLEMENTED`, traité comme « droits illisibles », fermé).

## Alternatives écartées

- **API REST (M-Files Web Service)** : partielle selon l'éditeur ; aucune ressource de droits
  documentée (ADR-0022).
- **Recalculer les droits à partir des ACL** (`GetSecurity` + listes nommées + groupes) : il faudrait
  reproduire les composantes automatiques et pseudo-utilisateurs ; tout écart ouvrirait un document
  à tort.
- **`CheckAccess`** pour la revérification : il n'évalue que pour l'appelant.
- **Écrire notre propre client gRPC** à partir des .proto : le paquet officiel MIT fait la même chose,
  avec la gestion des métadonnées et des erreurs maintenue par l'éditeur.

## Conséquences

- Nouveau paquet `connectors/mfiles` ; faux serveur gRPC (`fake_mfiles.py`) qui répond avec les
  messages officiels, sans prétendre valider quoi que ce soit sur un vrai coffre.
- `BaseConnector.refresh_secrets` (cœur) : utilisable par d'autres connecteurs à jetons tournants.
- Migration 0033 (numérotée après 0032 de l'API publique : si celle-ci est fusionnée d'abord,
  `down_revision` passe à « 0032 »).
- La vitrine peut dire « M-Files : en test » plutôt que « Bientôt », mais pas « disponible » avant
  la validation sur un vrai coffre.

## Sources

[1] Paquet `mfiles-grpc` 26.11.0, https://pypi.org/project/mfiles-grpc/ (README, LICENSE, docstrings
des stubs `IRPCObjectOperations`, `IRPCSearch`, `IRPCVault`, `IRPCUsersAdmin`, `IRPCLoginsAdmin`,
`IRPCLogin`, modules `mfiles_grpc.client`, `.values`, `.sso`) —
[2] https://developer.m-files.com/APIs/gRPC-API/ —
[3] https://developer.m-files.com/APIs/gRPC-API/runtime/authentication/ —
[4] https://developer.m-files.com/APIs/gRPC-API/runtime/errors/ —
[5] https://developer.m-files.com/APIs/gRPC-API/concepts/search/ et /guides/search/ —
[6] https://developer.m-files.com/APIs/gRPC-API/guides/paging/ —
[7] https://developer.m-files.com/APIs/gRPC-API/concepts/objects-and-versions/ et /guides/read-object/ —
[8] https://developer.m-files.com/APIs/gRPC-API/concepts/permissions/
