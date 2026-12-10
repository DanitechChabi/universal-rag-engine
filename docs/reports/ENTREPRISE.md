# Compte rendu — Entreprise : connexion unique et provisionnement (ADR-0064)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : quatrième phase de la liste « Fonctionnalités de Ragoria AI » : **SSO** (connexion par
l'annuaire de l'entreprise) et **SCIM** (comptes et groupes tenus par l'annuaire). Principe
directeur : l'annuaire dit **qui** est la personne et si elle fait encore partie de l'entreprise ;
Ragoria garde la main sur **ce qu'elle peut faire** (rôles, accès), et un administrateur ne peut
jamais être enfermé dehors.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| Annuaire OpenID Connect générique (Entra ID, Okta, Google Workspace, Keycloak…) : émetteur vérifié par découverte (`issuer` identique, adresses https), « Vérifier » sans enregistrer | `core/tests/test_sso.py`, `test_entreprise.py`, Playwright (émetteur inconnu puis bon émetteur) |
| Flux code d'autorisation + PKCE S256, `state` et `nonce` dans un cookie signé ; jeton d'identité reçu du point de jeton en TLS, contrôlé (`iss`, `aud`, `azp`, `exp`, `nonce`) ; `userinfo` si l'adresse manque (même `sub` exigé) | `test_entreprise.py` (émetteur pirate, jeton expiré, userinfo d'une autre personne : refus `bad_token`) |
| Rattachement par (émetteur, `sub`) puis par adresse unique d'un compte actif ; adresse réattribuée à une autre identité refusée (`conflict`) ; adresse non vérifiée, domaine hors liste, compte inconnu, compte désactivé refusés | `test_entreprise.py` |
| Création à la première connexion (option) : domaines obligatoires, licence respectée, rôle « utilisateur », sans mot de passe, tracée | `test_entreprise.py` |
| SSO obligatoire : mot de passe refusé aux utilisateurs (`auth.sso_required`, seulement après un mot de passe correct) ; **administrateurs gardent l'accès de secours** | `test_entreprise.py`, Playwright (message affiché) |
| SCIM 2.0 : `Users`, `Groups`, `ServiceProviderConfig`, `ResourceTypes`, `Schemas` ; filtres `eq` ; pagination ; PATCH des formes Entra ID et Okta ; erreurs au format SCIM | `test_entreprise.py`, Playwright (appel `/Users` avec le jeton) |
| Garde-fous SCIM : aucun rôle, aucun mot de passe ; dernier administrateur protégé (409) ; DELETE = désactivation + retrait, sessions révoquées ; réactivation par un nouveau POST ; groupe local intouché sauf réclamation par le même nom ; accès du groupe supprimés avec lui | `test_entreprise.py` |
| Jeton SCIM : haché (SHA-256), montré une seule fois, remplacé ou révoqué, dernière utilisation visible ; isolation entre organisations | `test_entreprise.py`, `test_schema.sh` (section 24), Playwright |
| Base : `user_identities`, `scim_tokens`, colonnes `external_id`, `managed_by`, `deprovisioned_at` ; RLS `org_isolation` ; fonction `urag_scim_org` | `database/tests/test_schema.sh` |
| Interface : cartes « Annuaire de l'entreprise » (étapes numérotées, adresses à copier avec confirmation, Vérifier, options expliquées) et « Provisionnement automatique (SCIM) » (jeton dans un encadré montré une fois) ; badges « Annuaire » et « SSO » ; bouton « Continuer avec … » sur l'écran de connexion, mis en avant et mot de passe replié quand le SSO est obligatoire ; messages de refus en clair ; recherche de réglages et fiche d'aide | vitest, Playwright (ordinateur et téléphone 390 px, sans défilement horizontal), captures |
| Audit : `auth.login` (`methode: sso`, motif de refus), `auth.identity_link`, `auth.provider_update`, `user.create` (`methode: sso`), `scim.*` ; jamais de jeton ni de secret | `test_entreprise.py` |

## 2. Fichiers

