# Ragoria pour Windows — guide

Architecture et choix : [ADR-0033](DECISIONS/ADR-0033-application-desktop.md).

## 1. Pour l'utilisateur

**À donner aux utilisateurs** : <https://ragoria.vercel.app/installer/>, où chaque écran est dessiné (ADR-0130).

**Installation** : lancer `Ragoria_<version>_x64-setup.exe`. Aucune installation de Docker, de
base de données ni de Python : tout est embarqué. Installation pour l'utilisateur courant, sans
droits d'administrateur. Windows 11 (ou 10 récent), 16 Go de mémoire recommandés, 20 Go libres.

> Tant que l'installateur n'est pas signé, Windows SmartScreen affiche « Windows a protégé votre
> ordinateur » : cliquer sur **Informations complémentaires** puis **Exécuter quand même**.

**Premier lancement** : création de la base locale, puis téléchargement des modèles d'analyse
(≈ 1,3 Go depuis huggingface.co, empreintes vérifiées, reprise possible). Une connexion Internet
est nécessaire ce jour-là seulement. Ensuite tout fonctionne hors ligne.

**Première ouverture : « Où sont vos papiers ? »** Ragoria montre les dossiers habituels qui contiennent des papiers
(Documents, Téléchargements, Bureau, OneDrive…). Gardez cochés ceux qu'il peut lire, puis « Lire ces dossiers ». Vos
fichiers ne sont ni déplacés ni modifiés, et chaque nouveau papier est lu tout seul en quelques minutes.

**Au quotidien**

| Fonction | Où |
|---|---|
| Interroger un papier depuis l'Explorateur | clic droit → « Demander à Ragoria » (Windows 11 : « Afficher plus d'options ») ; ou « Envoyer vers » → Ragoria ; ou glisser le fichier dans la fenêtre |
| Faire lire un dossier | clic droit sur le dossier → « Lire ce dossier avec Ragoria » ; ou écran Connecteurs |
| Poser une question sans chercher la fenêtre | raccourci clavier affiché dans Paramètres → Cet ordinateur |
| Être prévenu d'une échéance | une notification par jour au plus, à partir de 8 h (trois jours avant, la veille, le jour même) |
| Savoir si tout va bien, réparer, sauvegarder | Paramètres → Cet ordinateur → « État de Ragoria » |
| Session ouverte automatiquement (protégée par la session Windows) | à l'ouverture ; bouton « Ouvrir ma session » après déconnexion |
| Continuer en arrière-plan | fermer la fenêtre : Ragoria reste dans la zone de notification |
| Quitter, démarrer avec Windows, mises à jour ; en cas de souci : redémarrer, journal, dossier des données | menu de l'icône de la zone de notification |
| Version, emplacement des données | Paramètres → Cet ordinateur → « Pour le dépannage » |
| Une seule fenêtre | relancer Ragoria ramène la fenêtre existante |
| Taille et place de la fenêtre | retrouvées à l'ouverture ; sur un petit écran, elle le remplit, sans rien laisser sous la barre des tâches |

**Qui répond aux questions ?** (Administration → Intelligence artificielle, ADR-0094) : l'IA en ligne d'Archivexa, ou
**l'IA de cet ordinateur**, à installer une fois (1,2 ou 2,4 Go). Avec cette dernière, rien ne sort et tout marche sans
Internet, mais les réponses sont moins justes et plus lentes : voir [les mesures](reports/IA-DU-POSTE.md). Si l'IA en
ligne ne répond pas, celle de l'ordinateur prend la suite. Si son moteur s'arrête tout seul, Ragoria le relance, puis passe
en **mode prudent** (ADR-0105) : chaque réponse commence quelques secondes plus tard, et l'écran le dit.

**Clé USB, disque externe ou partage réseau** : tant qu'il est débranché, ses documents restent dans Ragoria et l'écran
Connecteurs dit qu'il attend. Un dossier soudain vide garde ses documents vingt-quatre heures.

