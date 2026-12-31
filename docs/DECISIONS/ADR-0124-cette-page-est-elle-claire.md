# ADR-0124 — « Cette page est-elle claire ? », et une image par métier quand on partage

- Statut : acceptée
- Date : 31 décembre 2026
- Demandée par le porteur du projet (« chercher de nouveaux moyens d'améliorer l'efficacité, la compréhension du site »)
- Complète : ADR-0123 (le site se comprend en essayant), 0102 (stockage en ligne)

## Contexte

On a su que le site n'était pas clair parce qu'une archiviste l'a dit de vive voix. Les autres visiteurs repartent sans rien dire.
Par ailleurs, un lien envoyé sur WhatsApp ou LinkedIn montrait la même image pour tout le monde.

## Décision

1. **Une question en bas des pages qui expliquent le produit** : « Cette page est-elle claire ? », avec « Oui » et « Pas tout à
   fait ». La seconde réponse ouvre un champ : « Quel mot ou quel passage vous a arrêté ? ». C'est la question utile : elle donne
   l'endroit à corriger.
2. **Anonyme.** On garde la page, la réponse, la phrase et le jour, pendant un an. Aucun nom demandé, aucun témoin de connexion.
   Une empreinte de l'adresse IP, renouvelée chaque jour et effacée sous deux jours, sert seulement à arrêter les envois en série
   (12 par connexion et par jour, 400 en tout).
3. **Lecture** : `/api/avis` (tableur, même mot de passe que l'export des visiteurs, fermé tant qu'il n'est pas réglé), ou dans
   Supabase, fiches `avis/fiches/`.
4. **Une image par métier et par langue** pour les liens partagés : la question du métier, la réponse, la page surlignée.
   `tools/site/apercus.py` les fabrique à partir des documents de l'essai ; la page porte une version qui change avec l'image, pour
   que WhatsApp et LinkedIn la relisent.

## Alternatives écartées

- **Un outil de mesure d'audience** : il dit où les gens partent, pas pourquoi, et il suit des personnes. Reste possible plus tard,
  sur décision du porteur du projet.
- **Une note de une à cinq étoiles** : elle ne dit pas quoi corriger.
- **Une fenêtre qui surgit** : elle interrompt la lecture qu'elle prétend améliorer.

## Conséquences

- La page Confidentialité décrit ce qui est gardé, en français et en anglais.
- Sans script, la question n'apparaît pas.
- Stockage en panne : la personne est prévenue que l'envoi n'a pas marché.
