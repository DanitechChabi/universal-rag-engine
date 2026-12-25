# Compte rendu : tableaux des PDF et données personnelles masquées

- Date : 25 décembre 2026
- Demande : intégrer Docling et le masquage des données personnelles sur la branche de travail, sans toucher à la démonstration en ligne
- Décisions : [ADR-0116](../DECISIONS/ADR-0116-tableaux-des-pdf.md), [ADR-0117](../DECISIONS/ADR-0117-donnees-personnelles-masquees.md)

## Fonctions réalisées

- **Tableaux des PDF** : chaque nombre garde sa colonne, même quand une case est vide, quand un titre couvre plusieurs colonnes ou quand
  le tableau continue à la page suivante. Le modèle de mise en page de Docling dit où sont les tableaux ; la grille est relue d'après la
  position des mots dans le fichier.
- **La preuve en tableau** : dans les sources, la ligne et la case qui appuient la réponse sont surlignées.
- **Données personnelles** : noms, téléphones, adresses, comptes, numéros d'identité et mots choisis par l'organisation ne partent plus
  à l'IA en ligne. Ragoria les remet dans la réponse.
- **Sous la réponse** : « Caché à l'IA en ligne : 3 personnes », avec la liste des repères.
- **Administration → Intelligence artificielle → Données personnelles** : activer ou couper, ajouter des mots, essayer sur un texte.

## Fichiers

- Tableaux : `core/src/urag_core/extraction/tableaux.py`, `ingestion`, `chunking` ; téléchargement du modèle (`fetch-models.sh`,
  `services/desktop/.../models.py`, `launcher.py`) ; écran `TableExcerpt.tsx`, `proof.ts` ; migration 0040 ; `eval/tableaux.py`.
- Masquage : `core/src/urag_core/ai/masking.py`, `ai/lexique/`, `ai/catalog.py`, `rag/` ; routes `ai_admin.py`, `chat.py` ; écran
  `Masking.tsx` ; migration 0041 ; `tools/construire_lexique_masquage.py`.

## Essais exécutés

| Essai | Résultat |
|---|---|
| Tests Python (unités et intégration, base et Qdrant réels) | 1 302 réussis, 32 sautés (services réels absents : Alfresco, Nextcloud, messagerie, Ollama, Tika ; compte root) |
| Essais sautés rejoués à part : vrais modèles d'encodage et de reclassement, démarrage du bureau hors compte root | 16 réussis |
| Schéma de la base et migrations 0040 et 0041 | réussis, identiques au schéma de référence |
| Tests d'interface | 219 réussis |
| Parcours complets dans le navigateur, dont « données personnelles » | 95 réussis sur 95 |
| Tableaux, ICDAR 2013, moitié réservée (67 PDF) | F1 96,3 % ; Docling complet 95,9 % |
| Noms complets masqués, 5 490 noms (WikiNEuRal) | 97,3 % |
| Questions à l'IA en ligne sur des documents fictifs, avec et sans masquage | mêmes faits et mêmes montants |

## Anomalies trouvées et corrigées

- Classement alphabétique : l'IA triait les repères comme du texte (1, 11, 4…). Tous les numéros ont maintenant la même longueur.
- « M. Codjia » suivi à la ligne de « M. Bio » était lu comme un seul nom.
- Relecture des PDF déjà connus : une contrainte de la base l'empêchait (migration 0040).

## Anomalie connue, non corrigée

Pour une liste, l'IA en ligne cite parfois un extrait qui n'existe pas (« [3] » quand il y en a deux). Constaté aussi sans masquage,
2 fois sur 12. Ragoria retire ce faux renvoi ; la réponse peut alors s'afficher sans source, et l'écran le signale.

## Limites

- Elles sont dans les fiches. Les deux principales : un nom écrit seul, sans aucun indice, peut échapper au masquage ; les images et
  les enregistrements envoyés pour être lus ne sont pas masqués.
- Jamais essayé sur un ordinateur Windows réel.

## Publication sur la démonstration

En ligne depuis le 25 décembre 2026, 11 h 01 (UTC), à la demande du porteur du projet. Le raccourci « Visiter l'administration » du menu
(ADR-0115) est parti avec.

| Contrôle | Résultat |
|---|---|
| Image essayée avant publication dans les limites de l'hébergeur (4 Go, 1,25 cœur) : 21 documents lus, arrêt brutal, reprise | réussi ; mémoire au plus : 58 % (relevé toutes les quelques secondes) |
| Compte de visiteur, PDF fictif à cases vides, trois questions à l'IA en ligne | réponses justes, case vide rendue vide, noms et téléphone remis, sources citées |
| Même essai dans un navigateur, par l'adresse publique | ligne et case de preuve surlignées, données cachées listées, aucune erreur de page |

Les documents d'essai ont été supprimés ; les comptes d'essai expirent en sept jours.

## Reste à faire

- Windows : nouvel installateur à publier ; la mise à jour téléchargera 171 Mo en arrière-plan.
- La demande de fusion nº 9 (`feat/extraction-docling`) reste ouverte ; son auteur décide de la fermer.
