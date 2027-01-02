# ADR-0149 — Une copie de sécurité que l'on sait remettre

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0102 (stockage chez Supabase), 0135 (demandes des clients), 0079 (licences de la boutique)

## Contexte

Le site et la passerelle gardent leurs fiches dans une base Supabase gratuite. Cette offre **n'a pas de sauvegarde automatique**. Un projet
effacé par erreur, un compte fermé ou une panne longue feraient perdre les visiteurs, les commandes, les demandes des clients, et surtout **la
clé qui signe les licences** : tirée par le site, elle n'existe que là. Les applications installées n'acceptent que les licences signées par
elle. Sans elle, il faudrait une nouvelle version de l'application pour en vendre d'autres.

## Décision

1. **Un fichier, fait depuis le téléphone** : `/equipe`, Réglages, « Faire une copie ». La page dit ce qui serait perdu aujourd'hui, puis ce qui
   n'est pas encore dans la dernière copie.
2. **Une phrase de sept mots** ferme le fichier (PBKDF2, 600 000 tours, AES-256-GCM). Le téléphone la tire au hasard ; la personne l'écrit sur
   papier, puis la recopie depuis ce papier : on sait ainsi qu'il est juste. Le serveur ne la garde pas, mais il la reconnaît la fois
   suivante, pour qu'une faute de frappe ne ferme pas la copie pour toujours.
3. **Chacun scelle sa part.** Le site ne donne la sienne qu'à la passerelle en production, reconnue à l'identité signée par Vercel, et déjà
   scellée : la clé des licences ne passe en clair ni par la passerelle, ni par le navigateur.
4. **Une copie se vérifie.** La page ouvre le fichier sur le téléphone, sans l'envoyer, et dit ce qu'il contient.
5. **Elle se remet.** « Remettre ce qui manque » ne change rien à ce qui existe. Une fiche garde sa date de fin, et ne revient pas si elle est
   passée. Une demande effacée par son auteur ne revient pas non plus : son empreinte est retenue. La clé des licences, si le site en a tiré une
   autre entre-temps, redevient celle que les applications connaissent.
6. **Trente jours sans copie** : une alerte sur le téléphone de l'équipe, en journée, une fois par mois au plus.

## Ce qui n'y est pas

Les clés des fournisseurs d'IA, à recréer chez eux : moins de secrets dans un fichier qui voyage. Les pages partagées par les clients, qu'ils peuvent
partager de nouveau. Les compteurs et les avis, sans nom.

## Alternatives écartées

- **L'offre payante de Supabase** (sauvegardes quotidiennes) : une dépense, à décider par le porteur du projet. Elle ne protégerait pas d'un compte
  fermé. La copie reste utile à côté.
- **Une copie automatique chez un autre hébergeur** : un compte et un secret de plus. À revoir avec les premières ventes.
- **Chiffrer dans le navigateur** : la clé des licences y passerait en clair.

## Conséquences

- La page Confidentialité le dit, en français et en anglais. Chaque nouvelle copie remplace la précédente, que la page invite à effacer.
- `_sceau.js`, `_identite.js` et `_stockage.js` existent en deux exemplaires, car Vercel publie chaque dossier séparément ; un essai vérifie
  qu'ils sont identiques.
