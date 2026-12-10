# ADR-0066 — Connecteur Microsoft 365 : SharePoint et OneDrive (Microsoft Graph), lecture seule

- Statut : **acceptée** (10 décembre 2026, phase 5 de la liste « Fonctionnalités de Ragoria AI » :
  « connecteurs », demandée par le porteur du projet : « continue »)
- Complète : ADR-0012 (secrets), ADR-0016 (identités externes), ADR-0032 (Google Drive, même modèle)
- Références : cahier des charges §5 (connecteurs), §11 (droits), §27 (fermé par défaut, ne jamais
  inventer d'intégration) ; `connectors/microsoft365`, migration 0026
- Documentation officielle suivie (Microsoft Learn, Microsoft Graph v1.0), aucun point d'accès inventé :
  « Microsoft identity platform and the OAuth 2.0 client credentials flow » ; `site-getbypath`
  (`GET /sites/{hostname}:/{relative-path}`) ; `drive-list` (`GET /sites/{siteId}/drives`,
  `GET /users/{id}/drives`) ; `driveitem-delta` (`GET /drives/{drive-id}/root/delta`, `token=latest`,
  `@odata.nextLink`, `@odata.deltaLink`, réponse 410 et en-tête `Location`) ; `driveitem-get` ;
  `driveitem-get-content` (réponse 302 vers une adresse de téléchargement préauthentifiée) ;
  `driveitem-list-permissions` ; ressources `permission`, `sharePointIdentitySet`, `sharingLink`,
  `file`, `hashes` ; `user-list` (`GET /users`) ; `group-list` (`GET /groups`) ;
  `group-list-transitivemembers` ; « Microsoft Graph throttling guidance » (429, `Retry-After`).

## Contexte

Les entreprises clientes rangent l'essentiel de leurs documents dans SharePoint (bibliothèques de
documents des sites d'équipe) et OneDrive. Ragoria sait lire des dossiers locaux, M-Files (simulateur)
et Google Drive. Microsoft 365 est le connecteur le plus demandé après eux.

## Décision

1. **Un connecteur `microsoft365`**, lecture seule, en application (« app-only ») : l'administrateur
   inscrit une application dans Microsoft Entra ID, lui accorde avec le consentement administrateur
   les autorisations **d'application** `Sites.Read.All`, `Files.Read.All`, `User.Read.All` et
   `GroupMember.Read.All`, et donne à Ragoria l'identifiant du locataire, l'identifiant de
   l'application et un secret client. Jeton : flux « client credentials »
   (`POST https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token`,
   `scope=https://graph.microsoft.com/.default`). Le secret est chiffré comme ceux de Google Drive
   (ADR-0032), jamais renvoyé ni journalisé.
2. **Périmètre explicite** : des sites SharePoint désignés par leur adresse
   (`entreprise.sharepoint.com/sites/Juridique`) dont on lit les bibliothèques de documents (toutes,
   ou celles cochées), et, au choix, les OneDrive de comptes nommés. Aucun site n'est lu « par
   défaut » : sans site ni compte désigné, la source refuse de s'enregistrer.
3. **Documents** : énumération complète par le journal `delta` de chaque bibliothèque (pages
   `@odata.nextLink` suivies jusqu'au bout ; une liste interrompue n'est jamais appliquée). Seuls les
   fichiers aux extensions retenues sont indexés ; dossiers et éléments supprimés ignorés. Version :
   `quickXorHash` (seule empreinte garantie par Microsoft), sinon `cTag`, sinon `eTag`. Identifiant
   externe : `{id de la bibliothèque}::{id de l'élément}` (un identifiant d'élément n'est unique que
   dans sa bibliothèque). Contenu : `GET /drives/{d}/items/{i}/content` sans suivre la redirection ;
   l'adresse préauthentifiée est ensuite lue **sans** le jeton, comme le demande la documentation.
4. **Changements** : `delta?token=latest` relevé avant chaque synchronisation complète, puis les liens
   `@odata.deltaLink` / `@odata.nextLink` conservés par bibliothèque. Un lien conservé n'est suivi que
   s'il pointe vers `https://graph.microsoft.com/` (le jeton n'est jamais envoyé ailleurs). Réponse 410
   (jeton trop ancien) : on repart de l'adresse `Location` fournie, ce qui réénumère la bibliothèque.
   Synchronisation toutes les 15 minutes, contrôle complet chaque jour (comme Google Drive) : il
   retire ce qui a disparu et recalcule tous les droits.
5. **Identités** : utilisateurs actifs et groupes de Microsoft Entra ID (`/users`, `/groups`,
   appartenances transitives). Identifiant externe = identifiant d'objet Entra (stable) ; le nom
   d'utilisateur principal et l'adresse ne servent qu'à **proposer** une correspondance.
6. **Droits, fermés par défaut** (`/drives/{d}/items/{i}/permissions`) :
   - `grantedToV2` et `grantedToIdentitiesV2` : un utilisateur ou un groupe Entra connu donne l'accès ;
     une identité inconnue (invité, compte externe) n'en donne aucun ;
   - groupes SharePoint (`siteGroup`, `sharePointGroup`) : Microsoft Graph v1.0 ne permet pas d'en
     lire les membres ; ils ne donnent **aucun** accès, sauf si l'administrateur les a explicitement
     associés à un groupe Entra dans la configuration (« Propriétaires du site Juridique » → groupe
     Entra « Juridique ») ;
   - lien « tout le monde » (`anonymous`) : toujours ignoré ; lien « organisation » (`organization`) :
     ignoré par défaut, option « membres de l'espace » ;
   - permission expirée (`expirationDateTime` passé) : ignorée ;
   - droits illisibles ou aucun droit retenu : document invisible.
   Microsoft précise qu'un appelant qui n'est pas propriétaire ne voit que les permissions qui le
   concernent : si l'application en voit moins qu'un propriétaire, Ragoria accorde **moins**, jamais
   plus. Comme pour M-Files, ce comportement devra être vérifié sur un vrai locataire.
7. **Débit** : 429 et 5xx traités comme des erreurs passagères (nouvelle tentative avec attente
   croissante du moteur) ; `Retry-After` respecté s'il est court.
8. **Non retenu pour cette phase** : notifications de changements (webhooks, il faudrait une adresse
   publique), autorisations déléguées par utilisateur, `Sites.Selected` (accord site par site par un
   script PowerShell), Teams, listes SharePoint, Notion, Slack (phases suivantes, sur leur
   documentation officielle).

## Conséquences

- Testé contre un faux Microsoft Graph (`httpx.MockTransport`) qui suit les formats de la
  documentation, et par la suite de conformité commune des connecteurs. **Non déclaré opérationnel
  tant qu'il n'a pas été vérifié sur un vrai locataire Microsoft 365** (comme M-Files, Q8).
- Migration 0026 : valeur `microsoft365` du type `source_kind`, intervalle par défaut de 15 minutes.
- Les sources Microsoft 365 comptent dans la limite de sources de la licence.
