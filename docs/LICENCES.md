# Licences des composants (livrable 29)

Statut : **audit de novembre 2026** (début de la phase 8). Règle du projet (`CLAUDE.md`,
cahier des charges §27) : aucune dépendance AGPL ou SSPL dans le produit. Ce document couvre
tout ce qui est livré au client : paquets Python et JavaScript, images Docker, paquets système
et modèles.

## 1. Contrôle automatique

`tools/verifier_licences.py` lit les licences des dépendances **livrées** (paquets Python de
production de l'API et du worker d'après `uv.lock`, paquets JavaScript intégrés à l'interface
construite) et **échoue** sur toute licence AGPL, SSPL, GPL, BUSL, RSAL, Commons Clause, non
commerciale ou inconnue. Il tourne dans l'intégration continue (`.github/workflows/tests.yml`) :
une nouvelle dépendance interdite bloque la fusion. Inventaire généré :
`docs/reports/licences-dependances.md`.

Résultat de l'audit : **92 dépendances livrées, aucune refusée** (dont `reportlab`, BSD, pour l'export PDF).

| Classe | Nombre | Paquets |
|---|---|---|
| Permissive (MIT, BSD, Apache-2.0, PSF, ISC…) | 84 | dont les 11 paquets de l'interface web (React, React Router, TanStack Query : MIT) |
| Copyleft faible | 4 | `psycopg`, `psycopg-binary` (LGPL-3.0) ; `certifi`, `tqdm` (MPL-2.0) |
| Autre système (Windows, navigateur) | 4 | `colorama`, `pywin32`, `tzdata`, `httpx2-jsfetch` : non installés sous Linux, à contrôler à la construction du mode Desktop |

## 2. Composants à copyleft faible : pourquoi ils sont acceptables, et à quelles conditions

| Composant | Licence | Utilisation | Obligation |
|---|---|---|---|
| psycopg 3 (pilote PostgreSQL) | LGPL-3.0 | bibliothèque non modifiée, chargée dynamiquement | fournir le texte de la licence ; l'utilisateur doit pouvoir remplacer la bibliothèque. Serveur : paquet Python remplaçable dans l'image. **Desktop : ne pas l'intégrer dans un exécutable monolithique** sans garder ce remplacement possible (phase 6) |
| certifi, tqdm | MPL-2.0 | non modifiés | fournir le texte ; publier nos modifications de ces fichiers (aucune) |
| FFmpeg, libvpx… intégrés à `opencv-python-headless` | LGPL-2.1 / BSD | dépendance de RapidOCR (moteur OCR facultatif, ADR-0017) | fournir les textes (`cv2/LICENSE-3RD-PARTY.txt`). Piste : rendre RapidOCR facultatif à l'installation retirerait OpenCV et FFmpeg de l'image par défaut (Tesseract est le moteur par défaut) |
| libgfortran, libquadmath (intégrées à OpenBLAS / OpenCV) | GPL-3.0 **avec exception d'exécution GCC** | bibliothèques d'exécution | aucune contrainte sur notre code (exception prévue pour ce cas) ; fournir les textes |

## 3. Images Docker et paquets système

| Image | Contenu principal | Licence | Remarque |
|---|---|---|---|
| `urag-app` (la nôtre) | Debian 12 (python:3.12-slim), Python 3.12, Tesseract 5.3 + données fra/eng, Leptonica | PSF, Apache-2.0, BSD-2 (Leptonica) | 162 paquets Debian, dont des programmes sous GPL (bash, coreutils…) |
| `urag-web` (la nôtre) | Caddy 2.10 sur Alpine | Apache-2.0 ; BusyBox (GPL-2.0) dans Alpine | — |
| `postgres:16` | PostgreSQL | PostgreSQL License (permissive) | image officielle |
| `qdrant/qdrant:v1.15.4` | Qdrant | Apache-2.0 | — |
| `ollama/ollama:0.12.3` | Ollama | MIT | — |
| `apache/tika:3.2.3.0` | Apache Tika + Java | Apache-2.0 ; OpenJDK GPL-2.0 avec *Classpath exception* | — |

