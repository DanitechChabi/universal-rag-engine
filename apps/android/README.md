# Ragoria pour Android

Une WebView restreinte au serveur Ragoria choisi (ADR-0050). Depuis la 0.2.0, deux fonctions tournent
sur le téléphone (ADR-0051) :

- **conversation vocale** : reconnaissance du français par Vosk (modèle `vosk-model-small-fr-0.22`),
  réponse lue par la synthèse vocale d'Android ;
- **scanner intelligent** : détection de la feuille, redressement, rendus, puis reconnaissance du
  texte par Tesseract (`tessdata_best` fra et eng). Le résultat est un PDF au texte sélectionnable.

L'APK pèse environ 73 Mo, pour des bibliothèques natives arm64-v8a et armeabi-v7a.

## Construire

Il faut un JDK 17 ou plus récent, et le SDK Android avec `platforms;android-35` et
`build-tools;35.0.0`. Gradle n'est pas nécessaire.

```sh
ANDROID_HOME=/chemin/vers/sdk ./apps/android/build.sh
# Résultat : apps/android/build/ragoria.apk
```

- Les tests de `Serveur` tournent à chaque construction. Pour vérifier en plus un vrai serveur :
  `RAGORIA_TEST_SERVER=https://ragoria-demo.vercel.app`.
- Pour signer, ajouter `ANDROID_KEYSTORE=/chemin/cle.p12` et `ANDROID_KEY_PASSWORD=…`
  (PKCS12, alias `ragoria`). Sans ces variables, l'APK n'est pas signé et Android refusera de
  l'installer.
- `versionCode` = nombre de commits. La version affichée vient de `version.txt`.
- Les bibliothèques et données de l'ADR-0051 sont listées dans `deps.txt` (adresse et SHA-256). Elles
  sont téléchargées une seule fois dans `DEPS_DIR` (défaut : `~/.cache/ragoria-android`), puis
  vérifiées. Elles ne vont **jamais** dans Git. Une empreinte fausse arrête la construction.
- Les tests JVM couvrent `Serveur` et `Feuille`, c'est-à-dire la détection de la feuille et les rendus.

## Construction par GitHub Actions

Le workflow `.github/workflows/android.yml` se lance à chaque modification de `apps/android/`, ou à
la main (« Run workflow »). Il dépose l'artefact `ragoria-android` (APK et `SHA256SUMS`, gardés
30 jours). Ce n'est pas une release.

Secrets du dépôt (Settings → Secrets and variables → Actions) :

| Secret | Contenu |
|---|---|
| `ANDROID_KEYSTORE_B64` | le fichier `.p12` encodé en base64 |
| `ANDROID_KEY_PASSWORD` | son mot de passe |

La clé n'est **jamais** dans Git (`.gitignore` exclut `*.p12`, `*.jks` et `*.keystore`). Toutes les
versions doivent être signées par la même clé. Empreinte SHA-256 du certificat :
`dd:e0:ce:41:dd:1c:a9:b5:a2:5a:68:a8:62:34:08:68:c7:cd:98:81:7b:1d:28:1e:43:c3:85:d0:85:da:41:74`.

## Publier une nouvelle version sur le site

À partir de la 0.3.0, l'application propose elle-même les nouvelles versions (ADR-0052), à partir
de `site/android/version.json`.

1. Augmenter `version.txt` et écrire les nouveautés dans `nouveautes.txt`, une par ligne, 8 au
   plus, en phrases courtes destinées aux utilisateurs.
2. Construire et signer l'APK, ou récupérer l'artefact `ragoria-android` du workflow.
3. Vérifier la signature : `apksigner verify --print-certs` doit afficher l'empreinte ci-dessus.
   Une autre clé ferait refuser la mise à jour sur tous les téléphones.
4. Remplacer `site/android/ragoria-android.apk`, puis
   `ANDROID_HOME=… ./apps/android/annonce.sh site/android/ragoria-android.apk`, qui écrit
   `site/android/version.json` (version, code, taille, SHA-256, nouveautés).
5. Mettre à jour la ligne « Préversion … » de `site/index.html` et la version par défaut de
   `site/api/telechargement.js`.
6. Committer l'APK et `version.json` **ensemble**, puis redéployer le site. Les téléphones
   préviennent dans la journée, ou tout de suite à l'ouverture de l'application.

Chaque version ajoute environ 73 Mo à l'historique Git. Pour l'éviter, on peut téléverser l'APK
dans l'espace public Vercel Blob, puis passer son adresse en second argument de `annonce.sh` et
régler `RAGORIA_ANDROID_URL` / `RAGORIA_ANDROID_VERSION` du projet Vercel.

## Essais

Aucun émulateur n'est disponible dans l'environnement de développement. Les vérifications sont :

- tests JVM (`Serveur`, `Feuille`, `Annonce`, `Retour`) ;
- reconnaissance vocale : le même modèle Vosk, essayé sur une phrase lue par synthèse, en tranches
  de 100 ms comme sur le téléphone ;
- scanner : la chaîne Java (détection, redressement, rendu) sur une photo de synthèse, puis
  Tesseract `best` sur le résultat ;
- `lint` Android : 0 erreur attendue ;
- `aapt2 dump badging build/ragoria.apk` ;
- `apksigner verify` ;
- le parcours Playwright « application Android », qui simule l'application côté web.

L'essai réel se fait sur un téléphone : premier écran, démonstration, connexion, scanner,
« Partager vers Ragoria » depuis une autre application, conversation vocale (y compris en mode avion), scanner
(bords, coins, rendus, texte du PDF), export d'une réponse, et mise à jour : depuis la 0.3.0, une
version supérieure annoncée doit être proposée, téléchargée, vérifiée puis installée, et son
panneau « Ragoria est à jour » doit s'afficher.
