# ADR-0087 — Aperçu des productions dans l'application

- Statut : proposée
- Date : 21 décembre 2026
- Complète : ADR-0086 (productions)

## Contexte

Le porteur du projet, qui travaille depuis son téléphone, a demandé (21 décembre 2026) de voir les
productions directement dans l'application : le classeur, la présentation, la page web, le code et le
texte rédigé, sans télécharger ni ouvrir une autre application.

## Décision

1. **Bouton « Aperçu »** sous chaque production, à côté des téléchargements. Il ouvre un panneau (feuille
   du bas sur téléphone) qui montre le contenu sous la forme du fichier : quadrillage d'Excel (lettres de
   colonnes, numéros de lignes, nombres alignés à droite, ligne de total), diapositives 16:9 aux couleurs
   du fichier PowerPoint (tailles proportionnelles à la largeur de l'écran), page web, code numéroté ligne
   par ligne avec copie, texte rédigé présenté comme une page.
2. **Le serveur envoie des données, jamais du HTML** : `GET /conversations/{id}/messages/{mid}/apercu
   [?vue=classeur|diapositives|page|code|document]` reprend exactement la fabrication du fichier
   (`urag_api.livrables.preview`) ; l'écran les affiche avec React, qui échappe tout. Mêmes droits que
   le fichier (`conversation_view`, 409 `message.masked`, 404) ; audit `conversation.preview` ;
   `Cache-Control: no-store`.
3. **La page web est la seule servie telle quelle**, dans un cadre isolé : `…/fichier?format=html&apercu=1`
   (ou `html-relecture`) répond `inline` avec `Content-Security-Policy: default-src 'none'; style-src
   'unsafe-inline'; img-src data:; frame-ancestors 'self'; sandbox`, et le cadre porte `sandbox=""` :
   aucun script, aucun formulaire, aucune requête, origine opaque. La version « à publier » s'ouvre en
   premier ; la version de relecture est à un toucher.
4. **Touche propre à Ragoria : toucher, c'est vérifier.** Une valeur du classeur tirée d'un document porte
   un coin doré (comme une cellule commentée dans Excel) ; la toucher, ou toucher le pied d'une
   diapositive ou un renvoi du texte, affiche en bas du panneau l'extrait exact, le document, la page et
   la date de modification. La fiche de traçabilité du fichier est repliée sous l'aperçu.
5. **Contrat partagé** : `apps/web/src/components/productionPreview.fixture.json` est vérifié des deux
   côtés (test du serveur `test_apercu_conforme_a_l_ecran`, tests de l'écran).

## Conséquences

- Aucune migration, aucune dépendance nouvelle ; aucun fichier stocké.
- Pas d'aperçu des fichiers produits par l'API publique (elle n'en produit pas encore).
- Rendu vérifié par les tests de l'écran (jsdom) ; pas encore dans un vrai navigateur ici (aucun
  navigateur installable dans l'environnement de développement).
