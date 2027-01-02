# Contrats d'API — Universal RAG Engine

Statut : **aligné sur les routes livrées en fin de phase 8** (comparaison automatique avec le
schéma OpenAPI généré par FastAPI). Le schéma (`/api/v1/openapi.json`, publié seulement si
`URAG_API_DOCS=1`) fait foi pour le détail des champs. Les routes du contrat de phase 0 qui n'ont
pas été livrées sont listées en §2.1 avec la raison.

---

## 1. Conventions

| Sujet | Règle |
|---|---|
| Préfixe | `/api/v1` ; changement incompatible ⇒ `/api/v2` |
| Format | JSON UTF-8 ; dates ISO 8601 en UTC ; identifiants UUID |
| Authentification | cookie `HttpOnly` (web) ou en-tête `Authorization: Bearer` (Desktop, scripts) |
| Anti-CSRF | en-tête `X-CSRF-Token` obligatoire sur POST, PUT, PATCH, DELETE avec cookie |
| Erreurs | RFC 9457 `application/problem+json` : `type`, `title`, `status`, `detail`, `code` stable (ex. `auth.locked`) — jamais de trace technique ni de donnée d'un autre utilisateur |
| Validation | Pydantic ; champ inconnu ⇒ 422 |
| Pagination | par curseur : `?limit=50&cursor=…` ⇒ `{ "items": [...], "next_cursor": "…" }` ; `limit` ≤ 200 |
| Tri / filtres | paramètres explicites, liste blanche par route |
| Idempotence | en-tête `Idempotency-Key` accepté sur les créations et lancements de tâches |
| Longues opérations | renvoient `202` + identifiant de tâche ; suivi par `/admin/jobs/{id}` |
| Diffusion progressive | `/chat` en Server-Sent Events (`text/event-stream`) |
| Limitation du débit | 429 + `Retry-After` |
| Ressource d'une autre organisation ou non autorisée | **404** (on ne révèle pas son existence), sauf routes d'administration où 403 est explicite |

Rôles : **SA** super_admin · **OA** org_admin · **DA** doc_admin · **U** user ·
**AU** auditor. « Tous » = tout utilisateur authentifié.

---

## 2. Routes

### Authentification

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| POST | `/auth/login` | public | `{login, password}` ⇒ cookies de session + `{user, roles, org}` ; 401 `auth.invalid` (même message pour compte inconnu) ; 423 `auth.locked` ; 403 `auth.sso_required` si l'organisation impose son annuaire et que le compte n'est pas administrateur (après vérification du mot de passe, ADR-0064) |
| POST | `/auth/site-demo` | public | démonstration publique (ADR-0077) : `{login, ts, nonce, signature}` signé Ed25519 par le site (clé publique `URAG_DEMO_SITE_KEY`) ⇒ `{access_token, roles}` du seul compte de service ; 2 minutes, usage unique ; 404 sans clé, 401 sinon |
| POST | `/auth/refresh` | public (jeton de rafraîchissement) | rotation ; réutilisation d'un ancien jeton ⇒ famille révoquée, 401 |
| POST | `/auth/logout` | Tous | révoque la session courante |
| GET | `/auth/me` | Tous | utilisateur, rôles, organisation, politique IA visible (mode, indicateur externe) ; `demo` : démonstration publique (ADR-0047) |
| GET | `/auth/login-page` | public | nom de l'organisation (installation à une organisation) et réglage de récupération de compte (§10.2) |
| POST | `/auth/reset-password` | public | `{login, code, new_password}` ⇒ 204 ; code à usage unique ; échecs comptés dans la limite par adresse ; sessions fermées (ADR-0028) |
| POST | `/auth/forgot` | public | `{login}` ⇒ 202 `{seal}` (mot-sceau) dans tous les cas, compte connu ou non ; si un serveur de courriel est actif, la récupération ouverte et le compte doté d'une adresse : courriel avec un lien `/connexion#recuperation=<login>&code=<code>` (le code reste après `#`) ; limite par adresse IP et 3 courriels par compte et par heure (ADR-0075) |
| POST | `/auth/password` | Tous | changement de son mot de passe (ancien requis) ; révoque les autres sessions |