- Décision et architecture : `docs/DECISIONS/ADR-0064-entreprise-sso-scim.md`, `docs/ENTREPRISE.md`.
- Base : `database/schemas/schema.sql`, `database/migrations/sql/0025_entreprise.sql`,
  `database/migrations/versions/0025_entreprise.py`, `database/tests/test_schema.sql` (section 24).
- Moteur : `core/src/urag_core/sso.py` (nouveau).
- API : `services/api/src/urag_api/routes/scim.py` (nouveau), `routes/oauth.py` (fournisseur
  `oidc`, découverte), `routes/auth.py` (`sso_blocks`), `routes/recovery.py` (`sso` de l'écran de
  connexion), `routes/admin.py` (`managed_by`, `sso` des listes), `main.py`.
- Web : `src/components/Enterprise.tsx` (nouveau), `src/pages/Admin.tsx`, `src/pages/Login.tsx`,
  `src/i18n.ts`, `src/settingsIndex.ts`, `src/help.ts`, `src/styles.css`.
- Tests : `core/tests/test_sso.py`, `tests/integration/test_entreprise.py` (nouveaux),
  `tests/integration/test_phase8.py`, `apps/web/src/help.test.ts`,
  `apps/web/tests/e2e/parcours.spec.ts`, `tests/e2e/serveur_de_test.py` (annuaire fictif local).
- Documentation : `docs/API.md`, `docs/GUIDE-ADMINISTRATEUR.md` (§11 : pas-à-pas Entra ID et Okta
  avec les libellés de leurs consoles), `docs/DECISIONS/README.md`, `docs/ROADMAP.md`.

## 3. Tests exécutés et résultats

| Vérification | Résultat |
|---|---|
| `database/tests/test_schema.sh` | tous passés (section 24 comprise) |
| `ruff check`, `ruff format --check` | conformes |
| vitest | 67 passés |
| `tsc --noEmit`, `vite build` | sans erreur |
| Playwright « entreprise » (2 parcours) et « connexion externe » | passés |
| pytest complet (`core/tests services tests`) | 334 passés, 3 ignorés (Tika, initdb en root, Ollama absents de l'environnement) ; dont `test_entreprise.py` 2 et `test_sso.py` 4 |
| Playwright complet | 52/52 passés (3,5 min) |

## 4. Anomalies rencontrées et corrigées

- Le bouton de l'annuaire mis en avant (SSO obligatoire) s'affichait vide : la règle `.oauth-btn`
  imposait le fond clair sous un texte blanc. Corrigé (`.oauth-btn.btn-primary`), vérifié sur
  capture téléphone.
- La carte de l'annuaire était recréée après l'enregistrement (clé React calculée sur les
  réglages), ce qui effaçait le message « Annuaire enregistré. ». Clé retirée : la carte garde son
  état et relit les réglages.
- `/auth/me` ne renvoie pas l'organisation : les tests d'intégration la lisent en base.
- Pas de fonction `urag_login_taken` : l'unicité de l'identifiant à la création est garantie par
  la contrainte de la base (point de sauvegarde + `IntegrityError` → `no_account`).

## 5. Décisions

- ADR-0064 : OpenID Connect générique plutôt qu'un connecteur par fournisseur ; jeton d'identité
  validé par TLS au point de jeton (OIDC Core §3.1.3.7, point 6) sans nouvelle dépendance ; SCIM
  sans rôles ; SAML 2.0 différé (vérification de signatures XML, dépendance système lourde).
- Le bouton de l'annuaire est proposé dans l'application Android (les annuaires d'entreprise
  acceptent l'affichage web intégré, contrairement à Google) ; il n'existe pas dans l'application
  Windows (compte local).

## 6. Limites connues et suite

- Non essayé contre un vrai locataire Entra ID ou Okta (aucun accès dans cet environnement) : les
  formes de requêtes viennent de la documentation officielle et sont couvertes par un faux annuaire.
  À faire lors de la première mise en service client : « Test Connection » côté Entra ID et une
  connexion réelle.
- Hors périmètre : SAML 2.0, rôles déduits des groupes de l'annuaire, déconnexion unique.
- Phases suivantes proposées : connecteurs, exécution de code.
