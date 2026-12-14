# ADR-0075 — Progression de la réponse : l'étape réellement en cours pendant l'attente

Statut : acceptée — décembre 2026. Complète ADR-0061 (analyses avancées) et ADR-0056 (recherche web).

## Contexte

Pendant qu'une réponse se prépare, l'interface montrait trois puces (recherche, passages retenus,
rédaction). Mais le serveur n'envoyait rien avant le premier mot du modèle : `meta`, `sources` et le
premier `token` arrivaient ensemble. Pendant toute l'attente, la plus longue (reformulation d'une
question de suite, recherche, lecture des extraits par le modèle), l'écran disait seulement
« Recherche dans vos documents ». Le porteur du projet a demandé une animation qui suive le travail
réel de l'assistant, pas seulement « En pleine réflexion ».

## Décision

- Le flux SSE de `POST /chat` gagne un événement `progression` `{etape}`, envoyé au moment où
  l'étape commence :
  - `reformulation` : seulement quand la question de suite est réellement envoyée au modèle pour
    être reformulée ;
  - `recherche` : avant la recherche dans les documents (pas pour une reprise, qui réutilise les
    passages de la réponse précédente) ;
  - `comparaison` : avant le relevé d'une comparaison de versions ;
  - `lecture` `{passages, documents}` : juste avant l'appel au modèle, qui lit les extraits avant
    d'écrire son premier mot ; `documents` donne au plus 3 titres, ceux des passages transmis,
    donc déjà visibles de l'utilisateur ;
  - `reflexion` : discussion libre sans extrait transmis, le modèle ne lit rien.
- La rédaction n'a pas d'événement : l'arrivée du premier `token` la montre. La recherche web garde
  ses événements `web` (ADR-0056), la recherche approfondie ses événements `etape` (ADR-0061).
- L'interface remplace les puces par un dessin animé aux couleurs de Ragoria : le R se trace à la
  craie, trait après trait, en boucle, et le point d'or fait le geste de l'étape (il bat pendant la
  réflexion, rebondit à la reformulation, tourne autour du R pendant la recherche, suit une ligne
  pendant la lecture et l'écrit pendant la rédaction). Sous le dessin, une pastille dit l'étape.
  Pendant la lecture, les titres des documents lus défilent sous la phrase. Avant le premier
  événement, elle dit « En pleine réflexion ». Avec `prefers-reduced-motion`, le R s'affiche déjà
  tracé et rien ne bouge ; le texte change toujours. La phrase est annoncée aux lecteurs d'écran
  (`role="status"`).
- Touche propre à Ragoria : montrer quels documents l'assistant est en train de lire, pas seulement
  qu'il travaille.

## Alternatives écartées

- Faire défiler des étapes à intervalles fixes côté interface : rapide à faire, mais l'écran
  dirait une étape qui n'a pas lieu.
- Réutiliser l'événement `etape` des analyses : les anciennes versions de l'interface prennent toute
  phase inconnue pour « rédaction du rapport ».

## Conséquences

- `meta` n'est plus forcément le premier événement : un client doit chercher les événements par
  leur nom (tests d'intégration mis à jour). Un client qui ignore `progression` n'est pas gêné.
- Tests : `tests/integration/test_phase1.py` (ordre recherche puis lecture, titres),
  `tests/integration/test_phase4.py` (reformulation annoncée), `apps/web/src/progress.test.ts`.
