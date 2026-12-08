# ADR-0043 — « Pour aller plus loin » : suggestions tirées des documents cités, sans appel au modèle

- Statut : **acceptée** (8 décembre 2026, demande du porteur du projet : rapprocher l'assistant
  des usages d'un assistant comme Claude)
- S'appuie sur : ADR-0030 (analyses multi-documents), ADR-0041 (filtre `document_ids`)

## Contexte

Les assistants grand public proposent des « questions de suite » sous chaque réponse, en général
rédigées par le modèle lui-même. Dans Ragoria, cela voudrait dire :

- un appel supplémentaire au modèle après chaque réponse (délai, consommation, et, avec une IA
  externe, un nouvel envoi de la question et de la réponse hors de l'organisation) ;
- des questions inventées qui peuvent porter sur ce que les documents ne contiennent pas, et
  mener à « les documents ne permettent pas de répondre ».

## Décision

1. **Aucun appel au modèle** : les suggestions sont construites dans l'interface à partir des
   **documents cités par la réponse** (titrés et accessibles, dans l'ordre des citations, 5 au
   plus — la limite du filtre `document_ids`).
2. **Elles reprennent les analyses existantes** (§8.5) : comparer (si plusieurs documents),
   synthèse, extraction des dates, montants et parties, chronologie. Deux ou trois au plus ;
   l'analyse qui vient d'être faite n'est pas reproposée.
3. **Un clic pose la question avec l'analyse choisie et le filtre `document_ids`** sur ces
   documents : le même chemin que la pièce jointe (ADR-0041), donc les droits sont revérifiés par la
   recherche (filtre restrictif, jamais élargissant) et la liste est enregistrée avec la question
   (migration 0020). Les documents visés s'affichent dans la bulle de l'utilisateur.
4. Rien ne s'affiche après une réponse sans source, « insuffisante », arrêtée ou en erreur.

## Alternatives écartées

- **Questions rédigées par le modèle** : coût et délai à chaque réponse, données envoyées une
  seconde fois à l'externe, risque de questions hors des documents.
- **Suggestions calculées par le serveur** : aucune information de plus que les citations déjà
  reçues par l'interface ; une route de plus sans bénéfice.

## Conséquences

- Instantané, gratuit, identique en local et avec l'IA externe ; testé par Vitest
  (`suggestions.test.ts`) et Playwright (« Pour aller plus loin »).
- Les suggestions sont génériques (type d'analyse + documents), pas propres au contenu. Une
  version rédigée par le modèle pourra s'ajouter plus tard, désactivable, si le besoin est confirmé.
