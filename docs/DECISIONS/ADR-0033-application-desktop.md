# ADR-0033 — Application Desktop (Windows) : Tauri + lanceur Python des services embarqués

- Statut : **acceptée** (phase 6, décembre 2026)
- Références : cahier des charges §4.1, `docs/DEPLOYMENT.md` §3, ADR-0004 (même socle de
  données), ADR-0013 (Server avant Desktop), ADR-0017 (OCR), ADR-0018/0021 (modèles ONNX)

## Contexte

Le mode Desktop doit fonctionner sur un poste Windows 11 sans installation manuelle ni
Docker, avec exactement le même code et la même sécurité que le mode Server (PostgreSQL +
RLS, Qdrant). Il doit offrir ce qu'on attend d'une application de bureau : une seule
instance, icône dans la zone de notification, fenêtre qui retient sa position, démarrage
avec Windows au choix, notifications, sélection de dossiers native, mises à jour, journal
consultable, arrêt propre.

## Décision

### Processus

```
Ragoria.exe (Tauri 2, Rust)                 fenêtre, zone de notification, menus
 └─ python -m urag_desktop serve            lanceur (Python embarqué)
     ├─ postgres  (pg_ctl, port aléatoire, 127.0.0.1, authentification scram-sha-256)
     ├─ qdrant    (port aléatoire, 127.0.0.1, clé d'API aléatoire)
     ├─ API       (uvicorn dans le processus du lanceur, sert aussi l'interface web)
     └─ worker    (fil du même processus)
```

- **Lanceur Python** (`services/desktop`, paquet `urag_desktop`) : seul responsable des
  services. Il écrit sur sa sortie standard des événements JSON (une ligne chacun :
  `progress`, `ready`, `error`) que Tauri affiche sur l'écran de démarrage. Il s'arrête
  proprement (worker, API, Qdrant, `pg_ctl stop -m fast`) quand son entrée standard se
  ferme : la fermeture de Tauri, même brutale, arrête donc tous les services.
- **Tauri** ne connaît que le lanceur. Il fabrique le **secret de démarrage** (32 octets
  aléatoires, transmis par variable d'environnement, jamais en argument visible dans la
  liste des processus) et l'utilise pour ouvrir la session locale.

### Données et secrets

- Dossier de données : `%LOCALAPPDATA%\app.ragoria.desktop\` (le désinstallateur propose de le
  supprimer : case « supprimer les données de l'application », décochée par défaut) (`pgdata`, `qdrant`, `models`, `logs`,
  `backups`, `tmp`, `profile.json`).
- `profile.json` contient les secrets du profil (clé maîtresse, mots de passe PostgreSQL,
  clé d'API Qdrant), **chiffrés par DPAPI** (portée utilisateur Windows) ; hors Windows
  (tests, développement) le fichier est en mode 600. Aucun mot de passe par défaut, aucun
  secret dans le dépôt.
- Les ports sont choisis au hasard à chaque démarrage et n'écoutent que sur `127.0.0.1`.
  PostgreSQL exige un mot de passe (scram) et Qdrant une clé : un autre compte Windows du
  même poste ne peut pas lire la base par le port local.

### Premier démarrage

1. `initdb` (superutilisateur `postgres`, mot de passe aléatoire, `--auth=scram-sha-256`,
   UTF-8, locale neutre `C`).
2. Base `urag`, migrations Alembic (les mêmes qu'en Server), mot de passe de `urag_app`.
3. Une organisation « Mon espace », un espace « Mes documents » ouvert à l'administrateur, et un
   administrateur local `admin` (mot de passe
   aléatoire jamais affiché : la session s'ouvre par le secret de démarrage, voir plus bas).
4. Téléchargement des modèles ONNX (révisions figées, empreintes SHA-256 vérifiées, reprise
   possible) avec progression affichée ; l'application est utilisable dès la fin.

Aux démarrages suivants : **sauvegarde automatique** (`pg_dump -Fc`, 3 dernières gardées)
avant toute migration en attente, puis migrations.

### Ouverture de session locale

Un profil local = une organisation + un administrateur (DEPLOYMENT §3.1). Le compte
Windows est la frontière de sécurité. Tauri appelle `POST /api/v1/desktop/handoff` avec
le secret de démarrage (en-tête), reçoit un code à usage unique valable 60 s, puis ouvre
`/api/v1/desktop/session?code=…` qui pose les cookies de session habituels. Ces routes
n'existent que si l'API est lancée en mode Desktop avec un secret ; la comparaison est à
temps constant ; chaque ouverture est inscrite au journal d'audit.

### Interface

L'API sert la version construite de l'interface web (`apps/web/dist`) avec la même
politique de sécurité du contenu que Caddy en Server. Dans la fenêtre Tauri, l'interface
détecte Tauri et active : bouton « Ouvrir ma session » sur l'écran de connexion,
« Parcourir… » (sélecteur de dossier natif) pour les sources de fichiers locaux. Les
commandes Tauri accessibles à la page sont limitées à une liste fermée
(`open_session`, `pick_folder`, `open_data_dir`, `open_logs`) et à l'origine
`http://127.0.0.1`.

