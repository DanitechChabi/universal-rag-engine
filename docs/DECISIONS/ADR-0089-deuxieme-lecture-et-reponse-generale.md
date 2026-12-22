# ADR-0089 — Deuxième lecture, et réponse générale signalée

- Statut : proposée
- Date : 22 décembre 2026
- Complète : ADR-0035 (IA en ligne), ADR-0072 (qualité des réponses)

## Contexte

Le porteur du projet juge l'IA « pas suffisamment intelligente ». Deux causes ont été relevées :

1. la réponse n'était rédigée qu'une fois, à partir des premiers passages trouvés : si la phrase utile se
   trouvait juste avant ou juste après le passage, l'assistant répondait « les documents n'en parlent pas » ;
2. une question sans rapport avec les documents (« quelle est la capitale du Bénin ? ») recevait un refus,
   ce qui, pour une personne qui découvre l'outil, passe pour une panne.

## Décision

1. **Documents joints lus en entier** quand ils tiennent dans la fenêtre du modèle (`Retriever.whole`), au
   lieu d'extraits choisis.
2. **Deuxième lecture** : si le premier essai conclut que les passages ne suffisent pas, l'assistant relit
   les passages voisins (`Retriever.around`) et élargit la recherche, une seule fois. L'écran le dit
   (« Je relis de plus près »).
3. **Réponse générale signalée** : si les documents n'en parlent toujours pas, le modèle peut répondre avec
   ses connaissances. La réponse porte alors en tête « Vos documents n'en parlent pas » ; elle n'a aucune
   citation, reste marquée `insufficient` et ne compte jamais comme une réponse sourcée. L'étiquette est
   posée par le serveur, pas par le modèle.
4. **Réglage** « Répondre aussi avec ses connaissances générales » (Administration, Intelligence
   artificielle), activé par défaut, coupé pour l'API publique.

## Changement de comportement à connaître

Jusqu'ici, sans passage autorisé, le modèle n'était pas appelé du tout. Désormais il peut recevoir **la
question seule**. Aucun extrait, titre ni nom de document ne part (`test_08_sans_passage_autorise_aucun_
extrait_ne_part`). Réglage coupé, le comportement d'origine revient : le modèle n'est pas appelé.

## Alternatives écartées

- Laisser le modèle mêler ses connaissances et les documents dans une même réponse : on ne saurait plus ce
  qui est vérifiable.
- Relire autant de fois qu'il faut : temps et coût imprévisibles, gain faible après la deuxième lecture.

## Conséquences

- Aucune migration. Un appel de plus au modèle quand le premier échoue.
- La mesure de recherche (40 questions du corpus d'évaluation) trouve le bon document pour les 37 questions
  qui ont une réponse ; elle ne mesure pas la qualité des réponses, faute de modèle ici.
