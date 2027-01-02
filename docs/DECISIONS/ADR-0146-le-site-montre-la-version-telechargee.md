# ADR-0146 — Le site montre l'application que l'on télécharge

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0123 (comprendre Ragoria en l'essayant), 0133 (la vraie page, phrase surlignée)

## Contexte

Les images de l'application, sur le site, dataient de la 0.3.1. Elles montraient un extrait de texte et un document nommé
« contrat_bail_alpha ». Un visiteur qui installait Ragoria trouvait autre chose. Et le plus parlant n'était montré nulle part : la
vraie page du document, avec la phrase surlignée, même sur un papier scanné.

## Décision

1. **Une commande refait les images** : `uv run python tools/site/captures.py --dossier … --publier`. Elle lance la vraie application sur
   une base neuve, y met des papiers, pose une question, touche la source et photographie l'écran d'un ordinateur et d'un téléphone.
2. **Les papiers sont ceux de l'essai de la page d'accueil**, fabriqués pour de vrai (`papiers_fictifs.py`) : procès-verbal tapé à la machine
   et scanné, arrêté en PDF, guide en Word, tableau de gestion en Excel. Le visiteur retrouve dans l'application les papiers qu'il vient
   d'interroger sur le site.
3. **Tout est vrai, sauf la rédaction.** Le modèle de démonstration récite la réponse de l'essai. La lecture du scan, la recherche, le
   contrôle des sources, la page et le surlignage sont ceux de l'application. Si l'extrait qui prouve la réponse n'est pas retrouvé, rien
   n'est photographié. Le site dit que les papiers sont inventés, et l'écran porte la mention « modèle de démonstration ».
4. **Une nouvelle version sans nouvelles images ne passe pas** : `site/media/captures.json` dit de quelle version elles viennent, et
   `site/tests/captures.test.mjs` la compare à la dernière.

## Conséquences

- Quarante secondes de plus à chaque version, sans rien dessiner à la main.
- L'application n'existe qu'en français : la page anglaise montre les mêmes images et le dit.
