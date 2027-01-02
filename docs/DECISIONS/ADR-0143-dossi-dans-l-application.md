# ADR-0143 — Dossi dans l'application : l'aide montre l'endroit

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0055 (aide rédigée), 0057 (réglages à retrouver), 0078 (visite), 0131 (premiers pas), 0139 (Dossi)

## Contexte

Une archiviste a écrit qu'elle « ne comprenait rien à l'application ». Les réponses existaient : trente et une fiches, rédigées par
l'équipe. Elles ne s'affichaient que sous une réponse de l'assistant, à qui pensait à lui demander comment marche Ragoria. Cela comptait
comme une question, et ne marchait ni sans connexion, ni quand l'IA était muette. Rien, à l'écran, ne portait le mot « Aide ».

Une fiche a une autre limite : « Administration → Utilisateurs » ne dit rien à qui ne sait pas où regarder.

## Décision

1. **« Aide » est dans le menu de chaque écran**, avec le visage de Dossi ; en haut à droite sur téléphone ; F1 au clavier.
2. **Dossi répond avec les fiches rédigées et l'index des réglages**, rien d'autre. Aucune IA, aucun envoi, aucune question comptée. Elle
   répond donc aussi sans connexion, et quand plus rien d'autre ne répond.
3. **Elle sait sur quel écran on est** : les fiches de cet écran viennent d'abord, puis les questions les plus courantes.
4. **« Me montrer » conduit au vrai bouton.** Un anneau l'entoure, une phrase dit quoi faire, et la page reste utilisable : la personne
   fait le geste elle-même, et Dossi passe à la suite. Elle ouvre le menu sur téléphone, déplie « Gestion », change d'écran si nécessaire.
   Si l'endroit n'est pas là, elle dit pourquoi, ou ce qu'il faut faire d'abord.
5. **Sur un grand écran, l'aide se range à côté de la page**, pour lire les étapes en les faisant.
6. **Elle lit la fiche à voix haute** quand l'appareil a une voix française.
7. **Chacun ne voit que ce qu'il peut faire** : les fiches d'administration restent aux administrateurs, celles de Windows à Windows. Un
   administrateur peut écrire à l'équipe depuis l'aide ; les autres apprennent que la personne qui gère Ragoria peut le faire.
8. **Une question sans réponse toute prête** se pose d'un geste aux documents.

La touche propre à Ragoria : l'aide ne décrit pas l'écran, elle le montre, et un essai parcourt tous les pas à pas sur ordinateur et sur
téléphone. Un bouton déplacé ou renommé fait échouer cet essai avant d'égarer quelqu'un.

## Alternatives écartées

- **Laisser l'IA répondre aux questions sur Ragoria** : elle inventerait des boutons, compterait une question, et se tairait sans connexion.
- **Une visite imposée à l'arrivée** : écartée par l'ADR-0131 ; on apprend quand on en a besoin.
- **Des vidéos** : lourdes, vite fausses, illisibles sans connexion.
- **Un service de « visites guidées »** : il verrait les écrans et les documents des clients.

## Conséquences

- Une nouvelle fonction s'accompagne d'une fiche (`apps/web/src/help.ts`) et, si elle a un bouton, d'un endroit (`apps/web/src/guide.ts`).
- Le dessin de Dossi n'existe qu'une fois, sur le site : `tools/site/pages.mjs` le recopie dans l'application, et un essai le vérifie.
- La gestion de la place d'un élément à l'écran est commune à la visite et au pas à pas (`components/pointing.ts`).
