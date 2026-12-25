# ADR-0116 — Tableaux des PDF : chaque nombre reste dans sa colonne, avec le modèle de Docling et sans Docling

- Statut : acceptée
- Date : 25 décembre 2026
- Demandée par le porteur du projet : intégrer Docling (« Vas y »), déjà essayé dans sa branche `feat/extraction-docling`
- Complète : ADR-0097 (surligneur de preuve), 0106 et 0108 (bibliothèque livrée)

## Contexte

Un PDF ne contient pas de tableau, seulement des mots posés à un endroit de la page. Ragoria les lisait ligne par ligne :
« Finances 400 12,5 14 ». Si une case est vide, plus rien ne dit à quelle colonne appartient le dernier nombre, et l'IA répond avec le
mauvais. La branche du porteur du projet a montré la bonne idée : confier cette lecture à Docling.

Docling complet a été mesuré. Il lit bien, mais il demande PyTorch : 6,1 Go installés sous Linux, 1,7 Go de mémoire, environ
4 secondes par page. L'application Windows et le serveur de démonstration ne peuvent pas le porter.

## Décision

1. **Prendre à Docling ce qu'il a de meilleur, son modèle de mise en page** (« Heron », ONNX, Apache-2.0, 171 Mo). Il dit où sont les
   tableaux et leurs titres. Il tourne avec le moteur ONNX déjà présent ; ni Docling ni PyTorch ne sont installés.
2. **Relire la grille avec ce que le fichier contient déjà** : la position exacte de chaque mot et les filets dessinés. Aucun
   caractère n'est deviné par un modèle.
3. **N'appeler le modèle que sur les pages qui le méritent** : mots alignés en colonnes, ou grille dessinée. Dans la bibliothèque
   livrée, 83 pages sur 1 395.
4. **En cas de doute, la page est lue comme avant.** Aucun mot n'est perdu ni répété.
5. **Une ligne porte ses titres.** Un titre qui couvre plusieurs colonnes est répété devant chacune (« 2024 – Dossiers »). Un tableau
   qui continue à la page suivante reprend les titres du début.
6. **Les PDF déjà connus sont relus une fois**, à la synchronisation suivante. Si les passages sont identiques, rien n'est recalculé.
7. **Le modèle est facultatif.** Sans lui, Ragoria lit comme avant. Sur Windows, une mise à jour le télécharge en arrière-plan.
   `URAG_PDF_TABLES=false` coupe tout.

La touche propre à Ragoria : dans les sources d'une réponse, le passage s'affiche comme un tableau, avec la ligne qui prouve et la case
du chiffre surlignées. La personne vérifie d'un coup d'œil, sans rouvrir le PDF.

## Mesure

Jeu public ICDAR 2013, moitié réservée : 67 PDF, 24 414 relations entre cases, de bout en bout (repérage et lecture).

| | Précision | Rappel | F1 | Coût |
|---|---|---|---|---|
| Ragoria | 96,6 % | 96,0 % | **96,3 %** | 1,0 à 1,6 s par page à tableau, 390 Mo pendant la lecture |
| Docling complet | | | 95,9 % | 4 s par page, 1,7 Go |

Réserve : quelques tableaux de cette moitié ont été regardés au début de la mise au point, et son score était affiché pendant les
réglages. L'écart avec Docling est faible ; il faut retenir que la lecture est du même niveau, pour une fraction du poids.
Rejouer : `eval/tableaux.py`.

## La branche `feat/extraction-docling` et la demande de fusion nº 9

Elles ne sont ni fusionnées ni modifiées. Leur base a plusieurs centaines de versions de retard, elles installent Docling complet, et
leur numéro de fiche (0017) est déjà pris. L'idée est reprise ici ; la fermeture de la demande revient à son auteur.

## Alternatives écartées

- **Docling complet**, même facultatif : deux lectures différentes selon l'installation, donc deux qualités de réponse.
- **TableFormer** (le second modèle de Docling, qui devine la grille) : dépend de PyTorch, et les positions du PDF suffisent.
- **MinerU, Marker, PyMuPDF** : conditions d'usage ou licence incompatibles avec le produit.

## Conséquences et limites

- 171 Mo de plus au premier téléchargement (1,3 Go au total).
- Les scans ne sont pas concernés : leur texte vient de la reconnaissance de caractères.
- Une ligne seule reportée à la page suivante reste du texte ordinaire.
- La bibliothèque livrée a été recalculée : 3 288 vecteurs.
