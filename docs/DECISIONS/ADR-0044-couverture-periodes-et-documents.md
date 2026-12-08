# ADR-0044 — Questions sur plusieurs périodes ou plusieurs documents : chacun représenté dans les passages

- Statut : **acceptée** (8 décembre 2026)
- Complète : ADR-0021 (reclassement), ADR-0030 (analyses multi-documents), ADR-0041 (pièce jointe)
- Mesure : `eval/periodes.py`, `docs/reports/periodes-phase9.json`

## Contexte

La mesure de la phase 7 (`docs/reports/reclassement-phase7.json`) montre une recherche qui
transmet au modèle la réponse de **toutes** les questions simples, mais pas celle des questions qui
comparent deux périodes (Q35, Q36 : « … à fin juin 2025 et à fin décembre 2025 ») : les notes
trimestrielles se ressemblent toutes, une seule recherche ramène surtout l'une des deux, et le
reclassement concentre les premières places sur elle. Le modèle ne peut alors comparer qu'à moitié.

Le même défaut touche les questions posées sur **plusieurs documents désignés** (pièces jointes,
suggestion « Comparer ces documents », ADR-0043) : rien ne garantissait que chaque document figure
dans les passages transmis.

## Décision

1. **Périodes** : une question qui cite 2 à 4 périodes distinctes (« fin juin 2025 », « quatrième
   trimestre 2024 », « T3 2024 », « December 2025 »…) est décomposée par des règles fixes en une
   sous-requête par période, sans les autres périodes ni leurs liaisons
   (`urag_core/retrieval/periodes.py`). L'année d'une date chiffrée (31/12/2026) n'est pas une
   période ; une question sans période ou avec une seule est inchangée.
2. **Documents désignés** : avec 2 documents ou plus dans `document_ids`, une recherche propre à
   chaque document (5 candidats, même vecteur de question).
3. Les listes de ces recherches entrent dans la **fusion RRF** avec la question entière, puis,
   **après** le contrôle des droits, le contrôle tardif et le reclassement, le meilleur passage de
   chaque période ou document est placé en tête, juste après le premier passage (`cover`). Seuls des
   passages déjà autorisés sont déplacés ; aucun n'est ajouté.
4. Le modèle reçoit en plus une consigne fixe du serveur : « PÉRIODES DEMANDÉES : … Donne
   l'information pour chacune, citée ; si l'une d'elles n'est pas dans les extraits, dis-le pour
   celle-là sans rien supposer » (version de prompt `2026-12-p7`). Les périodes sont celles de la
   question elle-même.
5. Aucun appel au modèle de plus, rien n'est envoyé ailleurs ; le filtre `document_ids` reste
   restrictif.

## Alternatives écartées

- **Décomposition par le modèle** (« query decomposition ») : un appel de plus avant chaque
  recherche, du délai, et avec une IA externe un envoi supplémentaire de la question.
- **Diversité imposée à toutes les questions** (MMR, plafond de passages par document) : dégrade les
  questions simples, dont la réponse tient souvent dans plusieurs passages d'un même document.
- **Augmenter le nombre de passages transmis** : plus de coût et de bruit pour le modèle, sans
  garantie que la seconde période y figure.

## Conséquences

Index réel : 47 documents BCEAO à texte natif du corpus public (896 pages, 2 027 passages ;
5 documents en échec d'extraction), bge-m3 et bge-reranker-v2-m3 en ONNX, réglages par défaut
(10 candidats reclassés, 6 passages transmis). 30 questions du corpus dont les documents sont
présents, plus 3 formulations brèves des comparaisons Q35 à Q37 (`eval/periodes.py`, rapport
`docs/reports/periodes-phase9.json`).

| Variante | Réponse dans les 6 passages | Comparaisons (6) | Durée médiane |
|---|---|---|---|
| sans décomposition | 26/33 | 4/6 | 3,34 s |
| **décomposition par période** | **27/33** | **5/6** | 3,67 s |

- Gain : « Dépôts des IMF au Bénin : T4 2024 vs T4 2025 » — sans décomposition, la valeur 2024
  n'est dans aucun des 12 premiers passages ; avec, elle est au rang 2.
- Aucune régression. Les 6 échecs communs sont 5 questions sur des documents scannés (pas d'OCR
  dans cette mesure) et « Nombre d'IMF en décembre 2024… » (la note 2024 parle de « SFD » :
  vocabulaire, pas période).
- Les 3 comparaisons du corpus, rédigées longuement, réussissaient déjà sur cet index ; l'échec de
  la phase 7 (index plus large, avec les lois scannées) n'a pas été reproduit ici.
- Coût : +0,3 s de recherche médiane (CPU 4 cœurs), seulement pour les questions décomposées.

- Documents désignés : sans la garantie, « loyer mensuel du bail » avec le bail et la procédure
  d'archivage joints ne renvoyait que le bail ; avec, les deux (`test_phase8::test_37`).

- Coût : une recherche dense et une recherche plein texte de plus par période ou document, sans
  reclassement supplémentaire.
- Les règles reconnaissent les formes françaises et anglaises courantes ; une période écrite
  autrement (« l'exercice précédent ») n'est pas décomposée : la question est traitée comme avant.
