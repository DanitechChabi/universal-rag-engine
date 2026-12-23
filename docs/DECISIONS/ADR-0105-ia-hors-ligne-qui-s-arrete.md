# ADR-0105 — IA hors ligne : un moteur qui s'arrête est relancé, puis passe en mode prudent

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0094 (IA de cet ordinateur)

## Contexte

Sur une machine d'essai Windows de GitHub, le moteur de l'IA hors ligne a démarré, puis s'est éteint un tiers de seconde après
le début de sa première réponse. Le même programme avait réussi le matin sur une autre machine. Ragoria abandonnait aussitôt :
« cet ordinateur ne semble pas lui convenir », après 1,2 Go téléchargés, sans trace de la cause.

## Décision

1. **Trois essais avant d'abandonner** : le moteur habituel, le même une seconde fois, puis le **mode prudent**.
2. **Mode prudent** : le moteur calcule en précision complète et sans sa mémoire des consignes (options `ATTENTION_BACKEND`
   « SDPA » et `INFERENCE_PRECISION_HINT` « f32 » d'OpenVINO, essayées ici avec la version livrée, 2026.5.1.0). Il évite ainsi les optimisations propres à chaque processeur.
3. **Le choix est retenu** (`etat.json`) : la personne ne subit pas un nouvel arrêt à chaque ouverture.
4. **En cours d'usage aussi** : un premier arrêt relance le moteur à la question suivante, le deuxième fait passer au mode
   prudent.
5. **Chaque arrêt laisse une trace** : code d'arrêt, processeur et dernières lignes du moteur, qui n'écrit jamais de question.
   L'essai automatique de GitHub affiche ce journal et signale le mode prudent par un avertissement.

## Alternatives écartées

- **Le mode prudent pour tous** : chaque réponse commence deux à quatre secondes plus tard, sans raison sur la plupart des
  ordinateurs.
- **Relancer la génération en silence au milieu d'une réponse** : une réponse commencée changerait sous les yeux de la personne.

## Conséquences

- Mesuré avec Qwen3 1,7B, même longue consigne, deuxième question : premier mot après 0,3 s d'habitude, 4,5 s en mode prudent.
- La cause exacte de l'arrêt reste inconnue : le journal de cette machine n'avait pas été gardé. Le mode prudent n'est donc pas
  prouvé contre cet arrêt-là ; il l'est contre un moteur d'essai qui s'éteint, et le journal dira la suite.
