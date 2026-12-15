# Compte rendu — Prise en main (décembre 2026)

## Fonctions réalisées

| Fonction | Où | Touche propre à Ragoria |
|---|---|---|
| Aide ⓘ « Qu'est-ce que ça change ? » sur les réglages délicats | Administration, IA | Montre ce que vivent les gens réglage activé puis désactivé, au lieu d'une définition |
| Visite guidée (ADR-0078) | Assistant | Éclaire l'écran réel et se termine par une vraie question sur un document lisible, puis désigne la source de la réponse |
| « Que faire ? » sous une réponse impossible | Assistant | Conseils selon le rôle : préciser, demander l'accès, déposer dans Mes documents, ou relier une source |
| « Pourquoi rien ? » sur une liste de documents vide | Documents | Compte ce que donnerait la liste sans chacun des filtres et désigne celui qui la vide ; propose de chercher dans le contenu avec l'assistant, la recherche par nom ne lisant pas le contenu |

## Fichiers

- `apps/web/src/pages/Documents.tsx` : composant `WhyEmpty` (une requête `limit=1` par filtre actif, uniquement quand la liste est vide).
- `apps/web/src/i18n.ts` : textes `documents.whyEmpty`.
- `apps/web/src/styles.css` : `.why-empty*`, `.insufficient-help*`.
- `apps/web/tests/e2e/parcours.spec.ts` : test « documents : une liste vide dit quel filtre la vide… ».

## Tests exécutés

- Playwright : nouveau test et test « exclure un document » : 2/2 réussis.
- vitest : 78/78. `tsc` : aucune erreur.
- Rendu vérifié au format téléphone (393 px).

## Décisions

- Pas de route d'API nouvelle : les comptes passent par `GET /documents` existant, donc par le même filtrage des droits.
- Le bouton « Retirer ce filtre » n'apparaît que si le retrait fait réapparaître des documents.

## Suite

- Écrans vides de Mes documents et des connecteurs : même principe à étendre si le besoin se confirme.
