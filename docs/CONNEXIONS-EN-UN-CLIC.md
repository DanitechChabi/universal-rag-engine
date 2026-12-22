# Allumer les connexions en un clic

Pour le porteur du projet. Chaque service demande **une seule déclaration**, faite par Archivexa. Ensuite, toutes les
installations de Ragoria ont le bouton « Relier », sans rien régler (ADR-0096).

## Comment ça marche

1. La personne clique sur « Outlook » dans **Paramètres → Connecteurs → Mes comptes**.
2. Microsoft lui demande son accord, en lecture seule.
3. Elle revient dans Ragoria : son compte est relié et la lecture commence.

Le site d'Archivexa sert de passage. Il ne garde ni jeton, ni document, ni adresse.

## Avant de commencer

Adresse de retour à déclarer **partout, à l'identique** :

```
https://ragoria.vercel.app/api/connexion/retour
```

Les valeurs se rangent dans **Vercel → projet `ragoria` → Settings → Environment Variables → Production**, puis il faut
republier le site. Un **secret** ne se colle jamais dans une conversation, un courriel ou le code.

| Service | Variables à créer |
|---|---|
| Dropbox | `RAGORIA_CONNEXION_DROPBOX_ID` (aucun secret) |
| Microsoft | `RAGORIA_CONNEXION_MICROSOFT_ID`, `RAGORIA_CONNEXION_MICROSOFT_SECRET` |
| Google | `RAGORIA_CONNEXION_GOOGLE_ID`, `RAGORIA_CONNEXION_GOOGLE_SECRET` |
| Notion | `RAGORIA_CONNEXION_NOTION_ID`, `RAGORIA_CONNEXION_NOTION_SECRET` |
| Slack | attendre (voir plus bas) |

Pour contrôler : <https://ragoria.vercel.app/api/connexion> donne la liste des services allumés.

## Dans quel ordre

### 1. Dropbox : le plus simple

1. Ouvrez <https://www.dropbox.com/developers/apps>, puis **Create app**.
2. Choisissez **Scoped access**, puis **Full Dropbox**. Donnez un nom, par exemple « Ragoria ».
3. Onglet **Permissions** : cochez `account_info.read`, `files.metadata.read`, `files.content.read`, puis **Submit**.
4. Onglet **Settings** : ajoutez l'adresse de retour dans **Redirect URIs**, puis copiez l'**App key**.

L'App key est publique : elle peut m'être envoyée telle quelle. Au départ, l'application accepte jusqu'à 500 comptes ; dès
50 comptes reliés, demandez le passage en production sous deux semaines
([règles de Dropbox](https://www.dropbox.com/developers/reference/developer-guide)).

### 2. Microsoft : Outlook, OneDrive et SharePoint d'un coup

1. Ouvrez <https://entra.microsoft.com>, puis **Applications → Inscriptions d'applications → Nouvelle inscription**. Il faut un
   annuaire Microsoft Entra ; un compte Microsoft personnel seul ne suffit plus toujours.
2. Types de comptes : **annuaires de toutes les organisations et comptes Microsoft personnels**.
3. URI de redirection : plateforme **Web**, avec l'adresse de retour.
4. **API autorisées → Microsoft Graph → Autorisations déléguées** : `User.Read`, `Mail.Read`, `Files.Read`,
   `Sites.Read.All`, `offline_access`.
5. **Certificats et secrets → Nouveau secret client**. Notez sa date de fin : il faudra le remplacer avant.

À savoir : tant que l'éditeur n'est pas vérifié, beaucoup d'entreprises exigent l'accord de leur administrateur. Ragoria le
dit alors clairement à la personne
([vérification de l'éditeur](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview)).

### 3. Notion

1. Ouvrez <https://www.notion.so/profile/integrations>, puis créez une intégration **publique**.
2. Capacités : **lire le contenu**, et lire les informations des utilisateurs, courriel compris. Rien d'autre.
3. Ajoutez l'adresse de retour, puis relevez l'identifiant et le secret OAuth.

### 4. Google : Gmail et Drive, avec un plafond

1. Ouvrez <https://console.cloud.google.com>, créez un projet, activez **Gmail API**, **Google Drive API** et **Admin SDK API**.
2. Écran de consentement **externe**. Portées : `gmail.readonly`, `drive.readonly`, et pour Google Workspace les trois
   `admin.directory.*.readonly`.
3. **Identifiants → ID client OAuth → Application Web**, avec l'adresse de retour.

À savoir : lire des courriels ou tout un Drive est un accès « restreint ». Sans vérification, la personne voit un
avertissement et l'application s'arrête à **100 comptes** en tout. Pour aller au-delà, Google demande une vérification, puis
une **évaluation de sécurité chaque année**, payante
([règles de Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)).

En attendant, Gmail se relie aussi par « Autre boîte mail », avec un code d'application.

### 5. Slack : attendre

Une application distribuée hors du catalogue de Slack ne peut lire qu'une page de 15 messages par minute. Publier d'abord
Ragoria dans le catalogue ([règles de Slack](https://docs.slack.dev/app-management/distribution)). D'ici là, un
administrateur relie Slack avec l'application de sa propre organisation, sans cette limite
([GUIDE-ADMINISTRATEUR.md](GUIDE-ADMINISTRATEUR.md)).

## Éteindre

- **Un service pour tout le monde** : retirer ses variables sur Vercel, puis republier.
- **Tout, sur une installation** : `URAG_CONNECT_RELAY=` (vide). Les boutons disparaissent.
- **Les comptes personnels, sur un serveur** : l'administrateur les ferme dans Paramètres → Connecteurs → Mes comptes.

## Ce qui reste à prouver

Tout a été testé contre de faux fournisseurs, jamais avec un vrai compte. Après chaque déclaration, reliez **un** compte
d'essai et posez une question avant de l'annoncer.
