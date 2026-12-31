# Site : se faire comprendre — compte rendu, 31 décembre 2026

Point de départ : une archiviste a parcouru l'accueil en essayant de comprendre Ragoria, sans y arriver. Le porteur du projet a
demandé d'améliorer chaque détail du site et de chercher de nouveaux moyens de le rendre clair.

## 1. Ce qui empêchait de comprendre

| Constat sur l'ancien site | Ce qui a changé |
|---|---|
| Il fallait lire quatre écrans de texte avant de voir une réponse | L'essai est sous le titre : on touche une question, la réponse et la page surlignée arrivent |
| L'exemple ne parlait à personne en particulier | Six métiers, trois documents fictifs chacun ; une page par métier |
| Des mots d'informaticien sur l'accueil | Mots simples, contrôlés par un essai ; les détails techniques sont sur la page Sécurité |
| 18 845 pixels de haut sur téléphone | 13 000 environ, avec plus de contenu utile |
| Personne ne disait ce qui restait obscur | « Cette page est-elle claire ? » et les questions restées sans réponse |

## 2. Fonctions réalisées

| Fonction | Fiche | PR |
|---|---|---|
| Essai immédiat, pages métier FR et EN, page Sécurité, outil qui écrit les parties communes | ADR-0123 | 15 |
| « Cette page est-elle claire ? », une image par métier pour les liens partagés | ADR-0124 | 16 |
| Film de 32 secondes, sans son, en deux langues | ADR-0125 | 16 |
| Politique de contenu et mise en cache | ADR-0126 | 16 |
| Fiche A4 par métier, à imprimer ou à envoyer ; page Connecteurs qui part de « Où sont vos documents ? » | ADR-0127 | 16 |
| « Posez votre question sur Ragoria », page introuvable utile | ADR-0128 | 17 |
| Le temps passé à chercher, avec les chiffres de la personne ; film annoncé aux moteurs de recherche | | 17 |

## 3. Fichiers principaux

- `tools/site/` : `pages.mjs` (parties communes, plan du site, politique de contenu), `metiers.mjs`, `archivistes.mjs`,
  `securite.mjs`, `apercus.py` (images de partage), `fiches.py` (PDF), `film/` (film).
- `site/` : `essai*.js`, `questions*.js`, `avis.js`, `menu.js`, `pages.js`, `api/avis.js`.
- `site/tests/` : `essai`, `pages`, `avis`, `fiches`, `questions`, `ecriture`.

## 4. Essais exécutés

| Essai | Résultat |
|---|---|
| `node --test site/tests/*.test.mjs` | 74 réussis, 0 échec |
| Parcours visiteur dans Chrome : téléphone, clavier, sans script, lien hostile, iPhone | 26 sur 26 |
| 46 pages ouvertes à 340, 390, 820 et 1280 pixels, politique de contenu active | aucune erreur, rien de coupé |
| Lighthouse, téléphone : accueil, métier, connecteurs, anglais | vitesse 99 ou 100, accessibilité, bonnes pratiques et référencement 100 |
| Les 14 codes des fiches relus depuis les PDF | chacun mène à sa page |
| Envoi de la fiche : appareil qui partage, qui redemande un geste, qui ne sait pas partager | conforme dans les trois cas |
| Pages en ligne comparées au dépôt après publication | identiques |

Premier affichage de l'accueil sur téléphone (réseau mobile simulé) : 1,1 s ; 142 Ko en tout.

## 5. Anomalies trouvées et corrigées

- La version anglaise laissait croire que l'application parle anglais : ses écrans sont en français, c'est dit partout.
- Le bouton « Acheter une licence en ligne » promettait un achat dont l'ouverture n'est pas garantie : libellé corrigé.
- La page introuvable débordait à droite sur téléphone.
- L'affiche du film pesait 36 Ko pour une vignette de 88 pixels : 8 Ko.
- Trois outils Python du site ne passaient pas les règles de style de l'intégration continue : corrigés.

## 6. Décisions

ADR-0123 à 0128. Laissés au porteur du projet, parce qu'ils engagent un compte ou des données personnelles : bouton WhatsApp avec son
numéro, mesure d'audience, voix sur le film.

## 7. Suite proposée

1. Relire chaque semaine les réponses de `/api/avis` : elles disent quel mot arrête les gens et quelles questions restent sans
   réponse.
2. Reprendre l'écran d'accueil de l'application avec la même méthode : une première question à toucher, puis la page.
3. Faire tester le site par trois personnes qui ne connaissent pas Ragoria, sans rien leur expliquer.
