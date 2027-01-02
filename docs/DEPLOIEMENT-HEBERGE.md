# Mode hébergé : Ragoria dans un seul conteneur (ADR-0045)

Pour un hébergeur qui n'accepte qu'une application, par exemple l'offre gratuite d'Altare
(4 Gio de mémoire, 125 % de CPU, 15 Gio de disque). Tout se fait depuis un téléphone.

## Ce que contient l'image

`ghcr.io/danitechchabi/ragoria-heberge:latest` (publique), construite par GitHub Actions
(`.github/workflows/image-hebergee.yml`) à chaque modification du code :

- PostgreSQL 16 et Qdrant, qui n'écoutent que dans le conteneur ;
- l'API, le worker et l'interface web, sur un seul port (`PORT`, 8080 par défaut) ;
- au premier démarrage, téléchargement des modèles d'analyse (≈ 1,3 Go, empreintes vérifiées).

Tout l'état (base, index, modèles, documents déposés, secrets internes) est dans le dossier de
données `/data`, conservé d'un déploiement à l'autre.

## Mise en place sur Altare (au téléphone)

### 1. Image publique (une seule fois)

L'image est publique (ADR-0045) : Altare la tire sans identifiant. Si elle ne l'est pas encore :
https://github.com/users/DanitechChabi/packages/container/ragoria-heberge/settings → « Danger
Zone » → « Change visibility » → Public. Le dépôt de code reste privé.

### 2. Créer l'application

1. Altare → Créer une app → onglet **Image Docker**.
2. Image : `ghcr.io/danitechchabi/ragoria-heberge:latest`
3. Laisser **Registre privé** désactivé, puis « Vérifier ».
4. Région : la plus proche de vos utilisateurs (pour l'Afrique de l'Ouest, une région d'Europe
   répond plus vite que Singapour).
