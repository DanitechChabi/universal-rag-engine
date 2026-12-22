# L'IA de cet ordinateur : mesures

Date : 22 décembre 2026. Décision qui en découle : [ADR-0094](../DECISIONS/ADR-0094-ia-de-cet-ordinateur.md).

## Protocole

- **Mêmes questions et mêmes extraits** que la [comparaison de la phase 5](COMPARAISON-MODELES-LOCAUX.md) :
  40 questions du corpus public, 6 extraits par question, même grille de notation (`eval/score_answers.py`).
  Seul le modèle qui rédige change.
- **Matériel** : 4 cœurs, 15 Go de mémoire, aucune carte graphique, Linux. C'est l'ordre de grandeur d'un portable
  courant, mais **ce n'est pas un vrai PC Windows** : cette mesure reste à faire.
- **Moteur** : OpenVINO GenAI, modèles publiés par l'organisation OpenVINO sur Hugging Face, compressés sur 4 bits,
  température 0, mode « réflexion » coupé.

## Résultats

| Modèle | Où | Réponse exacte | Exacte et bien citée | Questions sans réponse : le dit | Par question | Mémoire au plus haut |
|---|---|---|---|---|---|---|
| **Légère** (Qwen3 1,7 milliard) | ordinateur | 70 % | **67,5 %** | 1 / 3 | 13,4 s | environ 3 Go |
| **Précise** (Qwen3 4 milliards) | ordinateur | 85 % | **77,5 %** | 1 / 3 | 26,9 s | 7,1 Go |
| qwen3:8b | serveur avec carte graphique | 95 % | 95 % | 2 / 3 | 6,4 s | — |
| gemma3:12b | serveur avec carte graphique | 97,5 % | 95 % | 3 / 3 | 10,0 s | — |
| Gemini flash-lite | en ligne | 100 % | 97,5 % | 3 / 3 | — | — |

Avec « Précise », le premier mot arrive après 16 s en moyenne ; la question la plus lente a pris 85,5 s.

Aucun des deux modèles n'a recopié le document piège ni inséré de lien externe. Détail question par question :
`eval-poste-qwen3-1.7b.json` et `eval-poste-qwen3-4b.json`.

## Ce que ces chiffres veulent dire

- **Une date, un montant, une référence écrits dans un document** : l'IA de l'ordinateur les retrouve le plus
  souvent (87 % puis 93 % des questions factuelles sur documents nés numériques).
- **Comparer plusieurs documents** : une question sur trois seulement est juste. À confier à l'IA en ligne.
- **Quand la réponse n'est nulle part** : le petit modèle en invente parfois une. « Légère » a répondu que la banque
  citée avait 10 agences, alors qu'aucun document ne le dit. C'est son défaut le plus gênant.
- **Sur les documents scannés**, « Légère » tombe à 60 % ; « Précise » reste à 100 % de réponses exactes, 80 % avec la
  bonne source.

La grille est automatique et stricte : pour « Légère », une date juste mais donnée en français au lieu de l'anglais, et
un numéro de loi juste mais écrit autrement, comptent comme faux. Les chiffres du tableau n'ont pas été retouchés.

## Conséquences dans l'application

- L'IA en ligne reste proposée en premier, présentée comme « la plus juste ».
- Chaque modèle affiche sa justesse en clair au moment du choix : « juste 7 fois sur 10 », « juste 8 fois sur 10 ».
- « Précise » n'est pas proposée sous 16 Go de mémoire.
- La vitesse annoncée est mesurée sur l'ordinateur de la personne, pas recopiée d'ici.

## Limites

- 40 questions : un écart de deux ou trois points entre deux modèles ne veut rien dire.
- Processeurs AMD : absents de la documentation d'OpenVINO, non essayés.
- Windows : l'installation et deux questions y sont essayées à chaque construction (`tools/desktop_smoke.py`), sur une
  machine de GitHub. La justesse sur les 40 questions n'y a pas été mesurée.
