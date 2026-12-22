# ADR-0097 — Thème « Blanc » et surligneur de preuve

- Statut : acceptée
- Date : 22 décembre 2026
- Remplace : ADR-0070 (couleurs, grain de papier, heure dorée, projecteur) et l'aspect de l'ADR-0073. Le ruban des
  connecteurs et l'anneau de fraîcheur restent.

## Contexte

Le porteur du projet : « Je veux quelque chose de très élégant, couleur blanche ou équivalent élégant, pas un mélange
bizarre de couleurs. Inspire-toi des meilleures applications. »

Le thème précédent mêlait ivoire, or, ambre, lueurs, grain de papier, dessins à la main et une teinte par famille.

Ce que font les meilleures :

- **Linear** retire les séparateurs, adoucit les bordures et réduit le bruit visuel
  (<https://linear.app/now/how-we-redesigned-the-linear-ui>, <https://linear.app/now/behind-the-latest-design-refresh>).
- **Vercel Geist** : fond blanc presque partout, second fond avec parcimonie, bordures grises pleines
  (<https://vercel.com/geist/colors>).
- **Apple** : la couleur d'accent avec mesure, et une couleur = un sens
  (<https://developer.apple.com/design/human-interface-guidelines/color.md>).

## Décision

1. **Blanc et encre.** Fond `#ffffff`, texte `#0f0f11`, gris neutres, filets fins, ombres douces. Le thème sombre suit les
   mêmes règles (`#0b0b0c`, `#f4f4f5`).
2. **Une seule couleur, le surligneur** (`#ffe9a3`), avec un seul sens : *voici la preuve*. Il marque le numéro d'une
   source, la phrase qui appuie la réponse, et les blancs à compléter d'un document produit. Jamais de décoration.
3. **Les états** restent lisibles sans couleur : un point et un mot. Le rouge et l'orange ne servent qu'aux problèmes.
4. **Partout pareil** : site, application web, ouverture, page hors ligne, fenêtre Windows, écrans Android, pages
   d'accord, documents Word, PowerPoint, Excel et web produits par Ragoria.
5. Dessins, lueurs, grain, soulignés dorés, dégradés de cartes et couleurs de famille sont supprimés. Sur le site, les
   logos des services sont gris au repos et reprennent leur couleur au survol ; les photos sont en noir et blanc.
6. Le logo garde son point jaune, sans halo. La teinte choisie pour un agent reste sur son icône, assourdie.

### La touche qui n'existe pas ailleurs : le surligneur de preuve

Les assistants citent un document ; il faut encore y chercher la phrase. Dans Ragoria, l'extrait s'ouvre **sur la phrase
qui appuie la réponse, surlignée**. Au survol d'un numéro de source, la même phrase apparaît seule.

- Calcul dans le navigateur, sans IA (`apps/web/src/proof.ts`) : nombres, dates et mots porteurs de sens communs entre
  l'affirmation qui porte le renvoi `[n]` et chaque phrase de l'extrait.
- **Sans correspondance nette, rien n'est surligné** : une fausse preuve serait pire que rien.
- Défaut corrigé en chemin : l'extrait envoyé pendant la réponse s'arrêtait à 600 caractères, alors qu'un passage en fait
  jusqu'à 1 200. La phrase utile pouvait être coupée. Le passage entier est maintenant transmis, comme il l'était déjà à la
  relecture. L'API publique garde sa limite documentée de 600 caractères.

L'ouverture reprend l'idée : le nom s'écrit à l'encre, puis le surligneur passe dessous.

## Alternatives écartées

- **Garder l'or en petites touches** : c'est le mélange que le porteur du projet refuse.
- **Un bleu d'action** : une couleur de plus, sans rapport avec ce que fait Ragoria.
- **Faire désigner la phrase par l'IA** : plus lent, payant, et une IA peut se tromper de phrase avec assurance.

## Conséquences

- Contrastes vérifiés : au moins 4,5 pour 1 pour tous les textes, dans les deux thèmes ; 15,9 (clair) et 8 (sombre) pour
  le texte surligné.
- Les jetons `--gold` et `--amber` du code sont devenus des tons d'encre ; leurs noms seront retirés au fil des retouches.
- Les visuels déjà publiés sur les réseaux (`site/media/posts/`) gardent l'ancien aspect.