5. « Continuer », puis aux étapes suivantes :
   - **Nom** : `ragoria` (l'adresse sera `ragoria.go.altare.global`, ou avec un suffixe si le nom est pris) ;
   - **Port** : `8080` ;
   - **Dossier de données** (Data folder) : `/data` — indispensable, sinon tout est perdu au
     redéploiement ;
   - **Variables** : `URAG_ADMIN_PASSWORD` = un mot de passe de 12 caractères au moins, choisi par
     vous. C'est celui du compte `admin`. Il ne sert qu'au premier démarrage ; changez-le ensuite
     dans « Paramètres » si vous le souhaitez ;
   - **Health check path** (s'il est demandé) : `/api/v1/admin/health`.
6. Déployer. Le premier démarrage prend quelques minutes (téléchargement des modèles) ; la console
   d'Altare affiche l'avancement.

### 3. Première connexion

1. Ouvrir l'adresse https de l'application.
2. Se connecter avec `admin` et le mot de passe choisi.
3. Administration → Intelligence artificielle : l'IA en ligne d'Archivexa est activée par défaut (ADR-0035) ; vérifier
   l'état affiché.
4. Ajouter des documents : « Mes documents » (dépôt depuis le téléphone) une fois ouvert dans
   Administration, ou une source Google Drive. Une source « fichiers locaux » sur `/data/documents`
   n'est visible qu'une fois réglée pour hériter des droits de son espace (fermé par défaut).

### Mises à jour

Chaque modification du code publie une nouvelle image `latest`. Dans Altare, redéployer l'application
(ou activer « Update automatically », vérification toutes les 15 minutes). Le schéma de la base est
mis à jour au démarrage, après une sauvegarde automatique dans `/data/backups`.

### Démonstration publique (ADR-0077)

Pour que le formulaire « Essayer Ragoria » du site ouvre des comptes sur ce serveur :

1. Ouvrir https://ragoria.vercel.app/api/demo-cle : la page affiche une ligne
   `URAG_DEMO_SITE_KEY=…`. Cette clé est publique : elle ne sert qu'à vérifier les signatures du site.
2. Altare → l'application → variables : ajouter `URAG_DEMO_SITE_KEY` avec cette valeur.
   Redéployer. Les comptes ouverts par le site sont reconnus d'eux-mêmes ; `URAG_DEMO=true` n'est utile que
   pour griser aussi les fonctions des autres comptes non administrateurs du serveur.

Au démarrage, la console d'Altare affiche « Démonstration publique : compte « site-demo » prêt ». Le
compte est remis en état à chaque démarrage. Rien à régler dans Vercel.

**Ce que voit un visiteur** (ADR-0106) : la bibliothèque publique, 21 textes officiels ou sous licence libre, téléchargée au
premier démarrage (40 Mo, dans `/data/bibliotheque`), et ses propres dépôts. **Aucun autre espace ne lui est ouvert** : vos
dossiers et vos sources restent à ceux que vous avez autorisés. Pour montrer un espace aux visiteurs, ajoutez vous-même le groupe
« Démonstration » dans Espaces, après avoir vérifié que tout ce qu'il contient est public. Pour retirer la bibliothèque : Mes
documents → « Retirer la bibliothèque publique » ; elle ne revient pas au démarrage suivant.

**Visiter l'administration** (ADR-0115) : dans son menu, chaque visiteur peut ouvrir les écrans de gestion avec une entreprise
fictive, à l'adresse `/visite`. Aucune donnée du serveur n'y apparaît et aucun geste n'est enregistré. Rien à régler.

La bibliothèque est livrée déjà calculée (ADR-0108) : elle est prête peu après le premier démarrage, sans occuper le processeur.

Ancienne méthode, encore acceptée : même mot de passe dans `URAG_DEMO_SERVICE_PASSWORD` (Altare) et
`RAGORIA_DEMO_SERVICE_PASSWORD` (Vercel). Ce mot de passe ne doit jamais être collé dans une
conversation ni dans le dépôt.

### Si l'application s'arrête toute seule

Un hébergeur arrête une application qui dépasse sa mémoire ou son disque, sans lui laisser le temps d'écrire. Relancez-la depuis
la console de l'hébergeur (Altare : bouton « Start »). Au démarrage, une ligne `arrêt brutal la dernière fois` donne le dernier
état connu : `heure`, `memoire_mo` sur `memoire_limite_mo`, `disque_libre_mo`.

- Mémoire proche de la limite : donner plus de mémoire à l'application.
- Disque libre proche de zéro : agrandir le disque ou supprimer d'anciennes sauvegardes dans `/data/backups`.
- Ni l'un ni l'autre : la cause est du côté de l'hébergeur ou dans les lignes qui précèdent.

### Connecteurs en un clic (ADR-0071)

Pour que Notion, Microsoft 365 ou Google Drive se relient d'un clic sur la démonstration :

1. **Adresse publique** : les services renvoient vers l'adresse de retour, qui doit être celle que
   l'on utilise. Avec le relais `ragoria-demo.vercel.app` (ADR-0053), ajouter dans Altare la variable
   `URAG_PUBLIC_URL=https://ragoria-demo.vercel.app`, puis redéployer. Administration → Connexion
   signale l'écart s'il reste.
2. **Applications** : les créer chez chaque service avec l'adresse de retour affichée dans
   Administration → Connexion (`…/api/v1/sources/connect/<service>/callback`), puis y saisir
   l'identifiant et le secret (GUIDE-ADMINISTRATEUR §11.4). Jamais de secret dans une conversation
   ni dans le dépôt.
3. **Application Android** : la connexion par lien se fait dans Chrome (le retour depuis la page du
   service n'arrive pas dans l'application). La page Connecteurs de l'application le rappelle.

Comptes nécessaires : Notion accepte un espace de travail gratuit. Microsoft 365 demande un
administrateur d'un locataire professionnel. Google Drive en un clic demande un administrateur
Google Workspace ; avec un simple compte Gmail, utiliser « Mon Google Drive » (Paramètres).

## Variables reconnues

| Variable | Rôle | Défaut |
|---|---|---|
| `URAG_ADMIN_PASSWORD` | mot de passe du compte `admin`, premier démarrage seulement | (obligatoire) |
| `PORT` | port d'écoute | `8080` |
| `URAG_DATA_DIR` | dossier conservé | `/data` |
| `URAG_ORG_NAME` | nom de l'organisation créée au premier démarrage | `Ragoria` |
| `URAG_PUBLIC_URL` | adresse publique https (sinon `ALTARE_URL`) ; avec le relais, `https://ragoria-demo.vercel.app` | — |
| `URAG_CONNECT_NOTION_CLIENT_ID`, `…_SECRET` (et `MICROSOFT365`, `GOOGLE_DRIVE`) | applications des connecteurs en un clic pour toute l'installation (facultatif : l'administrateur peut les saisir dans Administration → Connexion) | — |
| `URAG_SHARE_SITE` | page de lecture des sites partagés par un lien (ADR-0101) ; vide : partage éteint | `https://ragoria-partage.vercel.app` |
| `URAG_ASSISTANCE` | onglet Assistance : écrire à l'équipe Ragoria, et partager l'état technique avec l'accord de l'administrateur (ADR-0136) ; `0` : retiré | `1` |
| `URAG_RERANK_BACKEND` | reclassement des passages (`onnx`) : 11 s par recherche sur 1,25 CPU | `none` |
| `URAG_OCR_ENGINE` | OCR des pages scannées | `tesseract` |
| `URAG_OCR_THREADS` | pages scannées lues en même temps (selon le quota de CPU, au plus 4) | automatique |
| `URAG_OCR_RELECTURE` | relecture par RapidOCR des pages que Tesseract lit mal (`0` pour couper, ADR-0074) | `1` |
| `URAG_DEMO` | démonstration publique : sources, renommage, sauvegardes et licence grisés pour les comptes non administrateurs (ADR-0047) | `false` |
| `URAG_DEMO_SITE_KEY` | démonstration publique : clé publique du site (https://ragoria.vercel.app/api/demo-cle) ; le site se connecte au compte de service par signature, sans mot de passe (ADR-0077) | — |
| `URAG_DEMO_SERVICE_PASSWORD` | démonstration publique : mot de passe du compte de service `site-demo` (24 caractères au moins), le même que `RAGORIA_DEMO_SERVICE_PASSWORD` dans Vercel ; compte, verrou, groupe « Démonstration » et accès remis en état à chaque démarrage (ADR-0077) | — |
| `URAG_LIBRARY_DIR` | dossier de la bibliothèque publique (ADR-0106) | `/data/bibliotheque` |
| `URAG_FORWARDED_ALLOW_IPS` | relais dont l'adresse cliente transmise est crue | `*` |

## Mesures (4 Gio, 1,25 CPU, comme l'offre gratuite d'Altare)

| | |
|---|---|
| Démarrage (modèles déjà téléchargés) | 54 s |
| Indexation de 6 notes BCEAO | 32 s, 2,65 Go au plus |
| Lecture des 21 documents de la bibliothèque, tableaux compris (ADR-0116) | 137 s, 2,3 Go au plus |
| Recherche, sans reclassement (défaut) | 0,1 s, 1,4 Go |
| Recherche, avec reclassement | 11,1 s, 2,4 Go |

## Limites

- Démonstration allégée : pas de reclassement des passages (gardé dans l'application de bureau et
  le mode Server).

- Une seule instance : pendant un redéploiement, l'application est indisponible une à deux minutes.
- Les sauvegardes restent dans le même dossier de données : en garder une copie ailleurs reste à
  organiser.
- Pas de modèle génératif local dans le conteneur : les réponses passent par l'IA en ligne
  d'Archivexa (désactivable dans Administration → Intelligence artificielle ; sans elle, la recherche fonctionne mais
  l'assistant ne rédige pas de réponse).
