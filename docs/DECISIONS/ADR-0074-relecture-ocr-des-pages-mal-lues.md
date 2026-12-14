# ADR-0074 — Relecture par RapidOCR des pages que Tesseract lit mal

Statut : acceptée — décembre 2026. Complète ADR-0017 et ADR-0046.

## Contexte

Le banc OCR de décembre 2026 (`docs/reports/BANC-OCR.md`, branche `claude/banc-ocr`) a comparé
Tesseract, RapidOCR et OCRia-nano (LlamaIndex) sur des pages de test abîmées et 61 pages de lois
scannées. Sur les vrais scans, propres, les trois moteurs se valent. Sur les vieux scans jaunis,
Tesseract ne rend rien (0 fait sur 41), alors que RapidOCR en retrouve 40 avec 2,5 % d'erreurs de
caractères. OCRia-nano fait mieux encore, mais sa licence demande un accord commercial pour un
produit qui concurrence LlamaParse ; il n'est donc pas retenu.

## Décision

- Tesseract reste le moteur par défaut (ADR-0017).
- Une page que Tesseract lit mal, c'est-à-dire sans texte reconnu ou avec une confiance inférieure à
  0,60, est relue par RapidOCR (`LocalRereadEngine`). La relecture est gardée si la page était vide
  ou si sa confiance est meilleure ; sinon le texte de Tesseract reste.
- RapidOCR n'est chargé qu'à la première page à relire (environ 0,8 Go de mémoire) et ne relit
  qu'une page à la fois, même quand les pages sont lues en parallèle. Sur l'hébergement Altare
  (4 Go), l'indexation monte à environ 2,65 Go : une seule relecture à la fois tient, deux non.
- Si le modèle RapidOCR ne peut pas être chargé (pas de réseau au premier usage), la relecture est
  abandonnée pour le reste du processus et le texte de Tesseract est gardé, comme avant.
- Pour un document marqué manuscrit, l'IA de vision en ligne relit les pages mal lues à la place de
  RapidOCR (ADR-0046 inchangée).
- `URAG_OCR_RELECTURE=0` coupe la relecture. Avec `URAG_OCR_ENGINE=rapidocr`, rien ne change.
- Le moteur enregistré devient `tesseract/…+relecture-rapidocr`. Un document déjà « indexé avec
  avertissement » par Tesseract seul est relu à la prochaine synchronisation, une fois.

## Conséquences

- Les pages bien lues ne coûtent rien de plus. Une page relue coûte en plus le temps de RapidOCR :
  environ 2 s par page sur un cœur de la machine GitHub, 5 à 6 s dans un bac à sable plus lent.
- Le modèle latin PP-OCRv5 de RapidOCR est téléchargé au premier usage (déjà le cas avec
  `URAG_OCR_ENGINE=rapidocr`).
- Les échelles de confiance des deux moteurs ne sont pas identiques ; la comparaison reste un
  critère simple, à revoir si des pages relues s'avèrent moins justes sur des documents clients.
- Tests : `core/tests/test_ocr_relecture.py`.
