# ADR-0119 — Mention de propriété dans chaque fichier source

- Statut : proposée
- Date : 26 décembre 2026
- Demandée par le porteur du projet : « met quelque chose dans le code qui empechera tout ceux qui le duplique de le copier »
- Complète : ADR-0029 (licences)

## Contexte

Le dépôt est public et sa branche par défaut n'a pas de fichier `LICENSE`. Un fichier copié seul ne disait pas à qui il
appartient. Aucun code ne peut empêcher la copie d'un code que tout le monde peut lire.

## Décision

1. **Une ligne en tête de chaque fichier source** : propriétaire, interdiction de copier, renvoi à `LICENSE`.
2. **`tools/mention_propriete.py`** la pose ; un test échoue si un nouveau fichier ne l'a pas.
3. **Le code de tiers n'est pas marqué** (swagger-ui, fichiers générés) : il garde sa licence.
4. **`LICENSE` complétée** : retrait des mentions, entraînement d'une IA et produit concurrent tiré du code sont interdits ;
   un dépôt visible n'est pas une autorisation.

## Alternatives écartées

- **Code qui bloque ou abîme une copie** : dangereux pour les clients en règle, et retiré en quelques minutes par un copieur.
- **Marque cachée** : inutile tant que le dépôt est public, puisque sa description y serait lisible.

## Conséquences et limites

- La mention avertit et sert de preuve ; elle n'empêche pas techniquement la copie.
- La barrière réelle est de rendre le dépôt privé, décision du porteur du projet.
- Le droit d'auteur protège le code, les textes et les images, pas l'idée elle-même.
