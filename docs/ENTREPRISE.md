# Entreprise — architecture détaillée (connexion unique et provisionnement)

Décision : [ADR-0064](DECISIONS/ADR-0064-entreprise-sso-scim.md). Code : `core/src/urag_core/sso.py`,
`services/api/src/urag_api/routes/oauth.py` (fournisseur `oidc`), `routes/scim.py`,
`routes/auth.py` (`sso_blocks`), `routes/recovery.py` (`/auth/login-page`),
`apps/web/src/components/Enterprise.tsx`, `apps/web/src/pages/Login.tsx`. Migration 0025.

Normes suivies, sans aucune extension inventée : OpenID Connect Core 1.0, OpenID Connect
Discovery 1.0, RFC 7636 (PKCE), RFC 7643 et RFC 7644 (SCIM 2.0).

## 1. Objets

| Objet | Rôle |
|---|---|
| `settings` clé `auth.oauth.oidc` | réglage de l'annuaire : `enabled`, `label`, `issuer`, `endpoints` (lus par découverte), `client_id`, `secret_id` (secret chiffré dans `secrets`), `allowed_domains`, `jit`, `enforce` |
| `user_identities` | rattachement (émetteur, `sub`) → compte ; unique par organisation ; créé à la première connexion réussie |
| `scim_tokens` | jeton SCIM : préfixe affichable, **hachage SHA-256** seulement, auteur, dates de création, de dernière utilisation et de révocation ; un seul actif par organisation |
| `users.external_id`, `users.managed_by`, `users.deprovisioned_at` | identifiant dans l'annuaire, compte tenu par SCIM, compte retiré par SCIM (contrainte : retiré ⇒ désactivé) |
| `groups.external_id`, `groups.managed_by` | groupe tenu par SCIM |
| `urag_scim_org(hash)` | fonction `SECURITY DEFINER` (propriétaire `urag_auth`) : organisation d'un jeton actif, lue avant de connaître l'organisation |

Toutes les tables ont `org_id` et la politique RLS `org_isolation` (FORCE RLS).

## 2. Connexion unique (OpenID Connect)

```
Navigateur ── GET /auth/oauth/oidc/start ──► Ragoria : state, nonce, PKCE dans un cookie signé (10 min)
           ◄─ 302 vers authorization_endpoint (scope « openid email profile »)
Annuaire   ── 302 /auth/oauth/oidc/callback?code&state ──► Ragoria
Ragoria    ── POST token_endpoint (TLS, code + code_verifier + secret) ──► jeton d'identité
           contrôles : iss = émetteur, aud contient client_id (azp si plusieurs), exp, nonce
           userinfo_endpoint si l'adresse manque (sub identique exigé)
           resolve_account → session ouverte, 303 vers / ; sinon 303 /connexion?oauth=<motif>
```

1. **Découverte** : `<émetteur>/.well-known/openid-configuration` ; l'`issuer` annoncé doit être
   exactement l'émetteur saisi (sans `/` final) ; points d'autorisation et de jeton en `https`.
   Faite par « Vérifier » (sans rien enregistrer) et à l'enregistrement si l'émetteur change ou si
   l'annuaire est activé.
2. **Jeton d'identité** : reçu directement du point de jeton en TLS (Core §3.1.3.7, point 6) ;
   tolérance d'horloge de 120 s. Signature non vérifiée, voir l'ADR (alternatives écartées).
3. **Rattachement** (`resolve_account`) : identité connue → compte ; sinon compte **actif** unique
   à la même adresse → identité créée (`auth.identity_link`) ; sinon création si `jit` (adresse
   dans un domaine autorisé, licence respectée, rôle « utilisateur », `user.create` avec
   `methode: sso`). Une adresse déjà rattachée à un autre `sub` du même émetteur est refusée
   (`conflict`) : un annuaire qui réattribue une adresse n'ouvre pas le compte de l'ancienne personne.
4. **Motifs de refus** affichés sur l'écran de connexion : `expired`, `refused`, `unverified`,
   `domain`, `no_account`, `locked`, `disabled`, `bad_token`, `conflict`, `no_email`, `license`,
   `error`. Chaque refus est tracé (`auth.login`, `outcome: failure`, `motif`).
