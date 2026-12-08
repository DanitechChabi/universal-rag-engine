# ADR-0028 — Récupération de compte par code émis par un administrateur

- Statut : **acceptée** (phase 8, novembre 2026)
- Complète : ADR-0011 (authentification), ADR-0026 (limites de connexion)
- Références : cahier des charges §10.2 et §11.3 ; `services/api/src/urag_api/routes/recovery.py`

## Contexte

Le §10.2 demande une « option de récupération de compte si configurée ». Le mode Server
s'installe souvent sur un réseau local, sans messagerie configurée ni accès à Internet ; les
comptes sont créés par un administrateur (pas d'inscription libre, ni LDAP dans le MVP, Q1).

## Décision

1. Un administrateur d'organisation émet pour un utilisateur un **code à usage unique** :
   12 caractères sans ambiguïté (sans 0/O ni 1/I), ≈ 60 bits, valable 1 h
   (`URAG_PASSWORD_RESET_TTL_MINUTES`), affiché une seule fois, à remettre de vive voix.
   Seul son hachage est stocké ; un nouveau code annule le précédent ; audit
   `user.password_reset_issued`. Le compte super-administrateur reste réservé à un super-administrateur.
2. L'utilisateur saisit, depuis l'écran de connexion (« Mot de passe oublié ? »), son identifiant,
   le code et un nouveau mot de passe (mêmes règles de solidité). Saisie tolérante (casse,
   séparateurs). Réponse identique pour un identifiant inconnu, un mauvais code ou un code expiré ;
   les échecs comptent dans la limite par adresse (ADR-0026) ; essais d'un même compte traités l'un
   après l'autre. Succès : mot de passe changé, blocage levé, **toutes les sessions fermées**,
   audit `auth.password_reset`.
3. L'option est **active par défaut** (elle ne demande aucune configuration externe) ; l'organisation
   peut la désactiver — les codes déjà émis sont alors refusés — et afficher une consigne
   (« Contactez le service informatique, poste 210 »).
4. L'écran de connexion affiche aussi le **nom de l'organisation** (§10.2), par une fonction publique
   qui ne répond que si l'installation n'en sert qu'une (aucune organisation hébergée n'est révélée).

## Alternatives écartées

- **Lien par courriel** : demande un serveur de messagerie, souvent absent sur un réseau local ;
  pourra s'ajouter quand une messagerie sera configurée (même table, même contrôle du code).
- **Mot de passe provisoire choisi par l'administrateur** : l'administrateur connaîtrait le mot de
  passe de l'utilisateur, et rien n'obligerait à le changer.
- **Questions secrètes** : réponses souvent devinables ; déconseillées par les guides actuels.