Les programmes sous GPL des images (outils du système de base) sont des **programmes distincts**,
livrés à côté du nôtre et non liés à notre code : la GPL ne s'étend pas à notre logiciel
(« agrégation »). Obligation quand nous **distribuons** une image (archive hors ligne
`docker save`, registre privé fourni au client) : rendre disponible le code source de ces
paquets. Debian le publie pour chaque version (`snapshot.debian.org`) ; la notice livrée
indiquera les paquets, leurs versions et cette source, et une offre écrite d'en fournir copie.
Quand le client télécharge lui-même les images officielles (installation en ligne), c'est
l'éditeur de l'image qui distribue.

## 4. Modèles

Licences lues sur les fiches Hugging Face (novembre 2026) :

| Modèle | Rôle | Licence | Remarque |
|---|---|---|---|
| BAAI/bge-m3 (export ONNX `Xenova/bge-m3`) | encodage | MIT (export : MIT déclarée) | — |
| BAAI/bge-reranker-v2-m3 (export ONNX `onnx-community/bge-reranker-v2-m3-ONNX`) | reclassement | Apache-2.0 (modèle d'origine) | **l'export ne déclare pas de licence** : œuvre dérivée d'un modèle Apache-2.0, à livrer avec la licence et la mention de BAAI. Plus sûr : produire notre propre export depuis le modèle d'origine (action ci-dessous) |
| docling-project/docling-layout-heron-onnx | repérage des tableaux dans les PDF (ADR-0116) | Apache-2.0 | modèle seul (171 Mo) ; ni Docling ni PyTorch ne sont installés |
| Qwen2.5-14B-Instruct, 7B, 1.5B | génération (ADR-0024 ; 1.5B en développement) | Apache-2.0 | — |
| Qwen3-1.7B et Qwen3-4B (versions OpenVINO int4, organisation OpenVINO sur Hugging Face) | IA de cet ordinateur (ADR-0094) | Apache-2.0 | téléchargés à la demande, révisions et empreintes figées |
| Qwen2.5-3B-Instruct | — | **licence propre (« other »)** | **à ne pas proposer** sans lecture de ses conditions |
| Llama, Gemma et autres | au choix du client | conditions propres à chaque éditeur | à vérifier avant toute recommandation ; jamais livrés par défaut |

Les modèles ne sont pas intégrés au code : ils sont téléchargés à l'installation à des
révisions figées et vérifiés par SHA-256 (`fetch-models.sh`), ou fournis dans le paquet hors
ligne avec leurs licences.

## 4 bis. Application Android 0.2.0 (ADR-0051)

Bibliothèques intégrées à l'APK, épinglées par SHA-256 dans `apps/android/deps.txt` :

| Composant | Licence | Rôle |
|---|---|---|
| Vosk Android 0.3.75 (Kaldi) | Apache-2.0 | reconnaissance vocale sur le téléphone |
| `vosk-model-small-fr-0.22` | Apache-2.0 | modèle de reconnaissance du français |
| JNA 5.18.1 | Apache-2.0 (au choix, avec LGPL-2.1) | appel de la bibliothèque native de Vosk ; retenue sous Apache-2.0 |
| Tesseract4Android 4.8.0 (Tesseract, Leptonica, libjpeg-turbo, libpng) | Apache-2.0, BSD-2, IJG/BSD, libpng | reconnaissance du texte du scanner |
| `tessdata_best` fra et eng, `pdf.ttf` | Apache-2.0 | données de lecture et police invisible du PDF |
| `androidx.annotation` | Apache-2.0 | compilation seulement |

Rien sous AGPL ni SSPL. Ces mentions figurent dans l'écran « À propos » de l'application
(ADR-0052).

## 5. Police et vidéos de l'interface

| Ressource | Licence | Remarque |
|---|---|---|
| Police Inter (`@fontsource-variable/inter`) | SIL Open Font License 1.1 | intégrable dans un logiciel commercial ; la licence accompagne le paquet |
| Vidéos du site vitrine (`site/media/`) | libres de droits (confirmé par le porteur du projet, décembre 2026) | fournies par le porteur du projet ; ré-encodées en 720p sans son. Conserver la référence de la banque d'images d'origine avec les fichiers sources |
| Vidéo de l'écran de connexion (`apps/web/public/media/clavier.mp4`, mains sur un clavier) | **provenance à confirmer** par le porteur du projet (référence d'origine 166338976) | fournie le 2 décembre 2026 ; ré-encodée en 720p sans son. À vérifier avant diffusion : licence de la banque d'images d'origine |
| Prénoms reconnus par le masquage (`core/src/urag_core/ai/lexique/prenoms.txt`) | Licence Ouverte 2.0 | Source : Insee, Fichier des prénoms (naissances 1900-2022), complété à la main ; aucun nom de personne, des prénoms seulement (ADR-0117) |
| Mots courants du masquage (`core/src/urag_core/ai/lexique/mots.txt`) | listes de mots isolés | tirés des documents de la bibliothèque publique et de publications de l'administration américaine (IRS, NIST ; domaine public) (ADR-0117) |
| 135 photos des sites (`core/src/urag_core/phototheque/`) | CC0 (domaine public volontaire) | choisies une à une sur skitterphoto.com, freestocks.org et nappy.co ; auteur, page d'origine et licence de chacune dans `catalogue.json`. Le dossier d'un site téléchargé cite celles qu'il contient dans `SOURCES.md` (ADR-0111) |
| 10 polices des sites (`core/src/urag_core/site_polices/`) | SIL Open Font License 1.1 | fichiers des paquets `@fontsource-variable`, non modifiés ; auteurs et texte de la licence dans `LICENCES.txt`, joint à chaque site téléchargé |
| Logo Ragoria (craie, `apps/web/public/*.svg`) | création du projet (ADR-0034) | tracés dessinés à la main en SVG d'après le logo fourni par le porteur du projet ; aucune police tierce |

