# Connecteurs — Universal RAG Engine

Statut au 23 décembre 2026 : dossiers, Alfresco, Nextcloud et boîte mail essayés sur de vrais serveurs ; services en ligne et M-Files
développés et testés contre de faux serveurs. M-Files ne sera déclaré opérationnel qu'après des tests sur un vrai coffre
(directive 27.5). Détail : [ESSAI-CHEZ-UN-PROSPECT.md](ESSAI-CHEZ-UN-PROSPECT.md) §5.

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
| `AwayError` | le support est absent : disque débranché, partage éteint, dossier non monté (ADR-0095) | aucun document retiré ; la source reste active et indique ce qu'elle attend ; nouvel essai au tour suivant |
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
- **Relecture rapide** (ADR-0095, aussi pour Nextcloud et WebDAV) : une empreinte de la liste des fichiers évite tout
  travail quand rien n'a changé ; relecture complète une fois par jour. Dans l'application Windows, un dossier est relu
  toutes les trois minutes (`sync_minutes` dans la configuration de la source).
- **Dossier absent ou soudain vide** : absent, rien n'est retiré (`AwayError`) ; vide alors qu'il contenait des
  documents, ils sont gardés vingt-quatre heures.
- **Fichiers restés dans le nuage** (OneDrive et semblables, attributs Windows « hors connexion ») : jamais téléchargés
  par Ragoria. Déjà lus, ils restent consultables ; jamais lus, ils sont comptés à part (`deferred`).
- **Doublons** : fichiers d'empreinte identique signalés ; indexés une seule fois
  par source si l'administrateur le choisit.
- **Droits** : pas de lecture des droits Windows (NTFS) dans le MVP. Accès par
  espace documentaire, **désactivé par défaut** (`inherit_space_access`), voir
  `SECURITY.md` §2.2. La lecture des droits NTFS est une évolution possible.
- **Rapport d'ingestion** : fichiers trouvés, indexés, ignorés (avec raison),
  en échec.

---

## 4. Connecteur M-Files (ADR-0085)

**Développé, non déclaré opérationnel** : testé contre un faux serveur gRPC qui répond avec les
messages du paquet officiel ; il attend une validation sur un vrai coffre (directive 27.5, Q8).
Tous les appels viennent du paquet officiel `mfiles-grpc` (MIT) et de developer.m-files.com
(ADR-0085, sources) ; aucun n'est déduit.

| Besoin | Réalisation |
|---|---|
| Connexion | `IRPCLogin.LogIn` : compte M-Files ou Windows (mot de passe chiffré), ou connexion en un clic (extension OAuth du coffre, TLS obligatoire) ; `KeepAlive` ; une reconnexion si la session expire ; jamais de nouvel essai sur identifiants refusés ; `LogOut` à la fermeture |
| Périmètre | types d'objets (`[0]` : documents) et classes (`classes`, OU par valeur à choix multiple) ; `browse()` liste les classes |
| Liste | `SearchObjects` paginé par identifiant (tri -102), « non supprimé », puis `GetObjectVersionAndPropertiesOfMultipleObjects` |
| Documents | un par fichier, identifiant `type-objet-fichier`, version = version de l'objet ; classe, auteur, création et propriétés nommées en métadonnées |
| Contenu | `DownloadFile_Begin` / `ReadBlock` (4 Mio) / `Stop` ; empreinte MD5 vérifiée |
| Droits | `GetEffectivePermissions` : M-Files liste qui voit (listes nommées, groupes, pseudo-utilisateurs, refus compris) ; liste vide ou illisible ⇒ `complete=False` |
| Revérification | `check_access()` à chaque question, sur la version actuelle (`late_check = True`) |
| Identités | `GetUsersAndUserContainers` ; adresses par `GetUsers` + `GetLogins` si le compte a le droit « gérer les utilisateurs » (sinon correspondances manuelles) |
| Changements | propriété 21 ≥ repère − 10 min, mémoire des versions vues, repère sur l'horloge du serveur ; objets supprimés si visibles ; contrôle complet quotidien pour le reste |

Configuration : `address`, `vault_guid`, `tls`, `ca_certificate`, `auth` (`mfiles` | `windows` |
`oauth`), `username`, `domain`, `object_types`, `classes`, `include_extensions`, `max_bytes`,
`page_size`. Identifiants : `{password}` ou, en un clic, `{refresh_token, client_secret?}`.

Compte technique conseillé : lecture seule, droit de coffre « voir et lire tout le contenu », et
« gérer les utilisateurs » pour les adresses (sinon le test de connexion le signale).

Restent à vérifier sur un coffre : voir ADR-0085, « À vérifier sur un vrai coffre ».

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

## 8 ter. Boîte mail (ADR-0092)

