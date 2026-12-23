# ADR-0109 — L'image hébergée est essayée pour de bon avant d'être publiée

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0045 (mode hébergé), ADR-0108 (boîte noire)

## Contexte

L'image du mode hébergé est prise automatiquement par la démonstration. Avant publication, GitHub vérifiait seulement qu'elle
refusait de démarrer sans mot de passe. Une image incapable de démarrer aurait donc pu arrêter la démonstration.

## Décision

`tools/essai_image_hebergee.sh` lance l'image construite dans les limites de l'hébergeur (4 Go, 1,25 cœur) :

1. elle doit démarrer et répondre, modèles téléchargés compris ;
2. les 21 documents de la bibliothèque doivent être prêts ; comme ils viennent d'Internet, un manque est signalé sans bloquer ;
3. elle est tuée, puis relancée : elle doit répondre de nouveau et raconter l'arrêt brutal ;
4. sa mémoire ne doit pas avoir été dépassée.

Un échec des points 1, 3 ou 4 empêche la publication : l'image précédente reste en service.

## Conséquences

- La publication prend quelques minutes de plus.
- Une panne de huggingface.co (modèles) retarde une publication ; la relancer suffit.
- Dans un script sous `pipefail`, ne pas écrire `commande | grep -q` après une commande bavarde : `grep` part à la première ligne
  trouvée, la commande coupée échoue, et un succès passe pour un échec. Le premier passage sur GitHub a été bloqué ainsi, à tort.
