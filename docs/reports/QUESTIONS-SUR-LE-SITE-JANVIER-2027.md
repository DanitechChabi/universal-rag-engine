# Le document du visiteur propose ses questions — compte rendu (2 janvier 2027)

Décision : [ADR-0150](../DECISIONS/ADR-0150-les-questions-du-visiteur-et-la-bonne-somme.md). Demande d'origine : « continue d'améliorer le site,
chercher de nouveaux moyens d'améliorer l'efficacité, la compréhension du site », et une archiviste qui n'avait « rien compris ».

## 1. Ce qui est fait

| Fonction | Où |
|---|---|
| Sous « Et avec un document à vous ? », le document déposé propose jusqu'à trois questions auxquelles il répond, avec leur page ; un toucher montre la phrase et la page surlignée | `site/votre.js` |
| Les règles sont des données, écrites une fois et recopiées pour le navigateur | `core/…/premieres_questions.py`, `tools/site/premieres.py` |
| Une valeur n'appartient qu'au mot le plus proche ; une date n'est celle du document que s'il le dit de lui-même | `_worth`, `_SIGNED` |
| Titres en capitales et scans sans accents compris ; la question retrouve les accents | `_flat`, `_proper` |
| Un long texte est parcouru jusqu'au bout pour les questions précises | `_LATER` |
| Les titres d'un document Word sont reconnus par leur style, sur le site comme dans l'application | `motsDeWord` |
| Questions nouvelles : période d'essai, délais de livraison, de paiement ou d'appel, offre valable, siège, capital, objet, rentrée, « Que faire en cas de… » | `_RULES` |

Touche propre à Ragoria : un visiteur dépose son Code du travail de soixante pages, et la page lui dit « À combien de jours de congé a-t-on
droit ? page 30 », sans que le fichier ait quitté son téléphone.

## 2. Essais

| Essai | Résultat |
|---|---|
| `core/tests/test_premieres_questions.py` : 76 phrases et leur question, 49 pièges, 16 phrases sans donnée, longs textes, tableaux, fichiers piégés | 151 réussis |
| `site/tests/votre.test.mjs` : les mêmes 141 phrases dans le moteur d'un navigateur, page et phrase de chaque réponse, 120 pages, titres Word | réussis |
| `tests/test_questions_du_site.py` : la copie des règles est à jour | réussi |
| 41 vrais fichiers lus par l'application et par le site | mêmes questions, mêmes pages |
| 44 documents dans l'application complète : page annoncée présente dans ce que l'IA reçoit | 49 sur 49 |
| Téléphone et ordinateur, cinq documents : questions, toucher, page surlignée, largeur, erreurs | vus, aucune erreur |

## 3. Anomalies trouvées et corrigées

- **« De quand date ce document ? » montrait la date d'un traité cité**, six fois sur neuf dans les textes officiels.
- **La mauvaise somme** : pénalité prise pour le loyer, remise prise pour le prix, retenue prise pour le salaire, heure d'ouverture d'une séance
  prise pour des horaires, « Je vous prie d'agréer » pris pour une demande.
- **Un signe « | » parasite dans un scan faisait sauter tout le passage**, pris pour un tableau.
- **Le premier calcul prenait 0,8 seconde** dans un navigateur, soit plusieurs secondes sur un petit téléphone : 20 à 60 millièmes désormais.

Aucune version publiée ne contenait ces défauts.

## 4. Limites connues

- Questions en français seulement ; la page anglaise garde la question libre.
- Une page scannée sans texte n'est pas lue par le site ; Ragoria, lui, la lit.

## 5. Suite

- Application : avec la prochaine version, après l'accord du porteur du projet.
