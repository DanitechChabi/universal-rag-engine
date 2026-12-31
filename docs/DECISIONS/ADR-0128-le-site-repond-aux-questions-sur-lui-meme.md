# ADR-0128 — Le site répond aux questions qu'on se pose sur lui

- Statut : acceptée
- Date : 31 décembre 2026
- Complète : ADR-0123 (le site se comprend en essayant), ADR-0124 (« Cette page est-elle claire ? »)

## Contexte

Une personne qui arrive avec une question précise (le prix, Mac, « mon patron verra-t-il mes fichiers ? ») devait lire l'accueil
pour la trouver. Ragoria fait justement le contraire avec les documents : on demande, il ouvre la page.

## Décision

1. **Un champ « Posez votre question sur Ragoria »** en tête des questions fréquentes. La réponse arrive avec la phrase du site qui le
   dit ; un geste ouvre la page à cette phrase, surlignée par le navigateur (fragment de texte), ou sur place si elle est sur l'accueil.
2. **Des réponses écrites d'avance** (`site/questions-fr.js`, `questions-en.js`), 48 fiches par langue, retrouvées dans la page par les
   mots de la question, fautes de frappe comprises. Aucun appel à une IA : rien ne part, rien n'est inventé, cela marche hors ligne.
3. **Chaque réponse est tenue par le site** : `site/tests/questions.test.mjs` échoue si la phrase citée n'est plus sur la page.
4. **Quand le site n'en parle pas, il le dit**, et propose d'envoyer la question (même service que l'avis, anonyme) ou d'écrire. Les
   sujets connus pour ne pas être traités (remboursement, traduction…) sont nommés, pour ne pas répondre à côté.
5. La page « introuvable » et l'essai renvoient vers ce champ (`/?demander=…`).

## Alternatives écartées

- **Une vraie IA derrière le champ** : un coût à chaque visite, une réponse que personne n'a relue, et des questions qui partent.
- **Une messagerie instantanée** : elle promet une présence que l'équipe ne peut pas tenir.

## Conséquences

- Une phrase du site changée oblige à revoir la fiche qui la cite ; le test dit laquelle.
- Les questions restées sans réponse arrivent dans les avis, précédées de « Question : ». Ce sont les prochaines fiches à écrire.
