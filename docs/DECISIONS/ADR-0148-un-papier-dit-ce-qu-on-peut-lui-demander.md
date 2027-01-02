# ADR-0148 — Un papier dit ce qu'on peut lui demander

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0106 (« Vos documents » et leurs questions prêtes), 0129 (première visite), 0145 (répondre avant d'avoir fini de lire)

## Contexte

Une archiviste a parcouru le site et l'application sans comprendre ce qu'on en fait. Devant une zone vide, une personne qui découvre Ragoria
ne sait pas quoi écrire. La bibliothèque publique a ses questions, rédigées à la main, avec la page de la réponse. **Les documents de la personne,
eux, n'avaient que deux phrases passe-partout** : « De quoi parle ce document ? », « Quelles dates et quels délais faut-il retenir ? ».

Or le premier papier qu'on ajoute est le moment où tout se joue.

## Décision

1. **À la lecture, Ragoria cherche dans le document jusqu'à trois questions auxquelles il répond** : « Quel est le loyer mensuel ? », « Quelle
   est la durée du bail ? », « Qu'est-ce qui est interdit ? ». Sans IA : une question n'est retenue que si une phrase contient le mot **et** la
   donnée attendue (un montant, une date, une durée). On sait donc à quelle page est la réponse.
2. **Dans le doute, rien.** Un texte long (plus de 24 passages) ne reçoit que des questions précises : « Quel est le délai ? » a vingt réponses
   dans un code. Un papier sans question à lui garde les deux phrases générales.
3. **Les questions sont là où l'on en a besoin** : sous le papier qu'on vient de joindre (« Vous pouvez demander »), dans « Vos documents », et
   après une réponse, dans « Pour aller plus loin », sans celles déjà posées.
4. **Une question proposée trouve toujours sa réponse.** Le passage est gardé avec elle : l'IA le reçoit en premier, avec les droits de la
   personne. Elle n'est pas non plus reformulée dans une conversation : une demande de moins à l'IA.
5. **Un document lu avant reçoit les siennes la première fois qu'il est affiché**, à partir des passages déjà en base. De nouvelles règles
   (`VERSION`) font de même. Rien n'est relu.
6. **Un passage qui s'adresse à une IA, un menu de site, un titre qui commande n'en donnent aucune** (docs/SECURITY.md §6).

## Mesures

| Mesure | Résultat |
|---|---|
| 24 papiers de métiers différents (baux, arrêtés, procès-verbaux, règlements, tableaux) | 24 ont au moins une question ; chaque réponse est à la page annoncée |
| 20 textes officiels longs (OHADA, codes, lois) | 11 ont une question précise, 9 aucune |
| Page annoncée présente dans ce que l'IA reçoit, recherche seule | 40 questions sur 53 |
| La même, avec le passage gardé et les questions vagues écartées des longs textes | 44 sur 44 |
| Temps ajouté à la lecture | moins de 50 ms pour trois cents pages |

La première mesure a changé la décision : la recherche seule manquait une question sur quatre dans les longs textes. Proposer une question puis
répondre « je ne trouve pas » aurait été pire que le silence.

## Ce qui est gardé

`document_versions.questions` : la question, le rang du passage, la page. Aucun montant, aucun nom, aucune réponse. Les mêmes droits que le
document ; la ligne part avec lui.

## Alternatives écartées

- **Demander des questions à l'IA** : une demande par document sur un quota de cent par jour, rien sans connexion, des questions parfois
  sans réponse, et le document envoyé sans que personne n'ait rien demandé.
- **Des exemples fixes selon le métier** : ils parlent d'un document que la personne n'a pas.
- **Montrer directement les réponses** (« Loyer : 450 000 FCFA ») : on lirait une fiche, sans apprendre le geste ni voir la preuve.

## Conséquences

- Les règles sont en français. Un document dans une autre langue garde les deux phrases générales.
- Une règle qui échoue sur un document étrange est notée dans le journal, et le document est lu normalement.
- « Vos documents » se rafraîchit à la fin de chaque lecture : la liste gardée par l'accueil restait en retard d'un papier.
