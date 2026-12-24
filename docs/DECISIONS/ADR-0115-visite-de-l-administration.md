# ADR-0115 — Visite de l'administration : les vrais écrans, une entreprise fictive, aucun appel au serveur

- Statut : acceptée
- Date : 24 décembre 2026
- Demandée par le porteur du projet, pour une personne qui essaie Ragoria : « Qu'elle ait accès à l'administration, mais ne pourra
  rien modifier de concret, juste pour voir »
- Complète : ADR-0047 (démonstration publique), 0106 (documents des visiteurs)

## Contexte

Un visiteur de la démonstration a un compte simple. Il pose des questions, mais ne voit rien de ce qui décide un responsable :
relier une GED, rapprocher les comptes, ouvrir un espace, relire le journal.

Lui ouvrir la vraie administration, même en lecture seule, montrerait les autres visiteurs, le journal, les titres de documents
privés et les réglages du serveur. Un rôle « lecture seule » demanderait aussi de revoir chaque adresse de l'API, et chaque oubli
serait une fuite.

## Décision

1. **Une adresse à part, `/visite`.** Les écrans sont ceux de l'application, sans copie ni capture. À cette adresse, toutes les
   lectures sont servies par un fichier de l'interface (`visite-donnees.ts`) qui décrit une entreprise inventée : huit personnes,
   quatre sources, une centaine de documents.
2. **Rien ne part vers le serveur, par construction.** Tous les appels de l'interface passent par une seule fonction, `raw()`. En
   visite, elle répond sur place. Une adresse inconnue est refusée, elle n'est pas demandée au serveur. Une modification est retenue
   avec le message « Visite : rien n'a été enregistré ». Les liens directs (ouvrir un document, exporter) et les sorties vers un
   autre service sont retenus aussi.
3. **Aucun droit n'est ajouté.** Le compte du visiteur reste un compte simple. L'API lui refuse l'administration comme avant.
4. **On sait toujours où l'on est.** Une barre le rappelle, dit en une phrase à quoi sert l'écran, et mène au suivant dans l'ordre
   où l'on met Ragoria en place. La sortie est toujours là. On entre et on sort par un vrai lien : la page est rechargée, la visite et
   la session n'ont rien en commun.
5. **L'entrée** est dans le menu des comptes de la démonstration, « Visiter l'administration ». Chaque fonction grisée y mène aussi.

La touche propre à Ragoria : ailleurs, on montre d'ordinaire une vidéo, des captures ou un bac à sable partagé que d'autres ont
modifié. Ici, la personne manipule les vrais écrans, chez une entreprise qui se tient d'un écran à l'autre, et ne peut rien abîmer.

## Cohérence de l'entreprise fictive

- Les totaux se recoupent : tableau de bord, connecteurs, documents, état de Ragoria. Un test le vérifie.
- Les dates suivent le jour de la visite, en heures de bureau.
- Les adresses utilisent `exemple.test` et `192.0.2.0/24`, réservés aux exemples. Aucun nom de client, aucune clé.

## Alternatives écartées

- **Rôle « lecture seule » sur le vrai serveur** : montrerait des données d'autres personnes, et un oubli suffirait à en montrer plus.
- **Seconde installation remplie de faux documents** : un serveur de plus à payer et à remettre en état après chaque visiteur.
- **Vidéo ou captures** : on regarde, on n'essaie pas, et elles vieillissent à chaque version.

## Conséquences

- Un écran d'administration qui lit une nouvelle adresse de l'API doit avoir sa réponse dans `visite-donnees.ts`. Le parcours
  automatique de la visite échoue sinon.
- `/visite` répond aussi sur une installation d'entreprise. Rien n'y mène, et l'écran ne montre que l'entreprise fictive.
- Une question ne peut pas être posée dans la visite : l'assistant est essayé pour de bon, avec le compte.

## Refus venus du réseau

Un relais (pare-feu, hébergeur) peut refuser une demande avant qu'elle n'atteigne Ragoria. L'écran affichait alors « Vous n'avez pas
accès à cette page », ce qui est faux. Ragoria motive toujours ses propres refus : un refus 403 sans motif vient donc d'ailleurs. La
demande est retentée une fois ; si le refus persiste, le message dit que le réseau a refusé.
