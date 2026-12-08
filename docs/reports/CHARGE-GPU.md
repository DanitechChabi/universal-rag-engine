# Mesure de charge de la génération sur GPU (Tesla T4)

Date : 3 décembre 2026. Outil : `eval/kaggle/mesurer_charge.py` (carnet Kaggle construit par
`eval/kaggle/preparer_charge.py`). Données brutes : [`charge-gpu-t4.json`](charge-gpu-t4.json).

Objet : mesurer ce que la phase 7 n'avait pas pu mesurer, la **rédaction des réponses par un vrai
GPU sous charge** (le test de charge de la phase 7 utilisait un GPU simulé). Cahier des charges :
§14.4 (objectifs de performance), §20.5 (tests de charge).

## 1. Conditions

| Élément | Valeur |
|---|---|
| Matériel | Kaggle, 2 × NVIDIA Tesla T4 (16 Go chacune) ; le modèle n'occupe qu'**une** carte |
| Serveur de modèles | Ollama 0.12.3 (version de `infrastructure/compose.yml`), **réglages par défaut** comme le conteneur du produit |
| Appel | identique à l'adaptateur `ollama` du produit : `/api/chat` en flux, température 0,1, contexte 8 192 jetons, 800 jetons de réponse au plus |
| Questions | les 40 questions de référence ; messages construits par le code du moteur (consigne, 6 extraits, découpage) ; ≈ 2 750 jetons lus par question |
| Charge | 1, 2, 4, 8 utilisateurs simultanés, chacun enchaînant les questions pendant 120 s |
| Modèles | `qwen2.5:14b` (défaut du produit, ADR-0024) et `qwen2.5:7b` |

Seule la **rédaction** est mesurée. Sur un serveur Ragoria, il faut y ajouter la recherche et le
reclassement (≈ 4,4 s médiane pour un utilisateur sur 4 cœurs, phase 7).

## 2. Résultats

**qwen2.5:14b** (10,7 Go de mémoire GPU ; premier chargement 80 s)

| Utilisateurs | Questions/min | Début de réponse (médiane / 90 %) | Réponse complète (médiane / 90 %) | Vitesse d'écriture | Échecs |
|---|---|---|---|---|---|
| 1 | 7,5 | 5,5 / 6,7 s | 8,2 / 10,3 s | 14,2 jetons/s | 0 |
| 2 | 6,5 | 14,4 / 16,4 s | 17,9 / 21,4 s | 11,7 jetons/s | 0 |
| 4 | 6,6 | 32,6 / 37,0 s | 35,5 / 40,9 s | 11,2 jetons/s | 0 |
| 8 | 6,3 | 69,2 / 80,0 s | 71,4 / 83,5 s | 11,2 jetons/s | 0 |

**qwen2.5:7b** (5,4 Go de mémoire GPU ; premier chargement 11 s)

| Utilisateurs | Questions/min | Début de réponse (médiane / 90 %) | Réponse complète (médiane / 90 %) | Vitesse d'écriture | Échecs |
|---|---|---|---|---|---|
| 1 | 12,9 | 2,8 / 3,4 s | 4,3 / 7,1 s | 22,5 jetons/s | 0 |
| 2 | 11,8 | 7,6 / 9,8 s | 9,8 / 12,4 s | 22,2 jetons/s | 0 |
| 4 | 12,6 | 16,3 / 19,9 s | 17,5 / 23,0 s | 21,4 jetons/s | 0 |
| 8 | 13,6 | 31,7 / 38,2 s | 33,4 / 39,7 s | 21,2 jetons/s | 0 |

## 3. Lecture

1. **Les réponses sont rédigées une par une.** Le débit (questions/min) ne change pas avec le
   nombre d'utilisateurs, et l'attente croît en proportion de la file : avec les réglages par
   défaut d'Ollama, le GPU ne rédige jamais deux réponses à la fois. Aucune perte : toutes les
   questions aboutissent, dans l'ordre d'arrivée.
2. **Capacité d'une T4 avec ce réglage** : ≈ 6,5 réponses/min avec le 14b, ≈ 12,5 avec le 7b. Un
   utilisateur seul attend ≈ 5,5 s (14b) ou ≈ 3 s (7b) avant le début de la réponse ; chaque
   personne déjà en file ajoute ≈ 9 s (14b) ou ≈ 4 s (7b).
3. **Le 7b est deux fois plus rapide** et tient dans 5,4 Go (cartes de 8 Go possibles).
4. **Le premier chargement** du 14b prend 80 s : sans effet pour les utilisateurs, le serveur
   précharge le modèle au démarrage (§14.4, phase 8).
5. Une seule des deux cartes est utilisée : Ollama ne répartit pas un modèle qui tient sur une
   carte. Une deuxième carte n'augmente pas le débit avec ce réglage.

### Qualité des réponses (contrôle, sans valeur de classement)

Notation simple sur les réponses de la mesure (première réponse obtenue pour chaque question) :

| Modèle | Réponse exacte (quand elle figure dans les extraits) | Abstention quand elle n'y figure pas | Questions sans réponse : abstention |
|---|---|---|---|
| qwen2.5:14b | 21/22 | 5/5 | 1/1 |
| qwen2.5:7b | 22/25 | 9/9 | 2/2 |

