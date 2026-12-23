# ADR-0111 — Un site sur mesure, écrit d'après la description de la personne, avec de vraies photos

- Statut : acceptée
- Date : 23 décembre 2026
- Demandée par le porteur du projet : « Créer un site sur mesure avec image avec ragoria. Un site parfait avec tout ce qui doit
  etre prevu pour un site »
- Complète : ADR-0100 (atelier de code), ADR-0101 (partage par un lien), ADR-0035 (IA en ligne)

## Contexte

L'atelier (ADR-0100) code un site à partir des documents. Il ne servait pas à une personne sans document : un boulanger, une
école, un artisan. Le résultat n'avait pas d'image, et il manquait ce qu'un vrai site doit avoir : mentions légales, page de
confidentialité, page d'erreur, icône, image affichée quand le lien est envoyé, plan du site.

Trois appels à l'IA écrivaient la page, son style et son script. Le résultat variait beaucoup, et un défaut dans l'un des trois
cassait la page.

## Décision

1. **L'IA écrit les textes, Ragoria construit la page.** Un seul appel rend un objet JSON : les textes et les photos choisies.
   L'en-tête, le menu, les sections, le contact, les horaires, le pied de page et les pages légales sont construits par
   Ragoria, avec cinq styles dessinés à la main. Si l'IA ne répond pas, le site est fait avec les mots de la personne, et cela
   est dit.
2. **Un formulaire en trois étapes.** Seuls le nom et l'activité sont demandés. Le formulaire écrit un message lisible dans la
   conversation : la même description peut être tapée ou dictée.
3. **Rien d'inventé.** Une phrase qui contient un prix, un nombre, une promesse ou un délai absent de la description est retirée
   avant l'affichage. Il en va de même du lieu, de l'équipe et des services (livraison, paiement) dont elle n'a pas parlé. Une
   galerie n'existe qu'avec ses photos : celles de la photothèque illustrent, elles ne montrent pas son établissement. Un horaire
   ne prouve qu'un horaire : « 12 rue… » ne justifie pas « une équipe de 12 personnes ». Rien d'oublié non plus : une prestation
   donnée que l'IA a laissée de côté est ajoutée sous son nom.
4. **135 photos livrées avec Ragoria**, choisies une à une, toutes CC0, sans visage reconnaissable au premier plan. Leur recherche
   se fait sur place, par le sens quand le modèle local est présent, par les mots sinon. Aucune photo n'est cherchée sur Internet.
5. **Les photos de la personne passent d'abord** et sont toutes placées. Elles sont réduites sur l'appareil, puis débarrassées de
   leur position GPS et de leurs autres informations cachées. Elle seule les voit avant de partager ou publier le site.
6. **Retoucher en touchant la page.** Un texte ou une photo touchés changent aussitôt dans l'aperçu. L'enregistrement n'appelle
   pas l'IA, comme les changements de style, de couleur et de coordonnées.
7. **Contrôle avant ouverture.** Une vingtaine de points : ce qui manque se remplit sur place, le reste est un conseil. Les
   contrastes, les textes de remplacement des images, le poids de la page et les liens sont vérifiés par programme.
8. **Un dossier prêt à poser chez un hébergeur** : pages, photos, polices, icônes, image de partage, page 404, `robots.txt`,
   plan du site et marche à suivre. Aucun service extérieur, aucun cookie, aucune mesure d'audience. La carte est un simple lien
   vers OpenStreetMap ; le formulaire prépare un courriel dans la messagerie du visiteur.
9. **Le site tiré des documents garde son fonctionnement**, et reçoit lui aussi les photos, le contrôle et le dossier complet.
   Les documents ne servent à un site décrit que si la personne le demande.

## L'originalité

- La page se corrige sous le doigt et l'essai reste gratuit : l'IA n'est rappelée que pour réécrire.
- Le contrôle dit ce qui manque dans les mots de tous les jours, et le remplit au même endroit.
- « Ouvert en ce moment » est calculé dans le fuseau horaire de l'établissement, d'où que l'on visite le site.
- Une photo prise au téléphone ne révèle jamais où elle a été prise.

## Alternatives écartées

- **Banque d'images en ligne** (Openverse, Commons) : quotas, et la description de l'activité partirait à un tiers.
- **Images fabriquées par une IA** : elles montreraient un commerce qui n'existe pas.
- **Laisser l'IA écrire tout le code** : plus de liberté, mais des pages inégales et des oublis (accessibilité, mentions légales).
- **Carte intégrée, bouton de messagerie privée, mesure d'audience** : services extérieurs, cookies, consentement à gérer.
- **Un seul fichier HTML** comme livraison principale : pratique à envoyer, mais lourd et sans page d'erreur ni plan. Il reste
  proposé en second.

## Conséquences

- Onze mégaoctets de photos et 350 kilo-octets de polices s'ajoutent au produit (licences dans `docs/LICENCES.md`).
- Nouvelle table `site_images` (migration 0038), isolée par organisation et lue par le seul auteur. Cent vingt images au plus par
  personne.
- Un site tient sur une page d'accueil, avec ses pages légales et sa page d'erreur. Plusieurs pages de contenu demandent une autre
  version.
- Les mentions légales sont un cadre à remplir, pas un conseil juridique : les obligations changent selon le pays.
- Le formulaire de contact dépend de la messagerie du visiteur. Le téléphone et l'adresse restent affichés à côté.
