# Dossi, l'assistante du site (2 janvier 2027)

Demande du porteur, le 2 janvier à 0 h 27 : « On peut mettre un avatar IA salesperson ? ».

## Ce qu'un visiteur trouve

- À l'arrivée, Dossi salue et se présente comme l'assistante IA de Ragoria. Sa tête dépasse de la carte, qui se range dès qu'on lit.
- « Quelle formule pour moi ? » : quatre questions, puis la formule, le prix par mois, le total selon la durée, ce qui est en plus, et
  deux boutons : recevoir le devis, essayer d'abord.
- « Nous sommes 12, combien pour un an ? » : la feuille de prix tout de suite. Les nombres en lettres sont compris (« une dizaine »,
  « vingt-cinq agents »), et « 10 000 documents » n'est pas pris pour un nombre de personnes.
- Un haut-parleur lit chaque réponse avec la voix de l'appareil.
- Cinq réponses de plus par langue : le prix par jour, le temps gagné, comment en parler à sa direction, pourquoi Ragoria, qui est Dossi.

## Ce que l'équipe reçoit

Une demande « Un devis », avec le nombre de personnes, la durée, le total, le métier, où sont les documents, ce qui peut sortir, et le nom
de l'organisation.

## Fichiers

`site/dossi.js`, `site/conseil.js`, `site/dossi.svg` (tiré du même dessin), `site/assistant.js`, `site/assistant.css`, `site/style.css`,
`site/questions-fr.js`, `site/questions-en.js`, `site/api/aide.js` (consigne de l'IA), `tools/site/{gabarit,pages,tarifs,assistance,juridique-fr,juridique-en}.mjs`,
`tools/site/safari.py`, `site/tests/dossi.test.mjs`.

## Essais

| Essai | Résultat |
|---|---|
| Essais du site | 131 sur 131 |
| Situations de visiteurs (7 tailles d'écran, clavier, autre page, sans réseau, sans script, connexion lente) | aucun écart |
| Sa voix, son repos, le mouvement réduit, la feuille de prix, la reprise sur une autre page, le devis | aucun écart |
| Accessibilité (axe) : 10 étapes, 2 langues, 2 tailles | aucun défaut |
| WebKit, moteur de Safari | rien à signaler |
| Connexion à 240 kbit/s | carte en 6,3 s, réponse en 3,3 s |
| Au repos | 24 images calculées en 6 s |

## Anomalies trouvées et corrigées

- Entre 1 024 et 1 240 pixels de large, le croquis du document passait sous le titre de l'accueil : il est maintenant à côté.
- « Combien ça coûte ? » répondait aussi à « C'est trop cher ? » : deux questions, deux réponses.
- La page Assistance et la carte d'arrivée disaient la même chose : la carte ne s'y montre plus.

## Suite

- Le nom et l'allure de Dossi attendent l'avis du porteur.
- La retrouver dans l'application, à côté du nouvel onglet Assistance.
