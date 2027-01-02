# Indexation plus rapide (décembre 2026)

Objectif : réduire le temps d'indexation d'un document sans changer ce qui est indexé.
Aucune réindexation n'est nécessaire : texte extrait, découpage, profil d'embedding et
`PIPELINE_VERSION` sont inchangés.

## Où passe le temps (mesures)

Banc d'essai : machine cloud à 4 cœurs, PostgreSQL 16 local, Qdrant en mémoire, OCR RapidOCR
avec les modèles livrés dans le paquet (PP-OCRv6 small ; les modèles latins du projet n'étaient pas
téléchargeables depuis la machine de test), encodeur factice (le modèle BGE-M3 n'était pas
téléchargeable non plus). Médiane de 3 essais.

| Document | Fragments | Extraction + OCR | Base de données + reste | Total |
|---|---|---|---|---|
| PDF scanné, 10 pages | 32 | 35,5 s | 0,08 s | 35,6 s |
| PDF texte, 20 pages | 83 | 0,04 s | 0,13 s → 0,07 s | 0,22 s → 0,19 s |
| DOCX, 40 chapitres | 132 | 0,21 s | 0,22 s → 0,10 s | 0,53 s → 0,34 s |

- L'OCR domine pour les scans (≈ 3,5 s par page). Les pages qui ont déjà une couche de texte ne
  passent pas par l'OCR (déjà le cas avant).
- Pour les documents texte, le calcul des vecteurs BGE-M3 domine en production (≈ 25 s par
  document en moyenne sur le corpus public, docs/reports/PHASE7.md) ; non mesurable ici.

## Changements

1. **OCR des pages en parallèle** (`extraction.extract_pdf`, `ocr.ocr_threads`) : pages rendues une
   à une (pdfium n'accepte qu'un fil), lues par l'OCR à plusieurs, au plus 2 × fils images en
   mémoire. Résultat identique (test : même texte, même ordre, mêmes avertissements). Réglage
   `URAG_OCR_THREADS` ; par défaut les cœurs utilisables, quota du conteneur compris, au plus 4.
   Tesseract est alors limité à un fil par page (`OMP_THREAD_LIMIT=1`).
   - RapidOCR (Desktop), 4 cœurs : 38,7 s → 32,8 s pour 10 pages (−15 %) ; RapidOCR utilise déjà
     tous les cœurs pour une page, d'où un gain limité.
   - Tesseract (serveur, défaut) : non installé sur la machine de test, gain non mesuré ; Tesseract
     utilise mal plusieurs cœurs sur une seule page, le gain attendu est nettement plus grand.
2. **Lots de l'encodeur ONNX regroupés par longueur** (`OnnxEncoder.encode`) : un lot est complété
   jusqu'à son texte le plus long ; en triant, le remplissage inutile disparaît. Estimation sur les
   documents du banc : 18 à 22 % de calcul en moins (1,27-1,32 fois le texte utile → 1,03-1,04).
   Chaque vecteur reste celui de son texte (test).
3. **Fragments écrits en un seul envoi groupé** (`IngestionService._ingest`) : identifiants choisis
   par l'application (UUID v4, comme `gen_random_uuid`) au lieu d'un aller-retour par fragment ;
   gain d'autant plus grand que la base est distante (hébergement).

## Essayé et écarté

- Lots de 16 ou 32 lignes pour la reconnaissance RapidOCR : plus lent (45-50 s au lieu de 37 s) et
  texte reconnu différent.
- Rendu à 200 ppp au lieu de 300 : pas plus rapide sur le scan de test (37,1 s contre 37,9 s), et
  risque sur les petits caractères.

## Tests

`core/tests/test_indexation_rapide.py` (6 tests). Suite hors intégration : 329 réussis ;
`test_rapidocr_lit_aussi_le_scan` échoue faute d'accès réseau aux modèles (préexistant).
Intégration (Qdrant, Ollama) non lancée : services absents de la machine de test.

## Mesuré depuis sur un vrai Windows (2 janvier 2027)

`tools/mesurer_lecture.py`, lancé par la construction Windows sur les ressources de l'installateur, avec les vrais modèles et le même
réglage de charge que chez un client. Ordinateur à quatre cœurs logiques :

| Lot | Temps | Par minute | Mille pages |
|---|---|---|---|
| 100 pages tapées (5 PDF de 20 pages, 420 mots par page) | 197 s | 30 pages | 33 minutes |
| 20 pages scannées (2 PDF de 10 pages, 200 points par pouce) | 118 s | 10 pages | 99 minutes |

Pour le texte tapé, c'est le calcul du sens qui prend le temps, pas la lecture du fichier. La mesure est refaite à chaque construction :
une version qui lirait nettement moins vite se verrait avant d'être publiée.
