# Compte rendu — Connecteur M-Files (ADR-0085)

Date : 20 décembre 2026. Branche : `claude/connecteur-m-files` (partie de `claude/phase-9-assistant`).

## 1. Fonctions réalisées

- Recherche documentaire : paquet officiel `mfiles-grpc` 26.11.0 (M-Files, **licence MIT**) et pages
  de developer.m-files.com ; faits et sources dans l'ADR-0085, qui remplace l'étude ADR-0022.
- Connecteur `mfiles` en lecture seule par l'API gRPC : connexion compte M-Files ou Windows, session
  entretenue (`KeepAlive`), une reconnexion si elle expire, jamais de nouvel essai sur identifiants
  refusés, `LogOut` à la fermeture ; erreurs M-Files traduites (refus, introuvable, coffre hors
  ligne, serveur trop ancien).
- Liste paginée par identifiant, classes au choix, un document par fichier avec classe, auteur et
  propriétés ; téléchargement par blocs de 4 Mio avec **empreinte MD5 vérifiée**.
- Droits : **M-Files dit qui voit chaque document** (`GetEffectivePermissions`) ; ACL brute gardée
  pour l'audit ; **revérification auprès de M-Files à chaque question** (`late_check`).
- Changements : dernière modification (propriété 21) avec marge de 10 minutes et mémoire des
  versions (aucun doublon), repère sur l'horloge du serveur, objets supprimés si visibles ; contrôle
  complet quotidien.
- **Connexion en un clic** (demande de Daniel) : extension OAuth du coffre lue sans session, code +
  PKCE, jeton de rafraîchissement exigé, `LogIn` de vérification, TLS obligatoire. Le cœur gagne
  `refresh_secrets` : renouvellement sous verrou, enregistré dans sa propre transaction avant usage.
- Base : migration 0034 (15 min, contrôle quotidien) ; API : `kind = mfiles` contrôlé, mot de passe
  chiffré ; interface : carte « M-Files » active, formulaire (en un clic ou compte technique), mise en
  garde « pas encore validé sur un vrai coffre », messages de retour, aide.

## 2. Fichiers

- `connectors/mfiles/` (connecteur, faux serveur gRPC `fake_mfiles.py`, `test_mfiles.py`).
- `connectors/base` (`refresh_secrets`), `core/src/urag_core/sources.py` (`_refresher`).
- `database/migrations/sql/0034_source_mfiles.sql`, `versions/0034_source_mfiles.py`,
  `database/schemas/schema.sql`, `database/tests/test_schema.sql` (§26).
- `services/api/src/urag_api/routes/admin.py`, `routes/connect.py`,
  `services/api/tests/test_connexion_mfiles.py`, `tests/integration/test_mfiles.py`.
- `apps/web/src/pages/SourceForm.tsx`, `pages/Sources.tsx`, `components/Connectors.tsx`, `i18n.ts`,
  `help.ts`, `styles.css`, `tests/e2e/parcours.spec.ts`.
- `docs/DECISIONS/ADR-0085-connecteur-m-files.md`, ADR-0022 (statut), `docs/CONNECTORS.md` §4,
  `docs/GUIDE-ADMINISTRATEUR.md` §5.2, `docs/API.md`, `docs/SECURITY.md`, `docs/ROADMAP.md`.
- `pyproject.toml`, `services/api/pyproject.toml`, `services/worker/pyproject.toml`, `uv.lock`.

## 3. Tests exécutés et résultats

| Suite | Résultat |
|---|---|
| `pytest connectors/mfiles` | 41 réussis, 1 ignoré (refus explicite : M-Files l'applique dans les droits effectifs, testé à part) |
| `pytest services/api/tests/test_connexion_mfiles.py` | 3 réussis (découverte, connexion complète, refus expliqués) |
| `pytest` hors intégration (tout le dépôt) | voir le message de commit |
| `database/tests/test_schema.sh` | tous les tests passés, §26 (M-Files) comprise |
| `vitest`, `tsc -b`, `vite build`, `ruff` | sans erreur |
| `tests/integration/test_mfiles.py` | **écrit, non exécuté** : Qdrant et Ollama absents de l'environnement de travail |
| Playwright (catalogue M-Files) | **écrit, non exécuté** : pas de navigateur local |

## 4. Anomalies et limites

- **Non déclaré opérationnel** : aucun vrai coffre n'a été utilisé. Points à vérifier : ADR-0085.
- Un appel `GetEffectivePermissions` par objet : à mesurer sur un gros coffre.
- Connexion en un clic : l'adresse de retour de Ragoria doit être autorisée chez le fournisseur
  d'identité du coffre (à confirmer pour M-Files Login Service).

## 5. Suite

Essai sur un coffre de test (M-Files Cloud d'évaluation ou coffre d'un client), puis
`tests/integration/test_mfiles.py` et Playwright dans la session Claude Code de Daniel.

## Complément du 23 décembre 2026 (ADR-0113)

- L'adresse suffit : version lue sans compte (`QueryVersion`), vérifiée sur un serveur M-Files Cloud public (27.1, 0,9 s).
- Le coffre n'est plus à taper : session sur le serveur, puis `GetVaults`.
- Lecture et droits : toujours essayés contre un faux serveur seulement. **Un vrai coffre reste nécessaire** avant de déclarer le
  connecteur opérationnel.
