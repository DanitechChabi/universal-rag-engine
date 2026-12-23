# ADR-0110 — Une question attend quand l'IA est occupée ; nombres en lettres ; un délai garde sa situation

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0035 (IA en ligne), ADR-0080 (progression), ADR-0100 (atelier, qui attendait déjà), ADR-0106

## Contexte

En posant à la démonstration les questions prêtes de la bibliothèque, trois défauts sont apparus.

1. L'IA en ligne accepte un nombre limité de mots par minute. Au-delà, elle répond « Elle revient dans 2 secondes ». Ragoria
   affichait cette phrase et abandonnait : la personne devait reposer sa question.
2. À « Dans quel délai les arbitres doivent-ils rendre leur sentence ? », la réponse était « 45 jours ». Ce délai existe, page 7,
   mais seulement pour compléter une sentence déjà rendue. La règle générale, six mois, est page 4 ; elle faisait partie des
   extraits lus. Chaque nombre cité était exact, la réponse était fausse.
3. La réponse sur les congés payés était juste, mais annoncée sans source : la loi écrit « trente jours », la réponse « 30 jours ».

## Décision

1. **La question attend et repart seule** quand toutes les IA autorisées sont occupées et que l'une dit quand elle revient.
   L'écran le dit, avec un compte à rebours envoyé par le serveur. La règle vaut pour la réponse, la deuxième lecture, la réponse
   tirée du web et la discussion.
2. **90 secondes au plus par question.** Au-delà, la raison est affichée, comme avant. Une à trois secondes sont ajoutées au
   hasard pour que les questions en attente ne repartent pas ensemble.
3. **Rien n'est compté deux fois** : l'attente n'a lieu qu'avant le premier mot, et la passerelle ne compte que les réponses.
4. **Consigne p14** : un délai, un montant ou une condition ne vaut que pour la situation de son extrait. La règle générale passe
   avant le cas particulier, qui est nommé.
5. **Les nombres écrits en lettres sont lus par leur valeur**, dans la vérification des citations comme dans le surligneur de
   l'écran. Cela complète l'ADR-0107. Un nombre différent reste refusé.

## Alternatives écartées

- **Attendre dans la passerelle** : ses fonctions ont une durée limitée, et l'écran ne pourrait rien annoncer.
- **Faire repartir la question depuis l'écran** : chaque client (site, poste, Android, API) devrait le refaire.
- **Vérifier par programme qu'un délai correspond à la question** : c'est une affaire de sens, pas de comparaison de texte.

## Conséquences

- Seuls les nombres en français sont lus en lettres.
- Une consigne réduit ce type d'erreur sans l'exclure. La page citée reste le moyen de vérifier.
- Pendant une forte affluence, une réponse peut mettre plus d'une minute à commencer.
