# ADR-0058 — Mode « Discussion » : une IA conversationnelle

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « je veux une IA
  conversationnelle, pas un mode vocal simplement, une IA conversationnelle avec qui on peut
  discuter » ; option retenue : un mode « Discussion » à côté du mode « Question »)
- Références : §8.3 (citations), ADR-0030 (types d'analyse), ADR-0036 (conversation vocale),
  ADR-0055 (aide intégrée), ADR-0056 (recherche web)

## Contexte

Ragoria ne répondait qu'à partir des documents : « cc » ou « crée-moi une page CSS » recevaient
« les documents ne permettent pas de répondre », et la conversation vocale ne faisait que poser
des questions documentaires. Les utilisateurs veulent aussi un interlocuteur : échanger, rédiger,
expliquer, coder, réfléchir, en gardant le fil.

## Décision

1. **Nouveau mode « Discussion »** dans le choix du type (`task = "discussion"`). Le mode
   **Question** reste strict et inchangé : réponse tirée uniquement des documents, citée.
2. **Conversation suivie** : les 12 derniers messages de la conversation sont transmis au modèle
   (renvois [n] retirés), avec le prénom de l'utilisateur, le nom de l'organisation et ses
   préférences de forme.
3. **Documents** : les extraits visibles de l'utilisateur (droits recalculés, extraits suspects
   écartés) sont proposés **seulement s'ils partagent au moins deux mots significatifs avec le
   message** (un seul pour un message très court) : une simple proximité de sens ramène toujours
   quelque chose, et rien ne part vers le modèle sans raison. Avec un document joint, la recherche
   est limitée à ce document. Si la politique interdit d'envoyer des documents au modèle choisi, la
   discussion continue **sans extraits** (jamais d'élargissement).
4. **Honnêteté de la réponse** : les renvois [n] sont vérifiés (un numéro inexistant est retiré) ;
   pas d'attribution automatique ; une note sous la réponse dit qu'elle est générale, ou que seuls
   les passages suivis d'un renvoi viennent des documents ; le texte sous la saisie le rappelle.
5. **Code** : les blocs ``` sont conservés intacts par le serveur et affichés comme du **texte
   brut** (jamais interprété), avec la langue et un bouton « Copier ». Hors code, les règles de
   sécurité du rendu restent les mêmes (ni lien, ni image, ni HTML actif).
6. **Conversation vocale** : elle utilise désormais le mode Discussion.
7. **Traçage** : `ai.discussion` (nombre d'extraits proposés ; texte du message seulement si le
   réglage de l'organisation l'autorise), appels externes et consommation comme pour une question.
8. Pas de recherche web en Discussion pour l'instant (elle reste propre au mode Question).

## Alternatives écartées

- **Discussion partout** (plus de mode strict) : on perdait la garantie « tiré uniquement de vos
  documents », essentielle pour un usage juridique ou administratif.
- **Discussion par défaut** : écarté par le porteur du projet ; le mode Question reste le point de
  départ.
- **Envoyer systématiquement les meilleurs extraits** : fuite inutile de contenu vers le modèle et
  réponses polluées par des documents hors sujet.

## Conséquences

- Le modèle peut affirmer des faits généraux inexacts : c'est signalé à l'utilisateur à chaque
  réponse, et le mode Question reste disponible pour une réponse prouvée.
- Une discussion consomme le quota de l'IA en ligne comme une question.
- Tests : `tests/integration/test_discussion.py` (code intact, historique, extraits cités et renvoi
  inventé retiré, droits, mode Question strict, traçage) ; Vitest (bloc de code non interprété) ;
  Playwright (choix du mode, envoi, rendu, copie, note).