**Aucune réponse inventée** : quand l'extrait utile manquait, les deux modèles ont répondu « les
documents disponibles ne permettent pas de répondre ». Limite de cette mesure : les extraits ont
été choisis sans OCR des documents numérisés ; pour 10 des 37 questions avec réponse (documents
scannés), le passage utile n'était donc pas transmis. Le classement de qualité des modèles reste
celui de la phase 5 (`COMPARAISON-MODELES-LOCAUX.md`, ADR-0024).

## 4. Deuxième mesure : 4 réponses rédigées en même temps

Mêmes conditions, avec `OLLAMA_NUM_PARALLEL=4`
([`charge-gpu-t4-parallele-4.json`](charge-gpu-t4-parallele-4.json)). Aucun échec.

Mémoire : le 14b ne tient plus sur une carte (réserve de contexte pour 4 réponses) et Ollama le
répartit sur les **deux** T4 (8,1 + 8,2 Go) ; le 7b reste sur une carte (6,7 Go).

| Modèle | Utilisateurs | Début de réponse, médiane (1 → 4) | Réponse complète, médiane (1 → 4) | Questions/min (1 → 4) |
|---|---|---|---|---|
| 14b | 1 | 5,5 → **3,5 s** | 8,2 → 5,4 s | 7,5 → 10,6 |
| 14b | 2 | 14,4 → **6,5 s** | 17,9 → 15,4 s | 6,5 → 8,1 |
| 14b | 4 | 32,6 → **9,1 s** | 35,5 → 23,2 s | 6,6 → 9,1 |
| 14b | 8 | 69,2 → **35,6 s** | 71,4 → 49,6 s | 6,3 → 8,6 |
| 7b | 1 | 2,8 → 2,7 s | 4,3 → 4,2 s | 12,9 → 13,1 |
| 7b | 2 | 7,6 → **3,7 s** | 9,8 → 9,1 s | 11,8 → 12,3 |
| 7b | 4 | 16,3 → **4,8 s** | 17,5 → 15,8 s | 12,6 → 14,9 |
| 7b | 8 | 31,7 → **21,8 s** | 33,4 → 30,5 s | 13,6 → 13,9 |

**Lecture.**

1. **Le débit total change peu** sur une T4 (7b : + 5 à 15 % ; 14b : ≈ + 35 %, mais avec deux
   cartes au lieu d'une) : la T4 est limitée par sa mémoire, pas par le nombre de réponses en
   cours. Les réponses simultanées s'écrivent plus lentement chacune (2 à 9 jetons/s).
2. **L'attente ressentie baisse fortement** : chacun voit sa réponse commencer 2 à 4 fois plus
   tôt jusqu'à 4 utilisateurs (7b : 4,8 s au lieu de 16,3 s), au lieu d'attendre son tour.
3. Le gain sur le 14b seul (5,5 → 3,5 s) vient sans doute du passage sur deux cartes et de la
   variabilité des machines Kaggle ; il n'est pas attribué au réglage.

## 5. Décisions

- Réglage ajouté au produit : `URAG_OLLAMA_NUM_PARALLEL` (fichier `.env` du serveur), transmis à
  Ollama. **Défaut 1** (comportement mesuré, sûr sur une seule carte de 16 Go) ; **4 conseillé**
  quand la mémoire GPU le permet (7b sur une carte de 12 Go et plus ; 14b sur 24 Go et plus, ou
  deux cartes de 16 Go). Sans assez de mémoire, Ollama déborderait sur le processeur : non mesuré,
  à éviter.
- La limite du produit suit : générations simultanées du modèle (`max_concurrency`, 2 par défaut,
  **par processus de l'API**). Le modèle de l'installation reprend `URAG_OLLAMA_NUM_PARALLEL`
  (variable `URAG_CHAT_MAX_CONCURRENCY` transmise par `compose.yml`) ; pour les modèles déclarés
  par l'organisation, colonne « Réponses simultanées » de l'écran IA (1 à 64, effet immédiat,
  tracé dans l'audit).
- Guide de dimensionnement mis à jour : `DEPLOYMENT.md` §2.4.

| Équipe (questions surtout à quelques-uns en même temps) | Conseil, d'après ces mesures sur T4 |
|---|---|
| Jusqu'à ≈ 10 personnes, précision d'abord | 14b, une carte de 16 Go, réglage 1 : 5,5 s pour commencer seul, ≈ 15 s à deux |
| Jusqu'à ≈ 20 à 30 personnes | 7b, réglage 4 : moins de 5 s pour commencer jusqu'à 4 questions simultanées |
| Au-delà, ou 14b avec plusieurs utilisateurs simultanés | carte plus récente et plus large (24 Go et plus) ou deux cartes, réglage 4 ; à mesurer sur le serveur loué |

Ces effectifs supposent que peu de personnes posent une question **à la même seconde** ; ils
restent à confirmer par l'essai sur serveur loué et par les installations pilotes.

## 6. Suite

1. Essai complet sur un serveur GPU loué (installation `install-server.sh`, recherche +
   rédaction de bout en bout), toujours à faire.
2. `preparer_charge.py` : ajouter l'OCR des documents numérisés pour que tous les extraits soient
   complets.
