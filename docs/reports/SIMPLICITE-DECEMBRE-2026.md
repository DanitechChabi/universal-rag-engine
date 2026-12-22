# Une application pour tout le monde — compte rendu

Date : 22 décembre 2026. Branche `claude/phase-9-assistant`. Demande du porteur du projet : une application facile même
pour une personne qui n'y connaît rien, de meilleurs connecteurs, une IA plus intelligente, une application Windows
complète, une présentation soignée, et la réponse à un problème concret de la vie de tous les jours.

## Le problème choisi : « j'ai reçu un papier, qu'est-ce qu'on me veut ? »

Une facture, une convocation, une mise en demeure : beaucoup de gens ne savent pas ce que le papier demande, avant quand,
ni s'il est honnête. Dans Ragoria, une photo suffit. Il dit en mots simples ce que le papier veut, relève les dates et les
sommes, signale les indices d'arnaque, puis rappelle l'échéance (ADR-0090).

## Fait

| Domaine | Ce qui change | Fiche |
|---|---|---|
| Papiers | photo expliquée simplement, dates à ne pas rater, sommes et signes d'arnaque relevés sans IA | ADR-0090 |
| Interface | accueil en quatre gestes, menu court, dépôt d'un fichier partout, écrans revus un par un | ADR-0091 |
| IA | deuxième lecture quand les passages ne suffisent pas ; réponse générale étiquetée « Vos documents n'en parlent pas » | ADR-0089 |
| IA | « Qui répond à vos questions ? » : en ligne, sur cet ordinateur, ou son propre compte ; le trajet des questions est dessiné | ADR-0094 |
| Connecteurs | boîte mail et Nextcloud : chacun relie ses comptes, visibles de lui seul (l'import de discussions WhatsApp a été retiré le jour même, ADR-0096) | ADR-0092 |
| Windows | dossiers trouvés et relus seuls, clic droit de l'Explorateur, raccourci, rappel du matin, état et réparation, restauration au démarrage | ADR-0095 |
| Windows | l'IA en ligne ne répond plus : celle de l'ordinateur s'installe sous le message d'erreur, puis reprend la question | ADR-0095 |

## Défauts trouvés en chemin et corrigés

| Défaut | Conséquence pour la personne |
|---|---|
| Dans l'application Windows, aucun document ne pouvait être joint, et le glisser-déposer ne marchait pas | fonction annoncée inutilisable |
| Photos de courriers refusées partout | idem, sur téléphone aussi |
| Disque débranché ou partage éteint : Ragoria oubliait les documents (serveur compris) | réponses perdues sans explication |
| Dossiers ajoutés jamais relus automatiquement sur Windows ; dossiers du disque D: refusés | nouveaux papiers introuvables |
| « Sauvegarder maintenant » sans effet sur Windows, aucune sauvegarde régulière | fausse impression de sécurité |
| Arrêt brutal : redémarrage parfois impossible, recherche abîmée jamais reconstruite | application en panne |
| Menu « ⋯ » affiché hors de l'écran quand il s'ouvrait vers le haut | « Modifier » et « Supprimer » inatteignables |
| « Politique enregistrée » affiché avant la réponse du serveur | message faux en cas d'échec |
| Fichier d'essais de la passerelle illisible depuis une fusion (accolade perdue) | 18 essais ne tournaient plus ; ils passent |

## Tests exécutés le 22 décembre

| Suite | Résultat |
|---|---|
| Python, intégration comprise | 729 réussis, 22 ignorés |
| Lanceur Windows, sans droits d'administrateur | 27 réussis |
| Interface : `tsc`, vitest | propre ; 131 réussis |
| Parcours dans un vrai navigateur (Playwright) | 79 réussis |
| Passerelle d'IA, site | 24 et 6 réussis |
| Schéma de la base | réussi |
| Application Windows (Rust) | 4 réussis ; compilation pour Windows réussie |
| Licences des dépendances livrées, application Windows comprise | 100 contrôlées, aucune refusée |

Justesse de l'IA de l'ordinateur : voir [IA-DU-POSTE.md](IA-DU-POSTE.md).

## Essai de bout en bout de l'application

`tools/desktop_smoke.py` vit une journée avec Ragoria, sans rien simuler : lire un dossier aux noms accentués, chercher par
le sens, ouvrir un papier depuis l'Explorateur, retirer puis remettre le disque, sauvegarder, subir un arrêt brutal,
relancer, installer la vraie IA de l'ordinateur, l'interroger, attendre qu'un nouveau papier soit lu tout seul, quitter.
Sous Linux, ses 21 vérifications passent ; l'IA « Légère » a répondu juste aux deux questions, en 2 à 4 secondes.

Les constructions GitHub, bloquées depuis le 12 décembre, ont repris le 22. L'installateur de l'envoi `9f978d8` a été
construit, installé et ouvert sur le Windows de GitHub, avec l'IA en ligne active. La journée complète y est désormais
exécutée à chaque construction, avant la fabrication de l'installateur.

## Ce qui n'est pas encore prouvé

- **Sur le PC d'une personne** : clic droit de l'Explorateur, raccourci clavier, notification du matin et glisser-déposer
  n'ont été ni vus ni essayés sous Windows. La machine de GitHub est un Windows Server, sans personne devant l'écran.
- Boîte mail et Nextcloud : essayés contre de faux serveurs, pas avec de vrais comptes.
- Réglages de Gmail, Yahoo, iCloud, La Poste et Zoho pris dans leurs pages officielles ; ceux d'Orange, Free, SFR, OVH, GMX,
  Hostinger, Infomaniak et Fastmail n'y ont pas été confirmés.
- Adresses « Où trouver ma clé » des services d'IA : à vérifier.
- Outlook.com, Hotmail et Live ne s'ouvrent plus avec un mot de passe : Ragoria l'explique et propose le transfert.

## Restent ouverts

- Sauvegardes de l'application Windows sur le même disque ; fichiers de « Mes documents » non compris.
- Fenêtre et installateur non signés, mises à jour automatiques non configurées.
- Notice de oneTBB (livré avec OpenVINO) à faire relire : voir [LICENCES.md](../LICENCES.md).

## Suite proposée

1. Essayer l'installateur sur un PC Windows 10 et un Windows 11, avec la liste des gestes ci-dessus.
2. Relier une vraie boîte mail et un vrai Nextcloud.
3. Faire essayer « Comprendre un papier » à cinq personnes qui n'ont jamais vu Ragoria, sans les aider.
