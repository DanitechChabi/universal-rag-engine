# ADR-0094 — L'IA de cet ordinateur, et un choix d'IA compréhensible

- Statut : proposée
- Date : 22 décembre 2026
- Complète : ADR-0033 (application Windows), ADR-0035 (IA en ligne par défaut)

## Contexte

Dans l'application Windows, répondre sans Internet demandait d'installer Ollama soi-même : une étape que
personne ne franchit hors de l'informatique. L'écran « IA » de l'administration parlait de fournisseurs, de
priorités et de politiques. Demande du porteur du projet : une IA plus capable, des alternatives, et une
application de bureau complète, « facile à utiliser même pour des gens lambda ».

## Décision

1. **Un moteur livré avec l'application** : OpenVINO GenAI (Apache-2.0), en extra `local-ai` du paquet
   `urag-desktop`. Aucun logiciel à installer, aucun droit d'administrateur.
2. **Deux modèles, pas un catalogue** : « Légère » (Qwen3 1,7 milliard) et « Précise » (Qwen3 4 milliards),
   Apache-2.0, révisions et empreintes SHA-256 figées. Le téléchargement reprend où il s'est arrêté.
   Ragoria lit la mémoire de l'ordinateur et conseille ; un modèle trop gros n'est pas proposé.
3. **Une vraie question avant de dire « prête »** : une fois téléchargée, l'IA doit répondre juste à une
   question sur un extrait, sur cet ordinateur. L'écran annonce la vitesse mesurée là, comparée à la
   vitesse de lecture, et la justesse mesurée sur nos questions de référence. Pas de promesse générale.
4. **Processus séparé**, lancé à la première question, arrêté après dix minutes sans usage : une panne du
   moteur n'atteint pas Ragoria, et la mémoire est rendue. Écoute sur 127.0.0.1 avec une clé tirée au
   hasard ; aucun relais d'entreprise n'est utilisé pour lui parler.
5. **Une seule question à l'écran : « Qui répond à vos questions ? »** En ligne, ou cet ordinateur. Le
   trajet des questions est dessiné : la ligne va jusqu'à l'IA en ligne, ou s'arrête sur un cadenas.
   Fournisseurs, priorités, plafonds et politique sont repliés sous « Réglages avancés ».
6. **Relais automatique** : quand l'IA en ligne est choisie et ne répond pas (coupure, questions du jour
   épuisées), celle de l'ordinateur prend la suite. L'inverse n'arrive jamais : « cet ordinateur » veut
   dire que rien ne sort.
7. **Son propre compte** (Mistral, Gemini, OpenAI, Anthropic, Groq, OpenRouter) : la clé est essayée, les
   modèles sont lus chez le service, le modèle choisi répond à une question d'essai, puis seulement il est
   enregistré, chiffré.

## Alternatives écartées

- **Installer Ollama à la place de la personne** : second logiciel, second programme de mise à jour, icône
  de plus ; il reste utilisable dans les réglages avancés.
- **llama.cpp** : l'archive officielle n'était pas joignable depuis l'environnement de construction, donc
  ni vérifiable ni mesurable. À réévaluer pour les ordinateurs sans processeur Intel.
- **Un seul gros modèle** : inutilisable sur un portable de 8 Go, le cas le plus courant.

## Conséquences

- Justesse mesurée sur les 40 questions de référence : `docs/reports/IA-DU-POSTE.md`. Le petit modèle est
  nettement moins juste que l'IA en ligne, et l'écran le dit.
- Mesuré sous Linux (4 cœurs, sans carte graphique). **À essayer sur un vrai PC Windows**, et sur un
  processeur AMD : la documentation d'OpenVINO ne cite que les processeurs Intel et ARM.
- Le moteur occupe environ 210 Mo une fois installé ; le modèle (1,2 ou 2,4 Go) n'est téléchargé qu'à la demande.
- Dictée, recherche web et lecture du manuscrit ont besoin de l'IA en ligne : elles s'arrêtent avec
  « cet ordinateur », et l'écran le dit au moment du choix.
