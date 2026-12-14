# Banc OCR : Tesseract, RapidOCR et OCRia-nano (14 décembre 2026)

Question du porteur du projet : OCRia-nano-1.5 (LlamaIndex, via LiteParse, annoncé le
10 décembre 2026) lit-il les scans plus vite que Tesseract, sans perte de qualité, sur un petit
serveur comme Altare (4 Gio, 1,25 CPU) ?

## Méthode

- Banc : `tools/banc-ocr/` ; exécution par GitHub Actions (`.github/workflows/banc-ocr.yml`,
  branche `claude/banc-ocr` seulement), sur une machine de 2 cœurs AMD EPYC 9V45 et 8 Go.
  Chaque moteur tourne dans un processus séparé, limité à 1 puis 2 cœurs (`taskset`) ; mémoire
  maximale = processus et enfants, échantillonnée toutes les 50 ms.
- Moteurs : Tesseract 5.5.0 `fra+eng` (comme Ragoria, une page par cœur, `OMP_THREAD_LIMIT=1`) ;
  RapidOCR PP-OCRv5 latin mobile (configuration de Ragoria) ; LiteParse 2.23.4 avec OCRia-nano
  1.5.0, pages fournies en PDF à 300 ppp.
- Pages de test : 7 pages au texte connu (loi, note bancaire chiffrée, courrier, procès-verbal,
  bordereau de versement, extraits du corpus de référence), rendues à 300 ppp puis abîmées à
  4 niveaux : propre ; scan moyen (inclinaison, flou, bruit, JPEG) ; vieux scan (photocopie,
  papier jauni et taché, encre pâlie) ; très abîmé (photocopie de télécopie). Qualité : taux
  d'erreur de caractères (CER) et de mots (WER) contre le texte exact, et 41 faits attendus
  (champ `doit_contenir` de `eval/corpus/questions.json`).
- Vrais scans : les 21 lois du Bénin du corpus public (`sgg-benin-*`), 4 premières pages,
  61 pages, rendues à 300 ppp. Pas de texte de référence : seuls les 6 faits des questions Q27 à
  Q30 sont vérifiés, et les textes ont été relus par échantillon.
- Licence des poids : page du modèle sur Hugging Face, lue le 14 décembre 2026. Le
  téléchargement des poids vaut acceptation de leur licence (accord du porteur du projet, pour
  une évaluation).

## Résultats

### Pages de test, 1 cœur (secondes par page · CER · faits retrouvés)

| Moteur | Propre | Scan moyen | Vieux scan | Très abîmé | Mémoire max |
|---|---|---|---|---|---|
| Tesseract | 0,72 s · 0,4 % · 41/41 | 0,78 s · 0,5 % · 41/41 | 1,25 s · **rien lu** · 0/41 | 1,19 s · 22,9 % · 15/41 | 130 Mo |
| RapidOCR | 2,16 s · 0,2 % · 41/41 | 2,02 s · 0,1 % · 41/41 | 1,84 s · 2,5 % · 40/41 | 2,05 s · 17,2 % · 17/41 | 753 Mo |
| OCRia-nano | 0,80 s · 0,2 % · 41/41 | 0,81 s · 0,1 % · 41/41 | 0,82 s · **0,6 %** · 40/41 | 0,81 s · **4,1 %** · 33/41 | 831 Mo* |

Sur 2 cœurs : Tesseract 0,53 à 0,94 s par page (243 Mo), RapidOCR 1,7 à 1,9 s (826 Mo),
OCRia-nano 0,66 à 0,74 s (1 168 Mo*). Le second cœur aide peu OCRia-nano et RapidOCR.

### Vrais scans (61 pages de lois), 1 cœur

| Moteur | Secondes par page | Faits | Mémoire max |
|---|---|---|---|
| Tesseract | **2,01** | 6/6 | 108 Mo |
| RapidOCR | 5,17 | 6/6 | 840 Mo |
| OCRia-nano | 2,40 | 5/6 (manqué : « 2025-19 », page 1 de la loi 2025-19) | 1 464 Mo* |

Ces scans officiels récents sont nets : les trois moteurs en donnent un texte presque sans faute.
OCRia-nano garde la mise en page (retraits), avec quelques déplacements de mots.

\* La mesure d'OCRia-nano inclut les images des pages que le banc garde en mémoire pour
construire le PDF (environ 12 Mo par page). OCRia-nano seul : environ 0,75 Go.

## Constats

1. **Vitesse** : sur des pages denses et propres, Tesseract reste le plus rapide sur 1 cœur
   (2,0 s contre 2,4 s). OCRia-nano ne va plus vite que sur les pages abîmées, où Tesseract
   ralentit. Les 26 pages par seconde annoncées concernent 16 cœurs et un mélange de PDF natifs
   et scannés ; ici, 1 cœur lit environ 0,4 page dense par seconde.
2. **Qualité** : identique sur les scans propres. Sur les vieux scans (papier jauni et taché),
   **Tesseract ne rend aucun texte** (même avec un retrait du fond essayé à part) ; RapidOCR et
   OCRia-nano les lisent. Sur les pages très abîmées, OCRia-nano est nettement le meilleur.
3. **Mémoire sur Altare** : l'indexation y monte déjà à 2,65 Go (DEPLOIEMENT-HEBERGE.md). Avec
   OCRia-nano ou RapidOCR chargé (environ 0,75 à 0,85 Go), on atteint 3,4 à 3,5 Go sur 4 : ça
   tient avec une seule page à la fois, sans marge pour deux lecteurs en parallèle. Tesseract
   ajoute 0,1 Go par page lue en même temps.
4. **Licence d'OCRia-nano** : usage commercial gratuit sous 2 M$ de revenus et de financement,
   mais licence commerciale obligatoire, quelle que soit la taille, pour un « Competing
   Service » : tout produit ou service qui offre du parsing de documents et concurrence un
   produit de LlamaIndex, dont LlamaParse et LlamaCloud. Ragoria, qui lit et indexe des
   documents pour une organisation, risque d'entrer dans ce cas. Attribution et copie de la
   licence sont aussi exigées. LiteParse lui-même est sous Apache 2.0.

## Recommandation

- **Garder Tesseract par défaut** : aussi juste sur les scans courants, le plus rapide sur
  1 cœur, très peu de mémoire, aucune contrainte de licence.
- **Ajouter une relecture locale des pages mal lues** : quand Tesseract rend une page vide ou de
  confiance inférieure à 0,60 (déjà calculée par Ragoria), la relire avec RapidOCR, déjà présent
  dans Ragoria et sous Apache 2.0. Cela couvre les vieux scans sans coût de licence ; seules les
  pages concernées paient les 2 s de plus.
- **OCRia-nano** : meilleur sur les pages les plus abîmées, mais à n'adopter qu'avec une
  confirmation écrite de LlamaIndex que Ragoria n'est pas un « Competing Service », ou avec une
  licence commerciale.

## Limites

- Les documents des clients de Ragoria n'ont pas été testés : pages fabriquées et lois
  publiques. L'abîmage des pages de test est simulé.
- La machine de mesure (AMD EPYC récent) est plus rapide que l'environnement de développement
  (Tesseract 1,2 s par page propre contre 0,72 s) ; le processeur d'Altare n'est pas connu.
  Sur Altare, compter des durées de 1 à 2 fois celles de ce rapport.
- Les poids d'OCRia-nano et les scans du corpus n'étaient pas accessibles depuis
  l'environnement de développement : toutes les mesures comparées viennent de GitHub Actions.
- 6 faits seulement sur les vrais scans : pas de taux d'erreur mesurable sans texte de
  référence.
