# ADR-0150 — Le site propose les questions du document du visiteur, et une question ne se trompe pas de somme

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0132 (« Et avec un document à vous ? ») ; corrige : ADR-0148 (les questions d'un papier)

## Contexte

Sur le site, un visiteur peut déposer son propre PDF ou son Word : la page le lit dans son navigateur, sans rien envoyer, et retrouve des
passages. Mais devant la zone vide, il devait inventer sa question. L'application, elle, sait depuis l'ADR-0148 dire ce qu'on peut demander à
un papier.

En reportant ces règles sur le site, chaque réponse a été relue à l'œil, document par document. **L'ADR-0148 se trompait parfois** :

- « De quand date ce document ? » renvoyait, six fois sur neuf, à la date d'un traité que le texte cite ;
- sur vingt-huit phrases ordinaires écrites pour la mettre en défaut, elle posait vingt-quatre fois la mauvaise question. « En cas de retard
  de loyer, une pénalité de 5 000 FCFA est due » donnait « Quel est le loyer ? ». Le mot était là, une somme aussi, mais pas la sienne.

La version qui contient l'ADR-0148 n'a pas été publiée : personne n'a vu ces questions.

## Décision

1. **Le document du visiteur propose jusqu'à trois questions auxquelles il répond**, avec leur page : « À combien de jours de congé a-t-on
   droit ? page 30 ». Un toucher montre la phrase et la vraie page, surlignée. Rien ne part, aucune IA.
2. **Les règles n'existent qu'une fois**, dans `core/src/urag_core/premieres_questions.py`, et ce sont des données : des motifs et des questions,
   sans code. `tools/site/premieres.py` les recopie dans `site/votre.js`. Un essai refuse une copie en retard, un autre fait passer les mêmes
   phrases aux deux.
3. **Une valeur appartient au mot le plus proche.** Le mot, puis sa valeur, sans le mot d'une autre entre les deux (pénalité, caution, remise,
   retard…) ; ou la valeur, « de », le mot.
4. **Une date n'est celle du document que s'il le dit de lui-même** : « Fait à Cotonou, le… », « Le présent contrat est signé… », « Cotonou,
   le… » en tête d'une lettre.
5. **Les accents ne comptent pas.** « ARRETE », « DEPOT DE GARANTIE », un scan mal relu : les règles s'écrivent avec les accents et se
   comparent sans. La question, elle, les retrouve.
6. **Un long texte est parcouru jusqu'au bout**, seulement pour les questions précises et seulement là où un de leurs mots apparaît.
7. Questions ajoutées : la période d'essai, le délai de livraison, de paiement ou d'appel, la validité d'une offre, le siège, le capital, l'objet,
   la rentrée ou l'assemblée à venir, et « Que faire en cas de panne ? » quand la consigne dit quoi faire.

## Mesures

| Mesure | Avant | Après |
|---|---|---|
| Phrases ordinaires et pièges (141) : la bonne question, jamais la mauvaise | 34 erreurs sur les 105 premières | 0 |
| 20 textes officiels longs (OHADA, codes, lois) : au moins une question | 11, dont 7 avec une mauvaise réponse | 14, réponses toutes relues et justes |
| Même document lu par l'application et par le site (41 fichiers) | | mêmes questions, mêmes pages |
| Temps ajouté dans un navigateur, premier document (ordinateur de bureau) | | 20 à 60 ms pour un décret ou un code de soixante pages |

## Alternatives écartées

- **Écrire les règles une seconde fois en JavaScript** : elles auraient divergé à la première correction.
- **Demander les questions à une IA depuis le site** : il faudrait envoyer le document, ce que la page promet de ne pas faire.
- **Poser la première question à la place du visiteur** : il perd de vue ce qu'il vient de faire ; un toucher suffit.

## Conséquences

- Les règles sont en français : la page anglaise garde la question libre et les boutons.
- Une règle qui change demande deux commandes : `uv run python tools/site/premieres.py`, puis `node tools/site/pages.mjs`.
- Le fichier du lecteur passe de 60 à 96 Ko (31 Ko transmis au lieu de 22) ; il n'est demandé qu'au moment de choisir un fichier.
