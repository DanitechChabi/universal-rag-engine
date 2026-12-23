# ADR-0113 — Une adresse suffit : reconnaître le logiciel, puis ne demander que ce qui manque

- Statut : acceptée
- Date : 23 décembre 2026
- Demandée par le porteur du projet : « Il faut que tout marche, que chaque connexion M-Files, Alfresco, etc. marche en un clic »
- Complète : ADR-0071 et 0096 (connexions par lien), 0085 (M-Files), 0092 (Nextcloud)

## Contexte

Relier une GED demandait de savoir ce que presque personne ne sait : le nom exact du logiciel, son port, l'adresse de son API,
l'identifiant du coffre (un GUID). Alfresco, très répandu, n'avait pas de connecteur. Et une fois la source reliée, l'administrateur
devait encore confirmer chaque collègue un par un avant que quelqu'un voie un document.

Une GED installée dans l'entreprise n'a pas de page « Autoriser cette application » commune à toutes, contrairement à Dropbox ou
Outlook. Un seul clic, sans compte, n'y est donc pas possible honnêtement. Ce qui est possible : une adresse, un compte, un bouton.

## Décision

1. **Un seul champ : « Collez l'adresse que vous ouvrez tous les jours ».** Celle du navigateur, telle quelle, avec tout ce qui la
   suit. Le même champ accepte une adresse mail et un chemin de dossier.
2. **Le logiciel se présente lui-même.** Ragoria interroge les trois logiciels possibles en même temps, sans compte :
   Alfresco (`/service/api/server`), Nextcloud (`/status.php`), M-Files (`QueryVersion`). Il affiche le nom et la version, et
   ne demande que ce qui manque. Les services en ligne sont reconnus à leur domaine et mènent à leur bouton.
3. **M-Files : plus de GUID.** Une session sur le serveur, puis la liste officielle des coffres du compte (`GetVaults`). Un seul
   coffre : il est pris. Plusieurs : on choisit un nom.
4. **Alfresco : connecteur complet**, en lecture seule, par l'API REST publique v1. Il ne dépend pas de son moteur de recherche,
   souvent absent ou en retard. Ce que chaque rôle ouvre a été mesuré sur de vrais serveurs, compte par compte. Un rôle inconnu
   n'ouvre rien.
5. **La personne qui relie voit tout de suite un résultat.** Elle a donné le mot de passe du compte : ce qu'il lit, elle peut déjà
   le lire. Son identité est reliée aussitôt, si elle garde la case cochée. Jamais une identité déjà confirmée pour quelqu'un
   d'autre.
6. **Les collègues se confirment ensemble.** Ragoria montre les personnes reconnues par leur adresse ou leur identifiant.
   L'administrateur décoche les erreurs et confirme en une fois. Avant ce geste, elles ne voient rien.
7. **Une réponse utile quand cela échoue.** Adresse inconnue, serveur injoignable, ou adresse du réseau interne tapée sur un Ragoria
   en ligne : chaque cas a sa phrase et sa suite.

## Sécurité

- Réservé aux administrateurs documentaires (à l'administrateur de l'organisation sur la démonstration), essais limités par
  personne, adresse de métadonnées d'un hébergeur refusée.
- Un mot de passe ne part sans chiffrement que vers le réseau interne, et l'écran le dit. Il est essayé avant d'être gardé, puis
  chiffré, jamais renvoyé.
- Alfresco donne le même ticket à toutes les fenêtres d'une personne : Ragoria ne le supprime jamais, sinon il la déconnecterait de
  son propre Alfresco.
- Nextcloud : le mot de passe d'application reçu est rendu (révoqué) quand la source est retirée.

## Alternatives écartées

- **Un assistant par logiciel**, avec port, API et coffre : c'est ce qui bloquait.
- **Confirmer tout seul les collègues qui ont la même adresse** : dans beaucoup de GED, chacun modifie sa propre adresse. Quelqu'un
  pourrait prendre celle d'un directeur. La confirmation reste un geste humain, mais un seul pour tous.
- **Lire les droits d'Alfresco par son moteur de recherche** : plus rapide, mais faux dès que l'index est absent ou en retard.
- **Membres des groupes par l'API v1** : sur un vrai serveur sans index, elle répond « aucun membre ». Remplacée par
  `/service/api/groups/{nom}/children`.

## Conséquences

- Migration 0039 : type `alfresco`, relecture toutes les 30 minutes.
- Un compte Alfresco ordinaire ne reçoit pas les droits des documents. Avec lui, seule la personne qui relie voit les documents ;
  l'écran recommande un compte administrateur.
- Un Ragoria en ligne ne joint pas une GED qui n'existe que sur le réseau de l'entreprise. Il faut alors l'application Windows ou un
  Ragoria installé sur ce réseau.
- M-Files reste **à valider sur un vrai coffre** : la reconnaissance a été vérifiée sur un serveur M-Files Cloud public, la lecture
  seulement contre un faux serveur.
- `tests/integration/test_vrais_serveurs.py` rejoue les parcours contre un vrai Alfresco, Nextcloud ou serveur de messagerie.
