# ADR-0123 — Le site se comprend en essayant

- Statut : acceptée
- Date : 31 décembre 2026
- Demandée par le porteur du projet : une archiviste a parcouru le site « essayant de comprendre mais rien », puis « ameliore
  encore chaque detail […] chercher de nouveaux moyens d'améliorer l'efficacité, la compréhension du site. A donf »
- Remplace : la démonstration animée et l'ordre des sections de l'ADR-0073 ; garde les dessins et l'or de l'ADR-0099 et
  l'ouverture de l'ADR-0112

## Contexte

Sur un téléphone, l'accueil mesurait 18 845 pixels, soit 22 écrans. Le produit n'apparaissait pas sur le premier. « Comment ça
marche » venait au douzième. Les phrases parlaient d'indexer, de passages, de SCIM et d'Argon2id. Pour voir Ragoria répondre, il
fallait remplir un formulaire en trois étapes.

Ce que disent les sources lues (Nielsen Norman Group, guide PAIR de Google, essais d'Aha Media sur le langage simple) : montrer
tout de suite un exemple de résultat, parler du bénéfice avant la technique, employer les mots des lecteurs. Un vendeur d'outils de
démonstration (Navattic) rapporte aussi que les démonstrations sans inscription, placées haut dans la page, sont bien plus
utilisées ; la source est intéressée, l'ordre de grandeur est à prendre avec prudence.

## Décision

1. **On essaie avant de lire.** Sous le titre, une carte montre quatre choses numérotées : vos documents, votre question, la
   réponse, la page qui le prouve. Six métiers (archives, mairie, notaire, banque, ressources humaines, ONG), trois documents
   fictifs chacun, questions libres ou proposées. Une question sans réponse dans les documents est refusée, comme dans Ragoria.
2. **Cet essai ne parle à aucun serveur.** Les réponses sont écrites d'avance (`essai-fr.js`, `essai-en.js`) et la page le dit. Le
   script retrouve la bonne à partir des mots du visiteur, fautes de frappe comprises. Aucune question n'est envoyée ni gardée.
3. **Le collègue, pas la machine.** L'accueil explique Ragoria par trois dessins : on lui montre ses dossiers, il les lit une fois,
   il répond avec la page. Vient ensuite ce qu'il ajoute à Windows, à ChatGPT et à une GED, que les gens connaissent déjà.
4. **Une page par métier.** Même plan pour les six : l'essai du métier, ce qui change dans la journée, des questions à poser à ses
   propres documents, ce qui reste le travail de la personne, les données sensibles. *Depuis le 1er janvier 2027, huit métiers : les
   écoles et les cliniques ont la leur. La question piège de la clinique est « Quelle dose de paracétamol pour un enfant ? » : le site
   montre qu'il ne répond pas quand les documents n'en parlent pas.*
5. **La technique a sa page.** `/securite/` répond d'abord en dessins (où travaille l'IA, qui voit quoi), puis donne les détails à
   l'informaticien. Un essai automatique refuse les mots d'informaticien sur l'accueil et les pages de métier.
6. **Un formulaire en deux étapes.** Le métier choisi dans l'essai et le pays du fuseau horaire sont proposés d'avance. Sur un
   téléphone, « Windows » propose d'envoyer le lien vers l'ordinateur ; sur un iPhone, seule la démo en ligne est proposée.
7. **Une seule source pour les parties communes.** `tools/site/pages.mjs` écrit l'en-tête, le pied, les pictogrammes employés, la
   carte de l'essai, les versions des fichiers et le plan du site dans les 46 pages, et fabrique les pages de métier et de sécurité
   dans les deux langues. Un essai échoue si une page n'est plus à jour.

La touche propre à Ragoria : **l'exemple s'envoie.** Un lien ouvre l'essai sur le métier et la question de la personne à qui on
l'écrit (`/?metier=notaire&question=…`). Elle voit une réponse sur ses mots à elle, sans compte ni formulaire.

## Alternatives écartées

- **Brancher l'essai sur la vraie démonstration** : une attente de plusieurs secondes, un serveur à protéger et des questions qui
  partent. La démo en ligne reste à un geste, avec un compte.
- **Une vidéo de présentation en tête de page** : elle se regarde sans rien apprendre de son propre métier, et pèse sur les
  connexions mobiles. Elle pourra compléter la page.
- **Demander d'abord le métier dans une fenêtre** : une question avant d'avoir rien montré.
- **Un générateur de site (Astro, Eleventy)** : une dépendance de plus pour 46 pages ; un script de 200 lignes suffit.

## Conséquences

- Les exemples sont fictifs et annoncés comme tels. Les essais vérifient que chaque chiffre cité existe dans la page surlignée et
  qu'une question d'un autre métier ne reçoit presque jamais de réponse (moins de 8 % de rencontres).
- Après un changement de texte commun, de style ou d'exemple : `node tools/site/pages.mjs`.
- La version anglaise dit que l'interface de l'application est en français pour l'instant.
