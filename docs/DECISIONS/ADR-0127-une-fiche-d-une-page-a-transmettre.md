# ADR-0127 — Une fiche d'une page à transmettre

- Statut : acceptée
- Date : 31 décembre 2026
- Complète : ADR-0123 (le site se comprend en essayant), ADR-0125 (film de présentation)

## Contexte

La personne qui comprend Ragoria doit souvent l'expliquer à quelqu'un d'autre : un directeur, un associé, un comité. Elle n'avait
qu'un lien à donner. Dans beaucoup de bureaux, une décision se prend devant une feuille, et un document circule par WhatsApp.

## Décision

1. **Une feuille A4 par métier**, en français et en anglais, et une feuille générale : l'exemple du métier en trois étapes, ce qui
   change, ce que la personne garde en main, un code à scanner vers la page du métier.
2. **Fabriquée par `tools/site/fiches.py`** à partir des pages et de l'essai. Rien n'est écrit deux fois. Le script s'arrête si le
   texte déborde de la page ; `site/tests/fiches.test.mjs` refuse une fiche qui ne dit plus la même chose que sa page.
3. **Un bouton « Envoyer la fiche »** remet le fichier lui-même à WhatsApp ou à la messagerie. Il n'apparaît que si l'appareil sait
   partager un fichier ; « Ouvrir le PDF » marche partout.
4. **Sans prix.** Une feuille imprimée circule longtemps ; les tarifs restent sur le site.

## Alternatives écartées

- **Une feuille de style d'impression** : la page imprimée ferait six feuilles, sans hiérarchie.
- **Demander une adresse avant de donner la fiche** : elle circulerait moins, et la personne cherche d'abord à comprendre.

## Conséquences

- Changer une page de métier demande de relancer `fiches.py` ; le test le rappelle.
- Les fiches portent leur date et l'en-tête `X-Robots-Tag: noindex` : un moteur de recherche mène à la page, plus à jour.
- La page Connecteurs part désormais de la même idée : « Où sont vos documents ? », avant les noms de logiciels.
