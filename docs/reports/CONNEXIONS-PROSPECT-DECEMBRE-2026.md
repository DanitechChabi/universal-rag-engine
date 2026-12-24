# Compte rendu : connexions prêtes pour un essai chez un prospect

24 décembre 2026. Décisions : [ADR-0113](../DECISIONS/ADR-0113-une-adresse-suffit.md) et
[ADR-0114](../DECISIONS/ADR-0114-certificats-d-entreprise.md). Fiche à suivre le jour même :
[ESSAI-CHEZ-UN-PROSPECT.md](../ESSAI-CHEZ-UN-PROSPECT.md).

## Fonctions réalisées

- **Une adresse suffit.** On colle l'adresse ouverte tous les jours ; Ragoria reconnaît Alfresco, Nextcloud ou M-Files, donne la version
  et ne demande que ce qui manque.
- **Connecteur Alfresco**, avec les droits de chaque personne ([détail](ALFRESCO.md)).
- **Certificats d'entreprise.** Sous Windows, les autorités installées sur l'ordinateur sont reprises. Ailleurs, le certificat est montré,
  et lui seul est accepté, à cette seule adresse. S'il change, la lecture s'arrête.
- **Lecture interrompue.** La source passe en « Interrompue », la cause est écrite sous son nom, et la lecture repart dès qu'une
  personne le demande.
- **Images sans texte.** Un logo ou une photo d'une source reliée est classé « Exclu » et ne compte plus comme une erreur.

## Essais exécutés

| Essai | Résultat |
|---|---|
| Suites Python (unitaires et intégration) | 1 246 réussis, 0 échec |
| Parcours dans le navigateur | 93 sur 93 |
| Interface, site, partage, passerelle | 202, 50 et 54 réussis, 0 échec |
| Application Windows, sur une vraie machine Windows de GitHub | 22 vérifications sur 22 ; 413 autorités de Windows reprises en plus des 113 publiques |
| **Vrai Alfresco 26.3.0** et **vrai Alfresco 7.4.2** (Community) | 36 documents, 5 personnes : 161 ouvertures permises, aucun écart de droits |
| Les deux mêmes, derrière un certificat d'entreprise | certificat montré, accepté, 36 documents lus |
| **Vrai Nextcloud 31**, accord donné dans sa page | relié, documents lus et retrouvés |
| Le même, derrière un certificat d'entreprise | refusé sans accord ; avec accord, dossiers et fichiers listés (pas de lecture complète) |
| **Vraie messagerie** (Dovecot, IMAP chiffré) | reliée, messages lus et retrouvés |
| M-Files, faux serveur, quatre sortes de certificats | refusé sans accord, lu avec accord |

## Anomalies trouvées et corrigées

- Modifier une source Nextcloud faisait perdre l'accord donné dans Nextcloud.
- Après un échec, redemander la lecture attendait le prochain essai automatique.
- Le résultat de la toute première connexion s'affichait sous le catalogue, hors de l'écran.
- La cause d'une lecture interrompue n'était écrite que dans le journal du serveur.

## Limites

- **M-Files** : la reconnaissance a été essayée sur un vrai serveur ; la lecture, seulement contre un faux serveur écrit d'après la
  documentation officielle. Il faut un vrai coffre. Un certificat M-Files expiré reste refusé, même accepté à l'écran.
- **Alfresco Enterprise** et les versions 5.2 à 7.3 n'ont pas été essayées.
- **Google, Microsoft, Dropbox, Notion, Slack** : une déclaration par service reste à faire par Archivexa
  ([CONNEXIONS-EN-UN-CLIC.md](../CONNEXIONS-EN-UN-CLIC.md)). Tant qu'elle manque, le bouton en un clic n'apparaît pas.
- L'installateur Windows n'est pas signé : Windows affiche un avertissement au premier lancement.

## Publication

- Application Windows **0.4.0** : dépôt public de téléchargement, empreinte vérifiée après mise en ligne.
- Serveur de démonstration et site : à jour.

## Suite

Relier un vrai coffre M-Files, puis faire les déclarations Google et Microsoft.
