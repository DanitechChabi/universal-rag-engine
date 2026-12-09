# ADR-0055 — Aide sur Ragoria intégrée à l'assistant

- Statut : **acceptée** (9 décembre 2026, essai du porteur du projet : « Comment utiliser
  ragoria » → « Les documents disponibles ne permettent pas de répondre… »)
- Références : ADR-0054 (prise en main), principe « rien d'inventé » (réponses tirées des
  documents seulement)

## Contexte

L'assistant ne répond qu'à partir des documents de l'organisation. Une question sur
l'application elle-même (« comment ajouter un utilisateur ? ») reçoit donc, à juste titre, un
refus. Pour un débutant, c'est une impasse.

## Décision

1. Des **fiches d'aide rédigées** (`apps/web/src/help.ts`) : une quinzaine, chacune avec ses
   étapes et, s'il y a lieu, un bouton vers l'écran concerné.
2. Quand la question porte sur Ragoria (son nom, ou une tournure « comment… » sur un objet de
   l'application), les fiches les plus proches s'affichent **sous** la réponse, marquées « Aide
   Ragoria · rédigée par l'équipe, pas par l'IA ». La réponse tirée des documents reste
   inchangée.
3. Les fiches d'administration ne sont montrées qu'aux rôles qui peuvent ouvrir ces écrans.
4. Tout se passe dans le navigateur : rien n'est envoyé, ni à l'IA ni au serveur.

## Alternatives écartées

- **Laisser l'IA répondre de mémoire** : contraire au principe « rien d'inventé », et elle ne
  connaît pas les écrans de Ragoria.
- **Indexer le guide comme un document de chaque organisation** : il apparaîtrait dans les
  recherches métier, les droits et les statistiques ; plus lourd pour un gain faible.

## Conséquences

- Les fiches doivent suivre l'interface : tout renommage d'écran se reporte dans `help.ts`
  (tests vitest et Playwright).
