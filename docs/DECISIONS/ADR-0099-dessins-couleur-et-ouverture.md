# ADR-0099 — Site : les dessins reviennent, l'or habite le blanc, une ouverture qui raconte Ragoria

- Statut : acceptée ; l'ouverture (point 3) est remplacée par l'ADR-0112
- Date : 22 décembre 2026
- Modifie : ADR-0097 (pour le site seulement ; l'application garde le thème « Blanc » tel quel)
- Remplace : l'ouverture de l'ADR-0065

## Contexte

Le porteur du projet, en voyant le site blanc : « Pourquoi la page est sans couleur, et pourquoi tu as enlevé les
dessins ? Je voulais que tu travailles juste sur le thème, l'animation. Travaille aussi sur l'animation du début. »

L'ADR-0097 avait retiré les dessins, les traits à la main et l'or. La demande ne portait que sur les couleurs de fond.

## Décision

1. **Tous les dessins et leurs mouvements reviennent**, à l'identique : scènes animées, traits des titres, flèches, coches.
   Ils sont maintenant remplis : papier blanc, loupe et passages trouvés en or. Les deux dessins du haut de page, réservés
   aux grands écrans, apparaissent aussi sur téléphone et tablette.
2. **Blanc et or.** Le beige et les gris bruns disparaissent. Fond blanc, une bande très claire (`#fffaed`) pour rythmer la
   page, un seul bouton doré en tête, encre presque noire. Une seule couleur, donc pas de mélange.
3. **L'ouverture raconte le produit** (3,2 s, une fois par visite, passable d'un geste) :
   RAGORIA s'écrit ; quatre documents portant le logo de leur source plongent dans le O, qui se remplit d'encre d'or ;
   l'encre coule en un trait sous le mot ; le mot rejoint la barre du haut et **ce même trait part souligner « page à
   l'appui »** dans le titre. L'ouverture ne s'arrête pas : elle devient la page.
4. **Respect du visiteur** : rien ne joue si le système demande moins d'animations, et le site s'affiche même si le
   navigateur ne sait pas animer.

## Conséquences

- Le site et l'application n'ont plus la même règle pour l'or : décor et preuve sur le site, preuve seule dans
  l'application, où l'on travaille.
- L'ouverture n'utilise ni image lourde ni bibliothèque : un dessin vectoriel et les animations du navigateur.