## 5 bis. Site vitrine (ADR-0132)

| Composant | Licence | Rôle |
|---|---|---|
| pdf.js 6.5.438, version « legacy » (Mozilla) | Apache-2.0 | lit dans le navigateur le PDF choisi par un visiteur ; deux fichiers non modifiés dans `site/lib/`, avec leur licence, comparés à leur empreinte par `site/tests/votre.test.mjs` |

## 6. Actions restantes

1. **Notice des tiers** livrée avec le produit (`THIRD-PARTY-NOTICES`) : textes complets des
   licences, générés depuis les métadonnées des paquets, des images et des modèles — à produire
   avec le paquet de livraison (phase 8).
2. **Export ONNX du reclassement par nos soins** depuis BAAI/bge-reranker-v2-m3, avec licence et
   empreinte, pour ne plus dépendre d'un export sans licence déclarée.
3. **Desktop (phase 6)** : composants embarqués dans l'installateur Windows (ADR-0033) —
   PostgreSQL 16 (binaires EDB, PostgreSQL License, permissive), Qdrant (Apache-2.0), Python
   autonome (python-build-standalone, PSF-2.0 et licences des bibliothèques jointes), Tauri et
   ses greffons officiels (MIT ou Apache-2.0), WebView2 (composant Windows, installé par le
   programme d'amorçage de Microsoft). IA de cet ordinateur : `openvino`, `openvino-genai`, `openvino-tokenizers` et
   `openvino-telemetry` (Apache-2.0 d'après leurs métadonnées). La notice de oneTBB, livré avec OpenVINO, cite un
   correctif pour libstdc++ sous GPL 3.0 **avec l'exception GCC Runtime Library 3.1**, qui permet la livraison dans un
   logiciel propriétaire. Relevé dans le paquet Linux ; à relire dans le paquet Windows avant la vente. Aucun composant
   AGPL/SSPL. Les textes de licence de
   `pgsql/share` et de Python sont livrés tels quels dans l'installateur.
4. Licence de notre propre logiciel et contrat de licence client : à décider par le porteur du
   projet (hors de ce document).

Ce document est une analyse technique, pas un avis juridique : une relecture par un juriste est
recommandée avant la première vente.
