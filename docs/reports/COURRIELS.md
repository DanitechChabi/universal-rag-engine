# Compte rendu — Courriels automatiques et création par Google (ADR-0075)

Demande du porteur du projet : « permettre la connexion par Google, l'envoi automatique de mail de
bienvenue, de réinitialisation de mot de passe, d'envoi des identifiants de démonstration ».

## Fonctions réalisées

| Fonction | Où |
|---|---|
| Envoi SMTP (STARTTLS, SSL, interne), messages texte + HTML « Encre et or », en-têtes d'envoi automatique | `core/src/urag_core/mail.py` |
| Réglage du serveur par organisation (mot de passe chiffré, jamais renvoyé), repli sur l'installation, essai immédiat avec l'erreur exacte | `routes/mail.py`, Administration → Connexion → Courriels automatiques |
| Courriel de bienvenue : identifiant + lien « Choisir mon mot de passe » (72 h, usage unique) ; mot de passe initial facultatif | `routes/admin.py` (`POST /users`), formulaire Utilisateurs |
| Identifiants de démonstration par courriel (variante « démonstration ») | `site/api/demande-demo.js`, `site/index.html`, `site/download.js` |
| Mot de passe oublié par lien, réponse identique que le compte existe ou non, 3 par heure | `routes/recovery.py` (`POST /auth/forgot`), écran de connexion |
| **Mot-sceau** anti-hameçonnage : même mot à l'écran et dans l'objet du courriel | `mail.SEALS`, `Login.tsx`, `styles.css` |
| Création du compte à la première connexion Google (domaines obligatoires), courriel de bienvenue Google | `routes/oauth.py`, carte Google |
| Lien porteur du code après `#` : jamais transmis au serveur, effacé de l'adresse à la lecture | `recovery.reset_link`, `Login.tsx` |

Aucune modification du schéma : les codes réutilisent la table de récupération (ADR-0028), les
réglages la table des paramètres, le mot de passe SMTP le coffre chiffré.

## Tests exécutés

- `tests/integration/test_courriels.py` (4 scénarios, serveur SMTP factice `tests/fake_smtp.py` avec
  authentification) : fermé par défaut, droits, validation, secret jamais renvoyé, essai, bienvenue
  sans mot de passe dans le courriel et HTML échappé, code à usage unique, démonstration,
  mot-sceau, limite horaire, récupération fermée, coupure par l'organisation sans repli,
  authentification SMTP refusée, port fermé, destinataire refusé, création Google (avec et sans
  réglage, domaine étranger, seconde connexion sans nouveau courriel).
- Parcours navigateur (Playwright) : réglage du serveur depuis l'écran, essai, création d'un compte
  sans mot de passe, ouverture du lien reçu, choix du mot de passe, connexion, puis « Mot de passe
  oublié » avec mot-sceau identique à l'objet du courriel reçu.
- Suites complètes : voir le message de commit (pytest, vitest, Playwright, ruff, tsc, build).

## Décisions

ADR-0075. Aucun mot de passe dans un courriel ; envoi après la réponse HTTP, sans écrire de lien
dans la file des tâches ; journal limité au domaine du destinataire.

## Anomalies et limites

- Un courriel peut être perdu si l'API s'arrête juste après la réponse (l'utilisateur redemande).
- Les courriels ne partent qu'une fois un serveur réglé par le porteur du projet, sur son instance
  et sur l'instance de démonstration.

## Suite

Modèles de courriel personnalisables par organisation ; connecteur Slack.