| Point | Comportement |
|---|---|
| Protocole | IMAP chiffré (port 993, certificat vérifié), `EXAMINE` et `BODY.PEEK` : rien n'est marqué lu, déplacé ni supprimé |
| Identifiants | mot de passe de la boîte ou code d'application, chiffré ; refusé une fois, plus aucun essai automatique |
| Périmètre | `folders` (vide : tous les dossiers utiles, jamais indésirables, corbeille, brouillons), `days` (365), `max_messages` (10 000), `attachments`, `newsletters` (envois en nombre écartés par défaut) |
| Contenu | une **conversation** = un document, sans le texte recopié, avec la dernière personne à avoir écrit ; une pièce jointe (25 Mo au plus) = un document |
| Droits | boîte personnelle : son propriétaire seul ; boîte partagée : autorisations de l'espace, si la case est cochée |

## 8 quater. Nextcloud et WebDAV (ADR-0092)

| Point | Comportement |
|---|---|
| Connexion | *Login Flow v2* : accord dans la page Nextcloud, mot de passe d'application reçu puis révoqué au retrait ; ou identifiant et mot de passe d'application saisis |
| Périmètre | `folder` (vide : tout), `include_extensions`, `max_size_bytes` |
| Suivi | `oc:fileid` : un fichier renommé ou déplacé n'est pas relu ; version = `getetag` |
| Droits | comme la boîte mail |

Réseau des comptes personnels : adresses publiques seulement sur un serveur, connexion vers l'adresse
vérifiée (`urag_connectors_base.net`).

Statut : **essayés sur de vrais serveurs**, Nextcloud 31.0.14 (accord, lecture, modification, suppression, mot de passe rendu) et
Dovecot 2.4 (IMAP chiffré, conversation, pièce jointe, accents) ; `tests/integration/test_vrais_serveurs.py`. Les boîtes Gmail, Yahoo
et iCloud restent à essayer avec un vrai compte.

## 8 quinquies. Comptes reliés en un clic (ADR-0096)

| Service | Lecture | Suivi des changements |
|---|---|---|
| Outlook | Microsoft Graph, `Mail.Read` ; une conversation = un document | liste des conversations, détails demandés pour celles qui ont changé ; les plus récentes d'abord |
| Gmail | API Gmail, `gmail.readonly` ; même découpe | comme Outlook |
| OneDrive, SharePoint | Microsoft Graph, `Files.Read` ou `Sites.Read.All` ; SharePoint : sites **suivis** par la personne | `delta` par bibliothèque |
| Google Drive | API Drive, `drive.readonly` | comme §5 |
| Dropbox | `files.metadata.read`, `files.content.read` | curseur `list_folder/continue` |

- Droits : le propriétaire du compte seul, comme la boîte mail (§8 ter). Fermé sur un serveur tant que l'administrateur
  n'a pas autorisé.
- Accord : relais d'Archivexa (`site/api/connexion`), qui ne garde rien ; réglage `URAG_CONNECT_RELAY`.
- Notion, Slack et Google Workspace passent aussi par le relais, pour l'organisation (administrateurs).

Statut : **développés et testés contre de faux fournisseurs ; à essayer avec de vrais comptes**
([CONNEXIONS-EN-UN-CLIC.md](CONNEXIONS-EN-UN-CLIC.md)).

## 8 sexies. Alfresco (ADR-0113)

| Point | Comportement |
|---|---|
| Protocole | API REST publique v1 (5.2 et suivantes), en lecture seule ; ticket réutilisé, jamais supprimé (Alfresco donne le même à toutes les fenêtres d'une personne) |
| Reconnaissance | `/service/api/server`, sans compte : édition et version ; l'adresse de Share, d'ACA ou d'une page quelconque suffit |
| Périmètre | `folder` (vide : tout), `include_extensions`, `max_size_bytes` |
| Droits | `permissions` de chaque document ; un refus l'emporte, le propriétaire et les administrateurs lisent toujours ; rôle inconnu : rien |
| Groupes | `/service/api/groups/{nom}/children` ; l'API v1 répond « vide » quand l'index manque |
| À la question | droits relus dans Alfresco avant de montrer un passage |
| Suivi | relecture des dossiers toutes les 30 minutes, sans dépendre de Solr ni d'Elasticsearch |

Statut : **essayé sur de vrais serveurs Community 26.3.0 et 7.4.2**, sans écart de droits
([reports/ALFRESCO.md](reports/ALFRESCO.md)). Édition Enterprise : à essayer.

## 8 septies. Relier par une adresse (ADR-0113)

`POST /sources/discover` interroge Alfresco, Nextcloud et M-Files en même temps, sans compte, et reconnaît les services en ligne à leur
domaine. Un connecteur qui veut en profiter fournit `recognize(adresse)` : il renvoie l'adresse exacte et la version, ou `None`. Il ne
suit pas de redirection vers un autre hôte et refuse les adresses de métadonnées (`urag_connectors_base.net`).

Certificat d'entreprise (ADR-0114) : `recognize(adresse, certificat)` et le réglage `certificate` de la source portent le certificat que
la personne a accepté, en PEM. Le connecteur le passe à `net.trust(certificat)`, qui n'accepte que lui, et traduit un refus par
`net.CERTIFICATE_CHANGED`. Il ne propose jamais de désactiver la vérification.

## 9. Connecteurs futurs

SFTP, S3, bases SQL : même
interface, même suite de conformité. La difficulté principale sera toujours la
traduction des droits ; la règle « incertain ⇒ invisible » s'applique à tous.
