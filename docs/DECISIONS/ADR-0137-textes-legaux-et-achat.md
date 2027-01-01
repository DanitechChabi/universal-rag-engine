# ADR-0137 — Des textes légaux qu'on lit, et un achat sur lequel on peut revenir

- Statut : acceptée ; les textes restent à faire relire par un juriste avant l'ouverture de la boutique
- Date : 2 janvier 2027
- Complète : ADR-0079 (acheter une licence), 0102 (stockage en ligne), 0135 (service client)

## Contexte

« Travaille sur l'aspect juridique, tout ce qui est juridique, financier, assistance clientèle du site. » Le porteur a fourni
l'attestation IFU et l'inscription au registre du commerce d'Archivexa.

Le site n'avait qu'une page « Confidentialité ». Au Bénin, vendre en ligne demande davantage : se nommer, dire le prix frais compris, les
étapes, les garanties, le droit de changer d'avis, et garder la preuve de la vente (Code du numérique, loi 2017-20 modifiée, articles 328,
338, 339, 346 à 354 et 357 à 370 ; loi 2007-21, articles 10 et 13 ; Acte uniforme OHADA, article 59).

## Décision

1. **Cinq textes, lisibles** : mentions légales, conditions d'utilisation, conditions de vente, confidentialité, données des organisations
   (l'accord de sous-traitance à joindre à un dossier). Chaque article a sa phrase simple à gauche et son texte à droite ; « L'essentiel »
   ne garde que les phrases simples. Le texte complet engage.
2. **Les informations de l'entreprise sont à un seul endroit** (`site/api/_editeur.js`) : pages, reçu et boutique les lisent là.
3. **La boutique ne s'ouvre pas sans adresse ni téléphone affichés** : la loi les exige avant toute vente (article 338, 15°).
4. **L'acheteur donne son accord, et nous en gardons la preuve** : version des conditions, empreinte du texte, date. Une version publiée ne
   change plus : la corriger, c'est en publier une nouvelle (`site/textes/`). Le programme refuse de faire autrement.
5. **Un consommateur choisit quand sa licence commence** : tout de suite, et il ne paie que les jours écoulés s'il change d'avis ; ou après le
   délai. Quinze jours ouvrables, comptés du lundi au vendredi, ce qui n'est jamais plus court que la loi.
6. **Après l'achat** : un reçu complet à imprimer, un rappel sept jours avant la fin dans l'agenda de l'acheteur, et la commande qui se retrouve
   avec son numéro et le courriel donné ce jour-là. Quinze essais par connexion et par jour.
7. **Chaque information a une durée, et elle s'efface seule** : trois ans pour un visiteur, dix ans pour une vente, 90 jours pour une commande
   jamais payée. Les fiches d'avant cette règle ont reçu une date, elles aussi.
8. **Un jour est un jour du Bénin** : un achat à 0 h 10 commence ce jour-là.

## Alternatives écartées

- **Un générateur de conditions générales** : des textes pensés pour la France ou l'Europe, sans les articles béninois, et que personne ne lit.
- **Un renouvellement automatique** : il faudrait garder un moyen de paiement, et prélever sans geste de l'acheteur.
- **Un compte client** pour retrouver sa licence : un mot de passe de plus pour un fichier qu'on télécharge une fois par an.

## Conséquences

- Changer un mot des conditions de vente demande une nouvelle date dans `_editeur.js` (`VERSION_VENTE`).
- `site/tests/juridique.test.mjs` vérifie les textes article par article.
- Restent à la charge du porteur : la relecture par un juriste, la déclaration à l'APDP, la facture normalisée (e-MECeF), et la vérification
  du statut de SasPay, qui se dit service technique et non établissement de paiement.
