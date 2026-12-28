# ADR-0120 — Lecture des sources : ni perte, ni boucle, ni serveur hostile

- Statut : proposée
- Date : 28 décembre 2026
- Demandée par le porteur du projet : « travaille sur chaque connecteur, sur chaque élément existant dans l'app »
- Complète : ADR-0032 (synchronisation), 0068 (Notion), 0076 (Slack), 0092 et 0096 (comptes personnels), 0095 (dossiers)

## Contexte

Relecture des treize connecteurs, de l'ingestion et du worker. Chaque défaut a d'abord été reproduit par un essai.

## Décision

1. **Une coupure n'est pas un échec.** Réseau, index ou service occupé : le document reste « en attente » et la tâche est reprise.
   Au dernier essai, il est déclaré en échec avec sa raison, au lieu de rester « en cours » pour toujours.
2. **Une tâche longue donne signe de vie** toutes les minutes (six heures au plus). Une tâche dont tous les essais ont fait
   planter le worker n'est plus reprise sans fin.
3. **Chaque organisation à son tour** : une grosse première lecture ne bloque plus les autres.
4. **Droits et version changés ensemble** : les clés d'accès vont dans l'index même si le contenu est aussi à relire.
5. **Réglages changés pendant une lecture** : elle est refaite aussitôt. Des droits retirés à un espace n'attendent plus le
   contrôle du lendemain.
6. **Mémoire de parcours** (`urag_connectors_base.memoire`) pour Notion et Slack : le texte composé pendant le parcours sert à
   l'indexation. En mémoire vive seulement, 64 Mo, deux heures, rendu si la version demandée est exactement la même et si la
   source a la même configuration et les mêmes identifiants.
7. **Réponses plafonnées** pour un serveur choisi par une personne (Nextcloud, WebDAV) ; XML en UTF-16 et UTF-32 refusé.
8. **Adresses internes déguisées** (NAT64, 6to4, Teredo, IPv4 écrite en IPv6) refusées comme les autres.
9. **Limite atteinte** (nombre de documents, profondeur) : dite sur la source, plus jamais passée sous silence.

## Alternatives écartées

- **Relire un seul fil Slack ou une seule page Notion** : un bloc synchronisé Notion dépend des autres pages, et la version
  indexée pourrait différer de celle annoncée par la liste.
- **Garder les textes sur le disque** : une copie de plus à protéger et à effacer.

## Conséquences et limites

- Après un redémarrage du worker, Notion et Slack sont reparcourus une fois.
- Microsoft 365 : un changement de droits sur un dossier n'apparaît pas toujours dans le journal de Microsoft ; le contrôle
  complet quotidien le rattrape.
- Vues publiées de Google Drive (`view`) : elles n'ouvrent plus le document dans Ragoria.
