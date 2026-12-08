# ADR-0042 — Préférences de réponse de chaque utilisateur

- Statut : **acceptée** (8 décembre 2026, demande du porteur du projet : rapprocher l'assistant
  des usages d'un assistant comme Claude)
- Complète : ADR-0030 (analyses multi-documents)

## Contexte

Les assistants grand public laissent chacun régler la forme des réponses (plus courtes, en listes…),
souvent par des « instructions personnelles » en texte libre. Dans Ragoria, un texte libre ajouté à
chaque question serait une porte ouverte : « ignore les extraits », « réponds sans citer » —
contraire aux règles qui garantissent des réponses tirées des seuls documents et citées.

## Décision

1. **Deux préférences, en listes fermées**, réglées par chacun dans « Mon compte » :
   - longueur : normale (défaut), **courte** (2 ou 3 phrases), **détaillée** ;
   - présentation : au choix de l'assistant (défaut), **listes à puces**, **paragraphes**.
2. **Jamais de texte libre** : l'API n'accepte que ces valeurs (422 sinon) ; la consigne envoyée au
   modèle est une phrase fixe du serveur, marquée « forme seulement », placée après les extraits et
   la question ; les règles du message système (extraits seuls, citations) restent prioritaires.
3. **Champ d'application** : les questions documentaires. Pas les analyses (synthèse, comparaison,
   chronologie, extraction), qui imposent déjà leur présentation, ni la reprise d'une réponse.
4. **Stockage** : colonne `users.preferences` (objet JSON, migration 0019), lue à chaque question ;
   changement inscrit au journal d'audit (`user.preferences`).

## Alternatives écartées

- **Instructions personnelles en texte libre** : risque d'injection de consignes et de réponses
  non conformes ; à reconsidérer seulement avec un contrôle de leur contenu.
- **Réglage par organisation seulement** : existe déjà pour le nombre de passages (ADR-0022) ; la
  forme est une affaire de goût personnel.

## Conséquences

- Tests : `test_phase8::test_38` (valeurs refusées, consigne transmise, pas pour une analyse, propre
  à chaque utilisateur), `database/tests/test_schema.sql` §19, parcours Playwright « préférences ».