**OneDrive et autres nuages** : les fichiers qui ne sont pas sur l'ordinateur ne sont pas téléchargés à votre place. Pour
qu'un dossier soit lu en entier : clic droit → « Toujours conserver sur cet appareil ».

**Données** : `%LOCALAPPDATA%\app.ragoria.desktop\` (base, index, modèles, journaux,
sauvegardes). Une sauvegarde automatique est faite chaque semaine et avant chaque mise à jour (les 3
dernières sont gardées dans `backups\`). Si la base ne s'ouvre plus, l'écran de démarrage propose de remettre la plus
récente. **Ces copies restent sur le même disque** : recopiez ce dossier de temps en temps sur une clé USB. Les fichiers
déposés dans « Mes documents » (`depots\`) n'en font pas partie. Les secrets du profil sont chiffrés par Windows (DPAPI) :
une copie du dossier n'est lisible que par le même compte Windows. La désinstallation conserve
les données, sauf si la case « supprimer les données de l'application » est cochée.

**Nouvelles versions** (ADR-0141). Ragoria demande au site, une fois par jour, le numéro de la dernière version, sans rien dire de
l'installation. S'il y en a une plus récente, un mot en haut de l'écran dit ce qu'elle apporte ; le fichier se télécharge dans le
navigateur et s'installe par-dessus : rien n'est à désinstaller, tout reste en place. « Rechercher des mises à jour » (icône près de
l'horloge) et Paramètres → Cet ordinateur font la même recherche à la demande. Pour ne jamais demander : le réglage au même endroit, ou
`URAG_UPDATE_SITE` vide. L'édition du Microsoft Store est mise à jour par Windows. Après une mise à jour, les documents que la nouvelle
version sait mieux lire sont relus en arrière-plan ; ils répondent pendant ce temps (ADR-0142).

**Adresse locale** : l'interface garde la même d'une ouverture à l'autre (fichier `port` du dossier des données). La fenêtre range sous
cette adresse le thème, le menu replié, la visite déjà vue.

**Google Drive personnel** : Paramètres → Connecteurs → « Mes comptes » → **Google Drive**. La page de Google s'ouvre
dans le navigateur habituel (Google refuse les fenêtres intégrées) ; après l'accord, le navigateur
affiche « Google Drive connecté » et Ragoria se met à jour seul. Préalable, une fois, par
l'administrateur du poste :

1. console.cloud.google.com : créer un projet, activer **Google Drive API** ;
2. écran de consentement (Google Auth Platform) : type « Externe », ajouter son adresse Gmail comme
   **utilisateur test** ;
3. Identifiants → Créer des identifiants → ID client OAuth → type **« Application de bureau »**
   (aucune adresse à déclarer) ;
4. Ragoria → Administration → Connexion externe → Google : coller l'ID client et le code secret,
   cocher « Autoriser chaque utilisateur à connecter son Google Drive personnel ».

Sans connexion Internet ou sans projet Google, un dossier synchronisé par Google Drive pour
ordinateur se lit comme n'importe quel dossier local.

## 2. Pour l'éditeur

**Construire l'installateur** : automatique dans GitHub Actions (`.github/workflows/desktop.yml`,
runner `windows-latest`) à chaque modification ; l'installateur est l'artefact
`ragoria-windows-installateur` de l'exécution. Le même travail vit d'abord une journée
avec Ragoria sous Windows (`tools/desktop_smoke.py`) : dossier lu, recherche, disque retiré, sauvegarde, arrêt brutal, IA de
l'ordinateur installée et interrogée, nouveau papier lu tout seul, arrêt propre. Puis il installe l'application et l'ouvre
(capture d'écran dans l'artefact `essai-client`).

**Publier une version** (ADR-0102) : monter le numéro dans `apps/desktop/src-tauri/tauri.conf.json` (et `Cargo.toml`,
`Cargo.lock`, `package.json`), puis envoyer. Après tous les essais, le travail `publier` envoie l'installateur au dépôt public
`ragoria-telechargements`, qui vérifie son empreinte et crée la version ; le site la propose dans les minutes qui suivent, avec
sa taille. Sans nouveau numéro, rien n'est publié. En cas de panne pendant l'envoi, relancer seulement ce travail dans GitHub
Actions (« Re-run failed jobs »).

Une seule fois, pour que GitHub publie tout seul :

1. Ouvrir <https://github.com/settings/personal-access-tokens/new>. « Repository access » : « Only select repositories »,
   puis `ragoria-telechargements`. « Permissions » : `Contents`, « Read and write ». Rien d'autre.
2. Dans le dépôt du code : Settings, « Secrets and variables », Actions, « New repository secret », nom
   `JETON_TELECHARGEMENTS`, et coller le jeton. Il ne se colle nulle part ailleurs.

Sans ce secret, le travail le signale et s'arrête sans échec : l'installateur reste disponible comme artefact, et
`python tools/publier_installateur.py <fichier>` le publie depuis un ordinateur qui a le droit d'écrire dans le dépôt public.

**Développer sous Linux** (sans installateur) :

```bash
pnpm --filter @urag/web build
cd apps/desktop && RAGORIA_PYTHON=$PWD/../../.venv/bin/python pnpm tauri dev
```

(binaires PostgreSQL 16 dans `/usr/lib/postgresql/16/bin` ou `URAG_PG_BIN`, Qdrant dans le PATH
ou `URAG_QDRANT_EXE`, utilisateur non root ; `URAG_DESKTOP_MODELS_FROM` pour une copie locale
des modèles.)

**Activer les mises à jour automatiques** (gratuit, distinct du certificat de signature) :

1. Sur votre ordinateur : `pnpm --filter @urag/desktop tauri signer generate -w ragoria-updater.key`
   (choisissez un mot de passe). Gardez la clé privée hors du dépôt, en lieu sûr.
2. Dans GitHub → Settings → Secrets and variables → Actions : secrets
   `TAURI_SIGNING_PRIVATE_KEY` (contenu de la clé privée) et `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` ;
   variable `TAURI_UPDATER_PUBKEY` (contenu du fichier `.pub`).
3. Publier une version : créer une « Release » GitHub contenant l'installateur, sa signature
   `.sig` et `latest.json` produits par la CI. L'application les cherche à l'adresse
   `…/releases/latest/download/latest.json` (menu « Rechercher des mises à jour »).

**Signer l'installateur** (supprime l'avertissement SmartScreen) : nécessite un certificat de
signature de code ; il s'ajoute à l'étape « Installateur NSIS » sans autre changement.

## 3. Édition du Microsoft Store (ADR-0118)

Microsoft signe gratuitement les paquets MSIX publiés dans son Store : aucun certificat à acheter. La même construction
fabrique ce paquet (`tools/fabriquer_msix.py`), l'installe et l'ouvre sous Windows, puis le garde comme artefact
`ragoria-microsoft-store`.

**Identité** : `apps/desktop/msix/identite.json` reprend, à la lettre près, la page « Identité du produit » de Partner Center.
Elle est publique. Ne pas la changer : le Store refuserait le paquet.

**Envoyer.** Télécharger l'artefact, déposer le fichier `.msix` tel quel dans la page « Packages » (ne pas le signer), et
justifier `runFullTrust` : « Ragoria est une application de bureau classique ; elle lance sa base de données et son moteur de
recherche en local pour lire les documents choisis par la personne. »

**Numéro de version** : le Store refuse un premier nombre nul. Ragoria 0.4.0 y porte le numéro 1.4.0.0.

**Différences avec l'installateur**

| | Installateur | Microsoft Store |
|---|---|---|
| Données | `%LOCALAPPDATA%\app.ragoria.desktop\`, gardées à la désinstallation | `%LOCALAPPDATA%\Packages\<famille>\LocalState\Ragoria\`, **supprimées à la désinstallation** |
| Mises à jour | menu de Ragoria | Microsoft Store |
| Explorateur | « Demander à Ragoria », « Lire ce dossier », « Envoyer vers » | « Ouvrir avec » → Ragoria |

Les deux éditions ne partagent pas leurs données : ne pas les utiliser ensemble sur le même ordinateur.
