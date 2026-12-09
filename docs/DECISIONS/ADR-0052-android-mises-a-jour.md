# ADR-0052 — Application Android : mise à jour dans l'application et notification des nouvelles versions

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « la fonction de mise à
  jour directement dans l'application, et de notification de dernière version »)
- Références : ADR-0050 (application Android, distribution hors boutique), ADR-0051 (voix et
  scanner, APK de 73 Mo)

## Contexte

L'application est distribuée par le site, sans boutique (ADR-0050). Sans boutique, rien ne
prévient l'utilisateur qu'une nouvelle version existe. Pour mettre à jour, il faut revenir sur le
site, remplir le formulaire et télécharger 73 Mo à la main. En pratique, les téléphones restent
sur d'anciennes versions.

## Décision

1. **Annonce publique.** Le site publie `android/version.json` : version, code de version,
   adresse, taille, empreinte SHA-256, date, jusqu'à 8 nouveautés. Le fichier est produit par
   `apps/android/annonce.sh` à partir de l'APK signé, avec les nouveautés de
   `apps/android/nouveautes.txt`. Il n'est jamais mis en cache (`max-age=0`). L'adresse de l'APK
   porte `?v=<code>`, pour ne jamais recevoir une ancienne copie en cache.
2. **Vérification.** L'application lit l'annonce à l'ouverture (au plus toutes les 6 heures), puis
   une fois par jour en arrière-plan. Le planificateur d'Android (`JobScheduler`) s'en charge,
   réseau requis, et la vérification survit au redémarrage du téléphone. L'adresse de l'annonce
   est fixe : `https://ragoria.vercel.app/android/version.json`.
3. **Fermé par défaut.** Une annonce est ignorée si un seul de ces champs est invalide :
   - version mal formée, ou code de version qui n'est pas plus récent que celui installé ;
   - adresse ailleurs que sur `ragoria.vercel.app` ou l'espace public Vercel Blob du projet, ou en
     dehors de https ;
   - taille au-delà de 200 Mo ;
   - empreinte mal formée.

   Les redirections du téléchargement sont soumises à la même règle d'adresse.
4. **Téléchargement.** Il se fait dans le cache privé de l'application, sans permission de
   stockage. Un téléchargement coupé reprend où il s'était arrêté (en-tête `Range`), ce qui compte
   sur une connexion mobile instable. Le panneau indique la progression. On peut le masquer : le
   téléchargement continue et le panneau revient quand la mise à jour est prête. Sur données
   mobiles, le panneau conseille le Wi-Fi.
5. **Contrôles avant installation.** L'installation est refusée si l'une de ces vérifications
   échoue :
   - empreinte SHA-256 égale à celle de l'annonce ;
   - même paquet (`com.archivexa.ragoria`) ;
   - code de version égal à celui de l'annonce et plus récent que celui installé ;
   - certificat de signature égal à celui de l'application installée.

   Android refuse de toute façon une mise à jour signée par une autre clé. Le contrôle de la
   signature en amont permet de le dire clairement à l'utilisateur.
6. **Installation.** Elle passe par l'installateur d'Android (`PackageInstaller`).
   - La première fois, Android demande d'autoriser Ragoria à installer des applications
     (« Autoriser depuis cette source ») ; le panneau l'explique.
   - Ensuite, Android demande une confirmation, ou, à partir d'Android 12, peut installer sans
     confirmation quand Ragoria s'est déjà installée elle-même.
   - Après la mise à jour, un panneau « Ragoria est à jour » présente les nouveautés une seule
     fois.
7. **Notifications.**
   - Elles passent par un canal « Nouvelles versions » et arrivent une seule fois par version,
     avec les nouveautés.
   - La question est posée par un panneau d'explication, une seule fois, au deuxième lancement au
     plus tôt. Android 13 et suivants ajoutent ensuite leur propre demande.
   - Dans « À propos », un interrupteur permet de changer d'avis. Après un refus définitif, il
     ouvre les réglages d'Android.
8. **Écran « À propos ».** Il est natif et s'ouvre depuis « Mon compte » (pont `about()`, adresse
   `ragoria://a-propos`). Il réunit :
   - la version installée ;
   - l'état des mises à jour, avec un bouton « Rechercher une mise à jour » ;
   - l'interrupteur des notifications ;
   - le serveur relié ;
   - les logiciels libres inclus et leurs licences.

   Cela règle l'action restante de l'ADR-0051. Le pont `appInfo()` donne à la page la version et
   la mise à jour disponible.

## Alternatives écartées

- **Google Play.** Il impose un compte de développeur payant et la revue de chaque version.
  Il reste possible plus tard : la clé de signature est la même.
- **Ouvrir l'APK dans le navigateur.** Il faudrait télécharger dans le dossier public, que tout
  le monde peut lire, et l'installation ne pourrait pas reprendre après une coupure. Rien ne
  serait contrôlé avant l'installation.
- **Notifications « push » par un service externe (Firebase).** Ce serait une dépendance et un
  service tiers de plus, alors qu'une vérification quotidienne suffit pour des versions
  mensuelles.
- **Mise à jour obligatoire.** Elle n'est pas nécessaire tant que le serveur reste compatible avec
  les anciennes versions : le pont web teste chaque fonction avant de l'appeler.

## Conséquences

- Nouvelles permissions :
  - `REQUEST_INSTALL_PACKAGES`, avec l'accord explicite de l'utilisateur ;
  - `POST_NOTIFICATIONS` ;
  - `RECEIVE_BOOT_COMPLETED`, pour conserver la vérification quotidienne ;
  - `ACCESS_NETWORK_STATE`, pour le conseil Wi-Fi.
- Publier une version, c'est remplacer l'APK du site et `version.json`, dans le même déploiement.
  Les téléphones en 0.3.0 ou plus la proposent d'eux-mêmes. Les 0.1.0 et 0.2.0, qui n'ont pas
  cette fonction, se mettent à jour une dernière fois à la main.
- Tests : `AnnonceTest`, contrôles en Java pur des règles de l'annonce (adresses, tailles,
  empreinte, nouveautés). Le parcours Playwright vérifie la version et le lien « À propos » dans
  « Mon compte ». L'installation elle-même se vérifie sur un vrai téléphone : 0.3.0 installée,
  puis annonce d'une version supérieure.
