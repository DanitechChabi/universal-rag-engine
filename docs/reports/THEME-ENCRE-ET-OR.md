# Compte rendu — Thème « Encre et or » et ruban vivant des connecteurs (ADR-0070)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : à la demande du porteur du projet, rechercher un thème plus élégant, avec des effets dans
chaque partie, et faire défiler de nombreux connecteurs en haut de la page Connecteurs. Condition :
ne rien ralentir.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| **Palette « Encre et or »** :<br>- clair : papier ivoire, encre chaude, ombres teintées ;<br>- sombre : encre profonde ;<br>- l'or n'apparaît qu'en filets : titres de page, page active du menu, reflet des boutons, sélection, ligne survolée des tableaux. | Captures 1280 px et 390 px, en clair et en sombre (Connecteurs, accueil, Documents, Paramètres, Administration) |
| **Grain de papier** : bruit centré, fondu en lumière douce. Sa moyenne reste exactement le fond, et il est peint une fois. | Mesure des pixels sur capture : aucun pavé autour des éléments peints en `var(--bg)` |
| **Heure dorée** (touche propre à Ragoria) : la lumière en tête de page suit l'heure locale. | vitest `theme-effects.test.ts` (positions, nuit, variables posées), Playwright (`--sun-x`, `data-daylight`) |
| **Projecteur** sur ordinateur : une lueur et un filet de bordure suivent le pointeur. Un seul écouteur, une écriture par image au plus. Inactif sur écran tactile et en mouvement réduit. | Capture de survol ; vitest (inactif sans pointeur fin) |
| **Ruban vivant** : deux rangées qui défilent en sens contraire (catalogue, puis feuille de route « Prévu »). Chaque connecteur relié montre l'état réel de ses sources (point d'or : à jour, vert : relié, rouge : en erreur). | vitest (priorité erreur > à jour > relié ; la feuille de route n'est jamais au catalogue), Playwright (ruban `aria-hidden`, pastille reliée, « Prévu » jamais « Disponible ») |
| Ruban sobre en ressources :<br>- seule la transformation est animée ;<br>- bords fondus par un masque ;<br>- pause au survol et hors de l'écran. | Playwright (`animationPlayState`) |
| Pause du ruban : bouton à bascule (`aria-pressed`), utilisable au clavier, choix retenu ; repli immobile en mouvement réduit. | Playwright (pause au clavier, persistance après rechargement, `animationName: none` en mouvement réduit) |

## 2. Fichiers

- Décision : `docs/DECISIONS/ADR-0070-theme-encre-et-or.md`, plus sa ligne dans l'index.
- Interface :
  - `apps/web/src/styles.css` : jetons, et une couche « Encre et or » en fin de fichier ;
  - `apps/web/src/daylight.ts` et `apps/web/src/spotlight.ts` : nouveaux ;
  - `apps/web/src/main.tsx` ;
  - `apps/web/src/components/Connectors.tsx` : `ConnectorRibbon`, `ribbonLive`, `ROADMAP`, initiales de la feuille de route ;
  - `apps/web/src/pages/Sources.tsx`, `apps/web/src/i18n.ts` ;
  - `apps/web/src/theme.ts` et `apps/web/index.html` : couleur de la barre d'état.
- Tests :
  - `apps/web/src/theme-effects.test.ts` : nouveau ;
  - `apps/web/tests/e2e/parcours.spec.ts` : nouveau test du thème, et couleur de barre mise à jour.
- Guides : `docs/GUIDE-UTILISATEUR.md` (§9 Affichage), `docs/GUIDE-ADMINISTRATEUR.md` (§5.2 Connecteurs).

## 3. Tests exécutés et résultats

- `tsc -b` et `vite build` : OK.
- vitest : 78 tests réussis (12 fichiers).
- Playwright, suite complète : 57 tests réussis (4,5 min).
- ruff check et ruff format : OK (aucun fichier Python modifié).
- Schéma inchangé : `test_schema.sh` non concerné.

## 4. Anomalies rencontrées et corrigées

- **Fondus du ruban** : ils étaient d'abord réalisés par des voiles de la couleur du fond. Sur le fond
  granuleux, ces voiles formaient deux pavés sombres, bien visibles en mode sombre. Ils sont
  remplacés par un masque, qui donne une vraie transparence.
- **Premier grain** : un voile posé sur du bruit brun éclaircissait le fond réel, de 13 à 19 de
  luminance en sombre. Le grain est désormais centré, en lumière douce.
- **Aurore animée** : elle était posée sur un calque à `z-index` négatif. Abandonnée au profit d'une
  lumière peinte en fond de page : un calque animé de moins, utile sur téléphone.

## 5. Décisions

Voir ADR-0070. Aucune marque officielle n'est utilisée pour les connecteurs de la feuille de route :
des initiales sur fond neutre, en pointillés, marquées « Prévu ».

## 6. Suite

- Connecteur Slack, d'après la documentation officielle.
- Puis l'interpréteur de code.
