# ADR-0126 — Le site n'exécute que ses propres scripts

- Statut : acceptée
- Date : 31 décembre 2026
- Complète : ADR-0081 (revue de sécurité), 0123 (parties communes du site écrites par un script)

## Contexte

Le site recueille des noms et des adresses. Rien n'interdisait à un script étranger, s'il parvenait un jour dans une page, de s'y
exécuter. Par ailleurs chaque page redemandait à Vercel si ses styles et ses scripts avaient changé : un aller-retour par fichier,
sensible sur un réseau mobile.

## Décision

1. **Politique de contenu** (`Content-Security-Policy`) sur toutes les pages : fichiers du site seulement, et les deux petits scripts
   écrits dans les pages, reconnus à leur empreinte. `tools/site/pages.mjs` calcule ces empreintes et met `vercel.json` à jour : la
   règle ne peut pas prendre de retard sur les pages.
2. **Styles et scripts gardés un an** par le navigateur. Leur adresse porte une version tirée de leur contenu ; un fichier modifié a
   une nouvelle adresse. Images : un jour, puis relues en arrière-plan.
3. `X-Content-Type-Options` et `Referrer-Policy` sur les mêmes pages.

## Alternatives écartées

- **`'unsafe-inline'` pour les scripts** : la règle ne protégerait plus de rien.
- **Interdire l'affichage du site dans un cadre** : le portfolio du porteur du projet pourrait vouloir le montrer ; le site n'a pas
  d'espace connecté à protéger.

## Conséquences

- Un service ajouté plus tard (mesure d'audience, messagerie) devra être inscrit dans la règle, donc décidé.
- Les pages servies par `api/` gardent leurs propres en-têtes.
