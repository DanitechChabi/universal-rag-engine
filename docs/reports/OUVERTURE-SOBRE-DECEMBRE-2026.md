# Compte rendu — Ouverture sobre (décembre 2026)

Demande : « Le ragoria de chargement est trop tap oeil et trop ia, je le veux parfait sans trop en faire ». Décision : ADR-0112.

| | Avant | Maintenant |
|---|---|---|
| Site | documents volants, O doré, goutte, trait qui traverse la page ; 3,2 s | nom encré une fois, fondu ; 1,3 s |
| Application | lettres écrites une à une, grain de craie, surligneur ; 3,5 s imposées | nom encré une fois ; 1,2 s, l'application se charge dessous |
| Page rechargée | animation rejouée si le serveur tardait | rien, ou le nom après 0,5 s d'attente |
| Windows | même animation, plus une barre animée | le nom est la progression, selon les vraies étapes |
| Android | nom et anneau tournant, puis animation | nom gris repris et encré par la page, à la même place |
| Accueil | nom réécrit en boucle | nom immobile |

## Fichiers

`apps/web/index.html`, `apps/web/public/ouverture.js`, `apps/web/src/opening.ts`, `apps/web/src/App.tsx`, `styles.css` ;
`site/index.html`, `site/en/index.html`, `site/app.js`, `site/style.css` ; `apps/desktop/ui/*` ; `MainActivity.java`. Supprimés :
`logo-intro*.svg`, `wordmark-trace*.svg`, `tools/wordmark_trace.py`.

## Essais

| Essai | Résultat |
|---|---|
| Interface : types, essais unitaires, construction | 199 réussis, dont lettres identiques au logo dans les quatre pages |
| Parcours de bout en bout | 90 réussis, dont trois nouveaux : ouverture, écran de démarrage Windows, reprise du nom dans la fenêtre |
| Site, ordinateur et téléphone, français et anglais | ouverture levée, titre souligné, rien au retour, clic qui passe, sans script |
| Fichiers refusés un à un (code, style, une fois ou toujours) | la page se répare seule, ou affiche « Réessayer », qui l'ouvre |

Anomalie trouvée sur la vraie démonstration : la protection de l'hébergeur refusait par moments des fichiers à l'adresse des essais,
et l'ouverture restait affichée sans issue (auparavant, une page blanche). D'où le point 7 de la décision. Sur le site, une page neuve
servie avec l'ancienne feuille de style, pendant une mise en ligne, étalait le nom en tête de page : il reste maintenant caché.

Contrôlé image par image : thème clair, thème sombre, serveur lent, code absent, écran de panne Windows.

## Reste à faire

- Windows : visible avec la prochaine version de l'installateur (après 0.3.1).
- Android : compilé par GitHub ; visible avec la prochaine application publiée (en attente des deux secrets de signature).
