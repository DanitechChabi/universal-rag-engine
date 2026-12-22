# ADR-0096 — Domaine professionnel, et chaque service relié par un seul bouton

- Statut : acceptée
- Date : 22 décembre 2026
- Remplace : ADR-0093 (discussions WhatsApp). Complète : ADR-0071, ADR-0092.

## Contexte

Le porteur du projet a tranché : « on reste sur du domaine strictement professionnel » et « je préfère que
chaque connexion soit en un clic ».

- L'import d'une discussion WhatsApp demandait un export à la main ; le seul raccourci, un client non
  officiel relié par QR code, est interdit par WhatsApp et peut faire bannir le numéro
  (<https://faq.whatsapp.com/1217634902127718>).
- La connexion « par lien » (ADR-0071) n'est en un clic que si l'organisation a d'abord déclaré sa propre
  application chez chaque fournisseur. En pratique, personne n'a de bouton en ouvrant Ragoria.

## Décision

1. **WhatsApp est retiré** : tuile, import, reconnaissance des exports, aide. Les documents déjà importés
   restent des documents ordinaires, que leur propriétaire peut supprimer.
2. **Un service relié = un bouton, un accord chez le fournisseur, c'est fini.**
3. **Archivexa déclare une fois** son application chez Microsoft, Google, Dropbox, Notion et Slack. Un relais sur son site
   (`site/api/connexion`) sert toutes les installations : aucune ne déclare rien.
4. **Le relais ne garde rien** : ni jeton, ni document, ni adresse de courriel. Les secrets des applications sont dans les
   réglages Vercel du site, dans aucune installation.
   - L'installation tire un secret, le garde, et n'envoie que son empreinte.
   - La personne revient avec un billet scellé (AES-256-GCM), valable trois minutes.
   - L'installation échange le billet et son secret contre le jeton, de serveur à serveur. Un billet volé seul ne vaut
     rien, et aucun jeton ne passe par une adresse web.
5. **Lecture seule partout.** Aucune autorisation demandée ne permet d'écrire, d'envoyer ou de supprimer.
6. **Comptes personnels** : Outlook, Gmail, OneDrive, SharePoint, Google Drive, Dropbox. Mêmes règles que l'ADR-0092 :
   visibles de leur propriétaire seul, fermés sur un serveur tant que l'administrateur n'a pas autorisé.
7. **Comptes de l'organisation** : Notion, Slack, Google Workspace, réservés aux administrateurs et fermés par défaut.
8. Une application déclarée par l'organisation elle-même (ADR-0071) passe toujours avant celle d'Archivexa.
9. **Le relais est actif par défaut**, par exception à la règle « API externes désactivées » : le porteur du projet a demandé
   la connexion en un clic. `URAG_CONNECT_RELAY` vide l'éteint ; les boutons disparaissent alors, rien d'autre ne change.
   Sans clic d'une personne, Ragoria ne demande au relais que la liste des services proposés.

### La touche qui n'existe pas ailleurs

Une tuile dit toujours pourquoi elle ne marche pas, et à qui en parler : pas encore autorisé par l'administrateur, adresse
non sécurisée, pas d'Internet, service annoncé « Bientôt ». Sur Android, le navigateur ouvert pour l'accord ramène dans
l'application ; sur Windows, la fenêtre suit la demande et affiche le résultat seule.

## Alternatives écartées

- **Chaque organisation déclare ses applications** : c'est l'ADR-0071. Elle reste possible, mais personne ne le fait.
- **Un service d'agrégation tiers** : les jetons et parfois les contenus passeraient chez un inconnu.
- **Garder les jetons sur le relais** : une seule faille ouvrirait tous les comptes de toutes les installations.
- **Mettre les secrets dans l'application installée** : ils seraient publics.

## Conséquences

- Le bouton d'un service n'apparaît qu'une fois son application déclarée par Archivexa :
  [CONNEXIONS-EN-UN-CLIC.md](../CONNEXIONS-EN-UN-CLIC.md).
- Google et Slack imposent une validation longue avant une ouverture à tous ; Microsoft peut exiger l'accord de
  l'administrateur d'une entreprise. Ces limites ne dépendent pas de Ragoria.
- Si le site d'Archivexa est en panne, un compte déjà relié par Microsoft, Google ou Dropbox ne renouvelle plus son jeton :
  la lecture reprend toute seule ensuite.
- Rien n'est déclaré opérationnel avant un essai avec de vrais comptes : tout a été testé contre de faux fournisseurs.
