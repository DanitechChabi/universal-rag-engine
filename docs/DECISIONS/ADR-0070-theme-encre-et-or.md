# ADR-0070 — Thème « Encre et or » : grain de papier, heure dorée, projecteur et ruban vivant des connecteurs

Statut : remplacée par l'ADR-0097 (22 décembre 2026), sauf le ruban des connecteurs.

## Contexte

Le porteur du projet demande un thème plus élégant, avec des effets dans chaque partie, par exemple
de nombreux connecteurs qui défilent en haut de la page Connecteurs. Il pose une condition : si cela
ralentit l'utilisation, trouver autre chose.

Ce qu'on retient de la recherche (tendances 2026 et bonnes pratiques) :
- les produits haut de gamme se dessinent d'abord en sombre ;
- il vaut mieux éviter le noir pur et préférer des gris profonds ;
- l'or s'emploie par touches, comme un luxe discret ;
- le verre dépoli (« glassmorphism ») s'essouffle et nuit aux contrastes : on le réserve au bouton
  de pause du ruban ;
- les effets doivent servir la hiérarchie, pas décorer chaque surface.

Pour un défilement de logos, les sources s'accordent :
- n'animer que la transformation d'une piste dupliquée ;
- mettre en pause au survol et au focus ;
- s'arrêter si le système demande moins d'animations (repli en rangée immobile) ;
- offrir une commande de pause, car une animation qui dure plus de 5 s en exige une (WCAG 2.2.2).

Contrainte forte : le porteur du projet utilise Ragoria sur un téléphone Android 11. Aucun effet ne
doit coûter au défilement ni à la saisie.

## Décision

1. **Palette « Encre et or »** (jetons de `styles.css`, l'identité ADR-0034 est conservée).
   - En clair : papier ivoire (`#f8f6f1`), surfaces crème, encre chaude (`#17150f`) et ombres
     teintées de brun plutôt que de noir.
   - En sombre : encre profonde (`#0d0c0a`), surfaces brun-noir et texte ivoire (`#f4f0e6`).
   - L'or n'apparaît qu'en **filets** et en **lumière** :
     - dégradé `--gold-grad` sous les titres de page ;
     - barre de la page active dans le menu ;
     - reflet des boutons principaux au survol ;
     - surlignage de sélection ;
     - filet de la ligne survolée dans les tableaux.
2. **Grain de papier** : un bruit gris centré sur 50 %, fondu en « lumière douce » dans la couleur du
   fond. Sa moyenne est exactement le fond, donc les éléments peints en `var(--bg)` ne forment pas de
   pavés. Il est peint une fois, sans calque ni animation.
3. **Heure dorée** (touche originale) : la lumière dorée en tête de chaque page suit la journée de
   l'utilisateur.
   - Le matin, elle vient de la gauche ; à midi, d'en haut ; le soir, de la droite.
   - La nuit, elle se centre et s'adoucit.
   - `daylight.ts` pose deux variables CSS (`--sun-x`, `--sun-a`) et la phase (`data-daylight`),
     recalculées tous les quarts d'heure.
   - La lumière est un fond de page, peint une fois, sans calque animé.
4. **Projecteur** sur ordinateur : une lueur dorée suit le pointeur sur la carte survolée, et le
   filet de bordure s'éclaire de son côté.
   - Un seul écouteur pour toute l'application et une écriture par image au plus (`spotlight.ts`).
   - Rien sur écran tactile, ni quand le système demande moins d'animations.
5. **Ruban vivant des connecteurs**, en haut de la page Connecteurs.
   - **Deux rangées** défilent en sens contraire :
     - les connecteurs du catalogue ;
     - la feuille de route publiée (CONNECTORS §9 : Alfresco, Nextcloud, SFTP, stockage S3, bases
       SQL). Ces connecteurs sont toujours marqués **« Prévu »**, en pointillés, avec de simples
       initiales sur fond neutre : jamais présentés comme disponibles.
   - Touche originale : le ruban est **vivant**. Chaque connecteur relié y montre l'état réel de ses
     sources, par ordre de priorité :
     - point rouge : en erreur ;
     - point d'or qui respire : à jour ;
     - point vert : relié.
     Ce n'est pas une vitrine de logos, c'est le pouls des connexions.
   - Performance :
     - seule la transformation de la piste est animée (travail du compositeur) ;
     - les bords sont fondus par un masque statique ;
     - pause au survol, et quand le ruban sort de l'écran (`IntersectionObserver`).
   - Accessibilité :
     - le ruban est décoratif (`aria-hidden`) : le catalogue en dessous porte les actions et les
       noms ;
     - un bouton à bascule « Mettre le défilement en pause » (`aria-pressed`) est accessible au
       clavier, et le choix est retenu sur l'appareil ;
     - en mouvement réduit, le ruban devient une rangée immobile, sans bouton.

## Alternatives écartées

- **Fond animé (aurore qui dérive) en calque à `z-index` négatif** : essayé, puis abandonné. Un
  calque animé de plus pour un gain minime ; la lumière de l'heure dorée suffit et reste immobile.
- **Fondus du ruban par des voiles de la couleur du fond** : avec le grain, les voiles formaient deux
  pavés plus sombres. Le masque donne une vraie transparence.
- **Flou d'arrière-plan sur toutes les cartes** : coûteux sur téléphone et nuisible aux contrastes.
- **Ruban en JavaScript** (mesure et `requestAnimationFrame`) : inutile, le CSS suffit et laisse le
  fil principal libre.
- **Logos officiels pour la feuille de route** : on n'affiche pas la marque d'un service que Ragoria
  ne sait pas encore relier.

## Conséquences

- Aucun changement d'API ni de schéma. Les écrans gardent leurs classes : seuls les jetons et une
  couche d'effets changent.
- Couleur de la barre d'état (application installée) : `#f1eee7` en clair, `#090807` en sombre.
- Tests :
  - vitest : heure dorée, état vivant du ruban, feuille de route jamais disponible, projecteur
    inactif sans pointeur fin ;
  - Playwright : ruban décoratif et vivant, pause au clavier retenue après rechargement, heure
    dorée posée, repli en mouvement réduit.
