# Compte rendu — Connecteur Slack (ADR-0076)

Date : 14 décembre 2026.

## 1. Fonctions réalisées

- Connecteur `slack` en lecture seule : canaux où l'application est invitée (restriction possible
  par une liste), historique borné (365 jours par défaut), plafond de 5 000 documents.
- Unité documentaire : un **fil** (message et réponses) = un document ; messages hors fil regroupés
  **par journée** ; mentions `<@U…>` → `@Nom` ; liens Slack rendus en texte ; « (modifié) » ;
  messages de service ignorés ; fichiers joints cités par leur nom ; lien permanent par
  `chat.getPermalink`.
- Droits : groupe `channel:<id>` = membres du canal rapprochés par adresse ; robots, comptes
  désactivés et adresses illisibles exclus ; membres illisibles → droits incomplets, personne.
- Débit : attente de `Retry-After` (≤ 90 s, 5 fois au plus) puis reprise à la synchronisation
  suivante ; lenteur des applications non publiées annoncée au test de connexion et dans le
  formulaire.
- Base : type `slack` et cadence de 60 min (migration 0028).
- API : `kind = slack`, jeton `xoxb-…` vérifié, chiffré, jamais renvoyé.
- Interface : carte « Slack » du catalogue désormais disponible ; formulaire avec les quatre étapes
  de création de l'application, canaux, historique, avertissement sur les droits et sur le débit ;
  la case « hériter de l'espace » n'est pas proposée pour Slack.
- Correction au passage : la radiographie affichait « 1 ne est visible par personne » ; elle dit
  désormais « 1 n'est visible par personne ».

- Connexion en un clic (OAuth v2, ADR-0071) : application déclarée une fois, portées toutes
  exigées, source identifiée par l'espace de travail, nombre de canaux rejoints annoncé au retour
  (et commande `/invite @Ragoria` s'il n'y en a aucun).

## 2. Fichiers

- `docs/DECISIONS/ADR-0076-connecteur-slack.md`, `docs/CONNECTORS.md` §8 bis,
  `docs/GUIDE-ADMINISTRATEUR.md` §5.2, `docs/API.md`, `docs/ROADMAP.md`.
- `connectors/slack/` (connecteur, faux Slack `fake_slack.py`, `test_slack.py`).
- `database/migrations/sql/0028_source_slack.sql`, `database/migrations/versions/0028_source_slack.py`,
  `database/schemas/schema.sql`, `database/tests/test_schema.sql` (section 25).
- `services/api/src/urag_api/routes/admin.py`, `pyproject.toml` (espace de travail),
  `services/api/pyproject.toml`, `services/worker/pyproject.toml`.
- `apps/web/src/pages/SourceForm.tsx`, `pages/Sources.tsx`, `components/Connectors.tsx`, `i18n.ts`,
  `help.ts`, `styles.css`, `tests/e2e/parcours.spec.ts` ; `tests/e2e/serveur_de_test.py`.
- `tests/integration/test_slack.py`.

## 3. Tests exécutés et résultats

Voir le message de commit et la section ci-dessous, mise à jour après la suite complète.

| Suite | Résultat |
|---|---|
| `pytest connectors/slack` | 16 réussis, 2 ignorés (pas d'incrémental, pas de refus explicite dans Slack) |
| `pytest tests/integration/test_slack.py` | réussi : canal privé lu par son seul membre, canal public par ses membres |
| `database/tests/test_schema.sh` | tous les tests passés, section 25 (Slack) comprise |
| Playwright ciblé (catalogue, Notion, Slack) | 3 réussis |
| `pytest tests/integration/test_connexion_par_lien.py` | réussi, dont « Slack en un clic » (portées retirées, aucun canal, reconnexion sans doublon) |

## 4. Anomalies et limites

- **Non déclaré opérationnel** avant un essai sur un vrai espace de travail Slack.
- Messages directs et fichiers joints (contenu) non lus.

## 5. Suite

Essai réel sur un espace Slack de test.
