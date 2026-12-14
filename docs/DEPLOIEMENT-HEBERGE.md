# Mode hébergé : Ragoria dans un seul conteneur (ADR-0045)

Pour un hébergeur qui n'accepte qu'une application, par exemple l'offre gratuite d'Altare
(4 Gio de mémoire, 125 % de CPU, 15 Gio de disque). Tout se fait depuis un téléphone.

## Ce que contient l'image

`ghcr.io/danitechchabi/ragoria-heberge:latest` (publique), construite par GitHub Actions
(`.github/workflows/image-hebergee.yml`) à chaque modification du code :

- PostgreSQL 16 et Qdrant, qui n'écoutent que dans le conteneur ;
- l'API, le worker et l'interface web, sur un seul port (`PORT`, 8080 par défaut) ;
- au premier démarrage, téléchargement des modèles d'analyse (≈ 1,2 Go, empreintes vérifiées).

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

## Variables reconnues

| Variable | Rôle | Défaut |
|---|---|---|
| `URAG_ADMIN_PASSWORD` | mot de passe du compte `admin`, premier démarrage seulement | (obligatoire) |
| `PORT` | port d'écoute | `8080` |
| `URAG_DATA_DIR` | dossier conservé | `/data` |
| `URAG_ORG_NAME` | nom de l'organisation créée au premier démarrage | `Ragoria` |
| `URAG_PUBLIC_URL` | adresse publique https (sinon `ALTARE_URL`) | — |
| `URAG_RERANK_BACKEND` | reclassement des passages (`onnx`) : 11 s par recherche sur 1,25 CPU | `none` |
| `URAG_OCR_ENGINE` | OCR des pages scannées | `tesseract` |
| `URAG_OCR_THREADS` | pages scannées lues en même temps (selon le quota de CPU, au plus 4) | automatique |
| `URAG_OCR_RELECTURE` | relecture par RapidOCR des pages que Tesseract lit mal (`0` pour couper, ADR-0074) | `1` |
| `URAG_DEMO` | démonstration publique : sources, renommage, sauvegardes et licence grisés pour les comptes non administrateurs (ADR-0047) | `false` |
| `URAG_FORWARDED_ALLOW_IPS` | relais dont l'adresse cliente transmise est crue | `*` |

## Mesures (4 Gio, 1,25 CPU, comme l'offre gratuite d'Altare)

| | |
|---|---|
| Démarrage (modèles déjà téléchargés) | 54 s |
| Indexation de 6 notes BCEAO | 32 s, 2,65 Go au plus |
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
