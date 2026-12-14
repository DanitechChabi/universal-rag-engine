# ADR-0071 — Champs sur mesure et connexion des connecteurs par un lien

Statut : acceptée — décembre 2026.

## Contexte

Le porteur du projet demande deux choses :

- « chaque champ doit être personnalisé, que ce soit les champs de paramètres, etc. ; ils doivent
  être originaux, pas des cases à cocher bizarres » ;
- « pour les connecteurs, la connexion doit être simplifiée : on clique juste sur un lien et le reste
  se fait ».

Jusqu'ici, les cases, boutons radio, listes et sélecteurs de date gardaient l'aspect du navigateur
(seule la couleur d'accent changeait). Relier Notion, Microsoft 365 ou Google Drive demandait de
créer une application chez le service, de copier un jeton ou un secret, puis de nommer chaque page
ou chaque site à la main (ADR-0032, ADR-0066, ADR-0068).

Ce que disent les documentations officielles des trois services :

- **Notion** (« Authorization », developers.notion.com) : une intégration **publique** utilise le
  code d'autorisation OAuth. On envoie la personne sur `https://api.notion.com/v1/oauth/authorize`
  (`owner=user`) ; elle y choisit elle-même les pages à partager. Le code s'échange contre un jeton
  par `POST /v1/oauth/token`, avec une authentification Basic (identifiant et secret de
  l'intégration). La recherche (`POST /v1/search`) ne renvoie que les pages partagées.
- **Microsoft** (« Grant tenant-wide admin consent », « Microsoft identity platform and the OAuth 2.0
  client credentials flow », learn.microsoft.com) : un administrateur accorde les autorisations
  d'application par `…/v2.0/adminconsent` ; le retour donne `tenant` et `admin_consent=True`.
  L'application demande ensuite son jeton pour ce locataire. La documentation met en garde : le
  `tenant` renvoyé ne prouve pas qui est l'administrateur. `GET /sites/getAllSites` liste les sites
  (`Sites.Read.All`).
- **Google** (« Using OAuth 2.0 for Web Server Applications », developers.google.com) :
  `access_type=offline` et `prompt=consent` donnent un jeton de rafraîchissement ; PKCE est
  recommandé. Les portées `drive.readonly` et `admin.directory.*.readonly` sont celles déjà
  utilisées par la délégation (ADR-0032).

## Décision

### 1. Champs sur mesure

Une couche « Champs sur mesure » en fin de `styles.css`. Elle est enveloppée dans `:where()`, pour
qu'un composant puisse toujours la préciser sans conflit de priorité.

- **Cases à cocher** : carré aux coins adoucis ; la coche se trace d'un trait de plume doré.
- **Boutons radio** : anneau, point d'or qui se pose.
- **Case seule dans une ligne de réglage** (`label.check`, `check-block`) : interrupteur.
- **Champs de saisie, listes, dates, curseurs, fichiers** : même bordure, même rayon, même anneau de
  focus doré ; chevron dessiné pour les listes ; bouton « Parcourir » assorti au thème.
- Focus toujours visible au clavier (`:focus-visible`) ; plus aucune animation si le système demande
  moins de mouvement.
- Les éléments restent les contrôles natifs du navigateur (`appearance: none` et dessin en CSS) :
  clavier, lecteurs d'écran et formulaires fonctionnent comme avant, sans composant JavaScript.

### 2. Connexion par lien

Sur la page Connecteurs, quand une application est déclarée pour Notion, Microsoft 365 ou Google
Drive, toute la carte du service devient un lien « En un clic ». Un clic conduit chez le service,
où la personne donne son accord ; elle revient ensuite sur Ragoria, qui fait le reste :

- crée la source (ou met à jour celle du même espace de travail, du même locataire ou du même
  domaine) ;
- découvre seul ce qu'il peut lire :
  - Notion : les pages cochées dans la fenêtre de Notion ;
  - Microsoft 365 : tous les sites SharePoint, sauf les sites personnels ;
  - Google Drive : tout ce que voit le compte administrateur ;
- lance la première synchronisation ;
- affiche un bandeau qui dit ce qui s'est passé et met la ligne de la source en évidence.

« Ajouter manuellement » reste proposé sous chaque carte : les formulaires existants ne changent pas.

Routes (`services/api/src/urag_api/routes/connect.py`) :

| Route | Rôle |
|---|---|
| `GET /sources/connect` | services connectables par lien pour l'organisation |
| `GET /sources/connect/{service}` | départ vers le service (302) |
| `GET /sources/connect/{service}/callback` | retour du service, création de la source, puis `/connecteurs?connexion=…` |
| `GET /admin/connect/apps`, `PUT` et `DELETE /admin/connect/apps/{service}` | applications déclarées par l'organisation |

Applications : déclarées une fois pour toute l'installation (variables `URAG_CONNECT_*`), ou par
l'administrateur de l'organisation dans **Administration → Connexion**. Celle de l'organisation
passe en premier. Pour Google Drive, l'application Google de la connexion (ADR-0031) sert aussi si
aucune autre n'est déclarée.

Sécurité :

- départ et retour réservés aux administrateurs documentaires ; au retour, le rôle et le statut de
  la personne sont vérifiés de nouveau ;
- état aléatoire (comparé en temps constant) et vérificateur PKCE dans un cookie signé, `HttpOnly`,
  limité au chemin `/api/v1/sources/connect`, valable 10 minutes et effacé au retour ;
- secrets de l'application et jetons chiffrés par la clé maîtresse, jamais renvoyés ni journalisés ;
- Microsoft : le `tenant` renvoyé doit avoir la forme d'un identifiant ou d'un domaine ; il ne sert
  qu'à demander le jeton de **notre** application, jamais à authentifier quelqu'un ;
- Google : adresse vérifiée obligatoire, jeton de rafraîchissement et toutes les portées exigés,
  sinon refus (« scope », « unverified ») ;
- droits :
  - Drive et Microsoft 365 appliquent les partages du service, comme avant ;
  - Notion ne publie pas les droits de ses pages : la source créée n'ouvre ses documents à
    **personne** tant que l'administrateur n'a pas choisi l'espace et coché la case. Le bandeau de
    retour le dit et propose « Choisir qui voit ces pages » ;
- motifs d'échec affichés sans détail technique : `expired`, `refused`, `pending` (le consentement
  Microsoft se propage encore), `scope`, `unverified`, `empty` (rien de partagé), `error` ;
- journal d'audit : `source.connect`, `connect.app_update`, `connect.app_delete`.

Google Drive gagne une variante d'authentification `auth: "oauth"` pour le mode Workspace : jeton de
rafraîchissement d'un administrateur au lieu de la délégation d'un compte de service. Le reste du
connecteur (annuaire, droits, journal des changements) est inchangé.

## Alternatives écartées

- **Bibliothèque de composants de formulaire** (Radix, Headless UI…) : une dépendance de plus, et du
  JavaScript pour ce que le CSS fait seul, au prix d'un réglage d'accessibilité à refaire.
- **Garder la saisie du jeton Notion comme seule voie** : c'est exactement ce que le porteur du
  projet trouve trop compliqué ; elle reste en « Ajouter manuellement ».
- **Microsoft par connexion déléguée** (code d'autorisation au nom de l'administrateur) : le
  connecteur travaille avec des autorisations d'application (ADR-0066), et un jeton délégué
  expirerait avec la session de l'administrateur.
- **Notion : indexer tout l'espace par la recherche** : on ne garde que les pages racines (celles
  dont le parent n'est pas partagé) ; le parcours reste celui de l'ADR-0068, par blocs enfants.

## Conséquences

- L'installation doit être joignable à son adresse publique (`URAG_PUBLIC_URL`). L'adresse de
  retour `…/api/v1/sources/connect/{service}/callback` est affichée dans Administration → Connexion,
  pour la déclarer chez le service.
- Microsoft : l'application déclarée doit être **multilocataire** (« comptes dans un annuaire
  organisationnel »), car le consentement passe par le point d'accès `organizations`. Ses
  autorisations d'application restent celles de l'ADR-0066.
- Google : l'application doit avoir Drive API et Admin SDK API activées. Pour une seule
  organisation, un écran de consentement de type « Interne » évite la validation de Google.
- Relais (ADR-0053) : le cookie de départ est posé pour l'adresse utilisée ; l'adresse de retour
  doit donc être la même (`URAG_PUBLIC_URL`). Administration → Connexion signale l'écart.
- Application Android : la page du service s'ouvre dans le navigateur, hors du cookie de
  l'application ; la carte n'y est pas un lien et renvoie vers Chrome (Google refuse d'ailleurs
  les pages d'autorisation dans un affichage web intégré).
- Application de bureau : la connexion par lien n'est pas proposée (pas d'adresse publique de
  retour) ; les formulaires manuels restent.
- Limites connues :
  - si Notion renvoie un jeton de rafraîchissement, il est conservé mais pas encore utilisé. Si le
    jeton d'accès expire, la synchronisation échoue : reconnecter par la carte met à jour la même
    source ;
  - au-delà de 500 sites Microsoft ou de 200 pages racines Notion, le surplus est ignoré ;
  - essais faits contre les faux Notion, Microsoft Graph et Google des tests, pas encore contre les
    vrais services.
