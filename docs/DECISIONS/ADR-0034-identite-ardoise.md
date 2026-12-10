# ADR-0034 — Identité « ardoise et craie », logo animé et chargements

- Statut : **acceptée** (décembre 2026)
- Remplace : la palette bleu nuit et or et le logo « R » d'ADR-0030 (le reste d'ADR-0030 demeure)
- Références : cahier des charges §10.1 (identité propre, modes clair et sombre)

## Contexte

Le porteur du projet a fourni le logo définitif — « RAGORIA » écrit à la craie, en blanc, sur
une ardoise noire — et jugé la palette bleu nuit et or « bizarre ». Il demande une interface plus
élégante et des chargements animés à partir du logo, dans l'esprit des génériques d'animation :
le R apparaît, une lampe, les autres lettres, puis le A revient écraser un document.

## Décision

- **Logo** redessiné en SVG (traits tracés à la main, filtre « craie » : turbulence et
  déplacement), pour être net à toutes les tailles et animable trait par trait :
  `wordmark.svg` (mot-symbole), `logo.svg` (monogramme R et point de lumière),
  `logo-think.svg` (R qui se retrace : l'IA prépare sa réponse), `logo-intro.svg` (ouverture).
- **Ouverture animée** (remplacée par l'ADR-0065, version sobre) (≈ 4 s, SVG autonome, sans script), traitée comme une petite scène
  réelle : lettres pleines (épaisseur, face éclairée par la lampe, ombre portée au sol). Le R
  surgit du sol, une lampe suspendue descend et s'allume au-dessus d'une feuille posée au sol,
  les lettres G-O-R-I-A tombent avec leur poids (impact écrasé, rebond, repos, ombre qui grandit),
  puis le A prend son élan hors champ, saute par-dessus le mot en se penchant (son ombre le suit
  au sol), retombe sur la feuille qui s'écrase sous lui et se stabilise à sa place. Principes
  d'animation classiques (anticipation, écrasement-étirement, arcs) ; aucune imitation d'un
  générique existant : la lampe est un luminaire, pas un personnage. Jouée en entier une fois
  par session ; image fixe pour les personnes qui réduisent les animations. Le logo statique
  (mot-symbole, icône) reste à la craie.
- **Palette** : noir ardoise (#141414), blanc cassé, gris chauds ; la lumière de la lampe
  (#e9b949) est le seul accent, réservé aux indicateurs (barre de chargement, curseur, liens
  actifs). Boutons principaux noirs en mode clair, blancs en mode sombre.
- **Chargements** : fine ligne de lumière en haut de l'écran pendant les requêtes (après
  150 ms, pour ne pas clignoter), entrée douce des pages, avatar « R qui se retrace » pendant la
  réponse, étapes en texte scintillant, lignes de craie qui se dessinent avant le premier mot.
- **Écran de connexion** : vidéo choisie par le porteur du projet (mains sur un clavier) et
  accroche « Avec Ragoria, économisez du temps en interrogeant vos documents ».

## Conséquences

Une seule source pour chaque forme du logo (générateur conservé hors dépôt ; les SVG font
foi). Le site vitrine garde encore l'ancienne palette : à harmoniser dans une étape suivante.
