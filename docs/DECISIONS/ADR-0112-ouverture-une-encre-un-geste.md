# ADR-0112 — Ouverture : le nom est là, l'encre le remplit, la page s'ouvre

- Statut : acceptée
- Date : 23 décembre 2026
- Demandée par le porteur du projet : « Le ragoria de chargement est trop tap oeil et trop ia, je le veux parfait sans trop en
  faire »
- Remplace : l'ouverture de l'ADR-0065 (application, Windows) et celle de l'ADR-0099 (site, point 3)

## Contexte

Trois ouvertures différentes, toutes chargées :

- le site montrait quatre documents qui volaient vers le O, un O rempli d'or, une goutte, puis un trait qui traversait la page
  (3,2 s) ;
- l'application écrivait les lettres une à une, avec un grain de craie, puis passait un surligneur jaune (3,5 s d'attente
  imposée, même quand tout était prêt) ;
- l'accueil réécrivait le nom en boucle, sans fin.

L'ouverture attirait l'attention sur elle-même et retardait la personne.

## Décision

1. **Un seul geste.** Le nom apparaît en gris clair, au centre, petit (176 px). L'encre le remplit une fois de gauche à droite
   (0,9 s), puis la page apparaît en fondu (0,25 s). Ni couleur, ni objet, ni rebond, ni grain. Les lettres sont celles du logo.
2. **La même partout.** Application, site, fenêtre Windows et Android : même taille, même place. D'un écran à l'autre, le nom ne
   bouge pas. Sur Android, le gris clair est affiché par le téléphone et la page l'encre ; sous Windows, l'écran de démarrage
   l'encre et l'application le reprend déjà encré.
3. **Elle sert à quelque chose.** Sous Windows, il n'y a plus de barre : le nom est la progression. L'encre suit les vraies
   étapes du démarrage (réglages, base, recherche, téléchargement, service) et ne recule jamais. En cas de panne, elle reste où
   le démarrage s'est arrêté.
4. **Elle ne fait plus attendre.** Elle est écrite dans la page elle-même et s'affiche avant le code. L'application se charge
   dessous. Une page rechargée ne la rejoue pas : le nom ne revient qu'après une demi-seconde d'attente. Après trois secondes, une
   phrase le dit : « Encore un instant… ».
5. **Le thème choisi dès la première image.** Un petit fichier (`ouverture.js`) lit la préférence avant l'affichage : plus
   d'éclair blanc chez les personnes qui ont choisi le thème sombre.
6. **L'accueil montre le nom, immobile.** La boucle est supprimée.
7. **Elle n'est jamais une impasse.** Si le code ou le style de l'application est refusé (réseau coupé, contrôle passager de
   l'hébergeur), la page se recharge seule, deux fois au plus, le nom restant en place. Ensuite elle le dit : « Le chargement a été
   interrompu. Réessayer ». Si même ce petit fichier n'arrive pas, le lien « Recharger la page » vient seul au bout de quinze
   secondes.

## Alternatives écartées

- Aucune ouverture : au premier chargement sur un réseau lent, la page restait blanche.
- Un anneau qui tourne : il ne dit ni ce qui s'ouvre, ni où en est le démarrage.
- Un bord d'encre net : il coupait les lettres comme une barre de progression. Un bord fondu sur un neuvième du mot reste discret.

## Conséquences

- Animations réduites sur l'appareil : le nom est encré d'emblée.
- Sur le site, la feuille de style joue et lève l'ouverture : elle ne peut pas bloquer la page si un script ne se charge pas. Un
  clic ou une touche la passe.
- Un navigateur trop ancien pour l'animation (`@property`) affiche le nom gris, puis encré, sans passage progressif.
- Les lettres figurent dans quatre pages ; un essai vérifie qu'elles sont identiques au logo.
