# ADR-0131 — Premiers pas sans obstacle : des mots d'archiviste, une leçon au bon moment, un téléchargement qui tient

- Statut : acceptée
- Date : 1er janvier 2027
- Complète : ADR-0078 (visite guidée), 0112 (ouverture), 0129 (première visite : un document déjà ouvert), 0130 (page « Installer »)

## Contexte

Une archiviste a écrit qu'elle ne comprenait rien à l'application. Relue avec ses yeux, l'application avait trois obstacles :

- **Le mot « indexé ».** Pour un archiviste, indexer, c'est choisir les mots-clés d'un document. Ragoria l'employait pour dire qu'il
  l'avait lu : un document « Indexé » semblait décrit, alors qu'il ne l'était pas.
- **Une visite en huit étapes posée sur le premier écran.** À la première ouverture sous Windows, elle cachait la seule chose à
  faire : « Où sont vos papiers ? ».
- **Le premier lancement.** 1,3 Go à télécharger, le nom technique des fichiers à l'écran, et un message d'échec à la première
  coupure de la connexion.

## Décision

1. **« Lu » remplace « indexé » partout** : Lu ; Lu, à vérifier ; Lecture en cours ; Relire ; Retirer de Ragoria ; Dossiers à lire.
2. **Sous une réponse : « C'est écrit dans contrat_bail, page 2 ».** Avant : « Ancrée dans 1 document ». La page se lit sans rien ouvrir.
3. **Le choix de l'espace se lit** : « Tous mes documents », au lieu de « Dans ».
4. **La visite ne s'impose plus.** L'accueil dit déjà quoi faire (ADR-0129). Après la première réponse, une seule bulle, sans
   assombrir l'écran ni prendre le clavier, montre le numéro qui ouvre la preuve. Toucher le numéro la fait partir. La visite
   complète reste à un clic en bas de l'accueil.
5. **Le premier téléchargement tient tout seul.** Il reprend de lui-même après une coupure, sans redemander un octet déjà reçu, tant
   que des octets arrivent, puis environ huit minutes sans progrès. L'écran dit « 540 Mo sur 1,3 Go, encore 12 minutes », ou
   « Connexion perdue : Ragoria réessaie tout seul ». Même chose pour l'IA de l'ordinateur ; « Annuler » répond tout de suite.
6. Les phrases de l'écran de connexion et du bas de l'accueil reprennent celles du site. L'une d'elles était devenue fausse : l'IA
   en ligne, et non l'IA locale, est active au départ depuis l'ADR-0035.
7. **Le premier écran relu sous Windows, sur une vraie installation.** Il disait « les documents de Mon espace » : à une personne
   seule sur son ordinateur, il dit maintenant « vos documents ». Le champ « Rechercher dans l'historique » attend la première
   conversation pour apparaître. Le menu dit « Agents IA » : dans une administration, les agents sont des gens.

## Alternatives écartées

- **Expliquer « indexé » dans une bulle d'aide** : un mot qu'il faut expliquer à chaque écran est un mot à changer.
- **Raccourcir la visite à trois étapes** : elle cacherait encore l'écran avant que la personne ait rien vu.
- **Réessayer sans fin** : au-delà de quelques minutes sans un octet, la cause n'est plus une coupure ; la personne doit le savoir.

## Conséquences

- Les statuts gardent leur nom technique dans l'API et la base (`indexed`, `indexed_with_warning`) : aucun client de l'API ne change.
- Le journal technique et la documentation du développeur continuent de parler d'indexation.
- Un nouveau texte de l'interface emploie « lire », jamais « indexer » : `apps/web/src/vocabulaire.test.ts` le vérifie.
