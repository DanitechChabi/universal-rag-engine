# ADR-0067 — Radiographie des droits d'une source

Date : décembre 2026. Statut : acceptée.

## Contexte

Ragoria traduit les droits de chaque source en clés d'accès et reste **fermé par défaut** : un
partage qu'il ne sait pas traduire avec certitude n'ouvre rien (ADR-0020, ADR-0032, ADR-0066).
C'est sûr, mais muet : un administrateur qui branche SharePoint voit « 0 document » dans les
réponses de ses collègues sans savoir pourquoi. Les outils du marché montrent au mieux un statut
« droits incertains » document par document ; aucun ne dit, pour une source entière, **qui voit
réellement quoi** dans l'outil, ni le geste qui corrige.

Le porteur du projet a demandé des touches d'originalité qui n'existent pas déjà.

## Décision

1. Chaque source a une **radiographie des droits** (`GET /sources/{id}/xray`, administrateurs des
   documents), calculée avec **la même règle que la recherche** (`urag_doc_visible`) sur les droits
   enregistrés à la dernière synchronisation et les clés réelles de chaque compte actif
   (`urag_user_access_keys`) :
   - répartition des documents par audience : personne, une personne, 2 à 10, plus de 10 ;
   - pour les documents invisibles, la cause : droits non retenus (raison du connecteur), ou
     titulaires sans compte relié dans Ragoria (comptes, groupes, espaces nommés) ;
   - les **partages écartés** par prudence (lien anonyme, lien « organisation », partage expiré,
     groupe SharePoint non relié, identité absente de l'annuaire), avec le nombre de documents.
2. Le calcul regroupe d'abord les documents par combinaison de droits (souvent quelques dizaines
   pour des milliers de documents), puis croise avec les comptes ; au-delà de 20 000 combinaisons,
   la radiographie le signale (`partial`).
3. Un seul geste d'écriture : **relier un groupe SharePoint** à un groupe Entra **choisi dans
   l'annuaire lu** pour cette source (`POST /sources/{id}/site-groups`), jamais un identifiant
   tapé ; un groupe absent de l'annuaire est refusé. Ragoria **suggère** le groupe Entra dont le
   nom figure dans celui du groupe SharePoint (« Membres de Juridique » → « Juridique ») ; la
   suggestion est présélectionnée mais jamais appliquée sans clic. Audit `source.site_group_link`,
   synchronisation complète.
4. Aucune donnée de contenu n'apparaît : noms de comptes, de groupes et d'espaces, et des nombres.

## Conséquences

- L'administrateur comprend le « fermé par défaut » au lieu de le subir, sans jamais l'affaiblir :
  la radiographie n'ouvre rien d'elle-même.
- Interface : plaque sombre façon négatoscope, une seule ligne d'or la balaie à l'ouverture et
  révèle les bandes ; actualisation toutes les 4 s pendant qu'elle est ouverte (les bandes glissent
  quand une synchronisation se termine) ; rien n'est animé si le système demande moins de mouvement.
