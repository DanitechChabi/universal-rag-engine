# ADR-0101 — Partage d'un site par un lien : hébergé chez Archivexa, illisible pour Archivexa

- Statut : acceptée
- Date : 22 décembre 2026
- Complète : ADR-0035 (passerelle Archivexa), ADR-0086 à 0088 (productions), ADR-0100 (atelier de code)

## Contexte

Demande du porteur du projet : « il faut aussi un moyen de partage. Un lien pour partager le site créé ».

Un site écrit par l'assistant se téléchargeait, puis il fallait lui trouver un hébergement. Une installation Ragoria est le
plus souvent sur un poste ou un réseau fermé : elle ne peut pas servir une page à l'extérieur. L'héberger ailleurs veut dire
faire sortir des informations tirées des documents, ce qui demande un accord, une trace et un moyen d'arrêter.

## Décision

1. **Un bouton « Partager »** sous un site ou un code qui s'exécute, et dans l'aperçu. Le lien s'ouvre dans n'importe quel
   navigateur, sans compte.
2. **La page part chiffrée.** L'installation la chiffre (AES-GCM, clé de 128 bits au hasard) et envoie le texte illisible à
   la passerelle. La clé est dans la partie du lien placée après « # », que les navigateurs n'envoient à aucun serveur.
   Archivexa conserve donc une page qu'elle ne peut pas lire. Toute personne qui a le lien entier peut la voir, et l'écran
   le dit.
3. **La page de lecture** (`services/partage`, `ragoria-partage.vercel.app`) déchiffre dans le navigateur et affiche le site
   dans un cadre isolé : origine opaque, aucun réseau. Un site partagé ne peut rien envoyer ni rien lire ailleurs.
4. **Avant l'envoi, on voit ce que le lien donne à lire** : chaque document et le nombre d'informations qui en viennent,
   les champs restés vides, les informations qu'aucun document ne confirme. La page partagée est la « page à publier » :
   ni numéro d'extrait, ni titre de document.
5. **Le lien vit avec le site.** Après une correction, « Mettre à jour la page » remplace le contenu à la même adresse. Un
   document modifié depuis est signalé à l'auteur.
6. **Le lien suit les droits.** Il s'arrête à sa date de fin, sur demande, quand le compte est désactivé, quand l'auteur
   n'a plus accès à l'un des documents de la page, ou quand la règle de l'organisation change. Le service de fond revoit
   les liens toutes les cinq minutes ; un arrêt demandé pendant une coupure est repris jusqu'à ce qu'il aboutisse.
7. **Fermé par défaut aux utilisateurs.** Administration → Dépôt et conservation : personne, les administrateurs (réglage
   de départ) ou tous les utilisateurs. Un administrateur voit les liens ouverts, leur auteur et leur fin, et peut les
   arrêter ; il ne voit pas l'adresse. Création, mise à jour, prolongation et arrêt sont au journal d'audit.
8. **Durées** : 7 jours, 30 jours, 3 mois ou un an ; 30 jours au plus pendant l'essai. 2 Mo au plus par page. Par jour, 20
   créations ou mises à jour pendant l'essai, 100 avec une licence.
9. **Désactivable** : `URAG_SHARE_SITE` vide éteint le partage sur toute l'installation, et les liens ouverts s'arrêtent.

La clé du lien et la clé de gestion sont gardées par l'installation dans la table des secrets, chiffrées par la clé
maîtresse, et effacées à l'arrêt. Table `shared_pages` (migration 0037) avec `org_id` et RLS.

## Touche propre à Ragoria

Les services de publication donnent une adresse à une page, puis l'oublient. Ici, le lien garde la mémoire des documents
d'où vient chaque information : on sait ce qu'il révèle avant de l'envoyer, et il se ferme seul quand son auteur perd
l'accès à l'un d'eux.

## Alternatives écartées

- **Servir la page depuis l'installation** : impossible derrière une box ou un pare-feu sans ouvrir le réseau de
  l'organisation.
- **Héberger la page en clair** : Archivexa verrait des informations tirées des documents de ses clients.
- **Créer un site chez un hébergeur au nom de la personne** : un compte de plus, et aucun arrêt automatique.
- **Un mot de passe en plus du lien** : la clé du lien en tient lieu. À reprendre si des organisations le demandent.

## Conséquences

- Les réponses de lecture sont gardées jusqu'à une minute par le réseau de l'hébergeur : une mise à jour ou un arrêt se voit
  d'ici une minute, et l'écran l'annonce.
- Une page déjà ouverte ou enregistrée par son destinataire reste chez lui, comme une pièce jointe.
- Une clé perdue ne se retrouve pas : sans la partie après « # », la page est illisible pour tout le monde.
- Si la clé maîtresse de l'installation change, un lien ouvert ne peut plus être arrêté d'ici ; il se ferme à sa date de
  fin. Archivexa peut retirer un contenu signalé à partir de son adresse, sans pouvoir le lire.
- La passerelle tient dans 10 fonctions sur les 12 permises par l'hébergement gratuit ; un test garde la limite.
