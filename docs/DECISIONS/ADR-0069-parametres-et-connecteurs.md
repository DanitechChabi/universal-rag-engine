# ADR-0069 — Paramètres rangés en sections, catalogue de connecteurs à logos, aperçu vivant et anneau de fraîcheur

Statut : acceptée — décembre 2026.

## Contexte

Demande du porteur du projet : tout ranger « comme les plus gros assistants d'IA », avec un design
qui donne envie de revenir chaque jour : les connecteurs regroupés avec leurs logos, et des
paramètres bien rangés (profil, personnalisation de l'IA, choix de l'agent, connecteurs), plus une
touche vraiment nouvelle. Jusqu'ici, « Mon compte » empilait des cartes, les sources s'ajoutaient
par une rangée de quatre boutons, et les préférences de réponse se limitaient à la longueur et la
présentation (ADR-0042).

## Décision

1. **Paramètres** (`/parametres`, l'ancienne adresse `/mon-compte` y redirige) : une colonne de
   sections, comme les grands assistants : **Profil**, **Personnalisation**, **Connecteurs**,
   **Apparence**, **Sécurité**. Sur téléphone, la colonne devient une rangée de pastilles qui
   défile et reste en haut. Le profil sert de sommaire : chaque section y est résumée en une ligne.
2. **Personnalisation de l'IA** : longueur, présentation, **ton** (neutre, chaleureux, direct) et
   **niveau de langage** (courant, simple, expert). Toujours des **listes fermées** (ADR-0042) :
   aucun texte libre n'est envoyé au modèle, donc pas de porte d'entrée pour détourner ses
   consignes. **Agent par défaut** : l'agent qui accueille chaque nouvelle conversation, choisi
   parmi les agents visibles (refusé sinon, oublié s'il est supprimé ou retiré) ; jamais transmis
   au modèle ; retirable au cas par cas (`?agent=aucun`).
3. **Connecteurs** (`/connecteurs`, l'ancienne adresse `/sources` y redirige ; menu renommé) : un
   catalogue de cartes avec le logo de chaque service, sa promesse, sa catégorie et son état
   (« 3 reliés », « Disponible », « Bientôt »). Slack et M-Files apparaissent « Bientôt », sans
   action, tant qu'ils ne sont pas livrés et testés. Dans Paramètres, chacun voit ses connecteurs
   personnels (Drive) et ceux de l'organisation ; « Connecter » y ouvre directement le bon
   formulaire (`/connecteurs?ajouter=notion`).
4. **Touches propres à Ragoria** :
   - **Aperçu vivant** : la même question d'exemple, réécrite à l'instant selon les réglages
     choisis, avant toute vraie question (texte fixe, aucun appel au modèle) ; et un **portrait**
     qui dit les réglages en une phrase (« Ragoria vous répond en allant à l'essentiel et sur un
     ton direct »).
   - **Anneau de fraîcheur** autour du logo de chaque source : il se vide à mesure que les données
     vieillissent, selon la cadence réelle de synchronisation (même règle que `urag_sources_due`),
     passe à l'ambre puis au rouge en cas de retard, et dit en clair « À jour : synchronisée il y a
     12 min · prochaine dans 3 min ».
5. Les logos sont des marques simplifiées, utilisées seulement pour désigner le service relié.

## Alternatives écartées

- Instructions personnalisées en texte libre (comme certains assistants) : contraire à ADR-0042 ;
  le ton et le niveau couvrent l'essentiel sans risque d'injection.
- Garder « Mon compte » et ajouter des cartes : la page s'allongeait sans ordre.
- Afficher Slack et M-Files comme disponibles : ce serait promettre un connecteur non testé.

## Conséquences

- `PUT /me/preferences` accepte `ton`, `niveau`, `agent` ; `GET` renvoie `agent: null` si l'agent
  n'est plus visible. Consignes de forme ajoutées dans `urag_core.rag.PREFERENCES`.
- Les liens, favoris et tests vers `/mon-compte` et `/sources` continuent de fonctionner.
- Le thème choisi dans Apparence et le bouton du menu restent d'accord (événement `urag-theme`).