5. **SSO obligatoire** (`enforce`) : `POST /auth/login` répond 403 `auth.sso_required` aux comptes
   sans rôle administrateur, **après** vérification du mot de passe (rien n'est révélé à qui ne le
   connaît pas). L'écran de connexion met le bouton de l'annuaire en premier et replie le mot de
   passe derrière « Se connecter avec un identifiant et un mot de passe » (accès de secours des
   administrateurs).
6. Le bouton de l'annuaire est aussi proposé dans l'application Android : contrairement à Google,
   les annuaires d'entreprise acceptent l'affichage web intégré. Il n'existe pas dans l'application
   Windows (compte local, ADR-0033).

## 3. Provisionnement SCIM 2.0

Base : `/api/v1/scim/v2`, type de contenu `application/scim+json`, jeton porteur `scim_…`.

| Ressource | Opérations |
|---|---|
| `Users` | GET (filtres `userName`, `externalId`, `emails.value`, `id` avec `eq` ; `startIndex`, `count` ≤ 100), GET par id, POST, PUT, PATCH, DELETE |
| `Groups` | GET (filtres `displayName`, `externalId` ; `excludedAttributes=members`), GET par id, POST, PUT, PATCH (`members[value eq "…"]`), DELETE |
| `ServiceProviderConfig`, `ResourceTypes`, `Schemas` | lecture |

Règles :

- **Aucun rôle** ni mot de passe par SCIM. Un compte créé est « utilisateur ».
- `active: false` ou DELETE désactive et **révoque les sessions** ; DELETE marque aussi
  `deprovisioned_at` (le compte disparaît des listes SCIM). Un POST du même `userName` le réactive
  (licence vérifiée).
- Le **dernier administrateur actif** ne peut être ni désactivé ni supprimé (409).
- Un groupe créé dans Ragoria n'est jamais touché par SCIM, sauf s'il est réclamé par un POST du
  même nom. DELETE d'un groupe SCIM supprime aussi ses accès aux espaces et aux agents.
- Erreurs au format `urn:ietf:params:scim:api:messages:2.0:Error` (`status`, `detail`,
  `scimType` : `invalidFilter`, `invalidSyntax`, `invalidValue`, `invalidPath`, `noTarget`,
  `uniqueness`).
- `last_used_at` du jeton mis à jour au plus une fois par minute.
- Audit : `scim.user.*`, `scim.group.*`, `scim.token.create|revoke`, jamais le jeton.

## 4. Interface

Administration → Connexion (ordinateur et téléphone ; pas dans l'application Windows) :

- **Carte « Annuaire de l'entreprise »** : trois étapes numérotées, adresse de retour avec bouton
  « Copier » (confirmation sur place), émetteur + « Vérifier » (résultat sous le champ), identifiant,
  secret (jamais réaffiché ; champ vidé après envoi), domaines, puis trois options : afficher le
  bouton, créer le compte à la première connexion, connexion obligatoire (grisée tant que le bouton
  n'est pas affiché).
- **Carte « Provisionnement automatique (SCIM) »** : adresse SCIM à copier, jeton montré **une
  seule fois** dans un encadré à copier, puis seulement son début, sa date, son auteur et sa
  dernière utilisation ; remplacement et révocation avec confirmation ; nombre de comptes et
  groupes tenus par l'annuaire.
- **Badges** : « Annuaire » (compte ou groupe tenu par SCIM) et « SSO » (compte rattaché à
  l'annuaire) dans les listes d'utilisateurs et de groupes.
- Recherche de réglages : « sso », « scim », « entra », « okta »… mènent aux deux cartes.

## 5. Tests

- `core/tests/test_sso.py` : découverte, contrôles du jeton, personne, normalisation.
- `tests/integration/test_entreprise.py` : parcours OIDC complet contre un faux annuaire
  (rattachement, création, refus, SSO obligatoire, administrateur de secours) et provisionnement
  SCIM (création, filtres, PATCH Entra ID et Okta, groupes, dernier administrateur, retrait,
  réactivation, jeton révoqué).
- `database/tests/test_schema.sql` section 24 : RLS, contraintes, fonction `urag_scim_org`.
- Playwright : « entreprise : annuaire OpenID Connect et jeton SCIM affiché une seule fois » et
  « réglages de l'annuaire au téléphone » ; le serveur de test répond à la découverte d'un annuaire
  fictif (`https://annuaire.exemple.test`) sans aucun accès réseau.
