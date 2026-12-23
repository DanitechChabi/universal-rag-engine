# ADR-0104 — Un agent préparé à partir d'une phrase, vérifié sur les documents

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0060 (agents), ADR-0052 (questions suggérées), ADR-0103 (une question comptée une fois)

## Contexte

Créer un agent demandait de remplir un formulaire d'une douzaine de réglages : icône, couleur, consignes, mode par défaut,
questions de départ, périmètre. Une personne qui n'est pas informaticienne ne sait pas ce qu'est une « consigne », et le bouton
« Créer un agent » la laissait seule devant ce formulaire. Elle sait en revanche dire ce qu'elle attend, comme à un collègue.

D'autres outils rédigent déjà une fiche d'agent à partir d'une phrase. À notre connaissance, aucun ne dit si les documents
permettent de tenir la promesse : on découvre le manque à la première question.

## Décision

1. **Une phrase suffit.** « Créer un agent » demande : « Que doit faire cet agent ? » Ragoria cherche dans les documents, puis
   propose un nom, une description, une image, des consignes et des questions de départ. La personne relit, puis « Créer et
   essayer » ouvre l'agent. « Tout remplir moi-même » et « Voir tous les réglages » gardent le formulaire complet.
2. **La proposition est vérifiée sur les documents, pas seulement rédigée** :
   - une question de départ n'est montrée que si un document lisible par la personne en parle, et le titre de ce document
     est affiché dessous ;
   - ce que le besoin demande et que l'IA n'a pas vu est recherché de nouveau dans tous les documents avant d'être annoncé
     « introuvable » ;
   - une consigne qui recopie un prix ou une date d'un document est retirée : l'agent relira le document, où le chiffre
     peut changer. Un chiffre donné par la personne reste ;
   - une consigne contraire aux règles de Ragoria (« ne cite aucun extrait ») est retirée.
   - un agent qui écrit, traduit ou relance s'ouvre en mode « Discussion », qui cite les documents sans refuser quand ils se
     taisent ; les autres s'ouvrent en mode « Question ».
3. **Les droits s'appliquent dès la préparation.** La recherche est celle de la personne : aucune question ne trahit un
   document qu'elle ne peut pas lire.
4. **Rien n'est enregistré avant « Créer ».** `POST /agents/prepare` rend un brouillon ; la création passe par la route
   habituelle et ses contrôles. L'audit garde des nombres (`agent.prepare`), jamais la phrase.
5. **Sans IA, un point de départ annoncé comme tel** : le modèle prêt à l'emploi le plus proche, ou un agent vide avec la
   phrase pour consigne.
6. **Une préparation compte pour une question.** Une réponse illisible de l'IA en ligne est redemandée une fois, comme suite de
   la même question (ADR-0103).
7. **Deux textes, un par sorte d'IA** (`ChatMessage.local`). L'IA d'un ordinateur suit mieux un exemple que des règles ; si elle
   le recopie, la copie est reconnue et la proposition écartée.

## Alternatives écartées

- **Une réponse en JSON** : les petites IA l'écrivent mal, et une virgule perdue perd tout. Des lignes à titre se relisent même
  mal orthographiées.
- **Un dialogue en plusieurs questions** : plus long qu'un formulaire pour un résultat voisin.
- **Limiter d'office l'agent à certains espaces** : un mauvais choix cacherait des documents sans que la personne le voie.

## Conséquences

- L'IA en ligne écrivait « CONSIGNES » de travers trois fois sur onze (« CONSINGES », « CONS »). La demande emploie « ORDRES »,
  et la lecture accepte un titre abrégé ou mal écrit.
- Un document qui parle d'un sujet ne répond pas toujours à la question : l'écran dit « le document qui en parle », pas « la
  réponse est vérifiée ».
