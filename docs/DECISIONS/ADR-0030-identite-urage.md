# ADR-0030 — Identité URAGE et refonte de l'interface

- Statut : **acceptée** (décembre 2026)
- Complète : ADR-0023 (interface web)
- Références : cahier des charges §10.1 (identité visuelle propre, mode clair et sombre),
  §10.4 (interface conversationnelle), §8.5 (questions multi-documents) ; décision Q10

## Contexte

L'interface livrée en phase 4 était fonctionnelle mais jugée peu attirante par le porteur du
projet, qui demande une expérience comparable aux assistants grand public, avec une identité
propre, et un nom définitif : **URAGE** (Universal RAG Engine). Choix du porteur du projet :
palette **bleu nuit et or**, police sans empattement, mise en page revue, vidéos sur l'écran de
connexion.

## Décision

1. **Nom et logo** : « URAGE », logo « U » doré sur carré bleu nuit ; nom complet en sous-titre.
2. **Palette** : bleu nuit (actions principales, colonne latérale) et or (preuves : citations,
   extraits, éléments actifs) ; mode sombre dédié où l'or devient la couleur d'action. Jetons dans
   `apps/web/src/styles.css` ; les écrans de gestion gardent leurs classes.
3. **Typographie** : Inter (OFL-1.1), servie par l'application elle-même (CSP `self`, aucun
   service de polices externe).
4. **Mise en page** : une seule colonne latérale bleu nuit (nouvelle conversation, navigation,
   conversations groupées par date, compte), repliable, en tiroir sur mobile ; accueil centré sur
   la zone de saisie ; réponses sans cadre, mises en forme (sous-ensemble Markdown rendu en
   éléments React, jamais de HTML), citations dorées avec aperçu au survol, sources du document en
   pastilles, panneau « Sources de la réponse ».
5. **Particularité URAGE** : la preuve est visible — chaque réponse indique les documents sur
   lesquels elle repose, les étapes de recherche s'affichent pendant la génération, et un menu
   « Type d'analyse » propose les analyses multi-documents du §8.5 (synthèse, comparaison,
   chronologie, extraction), qui ajoutent une consigne de forme et élargissent les passages sans
   changer les règles de citation.
6. **Avis 👍/👎** sur chaque réponse (colonne `messages.feedback` existante), sans texte libre,
   journalisé ; taux de réponses utiles au tableau de bord.
7. **Vidéos de connexion** : deux clips enchaînés, sans son, ré-encodés en 720p (≈ 1,5 Mo en
   tout), image fixe pour les personnes qui réduisent les animations.

## Alternatives écartées

- **Bibliothèque de composants** (MUI, shadcn…) : dépendances et poids supplémentaires pour un
  gain faible ; les jetons CSS suffisent.
- **Rendu Markdown par une bibliothèque produisant du HTML** : contraire à l'ADR-0023 (aucun HTML
  injecté).
- **Écran d'inscription** : les comptes sont créés par un administrateur (décision Q1).

## Conséquences

- La licence d'usage des vidéos doit être confirmée avant livraison (`docs/LICENCES.md` §5).
- Les tests Playwright suivent la nouvelle interface (menu d'export, menu d'analyse).
