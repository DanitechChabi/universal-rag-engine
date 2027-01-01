# ADR-0135 — Un assistant sur le site, une personne sous 24 heures

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0128 (poser sa question au site), 0035 (IA en ligne d'Archivexa), 0102 (stockage en ligne)

## Contexte

Le porteur du projet l'a demandé ainsi : « Met un assistant ia, pour des questions rapides et fréquemment posées, que l'utilisateur
trouve satisfaction même avec l'ia. S'il veut réellement parler à un vrai agent ragoria il sera répondu sous 24h », puis « Met en
place un excellent service après vente ».

Il a ensuite demandé un chat « professionnel tout en étant original », qui « doit déjà s'afficher quand on vient sur le site », et
rappelé que Ragoria « n'est pas un logiciel archivistique uniquement ».

Jusqu'ici, le site répondait à 53 questions toutes prêtes et donnait une adresse électronique. Un message envoyé à cette adresse
n'avait ni numéro, ni délai, ni suite visible.

## Décision

1. **Trois étages, du plus rapide au plus humain.** Une réponse toute prête, trouvée sur l'appareil, sans rien envoyer. Sinon une
   réponse rédigée par l'IA. Sinon une personne. À chaque étage, la personne dit si elle a sa réponse ; « pas encore » mène au suivant.
2. **L'IA ne sait que ce que dit le site.** Son savoir est fabriqué à partir des pages publiées (`tools/site/savoir.mjs`), exemples
   fictifs exclus. Elle ne voit ni documents, ni clients. Une question hors du site reçoit : « Je ne l'ai pas trouvé sur ce site ».
3. **Une réponse est contrôlée avant d'être montrée.** Elle doit citer un passage, et chaque nombre qu'elle contient doit y figurer : un
   prix ou un délai inventé fait retirer la réponse entière. La phrase de la page qui la prouve s'affiche avec elle.
4. **La personne sait à qui elle parle.** Les réponses de l'IA sont signalées, et le champ prévient qu'une question sans réponse toute
   prête passe par une IA en ligne. Adresses et numéros tapés dans la question sont masqués avant le départ. Rien n'est gardé.
5. **Une demande à l'équipe a un numéro, une heure limite et un lien de suivi.** Pas de compte à créer : la clé du lien ouvre cette
   demande et elle seule, et nous n'en gardons que l'empreinte. Le client ajoute un message, dit si c'est réglé, sinon les 24 heures
   repartent.
6. **L'équipe répond depuis son téléphone** (`/equipe` sur la passerelle, même mot de passe que `/admin`) : ce qui presse le plus en
   haut, avec le temps restant ; réponses modèles ; envoi par courriel ou WhatsApp depuis sa propre messagerie ; notes privées. Une
   notification arrive à chaque demande, et un rappel quand la limite approche.
7. **Le service est mesuré, non déclaré** : délai médian, part de réponses à temps, part de clients satisfaits.

## La forme du chat

- **Le chat est Ragoria lui-même.** La réponse ouvre la vraie page du site dans la conversation, à la bonne partie, avec ce qui précède
  et ce qui suit, et la phrase se surligne. Le passage est lu dans la page publiée au moment de répondre : aucun texte n'est recopié
  ailleurs, et un essai ouvre ainsi les 106 réponses toutes prêtes. Sur ordinateur, « Voir sur cette page » montre la phrase à côté.
- **Visible à l'arrivée.** Une carte salue, propose quelques questions et laisse écrire. Elle se montre une fois par visite, sans prendre
  le clavier, et se range dès qu'on fait défiler, qu'on touche la page ou qu'on atteint au clavier ce qu'elle cache. Elle couvre moins
  d'un tiers d'un écran de téléphone. Elle ne se montre ni pendant un achat, ni sur un écran trop bas, ni devant une demande qu'on suit.
- **Deux côtés, toujours visibles.** « Poser une question » et « Écrire à l'équipe ». Personne n'est obligé de passer par l'IA.
- **Chaque métier trouve ses questions** : elles sont écrites avec les réponses toutes prêtes et posées dans chaque page.
- **Écrire à l'équipe** annonce l'heure limite réelle, demande ce qui aide à répondre selon le sujet, puis donne un numéro, un lien et un
  suivi dans la même fenêtre. Quand l'équipe a répondu, le bouton le dit sur chaque page.
- **Le signe** est celui de la marque : le R et son point, qui respire. Aucun décor de métier, aucun son, aucun faux « en ligne ».

## Sécurité et vie privée

- Le site n'a aucune clé. Vercel signe l'identité de sa fonction ; la passerelle n'accepte que le projet du site, dans l'équipe
  Archivexa (même contrôle que le stockage, ADR-0102). Une version d'essai du site peut interroger l'IA, pas créer de demande.
- Le site n'accepte que les appels venus de ses propres pages. 25 questions à l'IA par connexion et par jour, 250 pour tout le site :
  un plafond à part, pour que les visiteurs n'épuisent jamais l'IA des clients. Le petit modèle passe d'abord.
- Les demandes sont rangées **chiffrées** (AES-256-GCM) et effacées un an après le dernier échange.
- La notification est vide : ni nom, ni message. Seules les adresses des services de notification des navigateurs sont appelées.
- 6 demandes par connexion et par jour, 200 pour tous ; un champ piège et un délai minimal écartent les robots.

## Alternatives écartées

- **Une messagerie d'assistance du commerce** (Intercom, Crisp, Tawk) : un script étranger sur chaque page, des témoins de connexion,
  des données chez un tiers de plus, et un abonnement.
- **Laisser l'IA répondre de mémoire** : elle inventerait des prix et des délais au nom d'Archivexa.
- **Envoyer les réponses par courriel depuis nos serveurs** : il faudrait un domaine et un service d'envoi. L'équipe répond depuis sa
  messagerie ; le lien de suivi montre la même réponse.
- **Un compte client** : un mot de passe de plus, pour poser une question.

- **Un décor d'archives** (un guichet, une sonnette, un tampon) : proposé, refusé par le porteur. Ragoria sert aussi des avocats, des
  banques, des cliniques, des écoles et des ONG.
- **Une fenêtre qui s'ouvre en grand à l'arrivée** : elle cacherait la page qu'on est venu lire, et les moteurs de recherche la pénalisent
  sur téléphone.

## Conséquences

- `site/api/licence-cle.js` rejoint `boutique.js` (même adresse publique) : l'offre gratuite de Vercel compte douze fonctions par projet.
- Modifier une page change le savoir de l'assistant. `node tools/site/pages.mjs` l'écrit, un essai vérifie qu'il est à jour.
- L'engagement de 24 heures est public. Si personne ne peut le tenir, la page Assistance et l'assistant doivent être changés d'abord.
