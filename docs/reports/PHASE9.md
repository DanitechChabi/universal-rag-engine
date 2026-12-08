# Compte rendu — Phase 9 : un assistant plus proche des usages d'un assistant comme Claude

Date : décembre 2026. Branche : `claude/phase-9-assistant`, partie de `main` après la fusion des
PR #3 à #8. Format de la directive 27.7. Décisions : ADR-0041 à ADR-0044.

Objet, à la demande du porteur du projet : rapprocher l'assistant des usages d'un assistant
conversationnel moderne **sans rien céder** sur ce qui fait Ragoria : réponses tirées des seuls
documents, citées, droits vérifiés à chaque recherche, rien d'envoyé à l'externe sans
autorisation.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Décision | Preuve |
|---|---|---|
| **Joindre un document à la question** (trombone ou glisser-déposer, 5 au plus) : déposé dans « Mes documents », indexé, puis la recherche est limitée à lui ; le filtre `document_ids` restreint, n'élargit jamais | ADR-0041 | `test_phase8::test_37`, Playwright « pièce jointe » |
| Pièces jointes **gardées avec la question** : la conversation rouverte les affiche et les rejoint à la question suivante ; droits revérifiés à la lecture (titre masqué si le document n'est plus accessible) | ADR-0041, migration 0020 | test du schéma §20, `test_37`, Playwright |
| **Préférences de réponse** (longueur, présentation) en listes fermées, jamais de texte libre envoyé au modèle | ADR-0042, migration 0019 | `test_phase8::test_38`, Playwright « mon compte : préférences » |
| **Raccourcis clavier** : Échap arrête la réponse, « / » va à la saisie, ↑ reprend la dernière question, « ? » affiche l'aide | — | Playwright « raccourcis clavier » |
| **Modifier n'importe quelle question** de la conversation (avec confirmation si des échanges suivent) ; réessayer la dernière réponse | — | `test_36`, `test_36b`, Playwright |
| **« Pour aller plus loin »** : 2 ou 3 analyses (comparer, synthèse, extraction, chronologie) des documents que la réponse vient de citer, posées sur ces seuls documents ; aucun appel au modèle | ADR-0043 | `suggestions.test.ts`, Playwright |
| Ouvrir un document cité **à la page de l'extrait** (`#page=N`) | — | `chat.test.ts`, Playwright |
| **Recherche : questions sur plusieurs périodes** décomposées par règles fixes, une recherche par période ; **plusieurs documents désignés** : chacun représenté dans les passages | ADR-0044 | `core/tests/test_periodes.py`, `test_37`, mesure §2 |

## 2. Mesure de la recherche sur le corpus public (ADR-0044)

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

## 3. Tests exécutés et résultats (fin de phase)

| Suite | Résultat |
|---|---|
| Schéma PostgreSQL (dont §19 préférences, §20 pièces jointes) | tout passé |
| Python : unitaires, connecteurs, intégration | **336 passés**, 7 sautés (Ollama, Tika, services absents) |
| Interface : Vitest / Playwright | **21 / 32 passés** |
| ruff, TypeScript | sans erreur |
| Mesure de la recherche avec les vrais modèles ONNX | §2 |

## 4. Anomalies et limites connues

- Le parcours Playwright « IA hybride » a échoué une fois sur quatre exécutions complètes
  (élément introuvable), puis est passé trois fois de suite ; non reproduit isolément. À surveiller.
- Les suggestions « Pour aller plus loin » sont génériques (type d'analyse et documents), pas
  propres au contenu de la réponse (choix de l'ADR-0043).
- Une période écrite autrement qu'avec une année (« l'exercice précédent ») n'est pas décomposée.
- Les rapports du FSB (anglais) n'ont pas pu être téléchargés ici : la mesure §2 porte sur les
  documents BCEAO à texte natif.

## 5. Décisions

ADR-0041 (pièce jointe), ADR-0042 (préférences de réponse), ADR-0043 (« Pour aller plus loin »),
ADR-0044 (couverture des périodes et des documents).

## 6. Suite

1. Hébergement de la démo : carte de débit physique (AWS ou Google Cloud) ou unité centrale
   (`install-server.sh`, tunnel Cloudflare) ; en attendant, le codespace.
2. Faire valider par échantillon les questions du corpus public par le porteur du projet.
3. Secours local de la dictée (Whisper sur la machine), M-Files sur un vrai coffre.
