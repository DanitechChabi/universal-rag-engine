# ADR-0054 — Prise en main sans formation

- Statut : **acceptée** (9 décembre 2026, remarque du porteur du projet : « supposons que tu ne
  maîtrises rien de l'application… comment vas-tu t'en sortir avec tous ces paramètres ? »)
- Références : ADR-0027 (refonte de l'assistant), ADR-0048 (téléphone)

## Contexte

Les fonctions ont été ajoutées une à une. Chacune est testée et sûre, mais l'ensemble ne dit
pas par où commencer. L'administrateur trouve 7 entrées de menu et 10 onglets d'administration,
dont plusieurs portent des noms techniques (« Correspondance des comptes », « Tâches »,
« Connexion externe »). Un débutant ne sait ni ce qui est important, ni à quoi sert chaque écran.

## Décision

1. **« Bien démarrer »** sur l'accueil de l'assistant : 2 à 4 étapes selon le rôle, cochées
   d'après l'état réel (documents, lecture terminée, conversations, autres comptes). Seule
   l'étape suivante est détaillée, avec son bouton. La carte disparaît une fois tout fait ;
   masquée, elle ne revient pas (préférence du navigateur, par compte). Aucun appel d'API
   nouveau : la carte lit les mêmes routes que les écrans existants, avec les mêmes droits.
2. **Administration en langage simple.** Les onglets sont renommés (« Accès aux documents »,
   « Comptes liés », « Activité », « Réglages », « Connexion Google / GitHub »,
   « Intelligence artificielle »). L'essentiel (utilisateurs, groupes, accès, IA) est montré
   d'abord ; le reste vient sous « Plus de réglages », ouvert d'office quand un lien mène à un
   réglage avancé. Chaque onglet commence par une phrase qui dit à quoi il sert.
3. **Une phrase d'explication** en tête du tableau de bord et de la liste des documents, comme
   déjà sur les sources, le renommage et le journal.
4. Défauts d'affichage corrigés au passage : l'accueil plus haut que l'écran rognait le titre
   (centrage « safe ») ; la rangée d'onglets fait défiler la rangée seule, jamais la page.

## Alternatives écartées

- **Visite guidée en bulles** : vite fermée sans être lue, et fragile sur téléphone.
- **Masquer les réglages selon un « niveau » choisi par l'utilisateur** : une question de plus
  avant même de commencer.

## Conséquences

- Les adresses des onglets (`?onglet=…`) ne changent pas : liens et favoris restent valables.
- Suite prévue : aide ⓘ sur les réglages délicats, écrans vides qui proposent l'action utile,
  réponse de l'assistant aux questions sur Ragoria lui-même, essai avec des débutants.
