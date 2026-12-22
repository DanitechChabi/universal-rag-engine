# ADR-0102 — Stockage en ligne chez Supabase, installateur dans un dépôt public GitHub

- Statut : acceptée
- Date : 22 décembre 2026
- Remplace : ADR-0098 (installateur dans le stockage de Vercel)
- Complète : ADR-0035 (passerelle IA), ADR-0037 (démonstration), ADR-0079 (boutique), ADR-0096 (relais), ADR-0101 (partage)

## Contexte

Le 22 décembre 2026 à 20 h 24, Vercel a suspendu pour trente jours les deux espaces de stockage du compte, offre gratuite
dépassée. Tout ce qui y écrivait s'est arrêté d'un coup : liens de partage, installateur Windows, nouveaux accès à la
démonstration, compteurs d'essai, clé de la recherche web. Le porteur du projet a demandé : « Déplace le stockage vers
Supabase et l'installateur vers GitHub ».

Deux besoins différents se partageaient un même outil : de petites fiches lues et écrites sans cesse, et un fichier de 254 Mo.

## Décision

1. **Une base Supabase à Paris**, projet `ragoria-stockage`, avec un seul tableau et une seule fonction SQL. Les fiches du site
   et celles de la passerelle ne se voient pas. Le tableau n'est visible d'aucune adresse publique de Supabase.
2. **Aucune clé à garder.** Vercel signe l'identité de chaque application en ligne (jeton OIDC de quelques heures). La fonction
   Supabase vérifie la signature, l'équipe, le projet et l'environnement de production, puis n'ouvre que l'espace de ce projet.
   Rien à copier, rien à renouveler, rien à voler dans un réglage.
3. **Les compteurs sont justes.** Une question ajoute un dans la base, au lieu de relire puis réécrire : deux questions au même
   instant comptent pour deux.
4. **Ce qui a une fin s'efface seul.** Compteurs du jour, pauses, adresses déjà servies. Le contenu d'une page partagée est
   effacé à sa date, sans attendre une visite ; seule la raison reste, pour dire « ce lien est terminé ».
5. **On s'arrête avant l'hébergeur.** La base se fixe ses propres plafonds, sous ceux de l'offre gratuite : 400 Mio de place et
   4 Go envoyés par mois. À la limite, seules les grosses fiches (pages partagées) attendent ; les compteurs, les commandes et
   les formulaires continuent. La page `/admin` montre les deux jauges.
6. **Une panne ne ment pas.** Un compteur illisible vaut zéro et les questions continuent ; un lien illisible est
   « indisponible », jamais « inconnu » ; une écriture perdue se dit.
7. **Ce qui était chez Vercel revient de lui-même.** Un lien déjà envoyé, la liste des fournisseurs, la clé de recherche et les
   fiches des visiteurs sont recopiés à la première lecture qui suit la réouverture de l'ancien espace.
8. **L'installateur dans un dépôt public**, `ragoria-telechargements`, sans une ligne du code de Ragoria. GitHub sert les
   fichiers de ses versions sans limite de débit
   (<https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases>). Le fichier y arrive en morceaux par un
   envoi Git ; le dépôt le rassemble, vérifie son empreinte SHA-256 et crée la version. L'empreinte est publique : chacun peut
   vérifier son fichier.

## Alternatives écartées

- **Vercel Pro** : proposé au porteur du projet, qui a choisi le déplacement gratuit.
- **Clé de service Supabase dans les réglages de Vercel** : elle ouvre tout le projet et ne se renouvelle qu'à la main.
- **Supabase Storage pour les pages partagées** : un second système d'accès pour des contenus de 2 Mo au plus, que la base garde
  très bien.
- **Installateur dans Supabase** : 50 Mo au plus par fichier dans l'offre gratuite.
- **Fabriquer dans le dépôt public** : il faudrait y mettre le code, ou un accès au code.

## Conséquences

- La clé du site pour la démonstration et celle de la boutique ont été tirées de nouveau, car les anciennes sont dans l'espace
  fermé. Le serveur de démonstration doit recevoir la nouvelle (`URAG_DEMO_SITE_KEY`, adresse `/api/demo-cle`). La boutique
  n'avait vendu aucune licence ; l'application Windows 0.3.1 porte la nouvelle clé.
- Les compteurs d'essai sont repartis de zéro le 22 décembre.
- Supabase met en pause un projet gratuit resté une semaine sans demandes. Vercel appelle la passerelle trois fois par jour :
  la base reste active, et le ménage se fait à ce moment.
- La publication automatique d'une version demande un jeton GitHub limité au dépôt public (`docs/DESKTOP.md`). Sans lui, la
  fabrication réussit et le signale.
- Avant de changer d'hébergeur, il suffit de remplacer la fonction : le site et la passerelle ne connaissent qu'une adresse.
