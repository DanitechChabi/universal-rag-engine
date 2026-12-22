# ADR-0098 — L'installateur Windows publié par sa propre fabrication

- Statut : remplacée par ADR-0102
- Date : 22 décembre 2026
- Complète : ADR-0033 (application Windows), ADR-0050 (téléchargements)

## Contexte

L'installateur en ligne datait du 3 décembre. Le remplacer demandait des gestes à la main : récupérer le fichier chez
GitHub, l'envoyer, changer deux réglages, redéployer. Il pèse 253 Mo, trop pour un fichier du site.

L'offre gratuite de Vercel fixe trois limites utiles à connaître
(<https://vercel.com/docs/vercel-blob/usage-and-pricing>) : 1 Go stocké, 10 Go envoyés par mois, 2 000 opérations
« avancées » par mois (envois et listes). Les dépasser coupe **tout** le stockage pendant trente jours : formulaires,
licences et compteur de questions compris.

## Décision

1. **GitHub publie lui-même**, après tous les essais, dans un travail séparé (`publier`, relançable seul). Le numéro de
   version commande : s'il dépasse celui en ligne, on publie ; sinon rien ne se passe.
2. **Aucun secret.** GitHub signe un jeton d'identité ; le site vérifie la signature, le dépôt, la branche, le fichier de
   fabrication et l'échéance. Il prête alors une place limitée à un seul nom de fichier, une taille et une heure.
3. **Le fichier reste privé.** Chaque visiteur reçoit une adresse signée valable une heure.
4. **Annonce après contrôle** : le site compare la taille reçue avant de proposer la version. La page affiche la version et
   la taille réelles, sans retouche à la main.
5. **Plafond du mois.** Le site compte les téléchargements et s'arrête à 8 Go, avant la coupure de Vercel, avec un message
   clair. La demande du visiteur est gardée.
6. **Lectures directes** partout où un fichier est connu par son nom (site et passerelle IA) : elles ne consomment plus les
   opérations rares.

## Alternatives écartées

- **Clé d'envoi dans les secrets GitHub** : un secret de plus à garder et à renouveler.
- **Fichier dans le dépôt** : 253 Mo à chaque version.
- **Publications d'un dépôt public** : gratuites et sans plafond, c'est la meilleure suite ; seul le porteur du projet peut
  créer ce dépôt.

## Conséquences

- Environ 31 téléchargements par mois avec l'offre gratuite. Au-delà : offre payante ou dépôt public.
- L'installateur n'est toujours pas signé par un certificat : Windows affiche son avertissement.
