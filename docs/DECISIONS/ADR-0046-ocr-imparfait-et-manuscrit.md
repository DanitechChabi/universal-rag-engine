# ADR-0046 — Texte mal reconnu et écriture manuscrite

- Statut : **acceptée** (8 décembre 2026, choix du porteur du projet)
- Complète : ADR-0017 (OCR), ADR-0035 (IA en ligne Archivexa), §8.2 (documents illisibles ou incomplets)

## Contexte

Les documents des clients sont souvent des scans : l'OCR (Tesseract) laisse des mots illisibles et
des bouts de phrase manquants, et il lit très mal l'écriture manuscrite. Aujourd'hui l'assistant
refuse de compléter (« N'invente rien ») et l'écran d'accueil promet « Aucune information inventée ».
Le porteur du projet veut que l'assistant réponde malgré ces trous, en reconstituant le sens d'après
la logique du texte, et que le manuscrit soit lu par une IA spécialisée.

Deux options ont été présentées pour chaque point ; le porteur du projet a retenu les suivantes.

## Décision

### 1. Reconstitution signalée

- L'assistant peut **compléter un passage dont le texte est manifestement abîmé** (mots tronqués,
  caractères parasites, fin de phrase manquante) quand le contexte rend le sens certain ou très
  probable.
- **Toute partie reconstituée est encadrée par ⟦ ⟧** dans la réponse. L'interface la souligne en
  pointillés avec la mention « Reconstitué : illisible dans le document » ; une mention sous la
  réponse indique qu'elle contient des reconstitutions. Les exports (PDF, DOCX, Markdown) gardent le
  marquage en toutes lettres : « [reconstitué : …] », « [illisible] ».
- **Jamais de valeur devinée** : chiffres, dates, montants, noms propres, références et numéros ne
  sont pas reconstitués ; ils sont écrits « ⟦illisible⟧ ». Garde-fou déterministe côté serveur :
  une reconstitution qui contient un chiffre est remplacée par « ⟦illisible⟧ », quoi qu'ait écrit le
  modèle.
- Le passage reste cité ([n]) : l'utilisateur peut toujours ouvrir l'original.
- Réglage de l'organisation « Reconstituer le texte mal reconnu », **activé par défaut**, désactivable
  par l'administrateur (Administration → Paramètres). Désactivé, la règle « N'invente rien »
  s'applique seule, comme avant.
- La promesse de l'accueil « Aucune information inventée » devient « Rien d'inventé en silence ».

### 2. Manuscrit lu par une IA de vision en ligne, sur accord

- Moteur `online_vision` : Tesseract d'abord ; une page dont la confiance est faible (< 0,60, cas du
  manuscrit) est envoyée à une **IA de vision via la passerelle Archivexa** (nouvelle route
  `POST /v1/vision/transcription`), qui en rend le texte.
- **Désactivé par défaut, activé source par source** par un administrateur documentaire (« Lire
  l'écriture manuscrite avec l'IA en ligne »), et seulement si la politique IA de l'organisation
  autorise l'envoi externe. La page entière quitte la machine au moment de l'indexation : c'est une
  exposition plus large que les extraits envoyés lors d'une question (ADR-0035), d'où l'accord
  explicite par source.
- Chaque page envoyée est tracée dans le journal d'audit (`ai.external_ocr` : document, page,
  moteur ; jamais de contenu). La passerelle ne conserve ni image ni texte ; quota de pages par jour
  (essai et licence), comme la dictée.
- Le modèle de vision est choisi par Archivexa dans l'administration de la passerelle (champ
  « modèle vision » de chaque fournisseur), d'après la documentation du fournisseur ; aucun nom de
  modèle dans le code de Ragoria.
- Le texte lu par l'IA est marqué comme tel (« page manuscrite lue par IA en ligne : à vérifier
  dans l'original ») : l'avertissement accompagne le passage dans les réponses.
- Passerelle indisponible ou quota atteint : le texte de Tesseract est gardé, la page reste « à
  vérifier » et elle sera relue à la prochaine réindexation.

## Alternatives écartées

- **Reconstitution sans signalement** : l'utilisateur ne peut plus distinguer le document de la
  supposition ; inacceptable pour des documents juridiques ou financiers.
- **Reconstitution des valeurs** (chiffres, dates, noms) : une erreur sur un montant ou une date est
  plus grave qu'une absence de réponse.
- **Modèle local pour le manuscrit** : les modèles libres disponibles sont surtout entraînés sur
  l'anglais (lecture médiocre du français) et lents sur un processeur partagé.

## Conséquences

- Plus de réponses sur des scans abîmés, toujours vérifiables (marquage, citation, original).
- Le manuscrit devient exploitable pour les organisations qui l'acceptent ; les autres ne changent
  rien (défaut fermé).
- Coût : une requête de vision par page manuscrite, à la charge d'Archivexa dans les quotas.
- Version de la consigne : `2026-12-p8`.

## Mise en œuvre (8 décembre 2026)

- Reconstitution : consigne `RECONSTRUCTION_RULE`, garde-fou `guard_reconstructions` (un chiffre
  dans `⟦…⟧` devient `⟦illisible⟧`), réglage `rag.reconstruction`, rendu en pointillés, exports en
  « [reconstitué : …] ».
- Manuscrit : route `POST /v1/vision/transcription` de la passerelle (fournisseurs dont le « Modèle
  de vision » est renseigné, quota de pages par jour) ; moteur `OnlineVisionEngine` (OCR local
  d'abord, page de confiance < 0,60 envoyée en PNG gris de 2000 px au plus, repli sur le texte local
  en cas d'échec) ; réglage de source `handwriting_online` (`PUT /sources/{id}/handwriting`),
  refusé si la politique d'IA n'autorise pas l'envoi des documents ; relecture des documents déjà
  indexés à l'activation ; audit `source.handwriting_online` et `ai.external_ocr` (nombre de pages,
  jamais le contenu) ; passage marqué « écriture manuscrite lue par IA en ligne : à vérifier ».
- Tests : `core/tests/test_reconstitution.py`, `core/tests/test_ocr_vision.py`,
  `tests/integration/test_reconstitution.py`, `tests/integration/test_manuscrit.py`, tests de la
  passerelle, parcours Playwright « sources ».
