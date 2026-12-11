# Compte rendu — Paramètres en sections et catalogue de connecteurs (ADR-0069)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : demande du porteur du projet de réordonner l'application : connecteurs regroupés avec leurs
logos, paramètres bien rangés (profil, personnalisation de l'IA, choix de l'agent, connecteurs),
design inspiré des grands assistants, avec une touche nouvelle.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| **Paramètres** (`/parametres`) : sections Profil, Personnalisation, Connecteurs, Apparence, Sécurité ; colonne sur ordinateur, pastilles défilantes sur téléphone ; profil servant de sommaire ; `/mon-compte` redirigé | Playwright (préférences, mot de passe, Drive personnel, Android), captures 1280 px et 390 px, clair et sombre |
| Personnalisation : longueur, présentation, **ton**, **niveau de langage** (listes fermées) ; consigne transmise au modèle | `tests/integration/test_phase8.py::test_38` (422 sur valeur libre, consignes présentes dans le prompt) |
| **Aperçu vivant** et **portrait de réponse** (touche propre à Ragoria) | vitest `settings.test.ts`, Playwright (3 points en « Détaillée », phrase du portrait) |
| **Agent par défaut** : proposé à chaque nouvelle conversation, refusé s'il n'est pas visible, oublié s'il est supprimé, jamais envoyé au modèle, retirable au cas par cas | test d'intégration, Playwright (accueil de l'agent dans l'assistant) |
| Apparence : thème système, clair, sombre, avec aperçus ; bouton du menu synchronisé | Playwright (`data-theme`) |
| **Connecteurs** (`/connecteurs`, menu renommé, `/sources` redirigé) : catalogue à logos (dossier, Google Drive, SharePoint/OneDrive, Notion ; Slack et M-Files « Bientôt » sans action), état « N reliés » | Playwright |
| **Anneau de fraîcheur** (touche propre à Ragoria) autour du logo de chaque source, selon la cadence réelle de synchronisation | vitest (cadences, niveaux), Playwright (libellé accessible) |
| Depuis Paramètres → Connecteurs, « Connecter » ouvre directement le bon formulaire | Playwright |

## 2. Fichiers

- Décision : `docs/DECISIONS/ADR-0069-parametres-et-connecteurs.md`.
- API et moteur : `services/api/src/urag_api/routes/chat.py` (préférences), `core/src/urag_core/rag/__init__.py` (ton, niveau).
- Web : `src/pages/Settings.tsx` (nouveau), `src/components/Connectors.tsx` (nouveau), `src/pages/Account.tsx`,
  `src/pages/Sources.tsx`, `src/pages/Assistant.tsx`, `src/App.tsx`, `src/components/Layout.tsx`, `src/theme.ts`,
  `src/i18n.ts`, `src/help.ts`, `src/settingsIndex.ts`, `src/styles.css`, `src/settings.test.ts`.
- Tests : `tests/integration/test_phase8.py`, `apps/web/tests/e2e/parcours.spec.ts`.
- Documentation : guides utilisateur et administrateur, `API.md`, `DESKTOP.md` et autres mentions de « Mon compte ».

## 3. Tests exécutés et résultats

| Suite | Résultat |
|---|---|
| `pytest` (toute la suite) | 430 réussis, 11 ignorés (Ollama absent, initdb en root, capacités optionnelles) |
| vitest | 72 réussis (5 nouveaux) |
| Playwright (toute la suite) | 56 réussis, dont 3 nouveaux parcours |
| ruff check / format, tsc, construction Vite | sans erreur |

## 4. Anomalies et limites

- Pas d'instructions personnalisées en texte libre, volontairement (ADR-0042) : ton et niveau en tiennent lieu.
- Logos simplifiés ; à remplacer par les fichiers officiels des chartes de marque si un usage commercial le demande.
- Le thème reste retenu par appareil (stockage local), pas par compte.

## 5. Décisions

ADR-0069.

## 6. Suite

Connecteur Slack (la carte « Bientôt » deviendra active une fois testé), puis l'exécution de code isolée.
