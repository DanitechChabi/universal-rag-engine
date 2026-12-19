# ADR-0082 — Démonstration : entrer en un geste, accès faciles à copier et à taper

- Statut : acceptée
- Date : 19 décembre 2026
- Complète : ADR-0075 (comptes de démonstration), ADR-0081

## Contexte

Après le formulaire de la vitrine, la personne recevait un identifiant et un mot de passe aléatoire
affichés en petit. Sur téléphone, les sélectionner pour les copier était presque impossible, et les
retaper dans l'application l'était à peine moins.

## Décision

1. **Ticket d'entrée à usage unique** : après la création du compte, la fonction de la vitrine demande
   au serveur un ticket (`POST /auth/entry-tickets`). Seul le compte de service de la démonstration
   peut en demander, et seulement pour un utilisateur actif dont l'unique rôle est `user`. Le ticket
   vaut 30 minutes et ne sert qu'une fois ; la base n'en garde que l'empreinte SHA-256
   (`sign_in_tickets`, migration 0030, sous RLS). La demande est journalisée (`auth.entry_ticket`).
2. **Bouton « Entrer dans la démonstration »** : il ouvre l'application avec le ticket dans le fragment
   de l'adresse (`#entree=…&identifiant=…`). L'application retire aussitôt le fragment de l'adresse,
   échange le ticket contre une session (`POST /auth/entry`, limité par adresse IP) et ouvre la session.
   Si le ticket a déjà servi ou expiré, l'écran de connexion s'affiche avec l'identifiant prérempli.
3. **Accès copiables d'un geste** : l'identifiant et le mot de passe sont deux grandes lignes ; toucher
   une ligne la copie (avec un repli pour les navigateurs sans presse-papiers moderne, et à défaut le
   texte est sélectionné). Un bouton copie les deux lignes ensemble.
4. **Mot de passe facile à taper** : trois mots courants et trois chiffres
   (ex. `lagune-mangue-baobab-482`), tirés sans biais avec `crypto`, au lieu d'une suite aléatoire.

## Alternatives écartées

- **Lien magique par courriel seulement** : il oblige à quitter la page et dépend de la livraison du
  courriel ; il reste en complément pour choisir son propre mot de passe.
- **Session ouverte directement par la vitrine** : la vitrine et l'application ne partagent pas de
  domaine ; un cookie ne peut pas être posé depuis la vitrine.
- **Ticket dans la requête (`?entree=`)** : il finirait dans les journaux des serveurs et l'historique ;
  le fragment ne quitte pas le navigateur.

## Conséquences

- Un ancien serveur sans `/auth/entry-tickets` répond 404 : la vitrine l'ignore et n'affiche que les
  accès à copier.
- Le mot de passe compte environ 31 bits d'entropie ; il protège un compte de 7 jours sur des documents
  d'exemple, avec blocage après plusieurs échecs, et la personne peut le changer.
