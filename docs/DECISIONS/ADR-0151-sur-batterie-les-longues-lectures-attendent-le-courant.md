# ADR-0151 — Sur batterie, les longues lectures attendent le courant

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0144 (lire sans ralentir l'ordinateur), 0145 (répondre avant d'avoir fini de lire)

## Contexte

Chez nos clients, le courant coupe souvent, parfois chaque jour. Un portable prend alors le relais, et sa batterie doit tenir jusqu'au retour :
c'est le moment où la personne en a le plus besoin. Or le premier jour, étudier mille pages occupe tous les cœurs pendant des heures, de quoi
vider cette batterie en une heure ou deux. Ragoria savait déjà s'effacer devant les autres logiciels et reprendre à la page près après une
coupure. Il ne savait pas qu'il était sur batterie.

Windows ralentit déjà sa propre recherche de fichiers sur batterie, par un réglage que presque personne n'a vu. Ragoria doit le faire, le dire
à l'écran, et laisser la personne choisir.

## Décision

1. **Sur batterie, ce qui est court se lit, ce qui est long attend.** Les mots d'un document tapé se lisent en une seconde : il répond. L'étude
   du sens, les registres scannés et les relectures attendent que l'ordinateur soit branché. Ce sont les tâches de rang `DEEP` et au-delà,
   déjà séparées des autres par l'ADR-0145.
2. **Ce que la personne vient d'ajouter n'attend pas**, même batterie presque vide : elle a ce document sous les yeux.
3. **Le courant coupe au milieu d'une longue lecture** : elle s'arrête après la page en cours, gardée, et reprend à la suivante au retour. Un
   document commencé parmi les courts est reconnu long à sa troisième page scannée.
4. **L'écran le dit, sans rien qui tourne** : « Sur batterie, 63 %. 21 documents attendent le courant. » Une question restée sans réponse
   pendant ce temps dit de brancher l'ordinateur ; attendre quelques minutes ne servirait à rien.
5. **La personne décide.** « Étudier quand même » relance tout, pour cette coupure. Au retour du courant, la question se reposera la fois suivante.
6. **Une réserve de 20 % est gardée quoi qu'il arrive**, pour finir une lettre ou fermer proprement.
7. **Dans le doute, rien ne change.** Un ordinateur sans batterie, une machine virtuelle ou un Windows qui ne répond pas lisent comme avant. Un
   serveur aussi : seule l'application de bureau regarde l'alimentation.

Windows ne donne que deux choses : branché ou non, et la charge. Elles servent sur place, ne sont ni gardées ni envoyées.

## Alternatives écartées

- **Lire au ralenti** : la batterie se vide quand même, plus lentement, et la lecture n'en finit pas.
- **Tout arrêter** : un papier reçu pendant la coupure ne pourrait pas être interrogé.
- **Suivre l'économiseur de batterie de Windows** : il ne s'allume qu'à 20 ou 30 %, quand l'essentiel est déjà dépensé.
- **Un réglage dans l'administration** : personne ne l'ouvrirait avant la coupure. Le choix est posé au moment où il compte.

## Conséquences

- `take(..., spare=True)` ne prend que les tâches de rang inférieur à `DEEP` ; `GET /indexing` donne `battery` ; `POST /indexing/battery` relance.
- La construction Windows vérifie que l'alimentation se lit avec l'interpréteur livré.
