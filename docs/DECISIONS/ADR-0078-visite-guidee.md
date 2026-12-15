# ADR-0078 — Visite guidée qui se termine par une vraie réponse sourcée

- Statut : acceptée
- Date : 15 décembre 2026
- Complète : ADR-0070 (prise en main), carte « Bien démarrer »

## Contexte

Le porteur du projet demande « un outil de prise en main rapide de l'app dans l'application ». Les
visiteurs de la démonstration publique découvrent Ragoria seuls, souvent sur un téléphone. La carte
« Bien démarrer » dit quoi faire, mais ne montre pas où se trouvent les choses à l'écran.

## Décision

1. **Visite guidée sur l'interface réelle** (`components/Tour.tsx`). Chaque étape assombrit l'écran
   autour d'un vrai élément, cerclé d'or : zone de question, modes, pièce jointe, voix, espaces,
   « Mes documents », historique. Une étape dont l'élément n'est pas à l'écran est sautée : droit
   absent, fonction coupée, menu replié sur téléphone. La visite ne montre donc jamais un bouton
   que la personne n'a pas. Commandes : Suivant, Retour, Passer, flèches du clavier, Échap.
   Le dialogue est accessible (`role="dialog"`, focus sur la bulle) et sans animation si le système
   le demande.
2. **Proposée une fois** à la première arrivée sur l'accueil (mémorisée par compte dans le
   navigateur), jamais imposée de nouveau. Elle se relance depuis l'accueil : « Découvrir Ragoria en
   une minute ». Elle ne s'ouvre pas d'elle-même dans un navigateur piloté par les tests.
3. **Touche propre à Ragoria : la visite finit par une preuve, pas par un texte.** La dernière étape
   propose « Résume le document « … » » sur 1 à 3 documents prêts **que la personne a le droit de
   lire** (`GET /api/v1/tour`, mêmes droits que la recherche, `urag_doc_visible`). Elle ne donne aucun
   compte ni aucun signe d'un document hors des droits. Une fois la réponse affichée, la visite
   éclaire le premier numéro de source : « Ce numéro renvoie au passage du document d'où vient la
   phrase ». Le débutant termine sa première minute avec une réponse réelle, tirée de ses propres
   documents, et sait vérifier d'où elle vient. Sans source (réponse insuffisante), la visite
   s'efface seule.

## Conséquences

- Les éléments montrés portent un repère `data-tour` : un écran remanié doit le garder.
- Test Playwright de bout en bout : étapes, retour, propositions, réponse, source éclairée, Échap.
  Le test des droits vérifie qu'un utilisateur sans accès ne reçoit aucune proposition.
