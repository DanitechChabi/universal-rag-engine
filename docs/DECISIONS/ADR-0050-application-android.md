# ADR-0050 — Application Android : client natif léger, signé, distribué par le site

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « vas y pour l'apk »)
- Références : ADR-0048 (application mobile installable), ADR-0049 (revue de design),
  ADR-0035 (API externes), ADR-0044 (démonstration publique)

## Contexte

L'application installable (ADR-0048) couvre déjà le téléphone. Certains utilisateurs veulent
pourtant une vraie application Android : une icône installée par un fichier, qui apparaît dans le
menu « Partager » sans passer par le navigateur et qui garde sa session. Le porteur du projet n'a
pas de compte Play Store, mais il a un site vitrine (ragoria.vercel.app). Il a aussi demandé :
aucune release GitHub, une construction faite par GitHub Actions et un fichier signé.

## Décision

1. **Client léger natif** (`apps/android/`) : une seule activité Java avec une WebView restreinte au
   serveur Ragoria choisi par l'utilisateur. Toute l'interface reste celle du web : un seul code,
   une seule revue de sécurité. On n'utilise **aucune bibliothèque tierce**, ni Capacitor, ni
   Cordova, ni TWA. Le fichier pèse environ 180 Ko.
2. **Serveur au choix** : un premier écran natif « Votre serveur » permet de saisir une adresse ou
   d'« Essayer la démonstration ». L'application **vérifie** l'adresse avant de l'accepter :
   - HTTPS uniquement ;
   - `/api/v1/admin/health` doit répondre comme un serveur Ragoria ;
   - les redirections sont refusées.

   « Mon compte » permet de changer de serveur. Le changement efface les cookies, le stockage et le
   cache.
3. **Sécurité, fermée par défaut** :
   - texte clair interdit et autorités de certification **système** seulement
     (`network_security_config`) ;
   - aucun accès de la WebView aux fichiers ni aux contenus du téléphone ;
   - pas de contenu mixte, pas de cookies tiers ;
   - `allowBackup=false`, et toutes les données exclues des sauvegardes et transferts ;
   - les liens vers d'autres sites s'ouvrent hors de l'application ;
   - un pont JavaScript minimal (`RagoriaAndroid`) n'offre que trois fonctions : couleur de la
     barre d'état, partage d'un texte, retour au choix du serveur ;
   - la connexion Google ou GitHub est masquée, car Google refuse les WebView. On se connecte avec
     son identifiant Ragoria.
4. **Permissions** : INTERNET, et RECORD_AUDIO, demandée seulement au premier usage du micro. Pas de
   permission CAMERA : le scanner passe par l'application Appareil photo, et la photo est déposée
   dans le cache privé (`FichiersProvider`, limité à `cache/photos/`).
5. **Partager vers Ragoria** : les fichiers reçus (PDF, Word, images, texte) sont copiés dans le
   cache privé, 64 Mo au plus. L'écran Partage les lit à l'adresse interne `/__android/partage/`,
   servie par l'application elle-même et jamais envoyée au réseau. Rien n'est envoyé sans l'accord
   de l'utilisateur.
6. **Téléchargements** :
   - les exports vont dans `Téléchargements/Ragoria` ;
   - les documents consultés s'ouvrent directement.
7. **Construction** :
   - `apps/android/build.sh` appelle les outils officiels du SDK (aapt2, javac, d8, zipalign,
     apksigner), sans Gradle ;
   - `versionCode` = nombre de commits ;
   - `version.txt` donne la version affichée ;
   - les tests de `Serveur` tournent à chaque construction.

   Le workflow `.github/workflows/android.yml` construit l'APK et le dépose comme **artefact**
   (30 jours). Ce n'est pas une release.
8. **Signature** : une clé RSA 4096 (PKCS12, alias `ragoria`) est gardée **hors de Git**, dans les
   secrets GitHub `ANDROID_KEYSTORE_B64` et `ANDROID_KEY_PASSWORD`. Sans ces secrets, le workflow
   produit un APK non signé et le signale. Empreinte SHA-256 du certificat :
   `dd:e0:ce:41:dd:1c:a9:b5:a2:5a:68:a8:62:34:08:68:c7:cd:98:81:7b:1d:28:1e:43:c3:85:d0:85:da:41:74`.
   Toutes les versions doivent être signées par cette même clé, sinon Android refuse la mise à jour.
9. **Distribution** : par le site vitrine.
   - Le bouton « Android » ouvre le même formulaire que Windows (plateforme enregistrée).
   - Le fichier est servi depuis `site/android/ragoria-android.apk`, avec le type MIME Android, ou
     depuis l'adresse `RAGORIA_ANDROID_URL` si elle est définie.
   - Sur un téléphone Android, le bouton Android passe devant celui de Windows.

## Alternatives écartées

- **Capacitor ou Cordova** : bibliothèques et outillage lourds (Gradle, Node), plus de surface
  d'attaque, et des greffons à suivre. Pour une enveloppe autour d'une interface web, cela
  n'apporte rien.
- **TWA (Trusted Web Activity)** : elle exige un domaine fixe déclaré dans l'APK
  (`assetlinks.json`). Or chaque organisation a son propre serveur.
- **Play Store** : il faut un compte payant et une procédure de revue. À reconsidérer plus tard ;
  la même clé pourra servir.
- **Release GitHub** : refusée par le porteur du projet. L'artefact du workflow suffit à la
  construction, et le site suffit à la distribution.

## Conséquences

- Une modification de l'interface web profite aussitôt à l'application, sans nouvelle version.
  Une nouvelle version n'est nécessaire que si le code de `apps/android/` change.
- Aucun émulateur n'est disponible dans l'environnement de développement (pas de KVM). Les
  vérifications automatiques sont les suivantes :
  - tests JVM de `Serveur` ;
  - `lint` Android : 0 erreur ;
  - `aapt2 dump badging` ;
  - `apksigner verify` ;
  - un parcours Playwright qui simule l'application côté web.

  L'essai réel se fait sur un téléphone.
- Perdre la clé empêcherait toute mise à jour : il faudrait désinstaller puis réinstaller. Le
  porteur du projet en garde une copie hors ligne.
- Procédure de publication : décrite dans `apps/android/README.md`.
