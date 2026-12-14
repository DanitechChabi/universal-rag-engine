# Connecteurs — Universal RAG Engine

Statut : **contrat de phase 0**. Aucun connecteur n'est implémenté. Le connecteur
M-Files ne sera déclaré opérationnel qu'après des tests sur un vrai coffre
(directive 27.5).

---

## 1. Principe

- Un connecteur sait **parler à une source** : se connecter, lister, lire le contenu,
  lire les droits, détecter les changements. Il ne sait **rien** de la RAG
  (découpage, embeddings, recherche).
- Le cœur (`urag-core`) ne connaît que l'interface commune, dans le paquet
  `urag-connectors-base`. Les connecteurs concrets sont des paquets séparés,
  découverts par un **registre** (points d'entrée Python `urag.connectors`).
  Ajouter une source = installer un paquet, sans modifier le cœur.
- Tout est **normalisé** dans des types communs avant d'entrer dans le cœur.

---

## 2. Interface commune

Correspondance avec la section 5.2 du cahier des charges :

| Opération demandée | Méthode |
|---|---|
| Tester la connexion | `test_connection()` |
| S'authentifier | `open()` |
| Explorer les ressources | `browse(container)` |
| Lister les documents | `list_documents(scope)` |
| Lire les métadonnées | inclus dans `SourceDocument` |
| Télécharger le contenu autorisé | `fetch_content(ref, dest)` |
| Récupérer les permissions | `get_access(refs)` + `list_principals()` |
| Documents modifiés / supprimés, synchroniser | `list_changes(cursor)` |
| Gérer les erreurs | exceptions typées (§2.3) |
| Fermer proprement | `close()` (gestionnaire de contexte) |
| *(en plus)* Revérifier les droits d'un utilisateur au moment de la question | `check_access(principal, refs)` — optionnel |

### 2.1 Types normalisés (extrait)

```python
@dataclass(frozen=True)
class DocumentRef:
    external_id: str           # identifiant stable dans la source
    version: str | None        # version telle que connue de la source

@dataclass(frozen=True)
class SourceDocument:
    ref: DocumentRef
    title: str
    filename: str | None
    extension: str | None
    mime_type: str | None
    size_bytes: int | None
    created_at: datetime | None
    modified_at: datetime | None
    author: str | None
    doc_class: str | None
    location: str | None       # chemin, vue, dossier…
    metadata: dict[str, JsonValue]          # métier normalisé (clés convenues)
    source_metadata: dict[str, JsonValue]   # brut, propre à la source
    content_hash: str | None   # si la source le fournit (sinon calculé à l'ingestion)

@dataclass(frozen=True)
class AccessEntry:
    principal: ExternalPrincipalRef | Literal["space"]   # "space" : membres de l'espace
    allow: bool                                          # False = refus explicite

@dataclass(frozen=True)
class DocumentAccess:
    ref: DocumentRef
    entries: tuple[AccessEntry, ...]
    complete: bool             # False ⇒ document traité comme invisible (fermé par défaut)
    reason: str | None         # pourquoi incomplet (affiché dans le rapport d'erreurs)
    raw: dict[str, JsonValue]  # instantané brut pour l'audit

@dataclass(frozen=True)
class Change:
    kind: Literal["upsert", "delete", "access_changed"]
    ref: DocumentRef
    document: SourceDocument | None
```

### 2.2 Interface

```python
class Connector(Protocol):
    kind: ClassVar[str]                       # "local_files", "mfiles"…
    capabilities: ClassVar[Capabilities]      # incremental, access, late_check, browse

    def __init__(self, config: SourceConfig, secrets: SecretView, log: Logger) -> None: ...
    def open(self) -> None: ...
    def close(self) -> None: ...
    def test_connection(self) -> ConnectionReport: ...

    def browse(self, container: str | None = None) -> list[BrowseItem]: ...
    def list_documents(self, scope: Scope) -> Iterator[SourceDocument]: ...
    def list_changes(self, cursor: SyncCursor | None, scope: Scope) -> ChangeBatch: ...
    def fetch_content(self, ref: DocumentRef, dest: Path) -> FetchedFile: ...

    def list_principals(self) -> PrincipalSnapshot: ...      # utilisateurs, groupes, appartenances
    def get_access(self, refs: Sequence[DocumentRef]) -> list[DocumentAccess]: ...
    def check_access(self, principal: ExternalPrincipalRef,
                     refs: Sequence[DocumentRef]) -> dict[DocumentRef, bool]: ...  # si late_check
```

`ChangeBatch` contient les changements **et** le nouveau curseur. Le curseur n'est
enregistré qu'après le traitement complet du lot, dans la même transaction : une
synchronisation interrompue reprend au dernier lot terminé (scénario de recette 16,
`test_phase3.py::test_10`).

Modes de synchronisation (`POST /sources/{id}/sync {mode}`) :

- `auto` (défaut) : incrémental si la source le permet et qu'un curseur existe ;
- `full` : liste complète, disparus retirés ; pour une source incrémentale, le
  curseur est relevé **avant** la liste (`current_cursor()`) pour ne rien perdre.

Une source qui ne journalise pas tous ses changements (par exemple les droits) exige
une synchronisation complète de contrôle périodique ; les identités (utilisateurs,
groupes, appartenances) sont relues à chaque synchronisation, quel que soit le mode.

### 2.3 Erreurs

| Exception | Signification | Réaction du cœur |
|---|---|---|
| `AuthenticationError` | identifiants refusés | source en erreur, administrateur prévenu, pas de nouvelle tentative automatique |
| `TransientError` | réseau, délai, serveur occupé | nouvelle tentative avec attente croissante |
| `NotFoundError` | document disparu entre la liste et la lecture | traité comme suppression |
| `AccessDeniedError` | le compte technique ne peut pas lire l'objet | document marqué « exclu » avec la raison |
| `UnsupportedError` | format ou fonction non pris en charge | document « exclu » |
| `ConnectorError` | autre | document « échec », sans bloquer les autres |

### 2.4 Tests de conformité

La **suite de tests commune** (`urag_connectors_base.conformance`, phase 3) est
exécutée sur chaque connecteur à partir d'un *banc* qui crée et modifie une source de
test : connexion, idempotence de la liste, contenu lisible, document inconnu,
modification et suppression détectées, un droit par document, droits incomplets ⇒
`complete=False`, curseur repris après interruption sans doublon ni perte, refus
explicite prioritaire (y compris dans `check_access`), fermeture propre. Les tests
sans objet pour une source (pas de droits, pas de curseur) sont sautés et signalés.

### 2.5 Source simulée

`connectors/simulator` décrit un « coffre » dans un fichier JSON : utilisateurs,
groupes, appartenances, droits par document (dont refus explicites et droits non
résolus), versions, journal de changements, lien d'ouverture. Il **ne simule pas
M-Files** et ne suppose aucune de ses interfaces : il sert à tester le cœur tant
qu'aucun coffre réel n'est disponible. Paquet de développement, jamais livré dans le
produit.

---

## 3. Connecteur fichiers locaux

- **Racines** : dossiers locaux, partages réseau (chemins UNC `\\serveur\partage`
  sous Windows), montages sur le serveur. Plusieurs racines par source.
- **Exploration** récursive, filtres par extension (liste blanche des formats
  prioritaires), exclusion de sous-dossiers (motifs), taille maximale.
- **Fichiers ignorés** : temporaires et système (`~$*`, `.~lock.*`, `*.tmp`,
  `Thumbs.db`, `desktop.ini`, `.DS_Store`, dossiers cachés, `$RECYCLE.BIN`,
  `System Volume Information`), liens symboliques sortant de la racine.
- **Identifiant externe** : chemin relatif à la racine (normalisé). **Version** :
  taille + date de modification ; l'empreinte SHA-256 est calculée à l'ingestion
  pour éviter les réindexations inutiles.
- **Changements** : comparaison avec l'état connu (curseur = date de la dernière
  exploration complète) ; surveillance en direct facultative (évènements du système
  de fichiers), avec exploration complète périodique de contrôle.
