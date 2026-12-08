# ADR-0045 — Mode hébergé : Ragoria entier dans un seul conteneur

- Statut : **acceptée** (8 décembre 2026)
- Complète : ADR-0025 (mode Server), ADR-0033 (mode Desktop, lanceur des services embarqués),
  ADR-0037 (démonstration publique)

## Contexte

La démonstration publique tournait dans un GitHub Codespace, qui s'arrête après une période
d'inactivité. Le porteur du projet a ouvert un compte chez Altare (offre gratuite : 4 Gio de mémoire,
125 % de CPU, 15 Gio de disque, **une seule application**). D'après la documentation de l'hébergeur
(docs.altare.gg, pages « Docker Apps » et « App Hosting », lues le 8 décembre 2026) :

- une application « Image Docker » tire une image d'un registre (Docker Hub, ghcr.io, registre privé
  avec identifiant et jeton), en linux/amd64, sans construction ;
- un « dossier de données » choisi dans les réglages (exemple donné : `/data`) est conservé au
  redéploiement ; tout le reste est remplacé ;
- une application qui expose un port reçoit une adresse https `nom.go.altare.global` ; la variable
  `PORT` et les variables système `ALTARE_*` (dont `ALTARE_URL`) sont fournies ;
- le déploiement « GitHub » ne décrit que des environnements détectés (Python, Node…), pas de
  Dockerfile.

Le mode Server (compose : PostgreSQL, Qdrant, API, worker, Caddy, Ollama) demande plusieurs
conteneurs. Le lanceur du mode Desktop fait déjà tourner PostgreSQL, Qdrant, l'API et le worker dans
un seul processus, avec **un seul exemplaire des modèles en mémoire** partagé par l'API et le worker.

## Décision

1. Un **mode hébergé** (`urag_desktop/hosted.py`) réutilise ce lanceur en mode Server : comptes
   multiples, connexion par mot de passe, cookies `Secure`, écoute sur `0.0.0.0:$PORT`, interface web
   servie par l'API, aucune route Desktop.
2. Image unique `infrastructure/docker/hosted.Dockerfile` : PostgreSQL 16 (dépôt PGDG), Qdrant
   v1.15.4 (binaire de l'image officielle), environnement Python de production, interface web
   construite. Les modèles ONNX (≈ 1,2 Go, empreintes vérifiées) sont téléchargés au premier
   démarrage dans le dossier de données, pas embarqués dans l'image.
3. **Tout l'état est dans le dossier de données** (`URAG_DATA_DIR`, `/data` par défaut) : base,
   index, modèles, dépôts, sauvegardes avant migration, `profile.json` (clé maîtresse et mots de passe
   internes tirés au hasard, fichier 600). Un redéploiement conserve donc tout.
4. **Aucun secret dans l'image ni dans Git.** Le mot de passe du compte `admin` est donné par la
   variable chiffrée `URAG_ADMIN_PASSWORD` de l'hébergeur, exigée au premier démarrage seulement
   (12 caractères au moins), retirée de l'environnement avant le démarrage des services et jamais
   journalisée. Sans elle, le conteneur refuse de démarrer.
5. Le point d'entrée démarre en root pour donner le dossier de données au compte `urag`, puis
   abandonne tous ses droits (`setpriv`) ; PostgreSQL et Qdrant n'écoutent que sur 127.0.0.1.
   **Constaté chez Altare** (8 décembre 2026) : l'image y tourne en root dans un espace
   d'utilisateurs isolé où tout changement d'utilisateur est refusé (`setresgid failed: Operation
   not permitted`). Le point d'entrée garde alors l'identifiant donné par l'hébergeur et charge,
   pour les seuls binaires PostgreSQL, `pg-sans-root.so` (code du projet,
   `infrastructure/docker/pg-sans-root.c`) qui leur présente l'identifiant 0 comme « daemon »
   (PostgreSQL refuse de tourner sous l'identifiant 0). Aucun droit n'est gagné : vérifié en
   reproduisant la situation (`unshare --user --map-root-user`), les processus tournent sous un
   identifiant ordinaire de la machine.
6. L'image est construite et publiée par GitHub Actions (`image-hebergee.yml`) dans ghcr.io.
   **Décision du porteur du projet (8 décembre 2026) : image publique**, pour que l'hébergeur la
   tire sans identifiant. Le dépôt reste privé ; l'image contient le code Python et l'interface
   construite, jamais de secret (vérifié : tous les secrets sont tirés au premier démarrage dans
   le dossier de données). Revenir à une image privée : réglages du paquet sur GitHub, puis jeton
   `read:packages` dans les réglages du registre de l'hébergeur.
7. **Démonstration allégée** : sans reclassement par défaut (`URAG_RERANK_BACKEND=none`) et OCR
   Tesseract inclus dans l'image (RapidOCR télécharge ses modèles à l'exécution depuis un serveur
   tiers). Le reclassement reste celui du poste (Desktop) et du mode Server.
8. Le relais https de l'hébergeur étant le seul chemin vers le conteneur, l'adresse cliente
   transmise par lui est prise en compte (`URAG_FORWARDED_ALLOW_IPS`, `*` par défaut, réglable).

## Alternatives écartées

- **Compose ou plusieurs applications** : l'offre gratuite n'accepte qu'une application.
- **Déploiement « GitHub » de l'hébergeur** : pas de Dockerfile documenté ; PostgreSQL et Qdrant ne
  s'installent pas dans un environnement Python détecté.
- **Modèles dans l'image** : image de plus de 2 Go à chaque mise à jour du code ; le dossier de
  données les garde d'un déploiement à l'autre.
- **Mot de passe administrateur tiré au hasard et affiché dans les journaux** : les journaux de
  l'hébergeur ne sont pas un canal sûr pour un secret.
- **Image privée avec jeton GitHub** : une étape de plus au téléphone et un jeton à renouveler ;
  écartée par le porteur du projet, qui accepte que le code de l'image soit lisible.
- **Ollama dans le conteneur** : un modèle génératif sur CPU partagé serait très lent et consommerait
  la mémoire ; la démonstration utilise l'IA en ligne d'Archivexa (ADR-0035), désactivable.

## Conséquences

- Mesure du 8 décembre 2026, conteneur limité à 4 Gio et 1,25 CPU, 6 notes BCEAO, 3 questions
  posées deux fois : démarrage en 54 s (modèles déjà présents) ; indexation des 6 PDF en 32 s
  (2,65 Go au plus) ; recherche **0,1 s** médiane et 1,4 Go sans reclassement, contre **11,1 s** et
  2,4 Go avec (le nombre de fils ONNX n'y change rien : 13,4 s à 1 fil, 10,9 s à 2).
- Sans reclassement, l'ordre des passages est celui de la fusion RRF : qualité moindre que celle
  mesurée en phase 7 avec reclassement ; acceptable pour une démonstration, signalé aux visiteurs.
- Une seule instance : pas de haute disponibilité ; les sauvegardes avant migration restent dans le
  même dossier de données (une copie hors de l'hébergeur reste à organiser).
- La même image convient à tout hébergeur d'un conteneur unique avec un volume persistant.
