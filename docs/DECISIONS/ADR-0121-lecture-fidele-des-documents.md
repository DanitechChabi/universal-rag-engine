# ADR-0121 — Lecture fidèle des documents bureautiques

- Statut : proposée
- Date : 28 décembre 2026
- Demandée par le porteur du projet : « je la veux parfaite »
- Complète : ADR-0008 (extraction), 0021 (contexte), 0116 (tableaux des PDF)

## Contexte

Un texte oublié ne se voit pas : Ragoria répond « ce n'est pas dans vos documents ». Un montant coupé en deux donne une réponse
fausse avec une citation juste. Des fichiers d'essai ont montré les deux : `Loyer;1200,50` lu « 1200 | 50 », ajouts suivis,
champs de formulaire, zones de texte et notes d'un Word ignorés, groupes d'une présentation ignorés, classeur réduit à sa
première ligne quand l'export annonce une taille fausse, cellules égales fusionnées, page web ancienne sans ses accents.

## Décision

1. **`extraction/bureautique.py`** lit ces éléments. Un texte supprimé en suivi des modifications n'est pas lu.
2. **Séparateur d'un CSV déduit** : celui qui donne des colonnes régulières ; encodages de Windows reconnus.
3. **Nouveaux formats, sans service extérieur** : ODT, ODS, ODP, TIFF de plusieurs pages (lu par la reconnaissance de texte),
   EML. Pièces jointes d'un EML nommées, pas lues.
4. **Découpage** : un titre sans texte dessous est indexé ; une ligne de tableau trop longue est coupée, l'en-tête répété.
5. **Bornes** : page démesurée rendue à 6 000 pixels au plus ; seuls les formats d'image courants sont ouverts, quel que soit le
   nom du fichier ; entités extérieures XML jamais résolues.
6. **Documents déjà indexés relus une fois** : l'extracteur porte `+fidele`. Texte identique : même version, rien n'est
   recalculé. Les PDF et les scans ne repartent pas à la reconnaissance de texte.

## Alternatives écartées

- **Augmenter `PIPELINE_VERSION`** : tous les scans repartiraient à la reconnaissance de texte.
- **Tika pour les formats LibreOffice** : un service Java de plus, absent de l'application Windows.

## Conséquences et limites

- Premier contrôle après la mise à jour plus long sur une source riche en fichiers bureautiques.
- En-têtes et pieds de page Word, SmartArt et graphiques : toujours pas lus. DOC, XLS, PPT, RTF : Tika.