- **Doublons** : fichiers d'empreinte identique signalés ; indexés une seule fois
  par source si l'administrateur le choisit.
- **Droits** : pas de lecture des droits Windows (NTFS) dans le MVP. Accès par
  espace documentaire, **désactivé par défaut** (`inherit_space_access`), voir
  `SECURITY.md` §2.2. La lecture des droits NTFS est une évolution possible.
- **Rapport d'ingestion** : fichiers trouvés, indexés, ignorés (avec raison),
  en échec.

---

## 4. Connecteur M-Files

### 4.1 Ce qui est certain

M-Files propose plusieurs interfaces officielles de programmation, dont la
disponibilité dépend de la **version** du serveur et de son **installation** :

- le service web REST (M-Files Web Service) ;
- l'API COM / .NET (bibliothèque cliente sous Windows) ;
- une API gRPC dans les versions récentes.

**Aucun point d'accès ni aucune méthode M-Files n'est supposé dans ce document.**
Le choix de l'interface et la liste exacte des appels seront établis à partir de
la documentation officielle correspondant à la version du client, puis vérifiés
sur un coffre de test.

### 4.2 Ce que le connecteur doit couvrir

| Besoin | Remarque |
|---|---|
| Connexion à un serveur et un coffre ; authentification | compte technique à droits limités en lecture ; TLS |
| Classes documentaires, sélection de ce qu'il faut indexer | `browse()` + `Scope` |
| Objets, fichiers (un objet M-Files peut contenir plusieurs fichiers) | chaque fichier → un `SourceDocument` ; identifiant externe = objet + fichier |
| Métadonnées (propriétés) | normalisées + copie brute dans `source_metadata` |
| Versions | nouvelle version ⇒ nouvelle `document_versions`, ancienne invalidée |
| Suppressions, objets détruits ou rendus inaccessibles | `Change(kind="delete")` |
| Changements incrémentaux | selon les possibilités de l'interface retenue (date de modification, journal) |
| Droits | listes de contrôle d'accès des objets, listes nommées, **permissions dépendant des métadonnées (pseudo-utilisateurs)**, refus explicites |
| Utilisateurs et groupes du coffre, appartenances | `list_principals()` ; groupes souvent synchronisés depuis Active Directory |
| Revérification au moment de la question | `check_access()` si l'interface permet de connaître les droits effectifs d'un utilisateur donné |

