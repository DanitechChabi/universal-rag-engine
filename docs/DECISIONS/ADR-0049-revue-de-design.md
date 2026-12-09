# ADR-0049 — Revue de design : thème, typographie et écrans sur téléphone

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « retravailler le design de
  chaque partie, thème et police compris, responsive parfait », avant l'application Android)
- Références : ADR-0034 (identité Ragoria), ADR-0048 (application mobile)

## Contexte

Un état des lieux a été fait sur chaque écran (assistant, Mes documents, tableau de bord, sources,
documents, renommage, journal, administration et ses dix onglets, compte, partage, connexion), à
390, 820 et 1440 px de large, en thème clair et sombre. Il a été comparé aux sites et applications
de Linear, Stripe, Vercel, Notion, Apple, Anthropic, Perplexity et Mistral.

Constats :

- **Téléphone** : les tableaux (sources, utilisateurs, tâches, journal, renommage) débordaient de
  l'écran et obligeaient à faire défiler de côté. Les chiffres du tableau de bord s'empilaient un
  par ligne. Les onglets de l'administration étaient coupés sans signe qu'ils défilent.
- **Thème clair** : la colonne latérale et l'en-tête du téléphone restaient noirs. Les assistants de
  référence (Perplexity, ChatGPT, Claude) gardent une colonne claire en thème clair. Le noir
  alourdissait l'écran et faisait deux interfaces en une.
- **Police** : Inter est celle de Linear, Notion et Mistral. Elle est libre (OFL), embarquée, lisible
  sur tous les écrans et respecte la CSP (aucune ressource externe). On la garde. Les titres étaient
  en revanche trop gras et trop peu serrés par rapport aux références.
- Contours noirs épais (source active, saisie au focus) : trop durs pour une identité dont le seul
  accent est l'or.

## Décision

1. **La colonne latérale et l'en-tête suivent le thème** : papier clair (`#f3f2ee`) en thème clair,
   ardoise en thème sombre. Le nom « Ragoria » est à l'encre sur clair et à la craie sur sombre. La
   page active est une pastille blanche, avec l'icône en or. Sur téléphone, l'en-tête est translucide
   et reste en haut. La couleur de la barre d'état (application installée) suit le thème.
2. **Typographie** : Inter conservée. Titres moins gras (640) et plus serrés (−0,028 em), équilibrés
   sur deux lignes. Chiffres tabulaires dans les tableaux et le tableau de bord.
3. **Tableaux sur téléphone** (≤ 640 px) : chaque ligne devient une fiche. La première cellule sert de
   titre, les autres sont précédées du nom de leur colonne. Les noms sont repris automatiquement de
   l'en-tête du tableau (`tableLabels.ts`) : aucune page n'a à le faire elle-même, et un tableau
   ajouté plus tard en profite. L'en-tête reste lisible par les lecteurs d'écran.
4. **Autres réglages pour le téléphone** :
   - tableau de bord sur deux colonnes ;
   - boutons d'en-tête de page en pleine largeur ;
   - filtres sur deux colonnes ;
   - onglets qui s'estompent à droite, l'onglet ouvert ramené dans la vue.
5. **L'or comme seul accent** : la saisie au focus, la source active et l'onglet ouvert sont soulignés
   en or plutôt qu'en noir.

## Conséquences

- Aucune donnée ni route d'API ne change : la décision ne touche que l'interface.
- L'identité « ardoise et craie » reste entière sur l'écran de connexion, le chargement, l'accueil
  de l'application et en thème sombre.
- Tests : vitest pour `tableLabels`. Le parcours de bout en bout vérifie le nom « Ragoria » visible
  dans la colonne (une version par thème).
