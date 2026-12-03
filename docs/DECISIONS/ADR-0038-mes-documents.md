# ADR-0038 — « Mes documents » : dépôt de documents par l'utilisateur

- Statut : **acceptée** (3 décembre 2026, choix du porteur du projet : fonction du produit, fermée par
  défaut, plafond par personne réglé par l'administrateur ; documents conservés quand le compte expire)
- Complète : ADR-0026 (dossiers autorisés), ADR-0032 (Drive personnel), ADR-0037 (démonstration publique)

## Contexte

Les documents de Ragoria viennent uniquement de sources déclarées par un administrateur (dossier
du serveur, Google Drive, M-Files). Un visiteur de la démonstration publique ne peut donc pas
essayer Ragoria sur ses propres documents, ce qui est pourtant le meilleur argument. Le même besoin
existe chez les clients : un utilisateur veut interroger un document reçu ponctuellement sans
attendre qu'un administrateur le range dans une source.

## Décision

1. **Fonction du produit « Mes documents »**, fermée par défaut à deux niveaux :
   - **installation** : dossier de dépôt `URAG_UPLOADS_DIR` (Server : `/depots`, monté en écriture
     depuis `$URAG_DATA_DIR/depots`, distinct du dossier `/documents` en lecture seule). Sans cette
     variable, la fonction n'existe pas ;
   - **organisation** : réglage `user_uploads` (`enabled`, `max_documents` par personne,
     `max_size_mb` par fichier), modifiable par un administrateur de l'organisation. Désactivé par
     défaut ; une fois activé : 5 documents, 20 Mo (plafonds : 100 documents, 50 Mo).
2. **Espace privé par utilisateur** : au premier dépôt, l'API crée l'espace « Mes documents ·
   <nom> · <id> », l'autorise au seul utilisateur, et y crée une source de type **`user_upload`**
   (nouvelle valeur de `source_kind`) qui hérite des droits de l'espace. Les documents d'une
   personne ne sont visibles que d'elle dans ses recherches ; les règles de filtrage (ADR-0006,
   RLS, `org_id`) sont celles de toutes les sources.
3. **Connecteur `user_upload`** : celui des fichiers locaux, dont la racine est **imposée** :
   `URAG_UPLOADS_DIR/<organisation>/<utilisateur>`, jamais lue dans la configuration. Ces sources ne
   sont créées que par l'API « Mes documents » : les routes d'administration des sources refusent
   ce type, et une source « fichiers locaux » ne peut pas viser le dossier de dépôt (il n'est pas
   dans `URAG_LOCAL_FILES_ALLOWED_ROOTS`). Elles ne comptent pas dans la limite de sources de la
   licence (comme le Drive personnel).
4. **Dépôt** : `POST /me/documents?name=<nom du fichier>`, contenu brut dans le corps (pas de
   dépendance d'envoi multipart). Contrôles avant toute écriture : fonction ouverte, extension parmi
   PDF, DOCX, XLSX, PPTX, TXT, MD, CSV ; taille lue en flux et arrêtée au plafond ; nom nettoyé
   (aucun chemin, aucun caractère de contrôle) ; nombre de documents de la personne compté sous
   verrou (deux envois simultanés ne dépassent pas le plafond). Écriture dans un fichier temporaire
   puis renommage ; la synchronisation de la source est demandée aussitôt. Un nom déjà présent est
   refusé (409) : l'utilisateur supprime d'abord l'ancien.
5. **Liste et suppression** : `GET /me/documents` (réglages, nombre utilisé, état d'indexation de
   chaque fichier) ; `DELETE /me/documents/{nom}` efface le fichier et retire le document de
   l'index à la synchronisation suivante, demandée aussitôt. Journal d'audit : `upload.add`,
   `upload.delete` (nom, taille ; jamais le contenu).
6. **Compte désactivé ou expiré** : les documents sont **conservés** (choix du porteur du projet) ;
   ils restent invisibles puisque le compte ne peut plus se connecter. Ils sont compris dans la
   sauvegarde (archive `depots.tar` de la sauvegarde vérifiée).
7. **Démonstration publique** : `preparer-demo-publique.sh` ouvre la fonction avec **2 documents**
   de 10 Mo au plus. Le formulaire du site et l'écran « Mes documents » rappellent de ne déposer
   aucun document confidentiel, et que les questions sont traitées par l'IA en ligne d'Archivexa
   (ADR-0035).

## Alternatives écartées

- **Source « fichiers locaux » ordinaire sur un sous-dossier de `/documents`** : ce dossier est en
  lecture seule pour l'application, et un administrateur documentaire pourrait alors faire indexer
  les dépôts de tout le monde dans un espace partagé.
- **Envoi multipart** : ajoute une dépendance pour un seul fichier par requête.
- **Suppression des documents à l'expiration du compte** : proposée, écartée par le porteur du
  projet (garder les documents d'un prospect qui revient).

## Conséquences

- Les documents déposés passent par la même chaîne que les autres (Tika sur le réseau interne,
  découpage, vecteurs) : un fichier piégé vise Tika, déjà isolé (sans accès Internet).
- Les dépôts conservés occupent le disque : la purge reste manuelle (supprimer le dossier
  `URAG_UPLOADS_DIR/<organisation>/<utilisateur>` et la source « Mes documents » correspondante).
  Un outil de purge sera ajouté si le volume le justifie.
- Un administrateur de l'organisation peut modifier les autorisations d'un espace « Mes documents »
  comme de tout espace : c'est visible dans le journal d'audit.
