# Compte rendu : visite de l'administration

- Date : 24 décembre 2026
- Demande : ouvrir l'administration à une personne qui essaie Ragoria, « juste pour voir », sans qu'elle puisse modifier quoi que ce soit
- Décision : [ADR-0115](../DECISIONS/ADR-0115-visite-de-l-administration.md)

## Fonctions réalisées

- **Visiter l'administration**, dans le menu des comptes de la démonstration. Les seize écrans de gestion s'ouvrent, ordinateur et
  téléphone, avec une entreprise fictive : huit personnes, quatre groupes, quatre sources, une centaine de documents, le journal, les
  sauvegardes, la licence.
- **Un fil d'un écran à l'autre** : neuf étapes, une phrase par écran, « Suite » et « Quitter » toujours visibles. Un détour hors du
  fil ne le fait pas perdre.
- **Rien n'est modifié** : ajouter un compte, synchroniser, supprimer, relier un service, ouvrir un document, exporter. Chaque geste
  est retenu et le dit.
- Les fonctions grisées du menu mènent aussi à leur écran, en visite.

## Fichiers

- `apps/web/src/visite.ts` : adresse, liens retenus, sortie. `apps/web/src/visite-donnees.ts` : l'entreprise fictive.
- `apps/web/src/components/Visit.tsx` : la barre et ses étapes. `apps/web/src/api.ts` : le point d'appel unique, qui répond sur place.
- `App.tsx`, `Layout.tsx`, `DesktopOnly.tsx`, `main.tsx`, `i18n.ts`, `styles.css` : branchement, textes, styles.

## Essais exécutés

| Essai | Résultat |
|---|---|
| Seize écrans parcourus sur ordinateur et sur téléphone, sans aucun serveur derrière | 0 requête vers l'API, 0 erreur, aucun débordement |
| Gestes tentés dans la visite (confirmer, synchroniser, tester, désactiver, supprimer, sauvegarder, ouvrir un document) | tous retenus, avec message |
| Tests d'interface | 216 réussis |
| Parcours complets, dont « visite de l'administration » sur téléphone | 91 réussis sur 94 au premier passage ; les 3 échecs venaient d'une faute de ce chantier dans la radiographie des droits, corrigée, puis ces 3 parcours et ceux qui touchent les mêmes écrans rejoués avec succès |

## Anomalies trouvées et corrigées

- Formulaire « Nouvelle clé » (Administration → API) : ses champs n'avaient jamais reçu le style des autres. Corrigé.
- Fiche d'un document sur téléphone : le titre et le bouton « Fermer » passaient sous la barre du haut. Corrigé.
- Champs étirés en hauteur à côté d'un champ accompagné d'une aide. Corrigé.
- Radiographie des droits : elle s'ouvrait en bas de l'écran, presque invisible. Elle vient maintenant à vous.
- Un refus venu d'un relais du réseau s'affichait « Vous n'avez pas accès à cette page ». La demande est retentée une fois, puis le
  message dit la vraie raison.

## Limites

- Dans la visite, on ne pose pas de question : l'assistant s'essaie avec le compte.
- Le champ « Collez l'adresse » n'y reconnaît pas de GED : il faudrait interroger le serveur, ce que la visite s'interdit.
- La cause du refus réseau vu une fois sur la démonstration n'est pas établie : il ne s'est pas reproduit.

## Vérification en ligne (24 décembre 2026)

- Serveur de démonstration injoignable de 7 h 29 à 8 h 27 (UTC), pendant la prise de la nouvelle image. Il est revenu après une
  intervention dans la console de l'hébergeur. Cause non établie. Comptes et documents intacts.
- Visite ouverte par son adresse directe, sur un écran de téléphone : 8 étapes, aucun débordement, aucune requête vers l'API,
  geste « Sauvegarder maintenant » retenu.
- Avec un compte de visiteur : question posée et réponse citée ; `/users`, `/admin/dashboard`, `/admin/audit`, `/sources`,
  `/groups` et `/admin/api-keys` répondent 403.
- **Anomalie** : l'entrée « Visiter l'administration » manquait dans le menu, faute du réglage `URAG_DEMO` chez l'hébergeur.
  Corrigée dans le code (complément de l'ADR-0047), avec un test sur le cas réel. Pas encore en ligne : la mise à jour redémarre le
  serveur, elle attend la fin d'un essai en cours.

## Suite

- Proposer la visite depuis le site, sans compte, si le porteur du projet le souhaite.
