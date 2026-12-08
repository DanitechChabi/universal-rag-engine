# ADR-0041 — Joindre un document à une question

- Statut : **acceptée** (8 décembre 2026, demande du porteur du projet : rapprocher l'assistant
  des usages d'un assistant comme Claude)
- Complète : ADR-0006 (droits, fermé par défaut), ADR-0038 (« Mes documents »)

## Contexte

Dans un assistant conversationnel, on joint un fichier et on pose sa question sur ce fichier :
« résume ce contrat », « quelles sont les échéances de ce document ? ». Dans Ragoria, la question
cherchait toujours dans tous les documents accessibles : un document déposé dans « Mes documents »
se retrouvait mêlé aux autres, et la réponse pouvait citer un document voisin.

## Décision

1. **Trombone dans la zone de saisie** (et glisser-déposer) : le fichier est déposé dans
   « Mes documents » (ADR-0038 : privé, plafonné, formats contrôlés, même chemin d'indexation).
   Aucun nouveau stockage, aucune nouvelle table. Un fichier de même nom déjà déposé est réutilisé.
2. **La question ne cherche que dans les documents joints** : nouveau filtre `document_ids`
   (5 au plus) de la recherche hybride (vecteurs et plein texte). C'est un filtre **restrictif** :
   il s'ajoute aux droits (`access_keys`, `deny_keys`) sans jamais les remplacer ; joindre
   l'identifiant d'un document interdit ne donne rien.
3. **Envoi bloqué tant que le document n'est pas lu** : l'interface affiche « envoi… »,
   « lecture… », « joint » ou « échec » (avec la raison) et n'envoie la question qu'une fois le
   document indexé.
4. **Comportement du moteur avec une pièce jointe** : pas de réponse « conversation ordinaire »
   (« merci, résume-le » vise le document) ; davantage de passages transmis au modèle (même nombre
   que les analyses multi-documents), pour qu'une synthèse couvre le document.
5. La pièce jointe reste attachée pour les questions suivantes de la conversation, jusqu'à ce que
   l'utilisateur la retire ; elle reste dans « Mes documents » (il la supprime là, s'il le souhaite).
6. **Gardée avec la question** (`messages.attached_documents`, migration 0020, 5 au plus) : la
   conversation rouverte depuis l'historique affiche les documents joints et les rejoint à la
   question suivante. Les droits sont revérifiés à la lecture : un document devenu inaccessible
   n'est plus nommé ni rejoint.

## Alternatives écartées

- **Envoyer le texte du fichier directement au modèle** (sans indexation) : contournerait les
  contrôles de format et de taille, la détection des consignes cachées dans les documents et le
  choix local/externe des extraits ; les citations ne seraient plus vérifiables.
- **Stockage temporaire propre à la conversation** : nouvelle table, nouvelle purge, nouveaux droits ;
  « Mes documents » couvre déjà le besoin.

## Conséquences

- Nécessite que « Mes documents » soit ouvert par l'administrateur ; sinon le trombone n'apparaît pas.
- La pièce jointe compte dans le plafond de « Mes documents ».
- Tests : `test_phase8::test_37` (filtre, droits, plafond de 5), parcours Playwright « pièce jointe ».
