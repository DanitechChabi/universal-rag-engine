# Ragoria pour Windows — guide

Architecture et choix : [ADR-0033](DECISIONS/ADR-0033-application-desktop.md).

## 1. Pour l'utilisateur

**Installation** : lancer `Ragoria_<version>_x64-setup.exe`. Aucune installation de Docker, de
base de données ni de Python : tout est embarqué. Installation pour l'utilisateur courant, sans
droits d'administrateur. Windows 11 (ou 10 récent), 16 Go de mémoire recommandés, 20 Go libres.

> Tant que l'installateur n'est pas signé, Windows SmartScreen affiche « Windows a protégé votre
> ordinateur » : cliquer sur **Informations complémentaires** puis **Exécuter quand même**.

**Premier lancement** : création de la base locale, puis téléchargement des modèles d'analyse
(≈ 1,2 Go depuis huggingface.co, empreintes vérifiées, reprise possible). Une connexion Internet
est nécessaire ce jour-là seulement. Ensuite tout fonctionne hors ligne.

**Au quotidien**

| Fonction | Où |
|---|---|
| Session ouverte automatiquement (protégée par la session Windows) | à l'ouverture ; bouton « Ouvrir ma session » après déconnexion |
| Indexer un dossier | Sources → Ajouter un dossier → **Parcourir…** (l'espace « Mes documents » est prêt) |
| Continuer en arrière-plan | fermer la fenêtre : Ragoria reste dans la zone de notification |
| Quitter, démarrer avec Windows, dossier des données, journal, mises à jour, redémarrer le service | menu de l'icône de la zone de notification |
| Version, emplacement des données | Paramètres → Sécurité → Application de bureau |
| Une seule fenêtre | relancer Ragoria ramène la fenêtre existante |

**Modèle de réponse** : Ragoria utilise Ollama s'il est installé sur le poste (ollama.com,
gratuit), sinon un fournisseur externe configuré dans Administration → IA (désactivé par défaut).
Sans l'un ni l'autre, la recherche et l'indexation fonctionnent, mais pas la rédaction des
réponses ; l'assistant l'indique clairement.

**Données** : `%LOCALAPPDATA%\app.ragoria.desktop\` (base, index, modèles, journaux,
sauvegardes). Une sauvegarde automatique est faite avant chaque mise à jour du schéma (les 3
dernières sont gardées dans `backups\`). Les secrets du profil sont chiffrés par Windows (DPAPI) :
une copie du dossier n'est lisible que par le même compte Windows. La désinstallation conserve
les données, sauf si la case « supprimer les données de l'application » est cochée.

**Google Drive personnel** : Paramètres → Connecteurs → **Connecter mon Google Drive**. La page de Google s'ouvre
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
ordinateur reste indexable comme n'importe quel dossier local.

## 2. Pour l'éditeur

**Construire l'installateur** : à la demande dans GitHub Actions (`.github/workflows/desktop.yml`,
runner `windows-latest`, onglet Actions → desktop-windows → « Run workflow ») ; plus à chaque
modification, pour ménager les minutes Actions (une compilation Windows compte double) ; l'installateur est l'artefact
`ragoria-windows-installateur` de l'exécution. Le même travail exécute un test de fumée réel
sous Windows (`tools/desktop_smoke.py`) : base, index, modèles, session locale, arrêt propre.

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