Connexion par un fournisseur d'identité externe (ADR-0031) :

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/auth/login-page` | public | `{organization, recovery, mail_reset, oauth: ["google" \| "github"], sso: {label, required} \| null}` (`mail_reset` : lien par courriel possible, ADR-0075) (fournisseurs activés ; `sso` : annuaire d'entreprise, ADR-0064) |
| GET | `/auth/oauth/{google\|github\|oidc}/start` | public | 302 vers le fournisseur (PKCE S256, état signé) ; 404 si non activé |
| GET | `/auth/oauth/{provider}/callback` | public | session ouverte pour le compte actif à l'adresse vérifiée, puis 303 vers `/` ; sinon 303 vers `/connexion?oauth=<motif>` (`expired`, `refused`, `unverified`, `domain`, `no_account`, `locked`, `disabled`, `error` ; annuaire : aussi `bad_token`, `conflict`, `no_email`, `license`) |
| GET | `/admin/auth/providers` | OA | réglages et adresse de redirection à déclarer ; secret jamais renvoyé (`has_secret`) |
| PUT | `/admin/auth/providers/{provider}` | OA | `{enabled, client_id, client_secret?, allowed_domains[], jit?}` ; 422 `oauth.incomplete` si activé sans identifiant ni secret ; `jit` (Google) : création du compte « Utilisateur » à la première connexion, 422 `sso.jit_domains` sans domaine autorisé (ADR-0075) |
| GET | `/admin/mail` | OA | `{enabled, host, port, security, username, has_password, from_email, from_name, active, installation, available}` ; mot de passe jamais renvoyé |
| PUT | `/admin/mail` | OA | `{enabled, host, port, security: starttls\|ssl\|none\|brevo_api, username?, password?, from_email, from_name}` (`brevo_api` : API web Brevo en HTTPS, `password` = clé API, 422 `mail.key_required` sans clé) ; 422 `mail.incomplete`, `mail.from_invalid`, `mail.insecure` (identifiant sans chiffrement), `mail.username_required` (mot de passe sans identifiant) |
| POST | `/admin/mail/test` | OA | `{to?}` (par défaut : l'adresse de l'administrateur) ⇒ `{sent_to, server}` ; 409 `mail.not_configured`, 422 `mail.to_invalid`, 422 `mail.failed` avec le message du serveur (pas 502 : les relais remplacent ce corps) |

### Utilisateurs, groupes, rôles

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/users` | OA, SA | liste paginée, filtre `status`, `q` ; chaque compte porte `managed_by` (`scim` ou `null`) et `sso` (rattaché à l'annuaire, ADR-0064) |
| POST | `/users` | OA, SA | `{login, display_name, email?, roles[], password?, send_welcome=true, demo_days?}` ⇒ `{id, welcome: off\|no_email\|not_configured\|queued}` ; mot de passe facultatif si le courriel de bienvenue peut partir, sinon 422 `user.password_required` ; `super_admin` attribuable seulement par SA (ADR-0075) |
| PATCH | `/users/{id}` | OA | `{display_name?, roles?, status?}` ; désactivation ⇒ sessions révoquées ; réactivation soumise à la licence (403 `license.limit`) ; super-administrateur protégé (403 `user.protected`). Pas de suppression : un compte se désactive (l'historique d'audit le référence) |
| POST | `/users/{id}/password-reset` | OA, SA | émet un code de récupération à usage unique (affiché une fois, valable 1 h par défaut) ; annule le précédent |
| GET/PUT | `/admin/settings/uploads` | OA | `{enabled, max_documents (1-100), max_size_mb (1-50)}` ; GET ajoute `available` (dossier de dépôt de l'installation) ; fermé par défaut (ADR-0038) |
| GET/PUT | `/admin/settings/retention` | OA | `{conversations_days, audit_days}` (30 à 3650 jours, 365 par défaut) : purge quotidienne par le worker (Q3, Q4) |
| GET/PUT | `/admin/settings/recovery` | OA | `{enabled, help}` : option « Mot de passe oublié ? » et consigne affichée |
| GET/POST | `/groups` | OA, SA | GET : `managed_by` (`scim` ou `null`) pour chaque groupe |
| PUT/DELETE | `/groups/{id}` | OA, SA | — |
| PUT | `/groups/{id}/members` | OA, SA | remplace la liste des membres |

### Espaces et sources

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET/POST | `/spaces` | DA, OA, SA (lecture : Tous pour les espaces accessibles) | — |
| PUT | `/spaces/{id}` | DA, OA, SA | `{name, kind, description?}` ; `kind` ∈ `general`, `equipe`, `client`, `projet` (ADR-0060) ; 409 `space.personal` pour un espace « Mes documents », 409 `space.name_taken` ; audit `space.update` |
| PUT | `/spaces/{id}/grants` | OA, SA | utilisateurs et groupes autorisés |
| GET | `/me/spaces` | U et + | espaces dont on est membre (le sien s'appelle « Mes documents », `kind: personnel`) ; un administrateur des documents voit aussi les autres espaces partagés (`member: false`), jamais l'espace personnel d'autrui |
| GET | `/sources` | DA, OA, SA | statut, dernière synchronisation, nombre de documents, en erreur ; `cadence_minutes` (relecture automatique) ; `waiting` : raison d'une attente (disque débranché, dossier soudain vide), aucun document n'est alors retiré |
| POST | `/sources` | DA, OA, SA | `{kind, name, space_id, config, credentials?}` ; `kind` ∈ `local_files`, `google_drive`, `microsoft365`, `notion`, `slack`, `mfiles`, `imap`, `webdav`, `alfresco` (ADR-0066, ADR-0068, ADR-0076, ADR-0085 : `config` validée par le connecteur, 422 si un secret y figure ; Notion : `credentials` = `{token}` ; Slack : `{token}` de la forme `xoxb-…`, `config` = `{channels?, days?}` ; M-Files : `{password}`, `config` = `{address, vault_guid, auth, username, domain?, classes?, tls?}`) ; `credentials` chiffrés, jamais renvoyés |
| GET | `/sources/{id}` | DA, OA, SA | configuration sans secret (`credentials_configured: bool`) ; `handwriting: {enabled, available, reason}` (lecture du manuscrit, ADR-0046) |
| PUT | `/sources/{id}` | DA, OA, SA | — |
| GET | `/sources/connect` | DA, OA, SA | connexion par lien (ADR-0071) : `{items: [{kind, available}], possible}` ; `kind` ∈ `notion`, `slack`, `microsoft365`, `google_drive`, `mfiles` (M-Files : `needs_address`, `redirect_uri` à autoriser chez le fournisseur d'identité du coffre) ; `available` : une application est déclarée ; `possible` : faux dans l'application de bureau |
| GET | `/sources/connect/{kind}` | DA, OA, SA | 302 vers le service (Notion : `oauth/authorize` ; Microsoft : `adminconsent` ; Google : OAuth hors ligne + PKCE) ; cookie signé `urag_connect` (10 min, `HttpOnly`) ; 404 `connect.unavailable` sans application |
| GET | `/sources/connect/{kind}/callback` | (cookie) | retour du service : crée ou met à jour la source (`config.connect_key`), lance la synchronisation, puis 303 vers `/connecteurs?connexion=…&service=…&source=…` ; `connexion` ∈ `ok`, `updated`, `expired`, `refused`, `pending`, `scope`, `unverified`, `empty`, `error` ; audit `source.connect` |
| DELETE | `/sources/{id}` | DA, OA, SA | retire de l'index (tâche) ; **ne touche jamais la source d'origine** |
| POST | `/sources/discover` | DA, OA, SA | ADR-0113 : `{address}` ⇒ `{kind, how, address, version, product, sso, vault, clear, blocked, help_url}` ; `how` ∈ `password`, `approval`, `agreement`, `personal`, `mail`, `folder` ; rien de reconnu : `{kind: null, reason, host}`, `reason` ∈ `unknown`, `unreachable`, `local`, `address`, `certificate` ; dans ce dernier cas (ADR-0114), `local` et `certificate: {why, fingerprint, names, issuer, until}`, `why` ∈ `unknown`, `name`, `expired` ; renvoyer `trust: <empreinte>` pour accepter ce certificat ; aucun compte envoyé ; 429 au-delà de 40 essais ; sur la démonstration, réservé à l'administrateur |
| POST | `/sources/connect/alfresco`, `/sources/connect/mfiles` | DA, OA, SA | `{address, username, password, folder, vault, mine, trust?}` ⇒ 422 `connect.certificate` si le certificat n'est plus celui accepté ; `{id, created, name, message, linked}`, ou `{choose: [{guid, name}]}` si le compte M-Files ouvre plusieurs coffres ; mot de passe essayé puis chiffré ; `mine` relie l'identité du compte à la personne connectée |
| POST | `/sources/connect/nextcloud/start`, `/wait` | DA, OA, SA | `{address, trust?}` ⇒ `{login_url, ticket}` ; `{ticket}` ⇒ `{state: "waiting" \| "connected", …}` (*Login Flow v2*, mot de passe d'application révoqué au retrait de la source) |
| POST | `/sources/{id}/test` | DA, OA, SA | `ConnectionReport` (sans secret) |
| POST | `/sources/{id}/sync` | DA, OA, SA | `{mode: "incremental" \| "full"}` ⇒ 202 + tâche |
| POST | `/sources/{id}/disable`, `/enable` | DA, OA, SA | — |
| PUT | `/sources/{id}/handwriting` | DA, OA, SA | `{enabled}` : lecture du manuscrit par l'IA de vision en ligne (ADR-0046), désactivée par défaut ; 422 `source.handwriting_unavailable` si la politique d'IA n'autorise pas l'envoi des documents ; l'activation relance une synchronisation complète (`job_id`) ; audit `source.handwriting_online`, puis `ai.external_ocr` (nombre de pages, jamais le contenu) |
| GET | `/sources/connect` | DA, OA, SA | `{items: [{kind, available}]}` : services connectables par un lien (ADR-0071) ; jamais dans l'application de bureau |
| GET | `/sources/connect/mfiles?address=…&vault=…` | DA, OA, SA | M-Files (ADR-0085) : extension OAuth du coffre lue sans session, 302 vers son fournisseur d'identité (PKCE) ; retour sur `/sources/connect/mfiles/callback` ; échecs : `nooauth`, `unreachable`, `address`, `vault`, `offline` |
| GET | `/sources/connect/{kind}` | DA, OA, SA | `kind` ∈ `notion`, `slack`, `microsoft365`, `google_drive` ; 302 vers le service avec un cookie d'état signé (10 min, PKCE pour Google) |
| GET | `/sources/connect/{kind}/callback` | DA, OA, SA (revérifié) | crée ou met à jour la source (fermée par défaut), lance la synchronisation, audit `source.connect` ; 302 vers `/connecteurs?connexion=ok\|updated\|expired\|refused\|pending\|scope\|unverified\|empty\|error&service=…&source=…` |
| GET | `/admin/connect/apps` | OA | `{items: [{kind, configured, origin, client_id, redirect_uri}]}` ; `origin` ∈ `organisation`, `connexion`, `installation` ; le secret n'est jamais renvoyé |
| PUT/DELETE | `/admin/connect/apps/{kind}` | OA | `{client_id, client_secret?}` (secret chiffré, requis la première fois : 422 `connect.incomplete`) ; audit `connect.app_update` |

### Comptes personnels (ADR-0092)

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| PUT | `/admin/settings/personal-connections` | OA | `{enabled}` ; fermé par défaut sur un serveur |
| GET | `/me/connections` | U et + | `{allowed, can_allow, max, items: [{id, kind, account, status, error, last_sync_at, documents, waiting}]}` |
| GET | `/me/connections/mail/provider?address=` | U et + | service reconnu, page où créer le code d'application, ou raison du refus |
| POST | `/me/connections/mail` | U et + | identifiants vérifiés avant d'être chiffrés ; 12 essais par 10 minutes |
| POST | `/me/connections/nextcloud/start`, `/wait` | U et + | `{login_url, ticket}`, puis `{state}` tant que l'accord n'est pas donné |
| POST | `/me/connections/nextcloud` | U et + | identifiant et mot de passe d'application saisis |
| POST / DELETE | `/me/connections/{id}/sync`, `/me/connections/{id}` | propriétaire | relire ; retirer et effacer ce qui a été lu |

### Identités externes (ADR-0016)

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| PUT | `/sources/{id}/credentials` | DA, OA | `{credentials}` : identifiants chiffrés (Google Drive : clé JSON du compte de service ; Microsoft 365 : `{client_secret}`, 8 à 1024 caractères) ; jamais renvoyés (`credentials_configured`) |
| GET | `/sources/{id}/xray` | DA, OA | radiographie des droits (ADR-0067) : `{documents, people, audience: {nobody, one, few, many}, causes (`uncertain`, `closed`, `empty_space`, `unlinked`), holders, ignored, entra_groups, partial, last_sync_at}` ; noms et nombres seulement |
| POST | `/sources/{id}/site-groups` | DA, OA | `{sharepoint_group, entra_group_id}` : relie un groupe SharePoint à un groupe Entra lu dans l'annuaire de la source (422 sinon) ; synchronisation complète ; audit `source.site_group_link` |
| GET | `/me/readable?per_space=30&q=` | U et + | documents que la personne peut questionner (ADR-0106), mêmes droits que la recherche : `{total, reading, preparing{state, ready, documents} ou null, spaces[{id, name, kind, library, total, documents[{id, title, extension, pages, date, theme?, publisher?, licence?, source?, year?, questions[{text, place}]}]}]}` ; `q` cherche dans les titres sans tenir compte des accents, `total` n'en dépend pas |
| GET, POST, DELETE | `/library` | DA, OA, SA | bibliothèque publique (ADR-0106). GET : `{available, state, ready, documents, size_bytes, space_id}`, `state` ∈ `absente`, `telechargement`, `reseau`, `lecture`, `prete`, `echec` ; POST : installe ou relance, 202, 422 si l'installation n'a pas de dossier prévu ; DELETE : retire tout, 204, 404 si absente |
| GET | `/me/documents` | U et + | « Mes documents » (ADR-0038) : `{enabled, available, max_documents, max_size_mb, formats, used, items[{name, size_bytes, status, detail, document_id, progress, refining, questions[{text, place}]}], source_id, naming_rule}` ; `questions` : celles auxquelles le document répond (ADR-0148) ; `available` faux : l'installation n'a pas de dossier de dépôt ; `naming_rule` : règle de nommage par défaut de l'organisation (renommage assisté de ses dépôts, ADR-0040), ou `null` |
| POST | `/me/documents?name=<fichier>` | U et + | contenu brut du fichier dans le corps ; 201 `{name, size_bytes, status}` ; 403 fermé, 409 plafond ou nom déjà pris, 413 trop gros, 422 format |
| DELETE | `/me/documents/{nom}` | U et + | supprime le fichier et le retire de l'index (synchronisation demandée) |
| GET | `/me/google-drive` | U et + | `{available, connected}` : Drive personnel (ADR-0032) |
| GET | `/me/google-drive/connect`, `/callback` | U et + | autorisation Google en lecture seule (PKCE, état signé) ; crée la source personnelle |
| DELETE | `/me/google-drive` | U et + | retire le Drive personnel, ses documents et ses identifiants |
| GET | `/sources/{id}/identities` | OA | utilisateurs et groupes de la source, appartenances, compte lié et état (`verified`) ; compteurs « à confirmer » et « sans compte » |
| POST | `/sources/{id}/principal-links/confirm` | OA | `{identities: [uuid]}` ⇒ `{confirmed}` : confirme ensemble les correspondances proposées et affichées ; audit `identity.confirm_together` ; `GET /sources` donne leur nombre (`to_confirm`, OA seulement) |
| PUT | `/principal-links` | OA | `{user_id, external_principal_id}` ⇒ lien **confirmé** (remplace une proposition) ; un groupe ne se lie pas ; audit `identity.link` |
| POST | `/principal-links/{external_principal_id}/confirm` | OA | confirme une proposition automatique ; audit `identity.confirm` |
| DELETE | `/principal-links/{external_principal_id}` | OA | supprime le lien, effet immédiat ; audit `identity.unlink` |
| POST | `/sources/{id}/principal-links/import` | OA | `{csv}` « login_local;identifiant_externe » ; tout ou rien (une ligne invalide ⇒ 422, rien d'importé) |

Les propositions automatiques (identifiant ou courriel identique, un seul compte possible)
sont créées à la synchronisation et **ne donnent aucun droit** avant confirmation.

### Documents

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/documents` | DA, OA, SA | métadonnées et état d'indexation ; filtres source, statut, format, date, classe |
| GET | `/documents/{id}` | DA, OA, SA | métadonnées, versions, erreurs, droits résumés, nombre de fragments — **pas le contenu** |
| POST | `/documents/{id}/reindex` | DA, OA, SA | 202 + tâche |
| POST | `/documents/{id}/exclude`, `/include` | DA, OA, SA | — |
| DELETE | `/documents/{id}/index` | DA, OA, SA | retire de l'index ; le document original n'est jamais supprimé |
| GET | `/indexing` | U et + | indicateur d'indexation de l'interface : `{active, scanning, running[{name, progress}] (3 au plus), running_count, queued, done, failed}` ; `done`/`failed` : traitements finis depuis 10 min ; portée : toute l'organisation pour DA/OA, sinon les seuls dépôts « Mes documents » de l'utilisateur (ADR-0038) ; noms de fichiers seulement, jamais de contenu |
| GET | `/documents/{id}/open` | Tous | **revérifie les droits** puis redirige vers la source (lien fourni par le connecteur) ou sert le fichier relu dans la source, sous CSP `sandbox` ; types actifs (HTML…) en téléchargement ; 404 identique pour absent, supprimé ou interdit ; audit `document.open` / `document.open_denied` |
| GET | `/documents/{id}/pages/{n}` | U et + | une page d'un PDF ou d'une image, telle qu'elle est : `{page, pages, width, height, words: [[mot, gauche, haut, droite, bas]], image}` ; places en dix-millièmes de la page, image WebP en `data:` ; droits de l'ouverture, revérifiés ; 404 pour une page absente, 415 pour un format sans page, 503 si la machine est occupée ; audit `document.page` (ADR-0133) |
| GET | `/documents/{id}/pages/{n}/words` | U et + | `{page, words}` d'une page scannée, relue sur la machine ; mêmes droits et mêmes refus |
| GET | `/documents/{id}/versions` | U et + | versions de contenu du document, la version actuelle en tête : `{document_id, title, items: [{id, label, date, current}]}` ; droits de la recherche (document actuel visible), 404 sinon ; une réindexation n'est pas une version (ADR-0061) |
| GET | `/documents/{id}/questions` | U et + | questions auxquelles le document répond, pour « Pour aller plus loin » : `{items: [{text, place}]}`, trois au plus, `place` (« page 4 ») nul si le format n'a pas de page ; trouvées à la lecture, sans IA (ADR-0148) ; droits de la recherche, 404 sinon |

### Recherche et conversations

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| POST | `/search` | U et + | `{query, filters?, limit?}` ⇒ passages autorisés avec score, document, pages (sans génération) |
| POST | `/chat` | U et + | `{conversation_id?, question, filters?, model_id?, task?, web?, examples?}` ⇒ flux SSE (§3) ; `task` `code` et `site` (ADR-0100) : atelier de code, `examples` autorise la recherche d'exemples techniques sur Internet ; `web` : recherche web si les documents ne suffisent pas (ADR-0056), ou d'emblée si la question la demande (« sur le net », ADR-0063 ; événement `web` `{etape: "recherche", requete, demandee}`, avis `notice` `web.off` / `web.unavailable` si elle ne peut pas avoir lieu), appliquée seulement si l'organisation l'a autorisée ; `task` ∈ `synthese`, `comparaison`, `chronologie`, `extraction` (§8.5, ADR-0030) : consigne de forme et 10 passages au moins ; `approfondie` (plan de 2 à 4 sous-questions, une recherche par angle, 18 passages au plus, rapport), `contradictions` (14 passages, documents alternés) et `versions` (un seul `document_ids`, `base_version_id?` ; relevé calculé par le serveur, puis explication citée ; erreur `versions.unavailable` sinon) — ADR-0061, `docs/ANALYSES.md` ; productions `redaction`, `tableur`, `presentation`, `site`, `code` (ADR-0086 : forme imposée, 12 passages de documents alternés, `meta.livrable`, fichier par `…/fichier` ; reconnues aussi sans `task` quand la question contient un verbe de fabrication et l'objet) ; ou `discussion` (ADR-0058) : conversation libre (historique transmis, connaissances générales, extraits visibles proposés s'ils partagent des mots avec le message, renvois vérifiés ; `meta` et `done` portent `discussion: true`, sans recherche web) ; `filters` : `{source_ids?, doc_classes?, document_ids?, space_ids?}`, `document_ids` (5 au plus) limite la recherche aux documents joints (ADR-0041), `space_ids` (10 au plus) aux sources de ces espaces (membres seulement, sinon 404 `space.not_found` ; ADR-0060), sans jamais élargir les droits ; `agent_id` (ADR-0060) : agent d'une nouvelle conversation, ignoré pour une conversation existante, qui garde le sien |
| GET | `/transcribe` | U et + | dictée possible maintenant ? `{available, engine, reason}` (ADR-0036) |
| POST | `/transcribe?language=fr` | U et + | corps : le son brut (`Content-Type: audio/webm`, `ogg`, `wav`, `mp4`…, 4 Mo au plus) ⇒ `{text, engine}` ; IA en ligne Archivexa seulement si la politique autorise l'envoi externe des questions et que le plafond n'est pas atteint (sinon `503 voice.unavailable`) ; refus du service : `502 voice.provider` ; audit `ai.external_transcription` sans contenu |
| GET | `/conversations` | auteur | ses conversations ; `q` : recherche littérale dans les titres et ses propres questions (jamais dans les réponses) ; `agent` : `{id, name, icon, color}` si la conversation a un agent encore visible, sinon `null` |
| GET | `/conversations/{id}` | auteur | messages + citations (droits revérifiés : extrait retiré et réponse masquée, `masked`, si un document cité n'est plus accessible) ; `actions` : actions suggérées gardées sous la réponse (ADR-0062), `null` si aucune ou si la réponse est masquée ; `attachments[{document_id, title, accessible}]` des questions (ADR-0041 ; titre `null` si le document n'est plus accessible) |
| PATCH | `/conversations/{id}` | auteur | renommer (`{title}`) |
| POST | `/messages/{id}/feedback` | auteur | `{value: 1 \| -1 \| 0}` : réponse utile, à revoir, avis retiré ; audit `message.feedback` ; compté au tableau de bord (`feedback_30d`) |
| GET | `/tour` | utilisateur | visite guidée (ADR-0078) : `{documents: [titre…]}`, au plus 3 documents prêts que l'utilisateur peut lire, pour proposer une première question |
| GET/PUT | `/me/preferences` | U et + | préférences de réponse (ADR-0042, ADR-0069) : `{longueur: courte\|detaillee\|null, presentation: listes\|paragraphes\|null, ton: chaleureux\|direct\|null, niveau: simple\|expert\|null, agent: uuid\|null}` ; `agent` : agent visible seulement (422 sinon), renvoyé `null` s'il ne l'est plus, jamais transmis au modèle ; toute autre valeur refusée (422) ; audit `user.preferences` |
| POST | `/conversations/{id}/rewind` | auteur | « Réessayer » / « Modifier » : retire sa dernière question et ce qui la suit, ou, avec `{answer_id}`, la question à laquelle cette réponse répond et tout ce qui suit ; renvoie `{question}` ; 404 s'il n'y en a plus ou si la réponse n'est pas de cette conversation ; audit `conversation.rewind` |
| DELETE | `/conversations/{id}` | auteur | suppression réelle (messages et citations effacés ; audit `conversation.delete`) |
| GET | `/conversations/{id}/export?format=pdf\|docx\|md[&message_id=]` | auteur | export de la conversation, ou d'une réponse avec sa question ; sources citées (document, pages, source, date) ; mêmes règles de droits que la lecture ; audit `conversation.export` |
| GET | `/conversations/{id}/messages/{mid}/fichier?format=xlsx\|pptx\|html\|html-relecture\|zip\|docx` | auteur | fichier d'une réponse (ADR-0086), fabriqué au téléchargement : classeur (extraits en commentaires, feuilles Sources et Traçabilité), présentation (extraits dans les notes), page web à publier (sans référence interne) ou de relecture (sources et extraits), code (zip avec LISEZMOI et SOURCES), texte rédigé (Word) ; droits de la lecture, 409 `message.masked` si un document cité n'est plus accessible, 404 sinon ; audit `conversation.production` |
| GET | `/conversations/{id}/messages/{mid}/apercu[?vue=classeur\|diapositives\|page\|code\|document]` | auteur | aperçu dans l'application (ADR-0087) : le contenu du fichier en données (feuilles et cellules avec leurs renvois, diapositives, fichiers de code, blocs du texte), `sources` (rang, document, référence, extrait) et `tracabilite` ; vue par défaut : celle de la forme ; mêmes droits et erreurs que `…/fichier` ; audit `conversation.preview`. `…/fichier?format=html\|html-relecture&apercu=1` : la page web servie `inline`, isolée (CSP `sandbox`, `frame-ancestors 'self'`) ; 422 `preview.unsupported` pour un autre format |
| GET | `/conversations/{id}/messages/{mid}/execution` | auteur | résultat du code d'une réponse (ADR-0088) : page HTML avec ses CSS et JavaScript de la même réponse intégrés (ou SVG, CSS, JavaScript seuls), servie `inline` avec CSP `sandbox allow-scripts`, `connect-src 'none'`, `frame-ancestors 'self'` (origine opaque, aucun réseau) ; ressources extérieures jamais chargées ; 422 `code.not_runnable` si rien n'est exécutable ; droits et erreurs de `…/fichier` ; audit `conversation.run` ; `?couleurs=r,v,b:r,v,b;…` : palette essayée dans l'aperçu (ADR-0100), admise aussi par `…/fichier` |
| GET | `/sites/options` | U et + | formulaire « Créer un site » (ADR-0111) : `{styles: [{id, nom, description, fond, voile, texte, accent}], couleurs: [{nom, rgb}], photos, images_max}` |
| GET | `/sites/photos?sujet=&limite=` | U et + | photothèque livrée, les plus proches du sujet d'abord ; sans sujet, tout le catalogue : `{photos: [{id, alt, largeur, hauteur, teinte, cadre, auteur, page, licence}], total}` ; `/sites/photos/{id}?largeur=80..1600` : l'image WebP |
| GET, POST | `/sites/images[?logo=true]` | U et + | photos et logos de la personne, visibles d'elle seule. POST : corps binaire (15 Mo au plus ; JPEG, PNG, WebP, AVIF, GIF) ⇒ 201 `{id, genre, largeur, hauteur, teinte}`, réduite et sans informations cachées ; 413 au-delà de 15 Mo, 422 si l'image est illisible ou si les 120 places sont prises |
| GET, DELETE | `/sites/images/{ref}` | auteur | l'image, ou son retrait ; 404 pour toute autre personne |
| GET | `/conversations/{id}/messages/{mid}/partage[?couleurs=…]` | auteur | ce qu'un lien donnerait à lire (ADR-0101) : `{permis, motif, titre, documents: [{titre, informations}], a_completer, a_verifier, durees, lien}` ; `motif` : `eteint`, `personne`, `admins` ; `lien` : le lien déjà ouvert de cette conversation, avec `change` si la page a changé depuis ; 422 `share.not_a_page` si la réponse n'est ni un site ni un code qui s'exécute |
| POST | `/conversations/{id}/messages/{mid}/partage` | auteur, selon la règle | `{jours?, couleurs?, lien?}` ⇒ 201, le lien et son adresse ; avec `lien`, met à jour la page à la même adresse ; 403 `share.<motif>`, 409 `share.gone` ou `share.keys`, 413 `share.too_large`, 503 `share.host` ; audit `share.create` ou `share.update` |
| GET | `/partages` | U | mes liens, ouverts et fermés : `etat` (`ouvert`, `arret` : arrêt demandé, `arrete`, `fini`), `raison`, `fin`, `modifies` (documents changés depuis) |
| PATCH / DELETE | `/partages/{id}` | auteur (arrêt : aussi OA) | `{jours}` : nouvelle durée à partir d'aujourd'hui, audit `share.extend` ; arrêt ⇒ `{arrete}`, `false` si l'hébergement ne répond pas encore, audit `share.stop` |

`/chat/{id}` du cahier des charges est couvert par `/conversations/{id}`.

### Agents (ADR-0060)

Un agent restreint, il n'élargit jamais : son périmètre devient un filtre, appliqué après les droits
de la personne qui pose la question. Détails : `docs/AGENTS.md`.

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/agents/templates` | U et + | modèles prêts à l'emploi : `{key, name, icon, color, description, default_task, instructions, starters}` |
| GET | `/agents` | U et + | agents visibles (privés à soi, partagés avec soi ou un de ses groupes, toute l'organisation) ; `can_share` : la personne peut partager ; `instructions` et `grants` seulement si elle peut modifier |
| GET | `/agents/{id}` | U et + | détail, consignes comprises (lecture seule pour qui ne peut pas modifier) ; 404 `agent.not_found` s'il n'est pas visible |
| POST | `/agents/prepare` | U et + | `{need}` (8 à 600 caractères) ⇒ `{draft, proofs: [{question, document_id, title}], missing, by_ai}` : brouillon à relire, rien n'est enregistré ; recherche avec les droits de la personne ; compte pour une question ; 503 `search.busy` ; audit `agent.prepare`, des nombres seulement (ADR-0104) |
| POST | `/agents` | U et + | `{name, description, icon, color, instructions, default_task, starters, web, model_id, visibility, template, scope: {space_ids, source_ids}, grants}` ; partage réservé à l'administrateur (403 `agent.share_forbidden`) ; périmètre limité à ses espaces (422 `agent.bad_scope`) ; audit `agent.create` sans les consignes |
| PUT | `/agents/{id}` | auteur, OA, SA | mêmes champs ; 403 `agent.forbidden` ; audit `agent.update` ou `agent.share` |
| DELETE | `/agents/{id}` | auteur, OA, SA | les conversations restent, sans agent ; audit `agent.delete` |

### Workflows (ADR-0062)

Tâches, validations humaines et circuits. Détails : `docs/WORKFLOWS.md`. Erreurs : `{code, title}`
(`task.not_found` 404, `task.forbidden` 403, `task.not_validator` 403, `task.blocked`,
`task.decided`, `task.comment_required`, `workflow.closed` 409, `task.bad_assignee`,
`task.bad_document` 422…). L'audit ne contient jamais le texte des tâches ni des commentaires.

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/tasks/people` | U et + | personnes à qui confier une tâche : `{id, name, me}` (comptes actifs, ni auditeurs ni désactivés) |
| GET | `/tasks/templates` | U et + | modèles de circuit : `{key, name, description, steps: [{kind, title}]}` |
| GET | `/tasks/summary` | U et + | `{open, unseen, overdue}` pour la personne |
| GET | `/tasks?view=moi\|confiees\|circuits\|toutes&etat=ouvertes\|closes\|toutes&message_id=` | U et + | tâches visibles (`toutes` : administrateur) ; `message_id` : ce qui a été créé depuis cette réponse (auteur de la conversation) ; chaque tâche porte `can: {edit, status, decide, delete, comment}` ; circuits pour `view=circuits` |
| GET | `/tasks/{id}` | visible | détail, fil d'activité, étapes du circuit ; marque la tâche vue pour la personne affectée ; document lié montré seulement s'il est lisible |
| POST | `/tasks` | U et + | `{title, description?, kind: tache\|validation, priority?, due_date?, assignee_id?, document_id?, message_id?, origin?}` ; audit `task.create` |
| PATCH | `/tasks/{id}` | auteur, OA | titre, description, priorité, échéance (`clear_due_date`), personne affectée ; audit `task.update` / `task.assign` |
| POST | `/tasks/{id}/status` | affectée, auteur, OA | `{status}` ; une étape terminée ouvre la suivante ; audit `task.status` |
| POST | `/tasks/{id}/decision` | personne affectée | `{decision: approuve\|corrections\|refuse, comment?}` (commentaire obligatoire sauf approbation) ; audit `task.decision` |
| POST | `/tasks/{id}/comments` | visible | `{body}` (2 000 caractères) ; audit `task.comment` |
| DELETE | `/tasks/{id}` | auteur, OA | hors circuit seulement ; audit `task.delete` |
| POST | `/workflows` | U et + | `{title, description?, template?, document_id?, message_id?, steps: [{kind, title, description?, assignee_id, due_date?}]}` (2 à 8 étapes) ; audit `workflow.create` |
| GET | `/workflows/{id}` | participant, OA | circuit, étapes, fil d'activité |
| POST | `/workflows/{id}/cancel` | auteur, OA | `{comment?}` ; étapes ouvertes annulées ; audit `workflow.cancel` |
| POST | `/messages/{id}/actions` | auteur de la conversation | actions suggérées `{items: [{type, title, due_date, priority, detail, template?}], available, cached}` (4 au plus, échéance gardée seulement si la date figure dans la réponse) ; calculées une fois puis gardées ; 409 `message.masked` si la réponse est masquée ; audit `actions.suggest` |

### Entreprise : annuaire et provisionnement (ADR-0064)

Détails : `docs/ENTREPRISE.md`. Annuaire OpenID Connect = fournisseur `oidc` des routes
`/auth/oauth/{provider}/…` et `/admin/auth/providers/{provider}` ci-dessus.

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/admin/auth/providers` | OA | l'élément `oidc` ajoute `{label, issuer, jit, enforce, discovered}` |
| PUT | `/admin/auth/providers/oidc` | OA | `{enabled, label?, issuer, client_id, client_secret?, allowed_domains[], jit, enforce}` ; émetteur vérifié par découverte ; 422 `sso.bad_issuer`, `sso.jit_domains` (création à la première connexion sans domaine), `sso.issuer_mismatch`, `sso.bad_discovery`, `sso.unreachable` ; audit `auth.provider_update` |
| POST | `/admin/auth/providers/oidc/discover` | OA | `{issuer}` ⇒ `{issuer, endpoints: {authorization, token, userinfo?}}` sans rien enregistrer (« Vérifier ») ; mêmes erreurs 422 |
| GET | `/admin/scim` | OA | `{enabled, base_url, token: {prefix, created_at, last_used_at, created_by} \| null, managed: {users, groups}}` |
| POST | `/admin/scim/token` | OA | 201 `{token, prefix, base_url}` : jeton montré **une seule fois** (seul son hachage est gardé) ; l'ancien est révoqué ; audit `scim.token.create` |
| DELETE | `/admin/scim/token` | OA | 204 ; provisionnement arrêté ; audit `scim.token.revoke` |

SCIM 2.0 (RFC 7643, 7644), base `/api/v1/scim/v2`, en-tête `Authorization: Bearer scim_…`, type
`application/scim+json`, erreurs `urn:ietf:params:scim:api:messages:2.0:Error` (401 jeton absent
ou révoqué) :

| Méthode | Route | Contrat |
|---|---|---|
| GET | `/Users` | filtres `userName eq`, `externalId eq`, `emails.value eq`, `id eq` ; `startIndex`, `count` (≤ 100) |
| GET, PUT, PATCH, DELETE | `/Users/{id}` | PATCH : formes Entra ID et Okta (`active`, `userName`, `displayName`, `name.*`, `emails`, `externalId`) ; DELETE désactive et retire le compte, sessions révoquées ; 409 sur le dernier administrateur actif |
| POST | `/Users` | crée (rôle « utilisateur », sans mot de passe) ou réactive un compte retiré ; 409 `uniqueness` ; 403 limite de licence |
| GET | `/Groups` | filtres `displayName eq`, `externalId eq` ; `excludedAttributes=members` |
| GET, PUT, PATCH, DELETE | `/Groups/{id}` | groupes tenus par SCIM seulement ; PATCH `members` (`add`, `remove`, `replace`, `members[value eq "…"]`) ; DELETE retire aussi les accès du groupe |
| POST | `/Groups` | crée, ou réclame un groupe Ragoria du même nom |
| GET | `/ServiceProviderConfig`, `/ResourceTypes`, `/Schemas` | capacités annoncées (PATCH oui ; bulk, tri, mot de passe, ETag non) |

### Modèles IA (phase 5)

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/admin/ai` | OA | politique, fournisseurs (sans clé : `key_configured`), modèles, plafonds et leur état, consommation du mois |
| PUT | `/admin/ai/policy` | OA | `{mode, allow_external_questions, allow_external_documents, allow_fallback_to_external, notify_user_on_external}` ; incohérence ⇒ 422 ; effet immédiat (scénario 15) |
| PUT | `/admin/ai/web-search` | OA | `{enabled}` : recherche web de l'assistant (ADR-0056), désactivée par défaut ; refusée (422 `ai.web_search_policy`) si la politique interdit l'envoi des questions à l'extérieur. État dans `GET /admin/ai` (`web_search: {enabled, available}`) ; `GET /models` et `GET /auth/me` indiquent `web_search` (bouton « Web » proposé) |
| PUT | `/admin/ai/code-model` | OA | `{id?, reserve?}` : IA qui écrit le code et les sites (ADR-0100) ; `id` vide : l'IA habituelle, et le compte relié pour le code est retiré avec sa clé ; `reserve` : ce modèle ne répond plus aux autres questions ; audit `ai.code_model` |
| POST | `/admin/ai/providers` | OA | `{kind, name, endpoint?, locality?, api_key?}` ; Ollama toujours local, OpenAI et Gemini toujours externes ; clé chiffrée, jamais renvoyée |
| PATCH / DELETE | `/admin/ai/providers/{id}` | OA | nom, adresse, activation, nouvelle clé (l'ancienne est supprimée) |
| POST | `/admin/ai/models` | OA | `{provider_id, name, priority, temperature?, max_output_tokens?, context_window?, max_concurrency?, input_cost_per_mtok?, output_cost_per_mtok?}` |
| PATCH / DELETE | `/admin/ai/models/{id}` | OA | mêmes champs que la création, tous facultatifs ; `max_concurrency` de 1 à 64 (« réponses simultanées » de l'écran IA) ; tracé dans l'audit |
| POST | `/admin/ai/models/{id}/test` | OA | test de disponibilité sans envoi de contenu ; un modèle n'est proposé qu'après un test réussi |
| PUT | `/admin/ai/limits` | OA | plafonds de consommation **externe** par jour et par mois (jetons ou coût estimé), alerte à 80 %, coupure de l'externe au dépassement |
| GET | `/models` | U et + | modèles que l'utilisateur peut choisir maintenant (politique et plafonds appliqués) ; `external_blocked_by_limit`, `notify_on_external` (scénario 14) |

Le chat accepte `model_id` : s'il n'est plus autorisé, le modèle autorisé de plus haute priorité répond.

### IA de cet ordinateur et choix de l'IA (ADR-0094)

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET / PUT | `/admin/ai/choice` | OA | qui répond : l'IA en ligne ou celle de l'ordinateur, et ce qui est disponible |
| POST / DELETE | `/admin/ai/account` | OA | compte chez un service d'IA : clé essayée, modèles lus, question d'essai, puis enregistrement chiffré |
| GET | `/admin/ai/local` | OA | modèles proposés selon la mémoire, installation en cours, vitesse mesurée ; `{available: false}` hors de l'application Windows, où installer, arrêter et retirer répondent 404 |
| POST / DELETE | `/admin/ai/local` | OA | installer (202) ou retirer l'IA de l'ordinateur |
| POST | `/admin/ai/local/cancel` | OA | arrêter le téléchargement ; il reprendra où il s'est arrêté |

### Application Windows (ADR-0095)

Ces routes répondent 404 hors de l'application Windows.

| Méthode | Route | Accès | Contrat |
|---|---|---|---|
| POST | `/desktop/opened` | fenêtre seule (`X-Urag-Desktop-Secret`) | `{paths}` : fichiers et dossiers choisis dans l'Explorateur ; `{count}` |
| GET / DELETE | `/desktop/opened` | OA | `{files: [{id, name, size, document_id}], folders: [{id, name, path, count}]}` ; `document_id` si Ragoria lit déjà ce fichier. DELETE : oublier |
| GET | `/desktop/opened/{id}` | OA | contenu d'un fichier annoncé, et de lui seul |
| GET | `/desktop/folders` | OA | dossiers habituels de l'ordinateur, comptés sans rien ouvrir : `{items: [{kind, name, path, count, complete, cloud, kinds, newest, added}]}` |
| POST | `/desktop/folders` | OA | `{paths}` ⇒ 201 `{added, already}` : une source par dossier, relue toutes les trois minutes |
| GET | `/desktop/reminder` | fenêtre seule | `{day, title, body}` à annoncer, vide avant 8 h ; la fenêtre ne montre qu'un rappel par jour |

### Comptes reliés en un clic (ADR-0096)

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/connexion/services` | U, DA, OA | `{personal: [{id, available, own}], organisation: [{id, available}], reason}` ; `reason` ∈ `null`, `eteint`, `injoignable`, `https` |
| POST | `/connexion/{service}` | U, DA, OA ; Notion, Slack et Google Workspace : DA, OA | `{url, etat}` : page d'accord à ouvrir ; 404 service inconnu ou pas encore ouvert, 422 adresse non sécurisée, 503 relais injoignable |
| GET | `/connexion/suivi?etat=` | U, DA, OA | application Windows : `{state: waiting \| done \| expired, to?}`, où en est l'accord donné dans le navigateur |
| GET | `/connexion/retour` | page ouverte par le relais | échange le billet contre le jeton, crée ou met à jour le compte, puis ramène dans Ragoria |

### Administration et exploitation

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/mises-a-jour` | tous | version de Ragoria (ADR-0141) : `{version, nouveautes[], store, suivie, prevenir, verifie, suivante: {version, taille, nouveautes[], lien} \| null}` ; `nouveautes` n'est rempli qu'après une mise à jour ; `suivie` : application Windows, hors Microsoft Store, pour l'administrateur ; le site est interrogé au plus une fois par jour |
| POST | `/mises-a-jour/verifier` | OA, application Windows | cherche maintenant ; 503 `update.unreachable`, 404 `update.elsewhere` ailleurs |
| PUT | `/mises-a-jour` | OA, application Windows | `{prevenir}` : être prévenu ou non |
| GET | `/admin/entretien` | OA | état de Ragoria (ADR-0095) : `{documents, index: {available, lost, restoring}, failed, pending, away: [{name, reason}], last_backup, disk, database_bytes}` |
| POST | `/admin/entretien` | OA, application Windows | 202 `{restored, retried, removed}` : remet dans l'index ce qui manque, retente les échecs, retire les restes d'anciens documents |
| GET | `/admin/assistance` | OA | assistance (ADR-0136) : `{accord, client, poste, envoye, echec, cause, a_retirer, message, apercu, demandes, contact}` ; `apercu` est l'état technique tel qu'il partirait à cet instant ; 404 `assistance.off` si `URAG_ASSISTANCE=0` ou en démonstration |
| PUT | `/admin/assistance` | OA | `{accord, client, poste}` : accepter (la fiche part aussitôt), changer les noms, ou retirer son accord (l'équipe efface tout ; injoignable, l'effacement est repris) ; audit `assistance.on`, `assistance.off` |
| POST | `/admin/assistance/envoyer` | OA | envoie la fiche maintenant ; 409 `assistance.no_consent` sans accord |
| GET | `/admin/assistance/message` | OA | ce que l'équipe a écrit et que personne n'a lu : `{message: {le, texte} \| null, reponses: [{numero, sujet}]}` ; l'équipe est interrogée au plus toutes les cinq minutes |
| POST | `/admin/assistance/lu` | OA | 204 : le message de l'équipe a été lu |
| POST | `/admin/assistance/demandes` | OA | `{sujet, message, nom?, courriel?, telephone?}` ⇒ 201 `{numero, sujet, cree, limite, etat, nouvelle}` ; 422 `assistance.message`, `assistance.courriel`, `assistance.telephone` ; 503 si l'équipe est injoignable ; audit `assistance.request` |
| GET | `/admin/assistance/demandes/{numero}` | OA | la conversation ; 404 si la demande n'a pas été écrite d'ici ; `{efface: true}` si elle n'existe plus chez l'équipe |
| POST | `/admin/assistance/demandes/{numero}` | OA | `{geste: ajouter \| avis \| fermer \| effacer, texte?, satisfait?}` |
| GET | `/admin/connect/apps` | OA | applications des connecteurs en un clic : `{items: [{kind, configured, origin, client_id, redirect_uri}]}` ; `origin` ∈ `organisation`, `connexion`, `installation` ; secret jamais renvoyé |
| PUT | `/admin/connect/apps/{kind}` | OA | `{client_id, client_secret?}` (secret chiffré ; vide = garder l'ancien ; 422 `connect.incomplete` sans secret) ; audit `connect.app_update` |
| DELETE | `/admin/connect/apps/{kind}` | OA | efface l'application et son secret ; les sources créées restent ; audit `connect.app_delete` |
| GET | `/admin/health` | public restreint (réseau local) : `{status}` ; OA, SA : détail par service | état de PostgreSQL, Qdrant, Ollama, connecteurs, worker |
| GET | `/metrics` | réseau interne seulement (non publiée par le relais) | indicateurs Prometheus (section 15) |
| GET | `/admin/dashboard` | OA, SA, DA | chiffres de la section 10.3 |
| GET | `/admin/audit` | AU, OA, SA | journal filtré, paginé, exportable |
| GET | `/admin/jobs` | DA, OA, SA | file de tâches, progression, erreurs |
| POST | `/admin/jobs/{id}/retry`, `/cancel` | DA, OA, SA | — |
| GET/PUT | `/admin/settings` | OA, SA | paramètres RAG : `{log_question_text, context_passages (2 à 12), reconstruction}` ; `reconstruction` (vrai par défaut, ADR-0046) : texte mal reconnu reconstitué et marqué ⟦ ⟧, valeurs (chiffres, dates, montants) jamais devinées ; audit `settings.rag` |
| POST | `/admin/backup` | OA, SA | 202 + tâche |
| GET | `/admin/backups` | OA, SA | historique |
| GET | `/admin/license` | OA | état (`active`, `expired`, `unlicensed`), limites, usage, historique, `verifiable` (clé publique présente) |
| POST | `/admin/license` | OA | `{document}` : fichier de licence signé ; 422 `license.invalid` ou `license.other_organization`, 409 `license.exists` ; la licence précédente est remplacée (ADR-0029). Les créations d'utilisateurs et de sources au-delà des limites renvoient 403 `license.limit` |
| GET | `/admin/license/shop` | OA | achat en ligne (ADR-0079) : `enabled` (`URAG_BOUTIQUE_URL` réglé, hors démonstration), `active_users`, `next_start` (lendemain de l'échéance en cours), `pending` (commande non payée) ; ne contacte pas la boutique |
| GET | `/admin/license/shop/price` | OA | tarif lu auprès de la boutique : `open`, `price_per_user_month`, `currency`, `durations`, `sandbox` ; 404 `shop.disabled` |
| POST | `/admin/license/shop/order` | OA | `{users, months, return_url}` : commande à la boutique, renvoie `checkout_url` (page SasPay) ; 422 `license.too_few_users`, `shop.no_email` ; jeton de la commande chiffré côté serveur ; audit `license.order` |
| POST | `/admin/license/shop/check` | OA | `status` : `none`, `pending` (+ `checkout_url`), `activated` (licence vérifiée et activée, audit `license.activate` avec la commande), `expired`, `cancelled` |
| DELETE | `/admin/license/shop/order` | OA | renoncer à la commande non payée (audit `license.order_abandon`) |

### Renommage assisté (ADR-0040)

Rien n'est renommé sans décision explicite sur le nom exact affiché. Droit de décider :
DA, OA, SA sur une source « fichiers locaux » dont le renommage est activé ; propriétaire seul
pour sa source « Mes documents ».

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET/POST | `/admin/naming-rules` | DA, OA, SA | règles de nommage ; `{name, definition, is_default}`, 422 `renaming.invalid_rule` avec la raison |
| PUT/DELETE | `/admin/naming-rules/{id}` | DA, OA, SA | — |
| PUT | `/admin/sources/{id}/renaming` | DA, OA, SA | `{enabled, rule_id}` : verrou d'écriture de la source (fermé par défaut ; « fichiers locaux » seulement) |
| POST | `/renaming/batches` | droit de décider | `{source_id, document_ids?, limit}` : lot de propositions « en attente » ; 403 `renaming.disabled`, 409 `renaming.no_rule` |
| GET | `/renaming/batches?source_id=` | droit de décider | 20 derniers lots |
| GET | `/renaming/batches/{id}` | créateur du lot ou DA | lot, propositions, champs relevés et passages justificatifs |
| POST | `/renaming/proposals/{id}/propose` | droit de décider | relève les champs dans le document (IA selon la politique de l'organisation) et propose un nom ; `proposed`, `incomplete` ou `unchanged` ; 503 `renaming.ai_unavailable` |
| POST | `/renaming/batches/{id}/decisions` | droit de décider | `{decisions: [{proposal_id, action: approve|refuse, name}]}` : `applied`, `refused`, `stale` (fichier modifié depuis la proposition), `failed` (nom déjà pris…) ; audit `document.rename` |
| POST | `/renaming/batches/{id}/revert` | droit de décider | rend leur ancien nom aux fichiers du lot restés inchangés ; audit `document.rename_revert` |

---

### API publique et clés d'API (ADR-0084)

Routes publiques sous `/api/public/v1` (clé `rgr_…`, schéma OpenAPI toujours publié) : voir
`docs/API_PUBLIQUE.md`. Administration des clés dans `/api/v1` :

| Méthode | Route | Rôles | Contrat |
|---|---|---|---|
| GET | `/admin/api-keys` | OA | `{base_url, plan, usage: {used, limit, remaining, resets_at, warning}, active_keys, items}` (`warning` : 80 % du quota atteints) ; une clé : `{id, name, prefix, account, spaces, scopes, created_at, created_by, expires_at, last_used_at, revoked_at, status, usage_month}` (révoquées depuis moins de 90 jours comprises) ; jamais la clé |
| POST | `/admin/api-keys/reach` | OA | `{account_id?, space_ids[]}` ⇒ `{account, spaces, documents, ready, personal_included: false, beyond_yours}` : portée avant création, aucun titre de document ; `beyond_yours` : documents que le compte lit et pas l'administrateur |
| POST | `/admin/api-keys` | OA | `{name, account_id?, space_ids[], scopes[], expires_in_days?}` ⇒ 201, la clé (`key`) montrée une seule fois et sa portée ; 409 `api.key_limit` (offre), 422 `api.bad_account` (compte inactif ou auditeur seul), 422 `api.bad_scope` (espace personnel ou inaccessible au compte), 403 `api.account_wider` (le compte lit des documents que l'administrateur ne lit pas) ; audit `api.key.create` |
| PATCH | `/admin/api-keys/{id}` | OA | `{name?, scopes?, space_ids?}` ; audit `api.key.update` |
| POST | `/admin/api-keys/{id}/rotate` | OA | nouvelle valeur (montrée une fois), mêmes réglages, consommation et conversations ; l'ancienne refusée dès l'appel suivant ; 404 si révoquée ou expirée ; audit `api.key.rotate` |
| DELETE | `/admin/api-keys/{id}` | OA | révocation immédiate ; 404 `api.key_not_found` ; audit `api.key.revoke` |
| GET | `/admin/api/plan` | OA | offre en vigueur (`source` : `defaut`, `licence`, `reglage`) et les trois offres |
| PUT | `/admin/api/plan` | SA | `{plan: gratuit\|particulier\|entreprise\|null, monthly_requests?, per_minute?, max_keys?}` (valeurs sur devis : Entreprise seulement, 422 `api.plan_custom`) ; audit `api.plan` |

---

### 2.1 Routes du contrat de phase 0 non livrées

| Route prévue | État | Raison, et ce qui la remplace |
|---|---|---|
| `GET/PUT/DELETE /users/{id}` | remplacées | `PATCH /users/{id}` (modification partielle) ; pas de suppression, la désactivation suffit et conserve l'audit |
| `GET/POST /users/{id}/links` | remplacées | correspondance des comptes par source : `GET /sources/{id}/identities`, `/principal-links` (ADR-0016) |
| `GET /chunks/{id}` | non nécessaire | les extraits cités sont renvoyés avec la réponse et relus avec la conversation, droits revérifiés (`GET /conversations/{id}`) |
| `POST /chat/{id}/cancel` | non nécessaire | le bouton « Arrêter » ferme le flux SSE de `POST /chat` ; le serveur cesse alors d'envoyer la réponse |
| `GET /sources/{id}/browse` | différée | exploration utile au connecteur M-Files, non livré tant qu'un coffre de test n'est pas disponible (aucun point d'accès inventé) |
| `GET /admin/metrics` | remplacée | `GET /admin/dashboard` (interface) et `/metrics` Prometheus (supervision) |
| `GET /admin/jobs/{id}` | non nécessaire | `GET /admin/jobs` renvoie l'état détaillé de chaque tâche |
| `POST /admin/restore` | volontairement absente | restauration par `restore.sh prepare` puis `confirm` sur le serveur (DEPLOYMENT.md §4) : elle arrête les services et remplace la base, ce qu'une API servie par ces mêmes services ne peut pas faire sans risque |
| `GET/POST /admin/organizations` | différée | une installation sert une organisation (décision Q2), créée par `install.sh` |

---

## 3. Flux `/chat` (Server-Sent Events)

Ordre des évènements :

```
event: meta        data: {"message_id": "...", "conversation_id": "...",
                          "model": {"id": "...", "name": "qwen3:8b", "locality": "local"}}
event: sources     data: {"candidates": 12}                 # nombre de passages autorisés retenus
event: token       data: {"text": "Le loyer mensuel est "}  # répété
event: citations   data: {"items": [{"rank": 1, "document_id": "...", "title": "Contrat de bail 2024",
                          "source": "Coffre M-Files", "pages": [3, 3], "excerpt": "...",
                          "version": "5", "open_url": "/api/v1/documents/…/open",
                          "warning": null}]}
event: done        data: {"insufficient": false, "answer": "...", "tokens_in": 3120, "tokens_out": 210,
                          "removed_citations": 0}
```

§8.2 du cahier des charges : `warning` signale un extrait issu d'une page mal reconnue par l'OCR ou
d'un document incomplet (pages illisibles) ; la réponse finale (`done.answer`) le mentionne
toujours (« Attention : … [n] »), même si le modèle l'a oublié. Quand les documents ne suffisent
pas, `done.documents_non_lus` compte les documents accessibles à l'utilisateur mais non lus
(illisibles, en échec ou en cours d'indexation) : la réponse s'y trouve peut-être.

Recherche web (ADR-0056) : avec `web: true`, organisation autorisée, quand aucun passage n'est
trouvé ou que la réponse sur les documents est insuffisante, l'assistant cherche sur le web.
Évènements `web` : `{"etape": "recherche"}` (la réponse sur les documents, déjà envoyée, est
remplacée), `{"etape": "reponse", "model", "resultats"}`, ou `{"etape": "indisponible" |
"aucun_resultat", "detail"?}`. Les citations web portent `web: true`, `url`, `source` (site) et
`modified` (date de publication) ; `meta.web` et `done.web` l'indiquent aussi. Gardées avec le
message (`messages.web_sources`), elles reviennent dans `GET /conversations/{id}` (`web: true`).

Reprise (§8.4) : un message qui demande seulement de retravailler la réponse précédente (« Résume »,
« Plus simplement », « En 3 points », « Traduis en anglais ») réutilise les passages qu'elle citait,
relus avec les droits du moment, sans nouvelle recherche ; `meta.reprise` vaut alors `true`. Sans
renvoi [n] du modèle, ces sources sont rattachées comme citations déduites.

- Si la politique impose de prévenir avant un appel externe, un évènement
  `external_notice` est envoyé avant tout `token`.
- Progression (ADR-0080) : `progression` `{etape}` annonce l'étape qui commence, avant `meta` :
  `reformulation` (question de suite envoyée au modèle), `recherche`, `comparaison` (versions),
  `lecture` `{passages, documents}` (juste avant l'appel au modèle ; 3 titres au plus, ceux des
  passages transmis) ou `reflexion` (discussion sans extrait). Chercher les événements par leur nom :
  `meta` n'est pas forcément le premier. IA occupée (ADR-0110) : `attente` `{secondes}`, une fois par
  seconde, puis l'étape interrompue est annoncée de nouveau ; 90 secondes au plus par question.
- Analyses avancées (ADR-0061) : `etape` `{phase: "plan", questions}`, puis `{phase: "recherche", index,
  total, question, trouves}` pour chaque recherche, puis `{phase: "redaction"}` (recherche approfondie,
  avant `meta`) ; `versions` `{document, ancienne, actuelle, ajouts, retraits, modifications,
  changements: [{type, avant, apres}], tronque?}` (comparaison de versions, avant `meta`). Les
  citations portent `versions` (nombre de versions de contenu du document) et, pour une comparaison,
  `version_tag` (`ancienne` ou `actuelle`). La conversation relue renvoie `analysis` pour chaque
  réponse (démarche ou relevé ; `null` si le document comparé n'est plus accessible).
- Agents et espaces (ADR-0060) : des évènements `notice` `{code, message}` peuvent précéder `meta` :
  `agent.unavailable` (l'agent de la conversation n'est plus visible : l'assistant général répond)
  et `scope.empty` (le périmètre demandé, croisé avec celui de l'agent, ne contient aucune source).
- `error` (problem+json) peut survenir à tout moment ; la génération est alors
  arrêtée proprement.
- Les citations ne sont envoyées qu'**après** validation : seules les références
  correspondant à un passage fourni sont conservées (`removed_citations` compte
  les références écartées).

---

## 4. Tests de contrat prévus

- Matrice **rôle × route** générée depuis les tableaux ci-dessus : chaque route est
  appelée avec chaque rôle ; le code attendu (200/403/404) est vérifié.
- Toute route sur un identifiant est testée avec un identifiant d'une autre
  organisation ⇒ 404.
- Aucune réponse ne contient de champ `password`, `password_hash`, `api_key`,
  `ciphertext`, `credentials` (vérification automatique sur toutes les réponses
  des tests).

### Démonstration publique (ADR-0047)

Avec `URAG_DEMO=true`, les actions d'écriture sur les sources (création, modification, suppression,
activation, test, synchronisation, identifiants, manuscrit, import des correspondances), le renommage
(règles, réglage par source, propositions, décisions, retour arrière), la sauvegarde et l'import de
licence répondent `403 demo.desktop_only` « Disponible dans l'application de bureau » à tout compte
qui n'est pas administrateur de l'organisation. La consultation reste possible.

Sans ce réglage, les comptes ouverts par le site (groupe « Démonstration » d'une organisation préparée par le compte de
service, ADR-0077) reçoivent les mêmes réponses, et `GET /auth/me` leur renvoie `demo: true`. Les autres comptes de la même
installation ne changent pas.
