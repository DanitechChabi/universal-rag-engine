# ADR-0107 — Un nombre vaut par sa valeur, pas par son écriture

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0097 (surligneur de preuve), ADR-0103 (réponse sans source signalée)

## Contexte

Première question posée sur la démonstration avec la bibliothèque publique : « Combien coûte l'inscription d'une société au
registre du commerce ? ». Réponse juste, 22 000 FCFA, mais accompagnée de « Aucun passage de vos documents ne confirme cette
réponse ». Le document écrit « 22.000 FCFA ». Le contrôle des citations comparait les caractères : il retirait la bonne source.

Les textes officiels francophones séparent souvent les milliers par un point, et les tableurs écrivent les décimales à
l'anglaise. Sur les 547 montants et décimales des 21 documents publics, 248 auraient été refusés dès que l'IA les écrivait à la
française. Dans l'autre sens, « 5 000 » était accepté sur la foi de « 10 000 », car seul « 000 » était comparé.

## Décision

1. **La valeur est comparée**, dans le contrôle des citations, dans l'atelier de code et dans le surligneur de l'écran :
   « 22.000 », « 22 000 », « 22,000 » (texte anglais) et « 22000 » se valent, de même que « 4,5 », « 4.50 » et « 0,045 » dit
   « 4,5 % ».
2. **Un arrondi au dixième ou au centième** de la valeur du document est accepté (7,46 dit « 7,5 »). Un autre écart ne l'est pas.
3. **Un nombre groupé est comparé en entier** : « 22 000 » n'est plus prouvé par un « 22 » et un « 000 » épars.
4. Les références (« 98-004 », « 36/H/2026 ») restent comparées à l'identique.
5. Les accents ne comptent plus pour rapprocher une phrase de son passage (« SOCIETE » d'un titre).

## Alternatives écartées

- **Demander à l'IA de recopier l'écriture du document** : consigne suivie irrégulièrement, et réponses moins lisibles.
- **Garder la source dès que l'IA en cite une** : une fausse preuve est pire que pas de preuve.

## Conséquences

- Un texte où « 1,234 » est ambigu (décimale française ou millier anglais) accepte les deux lectures.
- Un chiffre seul (« 3 associés ») n'est toujours pas vérifié : il figure partout.
