# Mesurer des modèles locaux sur un GPU Kaggle

Sert uniquement au **corpus public** de mesure : aucun document d'un client ne passe par Kaggle.

1. Ici, exporter les messages et extraits que le moteur enverrait au modèle (même index, même
   reclassement que la mesure de référence) :

   ```
   uv run python eval/run_eval.py --files <corpus> --label export --embedding onnx --model-dir <bge-m3> \
       --ocr tesseract --rerank-dir <reranker> --from-dump <index.dump> \
       --chat-provider export --export-prompts prompts.json
   ```

2. Publier `prompts.json` comme jeu de données Kaggle **privé**, puis lancer `generer_reponses.py`
   comme notebook avec GPU et Internet (compte Kaggle vérifié par téléphone, sinon Kaggle n'accorde
   ni GPU ni Internet). Les modèles sont servis par Ollama, avec les réglages de la mesure locale.

3. Récupérer `answers.json` et le noter avec la même grille que les autres mesures :

   ```
   uv run python eval/score_answers.py --prompts prompts.json --answers answers.json --label phase5-kaggle
   ```

La clé d'API Kaggle n'est jamais écrite dans le dépôt : elle est lue dans la variable
d'environnement `KAGGLE_API_TOKEN`.

## Mesure de charge sur GPU (`mesurer_charge.py`)

Mesure la génération **sous charge** (1, 2, 4, 8 utilisateurs simultanés), comme sur un serveur
Ragoria avec GPU : même appel que l'adaptateur `ollama` (flux, température 0,1, contexte 8 192,
800 jetons au plus), même version d'Ollama que `infrastructure/compose.yml`, réglages par défaut
d'Ollama. Modèles : `qwen2.5:14b` (défaut du produit, ADR-0024) puis `qwen2.5:7b`.

1. Ici, construire le carnet (messages construits par le moteur : consigne, 6 extraits, découpage) :

   ```
   uv run python eval/kaggle/preparer_charge.py --docs <dossier des PDF du corpus> --out ragoria-charge-gpu.ipynb
   ```

   Le carnet contient les messages compressés (extraits du corpus public) : il n'est **pas**
   versionné. Rien d'autre à téléverser sur Kaggle.

2. Kaggle : **Create → New Notebook → File → Import Notebook**, choisir le fichier ; réglages :
   **Accelerator = GPU T4 x2**, **Internet = On** (compte vérifié par téléphone) ; **Run All**
   (≈ 30 à 40 min).

3. Récupérer `charge-gpu.json` (onglet *Output*), le placer dans `docs/reports/`.

Réglages facultatifs, par `os.environ[...]` dans une cellule ajoutée avant la mesure : `URAG_MODELES`,
`URAG_NIVEAUX`, `URAG_DUREE` (secondes par niveau).

Variante : `--parallele 4` ajoute une cellule qui règle `OLLAMA_NUM_PARALLEL=4` (réponses rédigées
en même temps par Ollama) ; résultat `charge-gpu-parallele-4.json`.