### Fonctions de bureau (Tauri 2, greffons officiels)

single-instance (refocalise la fenêtre existante), tray (Ouvrir, Dossier des données,
Journal, Démarrer avec Windows, Rechercher des mises à jour, Quitter), window-state,
dialog, opener (liens externes dans le navigateur), notification, autostart, updater.
Fermer la fenêtre la masque dans la zone de notification (indiqué la première fois).

### OCR, modèle de langage

- OCR : `rapidocr` (aucun binaire Tesseract à installer, ADR-0017).
- Génération : Ollama s'il est installé sur le poste (détecté sur `127.0.0.1:11434`),
  sinon un fournisseur externe configuré par l'administrateur (désactivé par défaut,
  comme en Server). L'installation silencieuse d'Ollama n'est **pas** faite : elle
  dépend d'options d'installateur non documentées officiellement ; l'interface donne le
  lien de téléchargement officiel.

### Empaquetage (CI `desktop.yml`, `windows-latest`)

- Python 3.12 autonome (python-build-standalone, installé par `uv python install`) et les
  paquets du dépôt installés dedans → `resources/backend/python`.
- PostgreSQL 16 : binaires Windows d'EDB (`bin`, `lib`, `share` seulement) →
  `resources/backend/pgsql`.
- Qdrant (même version qu'en Server) : binaire Windows officiel → `resources/backend/qdrant`.
- Interface web construite → `resources/backend/web`.
- Installateur NSIS (par utilisateur, sans droits d'administrateur), en français.
- Test de fumée dans la CI : l'exécutable du lanceur démarre tous les services sur le
  runner Windows, l'API répond, l'ouverture de session fonctionne, l'arrêt est propre.

### Google Drive personnel en Desktop

Google n'autorise pas la connexion dans une fenêtre intégrée. Parcours prévu par sa documentation
pour les applications installées (« OAuth 2.0 for iOS & Desktop Apps », méthode « Loopback IP
address ») : client « Application de bureau », PKCE S256, page de Google ouverte dans le navigateur
du système, retour sur `http://127.0.0.1:<port de l'API>` sans chemin. Le navigateur n'ayant pas la
session Ragoria, l'état du parcours est gardé côté serveur (aléa de 32 octets, usage unique,
10 minutes) ; seul un état en attente est traité sur « / ». La suite (échange du code, source
« Google Drive » personnelle, correspondance de compte) est le code commun du mode Server.

## Alternatives écartées

- **Electron** : 100 à 150 Mo de plus, moteur Chromium à maintenir ; Tauri utilise WebView2
  déjà présent sur Windows 11.
- **PyInstaller pour le backend** : faux positifs fréquents des antivirus sur les
  exécutables non signés, extraction à chaque lancement ; Python autonome + paquets est
  plus transparent.
- **Service Windows** : exige des droits d'administrateur à l'installation ; inutile pour un
  usage par un seul utilisateur.
- **Mot de passe local demandé à chaque ouverture** : redondant avec la session Windows ;
  reste possible plus tard (option de verrouillage).

## Limites assumées

- **Installateur non signé** tant qu'aucun certificat de signature de code n'est acquis :
  Windows SmartScreen affichera un avertissement (« Informations complémentaires » →
  « Exécuter quand même »). La signature s'ajoute dans la CI sans changer le reste.
- **Mises à jour** : le greffon est en place ; elles ne s'activent qu'une fois la clé de
  signature des mises à jour Tauri (gratuite, distincte du certificat) créée par
  l'éditeur et rangée dans les secrets GitHub (`docs/DESKTOP.md`).
- Vérification finale sur un Windows 11 vierge à faire par l'éditeur : la CI exécute un
  test de fumée sur Windows Server (runner GitHub), pas une installation interactive.

## Conséquences

Un seul code applicatif pour Server et Desktop ; installateur ≈ 250 Mo (hors modèles,
≈ 1,1 Go téléchargés au premier lancement) ; le lanceur est testé sous Linux (mêmes
binaires PostgreSQL 16) dans la suite habituelle et sous Windows dans la CI.
