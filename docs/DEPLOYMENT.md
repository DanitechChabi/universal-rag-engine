# Déploiement — Universal RAG Engine

Statut : **mode Server livré en phase 7** (`infrastructure/`, ADR-0025, `docs/reports/PHASE7.md`) ;
mode Desktop à venir (phase 6). Ordre de réalisation : Server avant Desktop, voir ADR-0013.

---

## 1. Environnements

| Environnement | Usage | Particularités |
|---|---|---|
| Développement cloud (Claude Code) | écrire et tester le cœur | pas de GPU, pas de M-Files ; petits modèles sur CPU ; Docker à démarrer |
| Développement local | Daniel / développeurs | `docker compose up` de la pile de développement |
| Test / recette | validation des phases | serveur avec GPU (loué pour les tests de charge), coffre M-Files de test |
| Production client | installation sur site | Server ou Desktop ; **aucune dépendance obligatoire au cloud** |

Configuration par variables d'environnement (fichier `.env`, modèle dans
`.env.example`) ; aucun secret dans le dépôt.

---

## 2. Mode Server

### 2.1 Services (Docker Compose)

| Service | Image | Exposé | Rôle |
|---|---|---|---|
| `caddy` | Caddy 2.10 (`urag-web`) | **443** (réseau local) | HTTPS, sert le frontend, relaie `/api` seulement |
| `api` | `urag-api` | interne | FastAPI (uvicorn, plusieurs processus) |
| `worker` | `urag-worker` | interne | tâches : synchronisation, ingestion, OCR, embeddings, sauvegarde |
| `postgres` | PostgreSQL 16 | interne | données métier, fragments, file de tâches, audit |
| `qdrant` | Qdrant | interne (clé d'API) | vecteurs |
| `ollama` ou `vllm` | Ollama / vLLM | interne | génération locale (GPU) |
| `tika` (facultatif) | Apache Tika server 3.2 (`apache/tika`, Apache-2.0) | interne | formats anciens DOC, XLS, PPT, RTF ; activé par `URAG_TIKA_URL` ; sans lui, ces fichiers sont « exclus » avec la raison |

Pas de Redis ni de Celery (ADR-0003). Les modèles d'embedding et de reranking
tournent dans le `worker` (et l'`api` pour l'encodage des questions) via ONNX
Runtime, avec le GPU si disponible. L'OCR par défaut est **Tesseract** (ADR-0017) :
l'image du `worker` doit contenir les paquets système `tesseract-ocr`,
`tesseract-ocr-fra` et `tesseract-ocr-eng` (licence Apache-2.0). Sans eux, le
worker se replie sur RapidOCR, entièrement en Python.

### 2.2 Volumes et fichiers

| Volume | Contenu | Sauvegardé |
|---|---|---|
| `pgdata` | base PostgreSQL | oui (`pg_dump`) |
| `qdrant` | collections | oui (instantanés) — reconstructible depuis PostgreSQL |
| `models` | modèles téléchargés | non (re-téléchargeables ou fournis hors ligne) |
| `tmp` | fichiers temporaires d'extraction | non, purgé |
| `/etc/urag/master.key` | clé maîtresse des secrets | **à part**, hors des sauvegardes de la base |

### 2.3 Installation et mise à jour

Prérequis : Linux 64 bits (Ubuntu Server LTS conseillé), Docker et Docker Compose v2, 16 Go de
mémoire et 40 Go libres au moins ; pilote NVIDIA et NVIDIA Container Toolkit si GPU.

```bash
# 1. Images (construites, ou chargées depuis une archive pour un site hors ligne)
docker build -f infrastructure/docker/app.Dockerfile -t urag-app:latest .
docker build -f infrastructure/docker/web.Dockerfile -t urag-web:latest .
# 2. Installation (secrets, modèles vérifiés, base, migrations, organisation, HTTPS)
sudo infrastructure/scripts/install-server.sh --site rag.cabinet.local \
     --org-name "Cabinet Exemple" --org-slug cabinet --documents-dir /srv/documents
# 3. Contrôle de bout en bout (connexion, source, indexation, recherche)
python infrastructure/scripts/verify-install.py --url https://rag.cabinet.local \
     --login admin --password-file /var/lib/urag/premier-administrateur.txt
```

| Script (`infrastructure/scripts/`) | Rôle |
|---|---|
| `install-server.sh` | vérifications, secrets, `.env` (600), modèles, base, migrations, premier administrateur, démarrage, sauvegarde nocturne, test HTTPS ; relançable sans perte |
| `fetch-models.sh` | modèles ONNX à révision figée, empreintes SHA-256 ; `--from` pour un site hors ligne |
| `upgrade.sh` | sauvegarde vérifiée **obligatoire**, images (`--images archive.tar`), migrations, redémarrage, test de santé |
| `backup.sh`, `restore.sh`, `master-key.sh` | voir §4 |
| `verify-install.py` | essai de bout en bout par HTTPS |

- **Migrations explicites** (`install-server.sh`, `upgrade.sh`), jamais au démarrage de l'API :
  elles suivent toujours une sauvegarde vérifiée (ADR-0025).
- **Certificat** : par défaut, autorité interne du serveur ; installer
  `<données>/caddy/caddy/pki/authorities/local/root.crt` sur les postes (stratégie de groupe).
  Certificat de l'entreprise : `--tls-cert` et `--tls-key`.
- **Derrière un relais HTTPS existant** (relais de l'entreprise, GitHub Codespaces pour un essai :
  `docs/ESSAI-CODESPACES.md`) : `install-server.sh --behind-proxy` ; Caddy sert alors en HTTP
  simple, publié sur `127.0.0.1` seulement, et c'est le relais qui chiffre.
- **Dossiers de documents** : montés en lecture seule dans `/documents` ; ils doivent être
  lisibles par l'uid 10001 (`setfacl -R -m u:10001:rX /srv/documents`). Une source « fichiers
  locaux » se déclare sur `/documents/<sous-dossier>` : c'est le **seul** dossier autorisé
  (`URAG_LOCAL_FILES_ALLOWED_ROOTS=/documents` dans `compose.yml`) ; toute autre racine est refusée,
  pour qu'un administrateur documentaire ne puisse pas faire indexer les fichiers du serveur.
  Plusieurs organisations sur un même serveur : leur donner des sous-dossiers distincts et
  vérifier les racines déclarées (la règle est commune à l'installation).
- **Dépôts « Mes documents »** (ADR-0038) : `$URAG_DATA_DIR/depots`, monté en écriture dans `/depots`
  (`URAG_UPLOADS_DIR`), propriété de l'uid 10001, créé par `install-server.sh`. Jamais indexable
  par une source « fichiers locaux ». Compris dans la sauvegarde vérifiée (`depots.tar`) et restauré
  avec elle. La fonction reste fermée tant qu'un administrateur ne l'ouvre pas.
- **Bibliothèque publique** (ADR-0106) : `$URAG_DATA_DIR/bibliotheque`, monté dans `/bibliotheque`
  (`URAG_LIBRARY_DIR`), mêmes droits. Vide tant qu'un administrateur ne demande pas la bibliothèque ;
  40 Mo ensuite, téléchargés de `raw.githubusercontent.com` et contrôlés par leur empreinte. Hors de la
  sauvegarde, car tout se retélécharge : après une restauration, les fichiers sont redemandés avant toute
  lecture du dossier et aucun document ne quitte l'index. Sans cette variable, la bibliothèque n'existe pas.
- **Proxy d'entreprise** : `docker build --secret id=extra_ca,src=<autorité du proxy>` (le
  certificat ne reste pas dans l'image) ; images de base surchargeables (`--build-arg
  PYTHON_IMAGE=…`, `NODE_IMAGE`, `CADDY_IMAGE`) pour passer par un miroir.
- **Hors ligne** : `docker save` des images, `fetch-models.sh --from`, et `ollama pull` fait
  ailleurs puis copie du dossier `<données>/ollama`.

### 2.4 Dimensionnement

Configuration de référence du cahier des charges (section 4.2). Les limites de
concurrence (générations simultanées, tâches d'ingestion parallèles) sont des
paramètres ; le rapport de tests de charge fixera les valeurs par défaut.

**Client type retenu (décision Q6)** : 50 000 à 500 000 documents, dont 20 à 60 %
de scans. Ordres de grandeur, **premières mesures de la phase 2** ci-dessous :

| Élément | Hypothèse | Estimation pour 500 000 documents |
|---|---|---|
| Fragments | ≈ 20 par document | ≈ 10 millions |
| Vecteurs BGE-M3 (1024 dimensions) | 4 Ko par vecteur en clair | ≈ 40 Go ; ≈ 10 Go avec quantification int8 de Qdrant (à activer) |
| Texte des fragments + index plein texte | — | plusieurs dizaines de Go dans PostgreSQL |
| Pages à passer en OCR | 20 à 60 % des documents, ≈ 5 pages chacun | 0,5 à 1,5 million de pages |
| Durée de l'OCR initial | **2,6 s par page** mesurées (Tesseract, 300 dpi, 1 cœur) | ≈ 15 à 45 jours-cœur : 1 à 3 jours sur 16 cœurs |
| Embeddings | **6,4 passages par seconde** mesurés (ONNX int8, 4 cœurs) | ≈ 18 jours sur 4 cœurs pour 10 millions de fragments ; GPU ou plus de cœurs nécessaires |

Mesure de bout en bout (phase 2, corpus public de 83 documents dont 15 scans, CPU
4 cœurs) : **29 à 35 minutes**, OCR et embeddings compris, soit ≈ 2 fragments par
seconde (`docs/reports/PHASE2.md`).

Conséquences : quantification des vecteurs dans Qdrant dès la phase 1 ; un index
HNSW par organisation (ADR-0019) ; ingestion
par priorité (documents récents d'abord) pour rendre le logiciel utile avant la fin
de l'indexation initiale ; durée d'indexation annoncée au client à partir de la
mesure réelle.

**Capacité mesurée (phase 7, `docs/reports/PHASE7.md`)** : serveur de 4 cœurs et 16 Go sans GPU,
corpus de 92 documents : ≈ 20 recherches ou questions par minute, stable de 5 à 20
utilisateurs simultanés ; ≈ 4,5 s pour un utilisateur seul ; au-delà de la capacité, les
demandes attendent (60 s au plus) puis reçoivent « serveur occupé » (503). La limite est le
**reclassement sur CPU** (≈ 3 s pour 10 passages réels), pas la génération. Réglages :

| Paramètre | Défaut | Rôle |
|---|---|---|
| `URAG_API_WORKERS` | (mémoire visible en Go − 9) / 3, entre 1 et 4 | processus de l'API ; chacun charge l'encodeur et le reclassement (≈ 2,5 Go) |
| `URAG_ONNX_THREADS` | cœurs / processus de l'API | fils de calcul ONNX par processus |
| `URAG_OCR_THREADS` | cœurs utilisables (quota du conteneur compris), au plus 4 | pages d'un PDF scanné lues en même temps par l'OCR ; `1` = une à la fois |
| `URAG_OCR_RELECTURE` | `1` | pages que Tesseract lit mal relues par RapidOCR, une à la fois (ADR-0074) ; `0` pour couper |
| `URAG_SEARCH_CONCURRENCY` | 4 | recherches simultanées par processus ; les suivantes attendent sans connexion à la base |
| `URAG_SEARCH_QUEUE_TIMEOUT_S` | 60 | attente maximale avant le refus 503 |
| (démarrage) | — | les modèles sont préchargés avant que l'API ne se déclare prête (≈ 5 s) : la première question n'attend plus leur chargement (30,5 s → 3,7 s mesurés) |
| `URAG_RERANK_CANDIDATES` | 10 | passages reclassés (ADR-0021 : même qualité que 20, deux fois plus rapide) |
| « Réponses simultanées » d'un modèle (`max_concurrency`) | 2 ; écran « IA », colonne du tableau des modèles | générations simultanées **par processus de l'API** ; les suivantes attendent leur tour |

**Modèle de génération local** (ADR-0024) : télécharger `qwen2.5:14b` (GPU de 12 Go et plus)
ou `qwen2.5:7b` (8 Go) dans Ollama, puis le déclarer et le tester dans l'écran « IA » de
l'administration (`ollama pull qwen2.5:14b`).

**Génération sur GPU, mesurée sous charge** (Tesla T4, `docs/reports/CHARGE-GPU.md`) :

| Modèle | Seul : début / fin de réponse | Réponses par minute | Mémoire GPU |
|---|---|---|---|
| `qwen2.5:14b` | 5,5 s / 8 s | ≈ 6,5 à 9 | 10,7 Go (réglage 1) ; 16 Go sur deux cartes (réglage 4) |
| `qwen2.5:7b` | 2,8 s / 4,3 s | ≈ 12,5 à 15 | 5,4 Go (réglage 1) ; 6,7 Go (réglage 4) |

| Paramètre (`infrastructure/.env`) | Défaut | Rôle |
|---|---|---|
| `URAG_OLLAMA_NUM_PARALLEL` | 1 | réponses rédigées en même temps par Ollama. 1 : une par une (chaque personne en file ajoute ≈ 9 s avec le 14b, ≈ 4 s avec le 7b). 4 : chacun voit sa réponse commencer vite (7b : 4,8 s au lieu de 16 s à 4 utilisateurs) ; plus de mémoire GPU. Le modèle de l'installation suit automatiquement ce réglage (`URAG_CHAT_MAX_CONCURRENCY`, 2 si absent) ; pour un modèle déclaré dans l'écran « IA », porter ses « réponses simultanées » à la même valeur. |

Choix : 14b et réglage 1 pour une petite équipe (≈ 10 personnes) avec une carte de 16 Go ;
7b et réglage 4 jusqu'à ≈ 20 à 30 personnes ; au-delà, carte de 24 Go et plus ou deux cartes.
Après un changement : `docker compose up -d` (Ollama, l'API et le worker reprennent le réglage).

---

## 3. Mode Desktop

> Réalisé en phase 6 : voir [ADR-0033](DECISIONS/ADR-0033-application-desktop.md) et
> [DESKTOP.md](DESKTOP.md). Écarts avec ce plan initial : dossier de données
> `%LOCALAPPDATA%\app.ragoria.desktop\` ; Ollama détecté mais non installé silencieusement ;
> installateur NSIS non signé tant qu'aucun certificat n'est acquis.

### 3.1 Composition

```
Application Tauri (fenêtre, interface React)
 └─ démarre et surveille :
     ├─ urag-desktop-backend  (Python empaqueté : api + worker dans un seul processus)
     ├─ postgres              (binaires portables, données dans le profil utilisateur)
     ├─ qdrant                (binaire)
     └─ ollama                (installé silencieusement s'il est absent, ou fourni)
```

- Ports aléatoires sur `127.0.0.1` uniquement ; secret de démarrage partagé entre
  Tauri et le backend.
- Données dans `%LOCALAPPDATA%\UniversalRAG\` ; clé maîtresse protégée par DPAPI.
- Un profil local = une organisation + un utilisateur administrateur.
- API externes **désactivées** tant qu'elles ne sont pas configurées.

### 3.2 Installateur Windows

- Installateur MSI ou NSIS produit par Tauri, **signé** (certificat de signature de
  code requis avant toute diffusion commerciale).
- Taille estimée : 2 à 3 Go hors modèle de langage ; le modèle de langage est
  téléchargé au premier lancement ou fourni dans une édition hors ligne.
- Mises à jour : module de mise à jour de Tauri, paquets signés ; migrations de
  base au démarrage, sauvegarde automatique avant migration.
- Désinstallation : choix de conserver ou supprimer les données.
- Configuration minimale annoncée : Windows 11, **16 Go de mémoire**, 20 Go
  d'espace libre ; 8 Go possible en mode dégradé (génération externe ou très petit
  modèle).

---

## 4. Sauvegarde et restauration

| Élément | Méthode |
|---|---|
| PostgreSQL | `pg_dump` format personnalisé, compressé, empreinte SHA-256 |
| Qdrant | instantané de chaque collection (restauration en secondes ; reconstruction depuis PostgreSQL en dernier recours) |
| Configuration | `.env` **sans** ses lignes secrètes, `urag.env` |
| Clé maîtresse | **jamais** dans la sauvegarde : `master-key.sh export` (chiffrée par phrase de passe, PBKDF2 600 000 itérations), à conserver sur un autre support |
| Manifeste | date, révision du schéma, empreinte (tronquée) de la clé maîtresse, collections, `verified` |

```bash
sudo infrastructure/scripts/backup.sh [--dest /mnt/partage/urag] [--keep 14]
sudo infrastructure/scripts/master-key.sh export /media/cle-usb/urag-master.key.enc
sudo infrastructure/scripts/restore.sh prepare /var/lib/urag/backups/urag-20261126T021700Z
sudo infrastructure/scripts/restore.sh confirm /var/lib/urag/backups/urag-20261126T021700Z
```

- **Planifiée** chaque nuit à 2 h 17 par l'installation (`/etc/cron.d/urag-backup`, RPO 24 h) ;
- **À la demande** depuis l'administration (onglet « Sauvegardes ») : l'API dépose une demande,
  exécutée dans la minute par le serveur (`backup.sh --if-requested`, planifié chaque minute, sans
  effet sans demande ; `flock` empêche deux sauvegardes simultanées) ; historique et état visibles
  dans le même onglet ; chaque sauvegarde est journalisée dans l'audit (`backup.verified`,
  `backup.failed`) ;
  copier aussi les sauvegardes hors du serveur (`--dest` vers un partage ou un disque externe).
- **Vérification** : chaque sauvegarde est restaurée dans une base temporaire ; les nombres de
  lignes de 11 tables sont comparés ; elle n'est marquée `verified` (table `backups`) qu'ensuite.
- **Restauration en deux étapes** : `prepare` contrôle les empreintes et la clé maîtresse et
  affiche un résumé sans rien modifier ; `confirm`, dans l'heure, arrête les services, remplace
  base et index, applique les migrations et journalise `backup.restored`.
- **Serveur perdu** : nouvelle installation, `master-key.sh import`, puis `restore.sh`.
  Procédure **essayée** en phase 7 : serveur détruit, réinstallé et restauré en 20 s (petit corpus).

---

## 5. Licence

Fichier de licence signé par l'éditeur, vérifié **sur le serveur** sans connexion à Internet
(ADR-0029). Activation : administration, onglet « Licence », choix du fichier. Sans licence,
l'installation fonctionne sans limite et est signalée « non activée » ; une licence expirée est
signalée mais ne coupe jamais le service ; ses limites (utilisateurs actifs, sources) s'appliquent
aux ajouts.

Une licence active garde aussi l'IA en ligne d'Archivexa après l'essai (ADR-0140) : l'application la présente à la
passerelle à la place du jeton d'essai, sans réglage. Elle s'arrête à l'échéance, et reprend au renouvellement.

Côté éditeur (poste de l'éditeur, jamais un serveur client) :

```bash
# une seule fois : la clé privée reste HORS du dépôt, la clé publique est livrée avec le produit
python tools/licences_editeur.py cle --prive ~/secrets/urag-licences.pem \
    --publique core/src/urag_core/licence_editeur.pub
# puis recopier cette clé publique dans services/gateway/api/_lib/cles.js (CLE_EDITEUR) et publier la passerelle
# pour chaque client (nom d'organisation exact de l'installation)
python tools/licences_editeur.py emettre --prive ~/secrets/urag-licences.pem \
    --organisation "Cabinet Exemple" --type server --utilisateurs 30 --sources 5 \
    --expire 2027-12-31 --sortie licence-cabinet-exemple.json
```

---

## 6. Connexion par Google ou GitHub (facultative)

Désactivée par défaut (ADR-0031). Pour l'activer : déclarer une application chez le fournisseur
(Google Cloud : identifiant client OAuth « Application Web » ; GitHub : OAuth App), y renseigner
l'adresse de redirection affichée dans **Administration → Connexion**, puis saisir
l'identifiant et le secret dans ce même onglet. Conditions : le serveur doit joindre le
fournisseur sur Internet (sortie HTTPS de l'API) et être accessible aux utilisateurs à l'adresse
déclarée (`URAG_PUBLIC_URL` dans `urag.env` si elle diffère de celle reçue par le relais). Les
comptes restent créés par l'administrateur, avec l'adresse électronique utilisée chez le
fournisseur. Sur un site isolé, cette option est simplement laissée désactivée.

### 6.1 Google Drive (ADR-0032)

Le serveur doit joindre `oauth2.googleapis.com`, `www.googleapis.com` et `admin.googleapis.com`.

**Drive partagés d'une organisation (Google Workspace)**

1. Console Google Cloud : créer un projet, activer **Google Drive API** et **Admin SDK API**.
2. Créer un **compte de service** et une **clé JSON** (à conserver comme un secret).
3. Console d'administration Google (admin.google.com) → Sécurité → Accès et contrôle des données →
   Commandes des API → **Délégation au niveau du domaine** : ajouter l'identifiant client du compte de
   service avec les champs d'application :
   `https://www.googleapis.com/auth/drive.readonly`,
   `https://www.googleapis.com/auth/admin.directory.user.readonly`,
   `https://www.googleapis.com/auth/admin.directory.group.readonly`,
   `https://www.googleapis.com/auth/admin.directory.group.member.readonly`.
4. Ragoria → Sources → **Ajouter un Google Drive** : adresse d'un administrateur Google (compte
   délégué), fichier de clé JSON, identifiants des Drive partagés (fin de leur adresse).
5. Après la première synchronisation : Administration → Comptes liés, confirmer les
   correspondances proposées (par adresse électronique).

**Drive personnels des utilisateurs**

1. Même application Google que la connexion externe (§6) : activer **Google Drive API**, ajouter le
   champ d'application `drive.readonly` à l'écran de consentement et l'adresse de redirection
   `…/api/v1/me/google-drive/callback` (affichée dans l'onglet Connexion Google / GitHub).
2. Tant que Google n'a pas validé l'application (portée « restreinte »), déclarer les comptes autorisés
   comme comptes de test (100 au plus).
3. Administration → Connexion → Google : cocher **Autoriser chaque utilisateur à connecter son
   Google Drive personnel**. Chacun le connecte ensuite depuis « Paramètres ».

Les sources Google Drive se synchronisent seules (journal des changements toutes les 15 min, contrôle
complet quotidien).

### 6.2 Connecteurs en un clic (ADR-0071)

Chaque organisation peut déclarer ses applications dans Administration → Connexion. Pour fournir une
application à toutes les organisations de l'installation, renseignez dans `urag.env` (jamais dans le
dépôt) :

| Variable | Service |
|---|---|
| `URAG_CONNECT_NOTION_CLIENT_ID`, `URAG_CONNECT_NOTION_CLIENT_SECRET` | intégration publique Notion |
| `URAG_CONNECT_MICROSOFT365_CLIENT_ID`, `URAG_CONNECT_MICROSOFT365_CLIENT_SECRET` | application Entra multilocataire |
| `URAG_CONNECT_GOOGLE_DRIVE_CLIENT_ID`, `URAG_CONNECT_GOOGLE_DRIVE_CLIENT_SECRET` | client OAuth Google « Application Web » |

Adresse de retour à déclarer chez chaque service : `<URAG_PUBLIC_URL>/api/v1/sources/connect/<service>/callback`
(`notion`, `microsoft365`, `google_drive`). Le serveur doit joindre `api.notion.com`,
`login.microsoftonline.com`, `graph.microsoft.com`, `oauth2.googleapis.com` et
`openidconnect.googleapis.com` selon les services utilisés. Non proposé dans l'application de bureau.

### 6.3 Courriels automatiques (ADR-0075)

Chaque organisation règle son serveur dans **Administration → Connexion → Courriels
automatiques**. Un serveur commun à l'installation peut aussi être déclaré dans `urag.env` :
`URAG_SMTP_HOST`, `URAG_SMTP_PORT` (587), `URAG_SMTP_SECURITY` (`starttls`, `ssl` ou `none`),
`URAG_SMTP_USERNAME`, `URAG_SMTP_PASSWORD`, `URAG_SMTP_FROM`, `URAG_SMTP_FROM_NAME`, et la durée
du lien de bienvenue `URAG_WELCOME_LINK_TTL_HOURS` (72). L'API doit joindre le serveur SMTP (sortie
sur le port choisi). `URAG_PUBLIC_URL` sert à construire les liens envoyés. Aucun courriel dans
l'application de bureau.

---

## 7. Supervision

- **Santé** : `GET /api/v1/admin/health` (PostgreSQL, Qdrant) ; sondes Docker de l'API et du
  worker (fichier daté à chaque tour ; une tâche peut durer jusqu'à 15 min).
- **Journaux JSON** (API, worker, Caddy), sans contenu documentaire, question ni secret ; requêtes
  journalisées par modèle de route, sans paramètres ; rotation (5 × 20 Mo par service).
- **Métriques Prometheus** sur `http://api:8000/metrics`, **réseau interne seulement** (jamais
  relayé par Caddy) : requêtes et durées par route, et agrégats lus en base par `urag_metrics()`
  (documents par état, fragments, tâches, plus ancienne tâche en attente, jetons sur 24 h par
  localisation, échecs de connexion sur une heure).
- CPU, mémoire, disque et GPU : exportateurs standards du client (node_exporter, exportateur
  NVIDIA DCGM) ; Grafana facultatif.
