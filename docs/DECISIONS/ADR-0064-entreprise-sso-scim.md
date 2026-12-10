# ADR-0064 — Entreprise : connexion unique OpenID Connect et provisionnement SCIM 2.0

- Statut : **acceptée** (10 décembre 2026, phase 4 de la liste « Fonctionnalités de Ragoria AI » :
  « SSO », « SCIM », demandée par le porteur du projet : « continue avec la suite »)
- Références : ADR-0031 (connexion Google et GitHub), ADR-0016 (identités externes des sources),
  cahier des charges §10.2 (authentification), §11 (droits), §27 (sécurité d'abord)
- Normes suivies (documents officiels, aucun point d'accès inventé) : OpenID Connect Core 1.0
  (§3.1 « Authorization Code Flow », §3.1.3.7 « ID Token Validation »), OpenID Connect
  Discovery 1.0 (§4 « Obtaining OpenID Provider Configuration Information »), RFC 7636 (PKCE),
  RFC 7643 (schéma SCIM 2.0), RFC 7644 (protocole SCIM 2.0).

## Contexte

Une entreprise veut que ses salariés se connectent avec le compte de leur annuaire (Microsoft
Entra ID, Okta, Google Workspace, Keycloak…), sans un mot de passe de plus. Elle veut aussi que
l'annuaire crée les comptes, les tienne à jour et les désactive au départ d'une personne, sans
saisie manuelle dans Ragoria. Ragoria sait déjà ouvrir une session par Google et GitHub
(ADR-0031), sans jamais créer de compte.

## Décision

### 1. Connexion unique (SSO) : OpenID Connect, tout fournisseur conforme

1. **Un fournisseur « Annuaire d'entreprise »** (`oidc`), à côté de Google et GitHub, configuré par
   l'administrateur : nom affiché sur le bouton (« Microsoft », « Okta »…), **émetteur** (`issuer`,
   `https://` obligatoire), identifiant et secret de l'application (secret chiffré par la clé
   maîtresse), domaines autorisés. Fermé par défaut.
2. **Découverte** : à l'enregistrement et sur « Vérifier », Ragoria lit
   `<émetteur>/.well-known/openid-configuration` et exige que son `issuer` soit exactement
   l'émetteur saisi, et que les adresses d'autorisation et de jeton soient en `https`. Les adresses
   lues sont gardées avec la configuration.
