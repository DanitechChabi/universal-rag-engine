# ADR-0017 — Extraction : Docling pour les formats modernes, en deux modes

- Statut : **proposée** (décembre 2026), en attente de validation du porteur du projet
- Remplace en partie : ADR-0008 (extraction des PDF et des formats Office modernes)
- Références : cahier des charges §5.4 et §6.5, `docs/TESTING.md` §2, ADR-0009 (OCR)

## Contexte

ADR-0008 retenait plusieurs petites bibliothèques (`pypdfium2`, `python-docx`,
`openpyxl`, `python-pptx`) et écartait Docling, jugé lourd. Or la qualité des
réponses d'un système RAG dépend d'abord de la qualité de l'extraction : un tableau
aplati, des colonnes mélangées ou des titres perdus donnent des fragments sans
contexte, donc des réponses fausses. Le cahier des charges demande une extraction
structurée des tableaux (§6.5), et le premier client type a 20 à 60 % de scans (Q6).

Docling (IBM Research, projet de la LF AI & Data Foundation) convertit PDF, DOCX,
XLSX, PPTX, HTML, CSV, Markdown et images en un document structuré : titres
hiérarchisés, paragraphes, listes, tableaux cellule par cellule, numéro de page de
chaque élément. Il sait utiliser RapidOCR, déjà retenu par ADR-0009.

Vérifications faites en décembre 2026 (Docling 2.159.2) :

- **Licences** : `docling`, `docling-core`, `docling-parse`, `docling-ibm-models` sous
  MIT ; `rapidocr` et `transformers` sous Apache-2.0 ; `onnxruntime` sous MIT ;
  `torch` sous licences permissives. Aucune dépendance AGPL ou SSPL. Seule exception :
  la roue PyTorch pour GPU (PyPI, Linux) installe `cuda-toolkit` (licence NVIDIA) ;
  la roue CPU l'évite.
- **Poids** : environ 6 Go installé avec PyTorch GPU. C'est la réserve d'ADR-0008.
- **Mode sans modèle** : Docling a un pipeline PDF « natif » (`NativePdfPipeline`) qui
  lit le texte et les pages sans aucun modèle d'IA ; les formats Office, HTML et CSV
  sont lus par des lecteurs déclaratifs, eux aussi sans modèle.
- **Hors ligne** : les modèles (mise en page, TableFormer, OCR) se téléchargent une fois
  à l'installation (`docling-tools models download`) puis se chargent depuis un dossier
  local ; aucun appel réseau à l'exécution.

## Décision

1. Docling devient l'extracteur des formats **PDF, DOCX, XLSX, PPTX, HTML, CSV,
   Markdown** et, en mode complet, des **images** (PNG, JPEG, TIFF, BMP, WEBP).
2. Deux modes, choisis par configuration (`URAG_EXTRACTION_MODE`) :
   - **complet** (défaut en Server) : modèle de mise en page, TableFormer en mode
     précis, OCR RapidOCR sur moteur ONNX. Modèles chargés depuis
     `URAG_DOCLING_ARTIFACTS_PATH` ; le mode refuse de démarrer si ce dossier manque,
     pour qu'aucun téléchargement ne parte d'un serveur client.
   - **léger** (défaut en Desktop) : PDF par le pipeline natif, sans modèle. Pas de
     titres ni de tableaux reconnus dans les PDF, mais pages conservées ; les pages sans
     texte sont signalées pour l'étape OCR (ADR-0009). Office, HTML, CSV et Markdown
     gardent leur structure complète, car ils n'ont pas besoin de modèle.
3. Le module `urag_core.extraction` expose l'interface prévue par l'architecture,
   `Extractor.extract(path, mime) -> ExtractedDocument`, indépendante de Docling :
   le reste du cœur ne voit jamais les types Docling.
4. Docling est une **dépendance facultative** de `urag-core` (`urag-core[docling]`).
5. Inchangé : Apache Tika pour DOC, XLS, PPT, RTF et formats rares (ADR-0008) ;
   PyMuPDF reste interdit.
6. Services distants de Docling (`enable_remote_services`) et extensions externes
   (`allow_external_plugins`) désactivés.

## Alternatives écartées

- **Garder ADR-0008 tel quel** : plus léger, mais tableaux et structure des PDF à
  reconstruire à la main, avec une qualité inférieure sur les scans et les mises en
  page en colonnes.
- **Unstructured** : couverture comparable, mais dépendances plus nombreuses et
  partie la plus performante en service payant.
- **Lecture des pages par un modèle de vision (ColPali et similaires)** : bonne
  recherche visuelle, mais ne produit pas le texte structuré dont ont besoin les
  citations, la recherche lexicale et le découpage.

## Conséquences

- Meilleure restitution des tableaux et de la structure, donc des fragments plus
  utiles et des citations plus précises ; à mesurer sur le corpus de qualité (phase 1).
- Image Docker Server plus lourde (environ 6 Go avec PyTorch GPU) ; acceptable sur le
  serveur GPU prévu en phase 7. Utiliser la roue PyTorch CPU si le serveur n'a pas de GPU.
- Desktop : même en mode léger, le paquet `docling` tire PyTorch. L'empaquetage Desktop
  (phase 6) devra trancher entre Docling léger et le repli `pypdfium2` d'ADR-0008 ; la
  mesure de taille de l'installateur décidera.
- Les modèles font partie de l'installation : à inclure dans l'image Server et dans la
  procédure de mise à jour (`docs/DEPLOYMENT.md`).
- Reste à valider en phase 2 sur de vrais scans : choix du modèle de reconnaissance
  RapidOCR pour le français et seuil de confiance (ADR-0009).
- Vérification automatique des licences en intégration continue, avec une attention
  particulière aux dépendances ajoutées par chaque nouvelle version de Docling.
