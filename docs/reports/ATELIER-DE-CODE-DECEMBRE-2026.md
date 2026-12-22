# Atelier de code — compte rendu

Date : 22 décembre 2026. Branche `claude/phase-9-assistant`. Fiche : ADR-0100.

Demande du porteur du projet : une IA qui écrit du code avancé, au besoin une IA réservée à cet usage ; qu'elle cherche des
exemples sur Internet pour améliorer son code ; que les informations d'un site viennent des documents, pour les valoriser ;
que les couleurs `rgb` du code soient visibles.

## Fait

| Demande | Ce qui existe maintenant |
|---|---|
| Une IA pour le code | Administration → Intelligence artificielle → « IA pour le code » : un modèle installé ou un compte relié seulement pour cela. L'IA habituelle prend le relais si elle manque |
| Un code avancé | Longues réponses, fichiers repris là où ils se coupent, contrôle, puis une correction. Le code se modifie en le disant |
| Des exemples d'Internet | Une ou deux recherches techniques avant d'écrire, montrées à l'écran et citées. Aucun extrait de document ne part |
| Un site tiré des documents | HTML, CSS et JavaScript, avec filtre, calculateur ou recherche. « Origine des informations » montre, élément par élément, l'extrait d'où il vient |
| Ce que les documents ne disent pas | Champs « À compléter » dans l'aperçu, repris mot pour mot, sans IA |
| Les couleurs `rgb` | Code en couleurs, pastille devant chaque valeur, palette modifiable sous le résultat ; le fichier téléchargé garde le choix |

Fichiers principaux : `core/src/urag_core/rag/workshop.py`, `atelier.py`, `code_names.py`, `site_socle.py` ; `apps/web/src/components/Workshop.tsx`,
`ProductionPreview.tsx`, `CodeText.tsx`, `CodeAi.tsx` ; `services/gateway/api/_lib/passerelle.js`.

## Mesuré dans l'application, avec l'IA en ligne

| Essai | Résultat |
|---|---|
| Site d'un organisme de formation, à partir de ses documents | 16,5 s ; 28 informations tirées des documents |
| Téléphone et courriel complétés à la main | 0,28 s, sans appel à l'IA ; comptés à part (« 2 écrites par vous ») |
| Page avec un graphique | 3,5 s |
| Changement de palette | 2,1 s, textes toujours lisibles |

Contrôle des noms, mesuré sur du code réel : 354 fautes de frappe provoquées, 328 réparées, 7 signalées, 19 manquées, aucune
mal réparée. Sur 1 025 fichiers JavaScript justes, 2 signalés à tort (deux copies du même fichier).

Écrans regardés un par un : ordinateur, téléphone, thème sombre, carte d'administration.

## Tests exécutés

| Suite | Résultat |
|---|---|
| Python : moteur, API, bureau, licences | 394 réussis, 5 ignorés |
| Python : intégration, avec PostgreSQL et Qdrant | 238 réussis, 1 ignoré |
| Interface : `tsc`, vitest, construction | propre ; 142 réussis |
| Parcours dans un vrai navigateur (Playwright) | 79 réussis ; ils ne passent pas encore par l'atelier, contrôlé à la main dans l'application |
| Passerelle | 30 réussis |
| Site | 33 réussis |
| Licences | 106 dépendances contrôlées, aucune refusée |
| `ruff check`, `ruff format --check` | propres |

Ignorés : quatre demandent un modèle ou un service absent de cette machine, deux refusent de tourner en administrateur.

## Anomalies trouvées et corrigées

| Anomalie | Correction |
|---|---|
| Dans l'Administration, des icônes remplissaient toute la carte | Toute icône a maintenant une taille par défaut ; 21 écrans mesurés, plus aucune icône géante |
| Interrupteur allumé : le bouton rond avait la couleur du fond, on ne voyait qu'une pastille pleine | Bouton blanc sur noir, noir sur blanc en thème sombre |
| Deux demandes dans la même minute : la seconde échouait aussitôt | La passerelle annonce l'attente, l'atelier patiente puis reprend |
| Après un changement de palette, un texte pouvait devenir illisible | Contraste réglé de nouveau après chaque modification |
| Sur ordinateur, l'aperçu s'ouvrait au format téléphone | La largeur mesurée est celle du cadre |
| L'IA s'est arrêtée au milieu du script d'un site : la page a été livrée avec un menu bloqué | Second essai plus court, sinon le menu seul et l'avis que le filtre reste à écrire |
| Un nom mal écrit par l'IA (`carteVisibles`) arrêtait le filtre | Réparé sans IA quand un seul nom lui ressemble, sinon signalé et corrigé |
| L'erreur d'une page s'affichait sous le résultat, hors de vue | Elle est au-dessus, avec « Corriger » |
| Un filtre additionnait les prix et appliquait la remise au nombre de cartes | Consigne précisée : une règle ne sert que si la page a un champ pour ce qu'elle compte |
| À côté du résultat, l'onglet « Code » disait que le code n'avait pas été exécuté | Phrase différente pour une page et pour un programme |
| Graphique : des libellés passaient sur les barres | Consigne d'écriture précisée, essai refait |

## Ce qui n'est pas prouvé

- **Les exemples d'Internet n'ont pas pu être essayés de nouveau en vrai** après les derniers réglages : les dix recherches
  du jour étaient faites. Ils sont vérifiés par les tests, contre un faux moteur de recherche.
- **La passerelle en ligne est encore l'ancienne version.** Au dernier essai, un changement de palette demandé aussitôt après
  un site a été refusé (« offres gratuites épuisées ») ; il passe une minute plus tard. L'attente annoncée, les sites techniques d'abord et le décompte
  d'une demande entière comme une seule question ne serviront qu'après sa publication.
- Aucun compte payant n'a été relié pour le code. Le chemin est testé, la qualité d'écriture d'un tel modèle ne l'est pas.
- Le contrôle lit le code, il ne le comprend pas : un calcul faux mais bien écrit passe. D'où « Origine des informations » et
  la relecture avant de publier.
- Le Python produit est relu et contrôlé, jamais exécuté par Ragoria.

## Décisions

ADR-0100. Deux dépendances de plus dans l'interface : `highlight.js` (BSD-3-Clause) et `lowlight` (MIT).

## Suite proposée

1. Publier la passerelle, le serveur de démonstration et une nouvelle version Windows.
2. Refaire un essai réel avec exemples d'Internet, une fois la passerelle en ligne.
3. Relier un compte réservé au code et comparer les deux écritures sur les mêmes documents.
