# ADR-0139 — Dossi, l'assistante du site : un visage, une voix, un conseil de vente honnête

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0135 (assistant et service client), 0138 (page Tarifs)

## Contexte

Le porteur du projet l'a demandé ainsi : « On peut mettre un avatar IA salesperson ? ». Le chat du site répondait juste, mais il portait
le signe de la marque et n'avait personne à montrer. Il attendait la question : il ne conseillait pas. Un visiteur qui écrivait « nous
sommes 12, combien ? » recevait le prix pour une personne.

## Décision

1. **Un personnage dessiné, qui dit être une IA.** Dossi porte un badge avec son nom et « IA », son titre est « Assistante IA de
   Ragoria », et elle répond « Je suis Dossi, une IA » à qui le demande. Un faux visage humain filmé a été écarté : lourd sur un téléphone,
   payé chaque mois à un tiers, et trompeur.
2. **Elle est dessinée par le navigateur** (`site/dossi.js`, moins de 9 Ko) : aucune image à télécharger, aucun service extérieur. Son
   geste raconte le logiciel : elle lit, puis elle tend la page avec la phrase surlignée.
3. **Ses gestes disent ce qui se passe.** Elle écoute quand on écrit, lit quand elle cherche, tend une feuille quand elle a le prix, fait
   une moue quand elle ne sait pas. Chaque geste est un réglage que des ressorts rejoignent ; au repos, rien ne tourne. Avec le réglage
   « moins d'animations », elle reste immobile.
4. **Sa voix est celle de l'appareil**, sur demande seulement : un haut-parleur sous chaque réponse. Ses lèvres suivent le texte. Rien ne
   part si l'appareil a sa propre voix ; la page Confidentialité dit ce qui peut passer par le navigateur.
5. **Elle conseille en quatre questions** (`site/conseil.js`) : le métier, le nombre de personnes, où sont les documents, et si des
   extraits peuvent sortir. Ce qu'on sait déjà n'est pas redemandé : le métier vient de la page, le nombre vient de la phrase.
6. **Aucune IA dans un prix.** Le calcul est celui de la page Tarifs, et chaque conseil reprend une phrase que le site dit déjà. Ce qui
   est en plus (installation sur un serveur, formation) est écrit sous le prix, avant les boutons.
7. **Elle ne pousse pas.** À une personne seule, elle conseille de commencer sans payer. Elle propose son conseil une fois par
   conversation, jamais sur une page d'assistance ou un texte légal. Elle dit ce que Ragoria lit mal et ce qui n'existe pas encore.
8. **Le devis arrive prêt** : le message reprend les réponses, une ligne par information ; le visiteur le relit, ajoute le nom de son
   organisation et l'envoie. Tant qu'il ne l'envoie pas, rien ne sort de la page.

9. **Dans le doute, elle ne répond pas à côté.** Une réponse toute prête doit expliquer l'essentiel de la question (au moins 45 % de ses
   mots porteurs de sens) ou en reconnaître la tournure. Sinon l'IA lit toutes les pages, et la réponse voisine reste proposée si l'IA ne
   trouve pas. `site/tests/banque-questions.mjs` garde les vraies questions et la réponse attendue ; une question mal comprise en ligne
   s'y ajoute.

## Le nom

« Dossi » est le début de « dossier » : tout le monde en a, quel que soit le métier. « Ria » a été écarté (marque de transfert d'argent
présente au Bénin), « Oria » aussi (deux assistants IA portent ce nom). Le nom s'écrit à un seul endroit pour les pages fabriquées, le
chat et le badge : `PRENOM`, dans `tools/site/gabarit.mjs`. Pour en changer, modifier aussi les textes qui le citent
(`grep -rl Dossi site tools/site`).

## Ce qui a été écarté

- Un avatar vidéo d'un service spécialisé : un abonnement, plusieurs mégaoctets, des données confiées à un tiers.
- Une voix fabriquée en studio : elle demande de connaître les droits d'usage de l'abonnement. À revoir si le porteur le souhaite.
- Une relance automatique après quelques secondes : elle dérange celui qui lit.

## Conséquences

- Un prix ou un forfait qui change se modifie dans `tools/site/tarifs.mjs` et `site/conseil.js` ; `site/tests/dossi.test.mjs` compare les
  deux.
- Une nouvelle formulation de question de prix s'ajoute aux essais avant d'être reconnue.
