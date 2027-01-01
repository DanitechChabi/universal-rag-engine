# Juridique, tarifs et achat — compte rendu, 2 janvier 2027

Demande du porteur : « travaille sur l'aspect juridique, tout ce qui est juridique, financier, assistance clientèle du site », avec
l'attestation IFU et l'inscription au registre du commerce.

## 1. Fonctions réalisées

| Fonction | Fiche |
|---|---|
| Cinq textes légaux, en français et en anglais, chaque article résumé en une phrase ; « L'essentiel » et impression | ADR-0137 |
| Achat : accord daté aux conditions, choix du jour de départ pour un particulier, reçu à imprimer, rappel d'agenda, licence retrouvée | ADR-0137 |
| Une durée de garde pour chaque information, et son effacement automatique | ADR-0137 |
| Page « Tarifs » : prix exact pour N personnes et M mois, ce qui est compris, du premier au dernier jour, pièces pour un comptable | ADR-0138 |
| Dix réponses toutes prêtes de plus par langue (licence par personne, changer d'ordinateur, autre pays, écriture à la main, délai…) | ADR-0135 |

## 2. Fichiers principaux

`tools/site/{juridique,juridique-fr,juridique-en,tarifs}.mjs`, `site/{juridique,tarifs}.{css,js}`, `site/acheter/`, `site/api/{_editeur,_conditions,_boutique,
achat,commande,_prospects,_ancien}.js`, `site/textes/`, `site/tests/{juridique,tarifs,boutique}.test.mjs`.

## 3. Essais

| Essai | Résultat |
|---|---|
| Site (`node --test site/tests/*.test.mjs`) | 121 réussis |
| Les 24 informations de l'article 338 du Code du numérique, et les articles sur les données personnelles | chacune retrouvée dans les textes |
| Achat complet avec un faux paiement, téléphone et ordinateur : accord, paiement, licence, reçu, rappel, lien perdu sur un autre appareil | réussi |
| Le devis de la page et la boutique, sur 800 jours et quatre durées | mêmes dates, même montant |
| WebKit (Safari), huit pages à trois largeurs ; accessibilité (axe), huit pages sur téléphone et ordinateur | rien à signaler, aucun défaut |

## 4. Anomalies trouvées et corrigées

- Un achat à 0 h 10 commençait la veille : les jours étaient comptés à l'heure universelle. Ils le sont maintenant au Bénin.
- Le reçu imprimé perdait son tableau sur une page A4.
- Le formulaire d'achat signalait d'abord la dernière erreur : il suit maintenant l'ordre des champs.
- Le prix en dollars passait avant le prix en francs CFA.

## 5. Décisions attendues du porteur

1. Publier l'adresse et le téléphone : sans eux, la loi interdit d'ouvrir la boutique, et le programme aussi.
2. Faire relire les textes par un juriste.
3. Vérifier SasPay, qui se dit service technique et non établissement de paiement ; choisir un prestataire agréé si besoin.
4. Facture normalisée (e-MECeF) et déclaration à l'APDP avant la première vente.
5. Remises éventuelles (écoles, associations, grands nombres).