### 4.3 Stratégie pour les droits

1. Lire les droits de chaque objet et les traduire en `AccessEntry`.
2. Résoudre les permissions dépendant des métadonnées vers des utilisateurs ou
   groupes concrets **au moment de l'indexation** ; si la résolution échoue ou est
   ambiguë ⇒ `complete=False`.
3. Resynchroniser les droits à intervalle régulier (paramétrable) et à chaque
   modification d'objet détectée.
4. À chaque question, `check_access()` sur les documents retenus si possible.
5. Relier les utilisateurs M-Files aux comptes locaux (`principal_links`) :
   import manuel ou par fichier dans le MVP, Active Directory ensuite (ADR-0016).
   Un utilisateur local sans lien ne voit **aucun** document M-Files.

### 4.4 Informations nécessaires avant l'implémentation

- Version exacte de M-Files Server et mode d'installation (sur site, cloud).
- Interfaces activées (service web REST, gRPC) et méthode d'authentification
  (compte M-Files, Windows, fédérée).
- Un **coffre de test** avec : plusieurs classes, des documents à plusieurs
  versions, des fichiers multiples par objet, des droits variés (dont une
  permission dépendant d'une métadonnée et un refus explicite), au moins trois
  utilisateurs et deux groupes.
- Un compte technique de lecture et deux comptes utilisateurs de test.
- La documentation officielle de l'API pour cette version.

### 4.5 Plan de développement

Décision Q8 : **aucun coffre M-Files n'est disponible pour l'instant.** Les étapes
1 et 2 avancent ; les étapes 3 et 4 attendent un coffre de test. D'ici là, le
connecteur M-Files est présenté comme « en développement, non validé ».


1. ~~Tester le cœur contre un **simulateur** qui respecte le contrat~~ : fait en
   phase 3 (§2.5, `tests/integration/test_phase3.py`).
2. Étude de l'API sur la documentation officielle : faite en phase 3 (ADR-0022,
   **proposée**) ; l'API gRPC est retenue sous réserve de vérifications sur un coffre
   (licence du paquet, refus explicites, droits effectifs d'un autre utilisateur).
3. Implémentation réelle, suite de conformité sur le coffre de test.
4. Tests de droits spécifiques : chaque utilisateur de test pose les mêmes
   questions ; les réponses ne doivent citer que ce qu'il peut ouvrir dans M-Files.

---

## 5. Connecteur Google Drive (ADR-0032)

| Point | Mode Google Workspace | Mode Drive personnel |
|---|---|---|
| Authentification | compte de service, délégation au niveau du domaine (`delegated_user`) | autorisation de l'utilisateur (« Paramètres »), jeton de rafraîchissement chiffré |
| Périmètre | Drive partagés choisis (`shared_drive_ids`) ou tout ce que voit le compte délégué | tout ce que voit l'utilisateur |
| Identités | annuaire Google : utilisateurs, groupes, appartenances ; groupe implicite « tout le domaine » | le seul compte connecté, relié d'office à l'utilisateur |
| Droits | permissions Drive : utilisateur, groupe, domaine ; lien public ignoré (option : espace) | lui seul |
| Contenu | fichiers téléchargés ; Docs, Sheets, Slides exportés en DOCX, XLSX, PPTX (10 Mo au plus) | idem |
| Changements | journal Drive toutes les 15 min ; contrôle complet quotidien (partages) | idem |
| Ouverture d'un document | lien vers Google Drive (droits Google appliqués) | idem |

Variante « connexion par lien » (ADR-0071) : mode Workspace avec `auth: "oauth"` ; un administrateur
Google autorise l'application (`access_type=offline`, PKCE) et son jeton de rafraîchissement remplace
la délégation du compte de service. Identifiants : `{client_id, client_secret, refresh_token,
account_email}`. Annuaire, droits et changements sont inchangés.

Configuration (`config`) : `mode`, `auth`, `delegated_user`, `shared_drive_ids`, `public_links`
(`ignore` | `space`), `include_extensions`, `max_bytes`, `sync_minutes`. Identifiants : saisis à part
(`credentials`), chiffrés. Statut : **développé et testé contre un faux Google ; essai sur un vrai
Google Workspace à faire.**

## 6. Connecteur Microsoft 365 : SharePoint et OneDrive (ADR-0066)

Tout passe par **Microsoft Graph v1.0**, d'après la documentation officielle Microsoft Learn ;
aucun point d'accès n'est supposé.

| Point | Comportement |
|---|---|
| Authentification | application inscrite dans Microsoft Entra, flux *client credentials* (`/oauth2/v2.0/token`, portée `https://graph.microsoft.com/.default`) ; secret client chiffré, jamais renvoyé |
| Autorisations d'application | `Sites.Read.All`, `Files.Read.All`, `User.Read.All`, `GroupMember.Read.All`, avec consentement administrateur ; lecture seule |
| Périmètre | **nommé explicitement** : sites (`sites`, « hôte/chemin ») et OneDrive d'utilisateurs (`onedrive_users`) ; option `drive_ids` pour limiter aux bibliothèques choisies. Sans site ni OneDrive, la configuration est refusée |
| Identités | annuaire Entra : utilisateurs actifs, groupes, membres transitifs ; identifiant externe = identifiant d'objet Entra |
| Droits | `permissions` de chaque élément : utilisateur et groupe Entra retenus ; groupe SharePoint seulement s'il est relié par l'administrateur (`site_groups`) ; lien anonyme **toujours ignoré** ; lien « organisation » ignoré par défaut (option : espace) ; permission expirée ignorée ; aucun droit retenu ⇒ document invisible |
| Contenu | `/content` suit la redirection vers l'adresse préauthentifiée **sans** jeton ; taille plafonnée (`max_bytes`) ; jeton jamais envoyé hors de `graph.microsoft.com` |
| Changements | requête `delta` par bibliothèque toutes les 15 min (lien `@odata.deltaLink` conservé) ; réponse 410 : énumération reprise ; contrôle complet quotidien |
| Limitation | 429 : une nouvelle tentative si `Retry-After` ≤ 30 s, sinon erreur temporaire |

Configuration (`config`) : `tenant_id`, `client_id`, `sites`, `onedrive_users`, `drive_ids`,
`site_groups` (nom du groupe SharePoint → identifiant du groupe Entra), `organization_links`
(`ignore` | `space`), `include_extensions`, `max_bytes`. Identifiants : `{"client_secret": "…"}`.
Statut : **développé et testé contre un faux Microsoft Graph ; non déclaré opérationnel avant un
essai sur un vrai locataire Microsoft 365.**

## 7. Connecteur Notion (ADR-0068)

D'après la documentation officielle de l'API Notion (version `2026-12-01`).

| Point | Comportement |
|---|---|
| Authentification | jeton d'intégration interne (`Bearer`), en-tête `Notion-Version` ; jeton chiffré, jamais renvoyé, jamais envoyé hors de `api.notion.com` |
| Périmètre | pages racines **nommées** (`root_pages`, lien ou identifiant), partagées avec l'intégration ; sous-pages parcourues par les blocs enfants (jamais par la recherche) ; plafonds `max_pages` (5 000) et `max_depth` (25) |
| Contenu | une page = un document Markdown (titres, listes, citations, code, cases) ; sous-pages et bases citées par leur titre |
| Bloc synchronisé | indexé **une seule fois**, dans sa page d'origine ; les copies y renvoient |
| Droits | aucune API de droits : document porté par l'espace seulement, ouvert si la case « personnes autorisées sur l'espace » est cochée (décochée par défaut) |
| Changements | synchronisation complète toutes les 60 min ; version = empreinte du texte rendu |
| Limitation | 429/529 : jusqu'à 4 tentatives si `Retry-After` ≤ 30 s ; 5xx : une nouvelle tentative pour une lecture |

Configuration (`config`) : `root_pages`, `max_pages`, `max_depth`. Identifiants : `{"token": "…"}`.
Limites : bases de données et tableaux non lus. Statut : **développé et testé contre un faux
Notion ; non déclaré opérationnel avant un essai sur un vrai espace de travail.**

Connexion par lien (ADR-0071) : avec une intégration **publique** (OAuth), la personne coche les
pages dans la fenêtre de Notion ; les pages racines (parent non partagé) sont retrouvées une fois par
`POST /v1/search` et deviennent `root_pages`. Le parcours reste celui décrit plus haut.

## 7 bis. Connexion par lien (ADR-0071)

| Service | Accord | Ce que Ragoria trouve seul | Clé de la source |
|---|---|---|---|
| Notion | code d'autorisation (`owner=user`), jeton par `POST /v1/oauth/token` (Basic) | pages cochées dans la fenêtre de Notion (200 racines au plus) | espace de travail |
| Microsoft 365 | consentement administrateur (`organizations/v2.0/adminconsent`), puis *client credentials* pour le locataire renvoyé | `GET /sites/getAllSites`, sites personnels exclus (500 au plus) | locataire |
| Slack | OAuth v2 (`slack.com/oauth/v2/authorize`), jeton du robot par `POST oauth.v2.access` (Basic), portées toutes exigées | canaux où l'application est invitée (nombre annoncé au retour, `/invite` sinon) | espace de travail (`team.id`) |
| Google Drive | OAuth hors ligne d'un administrateur Workspace, PKCE, portées Drive et annuaire en lecture | tout ce que voit ce compte | domaine de son adresse vérifiée |

Une reconnexion au même espace, locataire ou domaine met à jour la source existante. Statut :
**testé contre les faux services des tests ; essai sur les vrais services à faire.**

## 8. Radiographie des droits (ADR-0067)

Pour toute source, `GET /sources/{id}/xray` montre qui, dans Ragoria, voit réellement chaque
document (même règle que la recherche), la cause de chaque invisibilité et les partages écartés
par prudence. Un groupe SharePoint non relié se relie depuis la radiographie, en choisissant un
groupe de l'annuaire lu (suggestion par le nom), sans jamais taper d'identifiant. Un espace
sans personne autorisée est signalé comme tel, avec le lien vers les accès aux espaces.

## 8 bis. Connecteur Slack (ADR-0076)

D'après la documentation officielle de l'API Web Slack (docs.slack.dev).

| Point | Comportement |
|---|---|
| Authentification | jeton de robot `xoxb-…` (`Bearer`) ; chiffré, jamais renvoyé, jamais envoyé hors de `slack.com` ; `ok` toujours vérifié |
| Portées | `channels:read`, `groups:read`, `channels:history`, `groups:history`, `users:read`, `users:read.email` |
| Périmètre | canaux où l'application est **invitée** (`/invite @Ragoria`), éventuellement restreints (`channels`) ; historique `days` (365) ; plafond `max_documents` (5 000) ; messages directs jamais lus |
| Contenu | un **fil** (message et réponses) = un document ; messages hors fil regroupés **par journée** ; mentions remplacées par le nom ; messages de service ignorés ; fichiers cités par leur nom |
| Droits | groupe `channel:<id>` = membres du canal, rapprochés par adresse ; robot, compte désactivé ou adresse illisible : rien ; membres illisibles : droits incomplets, personne |
| Changements | synchronisation complète toutes les 60 min ; version = empreinte du texte |
| Limitation | 429 : attente de `Retry-After` jusqu'à 90 s, 5 fois au plus ; application non publiée sur la Marketplace : une page d'historique par minute, annoncé à l'écran |
| Lien | `chat.getPermalink` |

Statut : **développé et testé contre un faux Slack ; non déclaré opérationnel avant un essai sur un
vrai espace de travail.**

## 9. Connecteurs futurs

Alfresco, Nextcloud, SFTP, S3, bases SQL : même
interface, même suite de conformité. La difficulté principale sera toujours la
traduction des droits ; la règle « incertain ⇒ invisible » s'applique à tous.
