# ADR-0129 — Première visite : un document déjà ouvert sur ses questions

- Statut : proposée
- Date : 31 décembre 2026
- Complète : ADR-0106 (« Vos documents » sur l'accueil), ADR-0123 (le site se comprend en essayant)

## Contexte

Une archiviste a dit ne rien comprendre à l'application. À la première ouverture, elle voyait un champ vide et une liste de documents
fermée : les questions prêtes existaient, derrière une flèche que rien n'invitait à toucher. Le site a montré que l'on comprend au
moment où l'on touche une question et où la page s'ouvre.

## Décision

1. **Tant que la personne n'a aucune conversation**, le premier document qui a ses questions s'affiche ouvert, avec une phrase :
   « Touchez une question pour voir la réponse et sa page. »
2. **Un geste suffit à le refermer**, et l'accueil revient à une liste fermée dès la première question posée.
3. **La phrase d'accueil dit quoi faire** : « Posez une question sur les documents de …, comme à un collègue. Ragoria répond et ouvre
   la page où c'est écrit. » Le respect des droits reste dit en bas de l'accueil.

## Alternatives écartées

- **Une visite guidée qui s'impose** : elle existe déjà, à la demande ; on la ferme sans la lire.
- **Poser une question à la place de la personne** : une réponse qu'elle n'a pas demandée, et du quota dépensé.

## Conséquences

- Aucune demande de plus au serveur : l'accueil lit la liste des conversations déjà chargée pour la colonne de gauche.
- « Mes documents » garde sa liste fermée.
