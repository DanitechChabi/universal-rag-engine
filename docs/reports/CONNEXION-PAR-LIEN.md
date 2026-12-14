# Compte rendu — Champs sur mesure et connexion des connecteurs par un lien (ADR-0071)

Décembre 2026.

## Demande

« Chaque champ doit être personnalisé, pas des cases à cocher bizarres ; pour les connecteurs, on
clique juste sur un lien et le reste se fait. »

## Fonctions réalisées

1. **Champs sur mesure** (`apps/web/src/styles.css`) : cases en « trait de plume », boutons radio à
   point d'or, interrupteurs pour les cases isolées, anneau d'or au focus, chevron des listes,
   bouton de fichier en pilule, erreurs signalées seulement après saisie. Clair, sombre, mouvement
   réduit.
2. **Connexion par lien** (`services/api/src/urag_api/routes/connect.py`) :
   - Notion : OAuth d'intégration publique, pages racines trouvées seules ;
   - Microsoft 365 : consentement administrateur, sites découverts par `getAllSites` ;
   - Google Workspace : OAuth web avec PKCE ; connecteur Google Drive en mode `auth: oauth`.
3. **Administration → Connexion → Applications des connecteurs** : identifiant, secret chiffré,
   adresse de retour à copier, origine (organisation, application Google de connexion, installation).
4. **Page Connecteurs** : cartes « En un clic » (trait d'or au départ), saisie manuelle conservée,
   bandeau de retour en langage simple (7 cas), ligne de la nouvelle source illuminée,
   « Choisir qui voit ces pages » pour Notion.

## Fichiers principaux

- `services/api/src/urag_api/routes/connect.py` (nouveau), `main.py`
- `connectors/google_drive/.../__init__.py`, `core/src/urag_core/config.py`, `.env.example`
- faux serveurs : `connectors/notion/fake_notion.py`, `connectors/microsoft365/fake_graph.py`
- `apps/web/src/components/Connectors.tsx`, `pages/Sources.tsx`, `pages/Admin.tsx`, `i18n.ts`,
  `settingsIndex.ts`, `styles.css`
- tests : `tests/integration/test_connexion_par_lien.py`, `apps/web/tests/e2e/parcours.spec.ts`

## Tests exécutés

| Suite | Résultat |
|---|---|
| `tests/integration/test_connexion_par_lien.py` (Notion, Microsoft 365, Google) | 3 réussis |
| Playwright « connecteurs en un clic » | réussi |
| ruff, tsc, vite build, vitest (78) | au vert |
| pytest complet, Playwright complet | voir le commit (relancés avant envoi) |

Cas couverts : fermé par défaut, rôle exigé, lien expiré, accord refusé, consentement pas encore
propagé, autorisations manquantes, rejeu du code refusé, reconnexion sans doublon, jeton chiffré,
synchronisation effective, secret jamais réaffiché.

## Anomalies et décisions

- Playwright n'intercepte pas la cible d'une redirection : le test prend la réponse de Ragoria et
  suit lui-même la redirection vers le service simulé.
- Le renouvellement automatique du jeton Notion reste à faire (limite écrite dans l'ADR).

## Suite

Courriels automatiques (bienvenue, mot de passe oublié, identifiants de démonstration) et création
de compte à la première connexion Google (ADR-0072).
