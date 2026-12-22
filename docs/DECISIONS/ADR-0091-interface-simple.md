# ADR-0091 — Une interface simple et cohérente

- Statut : proposée
- Date : 22 décembre 2026

## Contexte

« Elle n'est pas encore facile à utiliser », « une app qui soit visuellement parfaite » (porteur du projet,
22 décembre 2026). Revue de tous les écrans, clair et sombre, téléphone et ordinateur.

## Décision

1. **Accueil en quatre gestes** (comprendre un papier, écrire une lettre, résumer un document, demander un
   conseil). Tous les autres modes restent là, sous « Voir tout ce que je sais faire ».
2. **Menu court** : ce qui sert chaque jour d'abord ; le reste dans « Gestion », replié, qui se souvient.
3. **Dépôt partout** : un fichier se lâche n'importe où dans la page de l'assistant. Quand le dépôt est
   fermé, un administrateur l'ouvre d'un geste, sur place.
4. **Un seul en-tête de page** (`PageHead`) : titre, filet d'or, une phrase, actions à droite.
5. **Une action visible par ligne**, les autres dans « Plus d'actions » (`MoreMenu`), menu posé au-dessus
   de tout, utilisable au clavier.
6. **Administration en colonne** : sections rangées à gauche sur ordinateur ; au téléphone, la section
   ouverte tient sur une ligne et un appui montre les autres.
7. **Animations réduites respectées** : le nom Ragoria est alors écrit d'emblée.

## Défauts corrigés au passage

Menu d'export coupé en haut de l'écran ; écran de connexion désorganisé en connexion lente (la photo de fond
poussait le texte) ; onglet actif de l'administration hors de vue au téléphone ; dates du journal hors du
cadre ; icônes de l'historique coupées.

## Conséquences

- Les parcours d'écran ouvrent désormais « Plus d'actions » avant « Modifier » ou « Supprimer ».
- Ports des parcours réglables (`URAG_E2E_API_PORT`, `URAG_E2E_WEB_PORT`) : ils tournent en lots parallèles.
