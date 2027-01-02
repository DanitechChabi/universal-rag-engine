# ADR-0140 — La licence garde l'IA en ligne après l'essai

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0035 (IA en ligne), 0029 et 0079 (licences), 0059 (quotas par personne), 0136 (état des postes)

## Contexte

L'ADR-0035 prévoyait qu'une installation sous licence présente sa licence à la passerelle, et notait « pas encore fait ». Rien ne
l'avait repris depuis. Conséquence, trouvée en préparant le suivi des postes : un client qui achète gardait le jeton d'essai, et perdait
l'IA en ligne au septième jour. Les conditions du site disent le contraire : elle s'arrête « à l'échéance, jusqu'au renouvellement ».

Deux autres défauts tenaient au même oubli :

- sans réglage, une licence donnait droit à 10 questions par jour et par personne, trois fois moins que l'essai ;
- un poste était reconnu à sa licence : trois ordinateurs sous la même licence n'auraient eu qu'une fiche pour l'équipe, et l'achat
  aurait fait apparaître un deuxième poste.

Personne n'a été touché : la boutique n'est pas ouverte.

## Décision

1. **L'application présente sa licence dès qu'elle en a une**, à la place du jeton d'essai, sans rien demander à la personne
   (`urag_core.ai.online.licence_token`). La question qui suit l'activation en profite déjà.
2. **La licence ne part que vers la passerelle d'Archivexa.** L'adresse est comparée en entier ; un autre fournisseur reçoit sa propre
   clé, jamais la licence.
3. **Une licence terminée est présentée aussi** : la réponse parle alors de sa date de fin et du renouvellement, pas d'un essai dont la
   personne ne se souvient plus.
4. **La passerelle contient les mêmes clés publiques que l'application** (`services/gateway/api/_lib/cles.js`). Un essai automatique échoue
   si l'une change sans l'autre. La clé de la boutique n'ouvre qu'à des licences bornées, comme dans l'application.
5. **Qui a payé n'a jamais moins que pendant l'essai.** La règle est dans le code : allonger les limites de l'essai allonge celles des
   licences. Le plafond d'une installation suit le nombre de personnes de la licence.
6. **Un poste est une installation**, pas une licence : même fiche avant et après l'achat, une fiche par ordinateur.
7. **Une licence remboursée se retire** par son numéro (`LICENCES_RETIREES`). L'IA en ligne se ferme, l'assistance reste ouverte.
8. **Installée hors ligne, puis licenciée** : au retour d'Internet, la licence suffit ; aucun essai n'est demandé.

## Alternatives écartées

- **Un jeton de la passerelle échangé contre la licence** : un secret de plus à renouveler, à garder et à perdre, pour une signature
  que la passerelle sait déjà vérifier seule.
- **Remplacer le jeton d'essai enregistré** : il faudrait le refaire à chaque renouvellement. La licence est lue au moment de l'envoi.

## Conséquences

- La passerelle est publiée avant l'application : une application à jour devant une ancienne passerelle verrait sa licence refusée.
- La licence contient le nom de l'organisation, le nombre de personnes et les dates. La page Confidentialité le dit avant la sortie.
- Les 100 questions par jour et par personne sont une valeur de départ, à confirmer par le porteur du projet selon les offres d'IA.
