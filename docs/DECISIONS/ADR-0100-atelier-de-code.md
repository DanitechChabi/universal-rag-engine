# ADR-0100 — Atelier de code : une IA pour le code, des exemples d'Internet, des sites écrits à partir des documents

- Statut : acceptée
- Date : 22 décembre 2026
- Complète : ADR-0056 (recherche web), ADR-0086 à 0088 (productions, aperçu, code exécuté), ADR-0094 (choix de l'IA)
- Modifie : ADR-0086 pour la forme « page web », qui devient un site codé quand l'IA choisie a la place de l'écrire

## Contexte

Demande du porteur du projet : « L'IA est censée écrire du code, un code très avancé, je peux même mettre une autre IA
uniquement pour ceci, doit être capable de chercher sur internet les occurrences afin d'améliorer son code. Les
informations du site doivent être contenues dans les documents. Exemple pour valoriser les documents. Les couleurs rgb du
code doivent être aussi présentes. »

Jusqu'ici, le mode « Code » était une réponse ordinaire avec une autre consigne, limitée à la longueur d'une réponse. La
« page web » était une mise en page fixe : toutes les pages se ressemblaient et aucune n'avait d'interaction.

## Décision

1. **Une IA pour le code.** Administration → Intelligence artificielle → « IA pour le code » : un modèle déjà installé, ou
   un compte relié seulement pour cet usage (Mistral, Claude, OpenAI, Gemini, Groq, OpenRouter). Il peut être réservé au
   code. Sans choix, ou si ce modèle est en panne, l'IA habituelle écrit. La politique d'envoi reste la même pour tous.
2. **Des exemples cherchés avant d'écrire.** Une ou deux requêtes techniques, en anglais, sont rédigées à partir de la
   demande seule. Aucun extrait, aucun nom, aucun montant ne sort ; les requêtes envoyées s'affichent. La recherche suit
   l'autorisation de l'organisation (ADR-0056) et le bouton « Exemples » de chacun. Une page qui tente de donner des ordres
   à l'IA est écartée. Une technique reprise est citée dans le code et sous la réponse. Quand la recherche n'a pas pu avoir
   lieu (quota du jour), la raison est écrite.
3. **Un site se construit par étapes** : la page, puis son style, puis son script, puis un contrôle et une correction au
   plus. Chaque étape tient dans un appel d'environ 8 000 jetons, la limite des offres gratuites. Un fichier coupé reprend
   où il s'est arrêté. Une limite par minute fait patienter le temps annoncé par le fournisseur.
4. **Chaque information du site vient d'un document, et on le vérifie sans IA.** Chaque élément porte le numéro de son
   extrait. Un chiffre, une date ou une référence absents de cet extrait sont recherchés dans les autres, puis marqués « à
   vérifier ». Une phrase sans source et une promesse (« certifié », « garanti », « expert ») que nul document ne contient
   sont réécrites ou marquées. Un taux, un prix ou une monnaie inventés dans le script d'un calculateur sont des défauts.
5. **Ce que les documents ne disent pas se complète à la main.** Le téléphone, l'adresse, le courriel deviennent des champs
   dans l'aperçu. Ce que la personne y écrit entre dans la page mot pour mot, sans passer par l'IA, et reste compté à part :
   « 28 informations tirées de vos documents · 2 écrites par vous ».
6. **Un socle de style écrit à la main** (`site_socle.py`) porte la mise en page, le menu, le téléphone, l'impression et
   l'accessibilité. Le modèle choisit le caractère (couleurs, arrondi, police des titres) et les blocs propres au sujet. Les
   couleurs sont écrites en `rgb()` et réglées pour rester lisibles (contraste d'au moins 4,5), aussi après un changement
   de palette. Une couleur écrite dans la demande est gardée telle quelle.
7. **Le code se lit en couleurs**, avec une pastille devant chaque `rgb()`. La palette du code s'affiche sous le résultat :
   choisir une couleur change la page aussitôt, et le fichier téléchargé la garde.
8. **Le code se modifie en le disant.** « Change la palette », « ça ne marche pas » : seules les parties touchées sont
   réécrites, et une modification impossible à placer est annoncée au lieu d'abîmer le fichier.
9. **Rien de cassé n'est livré.** Sans exécuter le code, on relève les accolades jamais refermées, les fichiers appelés
   mais absents, les noms employés sans être définis. « carteVisibles » écrit pour « cartesVisibles » est réparé
   sur-le-champ quand un seul nom lui ressemble (`code_names.py`). Un script arrêté au milieu est réécrit plus court ; s'il
   échoue encore, la page garde son menu et annonce que son filtre reste à écrire. Une modification qui ne se termine pas
   laisse la version d'avant. Ce qui échoue seulement à l'exécution s'affiche au-dessus du résultat, avec « Corriger ».
10. **La page à publier ne garde aucune trace interne** (numéros d'extraits, commentaires de source) ; la version de
   relecture les montre.

## Touche propre à Ragoria

Le bouton « Origine des informations » entoure chaque élément du site : trait plein, il vient d'un document ; pointillé, il
reste à vérifier. Toucher l'élément ouvre l'extrait. Une personne qui ne sait pas lire le code peut donc relire un site
entier avant de le publier.

## Alternatives écartées

| Alternative | Pourquoi non |
|---|---|
| Laisser le modèle écrire tout le style | Un modèle qui repart d'une feuille blanche oublie le téléphone, l'impression ou le contraste |
| Un seul appel pour tout le site | Dépasse la limite par minute des offres gratuites ; une coupure perdait tout |
| Exécuter le Python produit sur le serveur | Un document piégé pourrait faire écrire un programme malveillant (ADR-0088) |
| Un analyseur JavaScript complet (`tree-sitter`) | Trois paquets binaires de plus à livrer sous Windows, et il ne voit pas un nom mal écrit, la faute la plus gênante rencontrée |
| Bibliothèques depuis un CDN | La page dépendrait d'Internet et d'un tiers ; le cadre d'exécution n'a pas de réseau |
| Envoyer un extrait au moteur de recherche pour mieux chercher | Les documents ne sortent pas (ADR-0056) |

## Conséquences

- Deux dépendances de plus dans l'interface : `lowlight` (MIT) et `highlight.js` (BSD-3-Clause), chargées seulement quand
  un code s'affiche.
- La passerelle accepte `usage: code` et compte une demande entière comme une question, quel que soit le nombre d'étapes
  (`SUITES_PAR_QUESTION`). Une ancienne passerelle marche encore, mais compte chaque étape.
- Un petit modèle local n'a pas la place d'écrire un site : il garde la mise en page automatique de l'ADR-0086.
- Le Python et les autres langages sont relus et contrôlés, jamais exécutés : la personne les essaie elle-même.
