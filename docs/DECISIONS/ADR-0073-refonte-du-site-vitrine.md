# ADR-0073 — Refonte du site vitrine : clair « Encre et or », maquette fidèle de l'application

Statut : acceptée — décembre 2026. Aspect remplacé par l'ADR-0097 ; la règle « aucun contenu inventé » demeure.

## Contexte

Le porteur du projet demande une page vitrine « ultra réaliste et professionnelle », pensée jusque
dans les détails. L'ancien site (ADR-0034, ardoise et craie, bleu nuit) ne ressemblait plus à
l'application, passée au thème clair « Encre et or » (ADR-0049, ADR-0070). Ses captures montraient
l'ancienne barre latérale sombre, et une phrase était fausse : « IA locale par défaut », alors que
l'IA en ligne d'Archivexa est activée par défaut dans les éditions Windows et Server (ADR-0035).

Le porteur du projet a validé la direction claire avant la construction.

## Décision

1. **Mêmes jetons que l'application** : ivoire `#f8f6f1`, encre `#17150f`, or en filets et points
   seulement, ombres teintées brun, Inter, titres en graisse 640. Une seule section sombre (Sécurité)
   et l'appel final, pour le rythme.
2. **La preuve plutôt que la promesse** : en tête, une maquette en HTML de l'écran réel (barre
   latérale claire, fil de conversation, renvois numérotés, panneau de source avec la page et
   l'extrait surligné). Quatre exemples sur des documents fictifs, dont un refus hors des droits.
   Renvoi survolé : extrait ; renvoi cliqué : document ouvert à la bonne page.
3. **Aucun contenu inventé** : ni clients, ni chiffres, ni témoignages, ni logos de références.
   Les maquettes sont étiquetées « exemple » ou « documents fictifs ». Les noms de modèles d'IA ne
   sont pas cités : la page dit « IA locale » ou « IA en ligne d'Archivexa ».
4. **Animations sobres** : l'exemple ne s'anime que visible, fait un seul tour puis s'arrête, et
   s'arrête dès que le visiteur interagit (WCAG 2.2.2). Introduction ADR-0065 conservée, une fois par
   session, passable d'un clic ou d'Échap, absente si le système réduit les animations.
5. **Accessibilité et partage** : onglets au clavier (flèches, Début, Fin), lien d'évitement,
   contrastes AA, `og:image` refaite (1200×630) dans la nouvelle charte, données structurées
   `SoftwareApplication` sans prix ni note.
6. Le formulaire (`download.js`, `api/`) est repris sans changement ; seul son habillage passe au clair.

## Alternatives écartées

- Garder des captures d'écran : elles vieillissent à chaque évolution de l'interface et ne se lisent
  pas sur téléphone. La maquette HTML reste nette et s'adapte à la largeur.
- Vidéos d'ambiance et effets de curseur de l'ancien site : décoratifs, lourds, sans lien avec le produit.

## Conséquences

- Quand un libellé de l'application change (menu, modes, mentions), mettre à jour la maquette de
  `site/index.html` et les exemples de `site/app.js`.
- Les vidéos et captures de `site/media/` (hors `posts/` et `og.jpg`) ne sont plus utilisées par la
  page ; elles restent en place tant que d'autres usages ne sont pas vérifiés.
