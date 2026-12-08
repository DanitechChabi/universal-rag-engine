# ADR-0031 — Connexion par Google et GitHub, pour des comptes existants seulement

- Statut : **acceptée** (décembre 2026)
- Complète : ADR-0011 (authentification), ADR-0026 (limites de connexion), ADR-0012 (secrets)
- Références : cahier des charges §10.2, §11.3 (identifiants et mots de passe ; LDAP / AD prévus
  plus tard), §12 ; demande du porteur du projet (« connexion avec GitHub, Google ») ;
  `services/api/src/urag_api/routes/oauth.py`, migration 0014

## Contexte

Le cahier des charges prévoit l'authentification par identifiant et mot de passe. Le porteur du
projet souhaite en plus la connexion par Google et GitHub, comme les assistants grand public. Le
produit sert des documents sensibles d'une organisation, souvent sur un réseau interne : une
connexion externe ne doit ni ouvrir l'accès à des inconnus, ni devenir obligatoire.

## Décision

1. **Fermé par défaut** : chaque fournisseur est désactivé tant qu'un administrateur d'organisation
   n'a pas saisi l'identifiant et le secret de l'application déclarée chez lui (onglet
   « Connexion externe ») ; le secret est chiffré par la clé maîtresse (`secrets`, but
   `oauth:<fournisseur>`) et jamais renvoyé. Réglages dans `settings` (`auth.oauth.<fournisseur>`).
2. **Aucune création de compte** : la session n'est ouverte que pour le compte **actif** de
   l'organisation dont l'adresse électronique est l'adresse **vérifiée** par le fournisseur
   (Google : `email_verified` ; GitHub : adresse principale `verified`), sans tenir compte de la
   casse, et seulement s'il y a une seule correspondance. Domaines autorisés facultatifs. Compte
   verrouillé : refus. Les comptes restent créés par l'administrateur (décision Q1).
3. **Échange « code d'autorisation » avec PKCE S256**, état et nonce aléatoires ; l'état, le
   vérificateur et l'organisation sont conservés dans un cookie `HttpOnly` signé par HMAC (clé
   dérivée de la clé des jetons, jamais celle-ci), `SameSite=Lax` (il doit revenir avec la
   redirection du fournisseur), 10 minutes, limité au chemin `/api/v1/auth/oauth`. Le code est
   échangé par le serveur, avec le secret ; l'identité est lue au point d'information du
   fournisseur avec le jeton obtenu (TLS), sans interpréter de jeton fourni par le navigateur.
4. Journal : succès `auth.login` avec `methode` ; refus `auth.login` en échec avec `motif`, qui
   comptent dans la limite par adresse (ADR-0026). Le début de l'échange applique cette limite.
5. L'écran de connexion propose les fournisseurs activés quand l'installation sert une seule
   organisation (décision Q2), comme le nom de l'organisation et la récupération de compte.
6. Points d'accès, d'après la documentation officielle des fournisseurs :
   - Google (OpenID Connect) : `https://accounts.google.com/o/oauth2/v2/auth`,
     `https://oauth2.googleapis.com/token`, `https://openidconnect.googleapis.com/v1/userinfo`
     (developers.google.com/identity/openid-connect/openid-connect) ;
   - GitHub (OAuth Apps) : `https://github.com/login/oauth/authorize`,
     `https://github.com/login/oauth/access_token`, `GET https://api.github.com/user/emails`
     (portée `user:email`) (docs.github.com/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps).

## Alternatives écartées

- **Inscription libre par Google ou GitHub** : quiconque possède un compte pourrait entrer ;
  contraire au « fermé par défaut » et aux droits documentaires.
- **Correspondance par identifiant du fournisseur, sans adresse** : demanderait une étape de
  liaison supplémentaire ; l'adresse vérifiée, saisie par l'administrateur à la création du
  compte, suffit et reste sous son contrôle.
- **Bibliothèque OAuth tierce** : l'échange tient en peu de lignes avec `httpx` (déjà présent) et
  reste lisible pour la revue de sécurité.

## Conséquences

- Le serveur doit joindre Google ou GitHub ; un site isolé laisse l'option désactivée.
- L'adresse de redirection doit être déclarée à l'identique chez le fournisseur
  (`URAG_PUBLIC_URL` si nécessaire).
- Essais : faux fournisseur dans les tests d'intégration (succès, état falsifié, refus, adresse
  non vérifiée, compte absent ou désactivé, domaine, fournisseur désactivé, PKCE) ; l'essai avec
  de vraies applications Google et GitHub reste à faire sur une installation accessible.
- Microsoft Entra ID (Azure AD), plus courant en entreprise, pourra s'ajouter de la même façon.
