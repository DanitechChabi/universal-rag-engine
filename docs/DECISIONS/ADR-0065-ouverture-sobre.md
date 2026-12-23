# ADR-0065 — Ouverture animée sobre : le mot s'écrit, le point d'or se pose

- Statut : **remplacée par l'ADR-0112** ; acceptée le 10 décembre 2026 (demandée par le porteur du projet : « quelque chose
  de plus sobre, moins extravagant, élégant et qui en tape un peu aussi », essai validé : « vasy »)
- Remplace la partie « ouverture animée » de l'ADR-0034 (scène de la lampe, des lettres qui
  tombent et de la feuille PDF). Le reste de l'ADR-0034 (logo, palette, craie) est inchangé.

## Contexte

L'ouverture de l'ADR-0034 jouait une petite scène (pièce sombre, lampe qui descend, lettres qui
tombent, feuille PDF écrasée par le A) pendant 3,9 s. Elle était jugée trop chargée, et ses
essais de version « réaliste » (vidéo générée) ont confirmé qu'une scène plus riche ne rendait
pas le produit plus sérieux. Ragoria s'adresse à des entreprises : l'ouverture doit installer la
marque, pas raconter une histoire.

## Décision

- Un seul geste, environ 3,3 s, sur une carte noire #101010 aux coins arrondis :
  1. le mot-symbole officiel (`wordmark.svg`, mêmes tracés, même filtre craie) s'écrit lettre
     par lettre en blanc cassé (#f3f2ee), en 1,6 s environ ;
  2. le point d'or #E9B949 tombe en haut à droite du mot et se pose avec un petit rebond,
     comme sur le monogramme ; un cercle fin s'ouvre et s'efface autour de lui ;
  3. un reflet doré étroit traverse le mot une seule fois ; puis tout reste immobile.
- SVG autonome sans script (5,8 Ko au lieu de 16 Ko), le même fichier pour l'application web,
  le site vitrine et l'application de bureau. Chaque application attend 3,5 s au lieu de 3,9 s.
- Préférence « réduire les animations » : aucune animation, le logo s'affiche tout de suite
  (et l'application web saute déjà l'ouverture dans ce cas).
- Le pixel art a été écarté : rendu rétro de jeu vidéo, contraire au ton recherché.

## Conséquences

- L'ouverture est plus courte et plus légère ; elle reprend les tracés réels du logo au lieu de
  lettres redessinées en volume.
- Les tests de parcours qui attendent l'ouverture (« identité : ouverture animée une fois par
  session ») restent valables : même fichier, même rôle `status`.