3. **Échange** : code d'autorisation, PKCE S256, `state` et `nonce` aléatoires dans un cookie signé
   de 10 minutes (comme ADR-0031). Le jeton d'identité est reçu **directement du point de jeton, en
   TLS** : comme le permet OpenID Connect Core §3.1.3.7 (point 6), la validation TLS du serveur
   tient lieu de vérification de signature. Sont toujours vérifiés : `iss` = émetteur, `aud`
   contient l'identifiant de l'application (et `azp` s'il y a plusieurs audiences), `exp` non
   dépassé, `nonce` identique à celui envoyé. Aucune nouvelle dépendance.
4. **Rattachement** : une identité est la paire (émetteur, `sub`), gardée dans `user_identities`.
   Ordre : identité déjà rattachée → compte rattaché ; sinon un seul compte **actif** de
   l'organisation avec la même adresse (`email` du jeton ou du point `userinfo`) → rattachement
   créé ; sinon **création à la première connexion** si l'administrateur l'a activée (rôle
   « utilisateur », sans mot de passe, adresse dans un domaine autorisé, obligatoires dans ce cas).
   Une adresse explicitement non vérifiée (`email_verified: false`) est refusée.
5. **SSO obligatoire** (réglage, désactivé par défaut) : la connexion par mot de passe est refusée
   (`auth.sso_required`) aux comptes qui n'ont pas le rôle administrateur. Les administrateurs
   gardent leur mot de passe : c'est l'accès de secours si l'annuaire tombe ou est mal configuré.
   L'écran de connexion met alors le bouton de l'annuaire en avant.
6. Un compte désactivé, verrouillé ou retiré par SCIM ne s'ouvre jamais, quel que soit le jeton.

### 2. Provisionnement : SCIM 2.0 (RFC 7643, 7644)

1. **Point d'accès** `/api/v1/scim/v2`, authentifié par un **jeton porteur** propre à
   l'organisation : généré par l'administrateur, montré **une seule fois**, seul son hachage
   SHA-256 est gardé (`scim_tokens`), révocable, date de dernière utilisation visible. SCIM est
   désactivé tant qu'aucun jeton n'existe.
2. **Ressources** : `ServiceProviderConfig`, `ResourceTypes`, `Schemas`, `Users`, `Groups`.
   Filtres pris en charge : `userName eq`, `externalId eq`, `emails.value eq` (utilisateurs),
   `displayName eq`, `externalId eq` (groupes) ; pagination `startIndex` / `count` (100 au plus).
   `PATCH` accepte les formes envoyées par Entra ID et Okta (`op` sans casse imposée, `path` ou
   objet `value`, `active` booléen ou texte « True »/« False », membres par `members[value eq "…"]`).
   Erreurs au format SCIM (`urn:ietf:params:scim:api:messages:2.0:Error`, `scimType`).
3. **Correspondance** : `userName` → identifiant de connexion (unique sur l'installation),
   `displayName` (ou `name`) → nom affiché, adresse principale → `email`, `active` → état,
   `externalId` gardé. Groupes SCIM → groupes Ragoria (`displayName`, membres) : les accès aux
   espaces donnés à un groupe suivent donc l'annuaire.
4. **Limites voulues** :
   - SCIM **ne donne aucun rôle** : un compte créé est « utilisateur » ; les rôles restent décidés
     dans Ragoria. SCIM ne pose ni ne lit aucun mot de passe.
   - SCIM ne peut pas désactiver ni supprimer le **dernier administrateur actif** (409) : un jeton
     volé ne peut pas fermer l'organisation à ses administrateurs.
   - `DELETE` d'un utilisateur le **désactive et le retire** de SCIM (`deprovisioned_at`), sessions
     révoquées ; conversations et journal d'audit restent soumis aux purges habituelles. Un nouveau
     `POST` du même `userName` le réactive.
   - Un groupe créé dans Ragoria (non géré par SCIM) n'est jamais modifié par SCIM, sauf s'il est
     réclamé par un `POST` du même nom (il devient alors géré par l'annuaire, tracé).
5. **Traçage** : `scim.user.create|update|disable|delete`, `scim.group.create|update|delete`,
   `scim.token.create|revoke`, avec identifiants et champs changés, jamais le jeton.

### 3. Hors de cette phase

- **SAML 2.0** : il faudrait vérifier des signatures XML (bibliothèque `xmlsec`, dépendance
  système lourde). Tous les annuaires visés proposent OpenID Connect ; SAML sera ajouté si un client
  l'exige, par une décision séparée.
- Rôles déduits des groupes de l'annuaire, déconnexion unique (back-channel logout).

## Alternatives écartées

- **Vérifier la signature du jeton d'identité (JWKS)** : utile quand le jeton transite par le
  navigateur ; ici il vient directement du point de jeton en TLS, ce que la norme accepte. Cela
  éviterait une bibliothèque JOSE de plus sans gain de sécurité réel dans ce flux.
- **Créer les comptes à chaque connexion SSO sans SCIM** : les départs ne seraient jamais vus ;
  la création à la première connexion reste une option, désactivée par défaut.
- **Jeton SCIM en clair dans les réglages** : une fuite de la base donnerait l'accès SCIM ; seul
  le hachage est gardé.

## Conséquences

- Migration 0025 : `user_identities`, `scim_tokens`, colonnes `users.external_id`,
  `users.managed_by`, `users.deprovisioned_at`, `groups.external_id`, `groups.managed_by`,
  fonction `urag_scim_org(hash)` (lecture du jeton avant de connaître l'organisation).
- Écran d'administration « Connexion d'entreprise » : carte de l'annuaire (adresse de retour à
  copier, Vérifier, création à la première connexion, SSO obligatoire), carte SCIM (adresse de
  base, jeton montré une fois, révocation). Badges « SSO » et « Annuaire » dans la liste des comptes.
- Architecture détaillée : `docs/ENTREPRISE.md`.
