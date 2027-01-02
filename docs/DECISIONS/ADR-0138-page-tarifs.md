# ADR-0138 — Une page « Tarifs » qui donne le prix exact

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0079 (acheter une licence), 0137 (textes légaux et achat), 0135 (service client)

## Contexte

L'accueil montrait trois forfaits, en dollars d'abord. Une équipe de quatre personnes ne pouvait pas savoir ce qu'elle paierait, ni ce qui
était en plus, ni ce qui se passerait à la fin. La loi 2007-21 demande un prix en francs CFA, frais compris, et c'est en francs CFA que
la boutique encaisse.

## Décision

1. **Le prix d'abord, calculé sous les yeux** : « Nous sommes 4 personnes, pour 12 mois », et le devis se remplit. Le calcul se fait dans la
   page, avec les mêmes règles que la boutique (un essai compare les deux sur 800 jours). Rien n'est envoyé.
2. **« Recevoir ce devis »** ouvre l'écriture à l'équipe, message déjà rédigé : il ne reste qu'à donner le nom de l'organisation. Quand la
   boutique est ouverte, « Acheter maintenant » mène au paiement avec les mêmes choix.
3. **Le franc CFA avant le dollar**, partout. Le dollar reste un repère pour les autres pays.
4. **Ce qui est compris, ce qui ne l'est pas, ce qui est en plus** : trois listes courtes. L'installation sur un serveur et la formation
   restent sur devis.
5. **Du premier au dernier jour**, avec les vraies dates d'une licence prise aujourd'hui : payer, changer d'avis, être prévenu, ne rien devoir.
6. **Les trois forfaits viennent de l'accueil**, repris par le programme : un seul texte à tenir à jour.

## Conséquences

- Le prix est écrit dans `tools/site/tarifs.mjs` (`PRIX`) et réglé dans la boutique (`RAGORIA_PRIX_UTILISATEUR_MOIS`). La page prend celui de la
  boutique s'il diffère. `site/tests/tarifs.test.mjs` refuse deux prix différents dans le site.
- Les remises (écoles, associations, grands nombres) n'existent pas encore : c'est au porteur d'en décider.
