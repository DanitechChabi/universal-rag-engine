# Essai chez un prospect

Une page à suivre avant, puis pendant le rendez-vous. Comptez une demi-heure de préparation.

## 1. Quatre questions à poser avant

1. **Quel logiciel, et quelle version ?** M-Files, Alfresco, SharePoint, Nextcloud, un dossier partagé…
2. **Son adresse s'ouvre-t-elle hors du bureau ?** Essayez depuis un téléphone, sans le wifi de l'entreprise.
3. **Qui a un compte administrateur en lecture ?** Cette personne tape elle-même le mot de passe, dans Ragoria.
4. **Un coffre ou un dossier d'essai est-il possible ?** Trente documents sans rien de confidentiel suffisent.

## 2. Où faire l'essai

| La GED s'ouvre… | Utilisez |
|---|---|
| partout, en `https://` | votre serveur Ragoria en ligne ou l'application Windows |
| seulement au bureau | l'**application Windows**, sur un ordinateur du bureau |

Le serveur de démonstration ne peut pas entrer dans le réseau d'une entreprise. Ce n'est pas une panne.

**Avec l'application Windows, préparez l'ordinateur la veille.** Il faut la version 0.4.0 ou une plus récente : les précédentes ne
connaissent ni Alfresco ni « Collez l'adresse ». L'installateur pèse environ 270 Mo ; à la première ouverture, Ragoria télécharge encore
environ 1,2 Go, une seule fois. Ouvrez-la donc une fois avec une bonne connexion, avant le rendez-vous. Les réponses de l'IA en ligne
demandent Internet ; si le réseau du prospect le bloque, partagez la connexion de votre téléphone.

## 3. Relier

1. **Connecteurs**, puis collez l'adresse que le prospect ouvre tous les jours.
2. Ragoria affiche le logiciel reconnu et sa version.
3. L'administrateur entre son compte. Pour Nextcloud, il donne son accord dans la page qui s'ouvre.
4. **Relier**. Les documents arrivent par vagues ; les premiers se questionnent sans attendre la fin.

Pour aller vite, dépliez « Ne lire qu'un dossier » et donnez un seul dossier (Alfresco).

## 4. Ce qu'il faut montrer

1. Une question dont le prospect connaît la réponse. Ouvrez la source : la phrase est surlignée.
2. Une question dont la réponse n'est nulle part. Ragoria le dit.
3. La même question avec le compte d'un collègue qui n'a pas le droit de lire ce document. Rien n'apparaît.

Pour le troisième point, créez d'abord le compte du collègue avec la même adresse que dans la GED, puis confirmez-le dans
« Connecteurs ».

## 5. État de chaque connexion au 24 décembre 2026

| Service | Geste demandé | Essayé sur | Reste à faire |
|---|---|---|---|
| Dossier de l'ordinateur ou du réseau | choisir le dossier | de vrais fichiers | rien |
| **Alfresco** | adresse, compte | vrais serveurs 26.3 et 7.4 (Community), en http et derrière un certificat d'entreprise | essai en édition Enterprise |
| **Nextcloud** | adresse, accord dans sa page | vrai serveur 31 | lecture complète derrière un certificat d'entreprise |
| **Boîte mail d'équipe** (IMAP) | adresse, mot de passe | vrai serveur Dovecot | chez Gmail, Yahoo, iCloud : un code d'application |
| **M-Files** | adresse, compte | reconnaissance sur un vrai serveur M-Files Cloud ; lecture contre un faux serveur | **un vrai coffre** |
| Google Drive, SharePoint, OneDrive, Outlook, Gmail, Dropbox, Notion | un bouton, un accord | faux fournisseurs | une déclaration par service, par Archivexa ([CONNEXIONS-EN-UN-CLIC.md](CONNEXIONS-EN-UN-CLIC.md)) |
| Slack | un bouton ou un jeton | faux Slack | idem |

Ne promettez pas M-Files avant un premier essai sur un coffre du prospect ou un coffre d'évaluation.

## 6. Si cela bloque

| Message | Cause habituelle | Que faire |
|---|---|---|
| L'adresse « est introuvable d'ici » ou « appartient à un réseau interne » | GED ouverte seulement au bureau, ou VPN coupé | application Windows sur un ordinateur du bureau |
| « Est-ce bien votre serveur … ? » | certificat signé par l'entreprise, normal sur un réseau interne | faire comparer l'empreinte par l'informaticien, puis « C'est notre serveur, continuer » |
| « Dernière lecture interrompue » sous une source | GED arrêtée, réseau coupé ou certificat changé | lire la cause affichée, corriger, puis « Synchroniser » : la lecture repart aussitôt |
| « Aucun logiciel connu ne répond » | adresse d'un portail devant la GED | demander l'adresse du serveur lui-même |
| « Connexion d'entreprise (SAML) » | la GED refuse les mots de passe | demander un compte interne à la GED |
| Peu ou pas de documents | compte aux droits réduits | compte administrateur en lecture |
| Des images « Exclu » | logos et photos sans texte | rien : ce n'est pas une erreur |
| Un collègue ne voit rien | compte pas encore confirmé | Connecteurs, puis « Confirmer » |
