# Ragoria — guide de l'administrateur

Ce guide s'adresse aux **administrateurs** de Ragoria : administrateur de l'organisation,
administrateur documentaire, auditeur. Il décrit l'administration **dans l'application**.
L'installation et l'exploitation du serveur (Docker, HTTPS, mises à jour, sauvegardes en ligne de
commande, supervision) sont dans le [guide de déploiement](DEPLOYMENT.md) ; l'application Windows
dans [DESKTOP.md](DESKTOP.md) ; les incidents dans le [guide de dépannage](GUIDE-DEPANNAGE.md).

## 1. Rôles

| Rôle | Peut |
|---|---|
| **Utilisateur** | poser des questions sur les documents auxquels il a droit |
| **Administrateur documentaire** | en plus : tableau de bord, sources, documents |
| **Auditeur** | consulter le journal d'audit (ne pose pas de questions) |
| **Administrateur** (de l'organisation) | tout ce qui précède, et l'écran Administration |

Un compte peut cumuler plusieurs rôles. Le menu de gauche n'affiche que les écrans permis.

> Principe de sécurité : **fermé par défaut**. Un document n'est visible que si une règle l'autorise
> explicitement (droits de la GED, ou autorisation d'espace pour les dossiers locaux). Toute
> recherche filtre les droits **avant** de lire les passages.

## 2. Premiers pas après l'installation

**Trouver un réglage.** L'administration range ses onglets en quatre familles : **Personnes**
(Utilisateurs, Groupes, Comptes liés, Connexion), **Documents** (Accès aux documents, Dépôt et
conservation), **Assistant** (Intelligence artificielle) et **Système** (Activité, Sauvegardes,
Licence). Chaque réglage n'a qu'une place. En haut à droite (sous le titre sur téléphone), la
saisie **« Trouver un réglage »** retrouve n'importe lequel par ses mots ou les vôtres (« mot de
passe », « internet », « budget », « qui voit »…), sans souci d'accents et malgré une faute de
frappe ; elle couvre aussi les réglages de **Paramètres**. La touche **/** y place le curseur,
↑ ↓ choisissent, Entrée ouvre : le bon onglet s'affiche et la carte s'entoure brièvement d'un halo. Saisie vide : les familles sont proposées pour parcourir (ADR-0057).

Le premier administrateur est créé par l'installation (serveur : mot de passe dans
`/var/lib/urag/premier-administrateur.txt` ; application Windows : session ouverte
automatiquement). Ordre conseillé :

1. **Paramètres** → **Sécurité** → changer le mot de passe initial.
2. **Administration → Accès aux documents** : créer un espace (ex. « Juridique »).
3. **Sources → Ajouter un dossier** (ou un Google Drive) dans cet espace.
4. **Administration → Groupes** puis **Accès aux documents** : ouvrir l'espace aux bonnes
   personnes.
5. **Administration → Utilisateurs** : créer les comptes.
6. **Administration → Intelligence artificielle** : vérifier la politique d'IA et le modèle de réponse.
7. **Administration → Licence** : activer la licence reçue d'Archivexa.

## 3. Utilisateurs (Administration → Utilisateurs)

- **Nouvel utilisateur** : identifiant, nom, courriel (facultatif, mais nécessaire pour la
  connexion Google/GitHub), mot de passe initial (12 caractères au moins), **rôles**. Les rôles se
  choisissent à la création.
- **Courriel de bienvenue** (si les courriels automatiques sont réglés, §11.5) : le mot de passe
  initial devient **facultatif**. L'utilisateur reçoit son identifiant et un lien à usage unique
  « Choisir mon mot de passe » (72 h) : personne d'autre ne connaît son mot de passe. Le courriel
  ne contient jamais de mot de passe. Interrupteur « Envoyer le courriel de bienvenue » sur le
  formulaire ; un message confirme l'envoi, ou dit pourquoi il n'a pas eu lieu (pas d'adresse).
- **Désactiver / Réactiver** : un compte désactivé ne peut plus se connecter ; ses conversations
  sont conservées.
- **Code de récupération** : pour un utilisateur qui a oublié son mot de passe. Le code s'affiche
  **une seule fois** ; remettez-le en personne ou par téléphone, jamais par écrit. Il ne sert qu'une
  fois et expire rapidement. L'utilisateur choisit lui-même son nouveau mot de passe depuis l'écran
  de connexion (« Mot de passe oublié ? », à activer dans **Paramètres**).

Après plusieurs échecs, un compte est verrouillé quelques minutes ; le nombre d'essais par poste est
aussi limité.

## 4. Groupes (Administration → Groupes)

Un groupe rassemble des utilisateurs (un service, une équipe) pour leur ouvrir un espace en une
fois. **Modifier les membres** : effet immédiat sur les droits. Supprimer un groupe retire à ses
membres les accès qu'ils tenaient de lui.

## 5. Espaces, sources et droits

### 5.1 Espaces (Administration → Accès aux documents)

Un espace regroupe des sources. **Modifier** change son nom, son **type** (général, équipe, client,
projet) et sa description : les utilisateurs les voient dans le bouton « Tous mes documents » de l'assistant et dans
l'éditeur d'agents. Les espaces « Mes documents » de chacun n'apparaissent pas ici.
**Modifier les autorisations** désigne les utilisateurs et groupes autorisés ; effet immédiat. Les autorisations d'espace s'appliquent aux sources **sans droits
propres** (dossiers locaux), et seulement si la source a coché « Les personnes autorisées sur
l'espace voient les documents de cette source ».

### 5.1 bis Agents partagés (menu Agents IA, ADR-0060)

Chacun peut créer des agents **privés**. Seuls les administrateurs de l'organisation peuvent les
**partager** : avec des personnes et des groupes choisis, ou avec **toute l'organisation**.

- Partager un agent ne donne accès à **aucun document** : chaque personne n'obtient que ce que ses
  propres droits lui permettent de lire, dans le périmètre de l'agent.
- Les consignes s'ajoutent aux règles de Ragoria sans pouvoir les remplacer (citer ses sources, ne
  rien inventer, respecter les droits).
- Ceux qui utilisent un agent partagé lisent ses consignes sans pouvoir les modifier ; seuls son
  auteur et les administrateurs le modifient ou le suppriment.
- Le journal d'audit enregistre `agent.create`, `agent.update`, `agent.share` et `agent.delete`,
  sans le texte des consignes ; chaque réponse porte l'agent utilisé.

### 5.2 Connecteurs (menu Connecteurs, anciennement Sources)

| Type | Droits appliqués |
|---|---|
| **Dossier de documents** (fichiers locaux) | autorisations de l'espace, si la case est cochée ; sinon **personne** |
| **Google Drive** (Google Workspace, Drive partagés) | partages de chaque fichier dans Google, via la correspondance des comptes |
| **Microsoft 365** (sites SharePoint, OneDrive) | partages de chaque fichier dans Microsoft 365, via l'annuaire Entra |
| **Notion** (pages d'un espace de travail) | autorisations de l'espace, si la case est cochée ; sinon **personne** (Notion ne publie pas les droits de ses pages) |
| **Google Drive personnel** (connecté par chaque utilisateur dans « Paramètres ») | visible de son propriétaire seul |
| **Boîte mail** ou **Nextcloud** personnels (chacun, dans « Paramètres ») | visibles de leur propriétaire seul ; vous n'en voyez ni l'adresse ni les noms de fichiers |
| **Boîte mail partagée** (contact@, factures@), **Nextcloud** d'équipe | autorisations de l'espace, si la case est cochée ; sinon **personne** |
| **Slack** (canaux où l'application est invitée) | **membres du canal**, reconnus par leur adresse (correspondances à confirmer dans « Identités ») ; un canal privé reste privé |
| **Alfresco** (tout le dépôt ou un dossier) | **ceux qu'Alfresco autorise**, document par document ; relu dans Alfresco à chaque question. Demande un compte administrateur en lecture ; avec un compte ordinaire, seule la personne qui relie voit les documents |
| **M-Files** (un coffre ; en attente de validation sur un vrai coffre) | **ceux que M-Files autorise**, document par document, reconnus par leur adresse ; revérifié auprès de M-Files à chaque question |

**Relier par une adresse (ADR-0113).** En haut de « Connecteurs », collez l'adresse que vous ouvrez tous les jours : celle
d'Alfresco, de M-Files, de Nextcloud, de SharePoint ou de Google Drive, une adresse mail, ou le chemin d'un dossier. Ragoria affiche
le logiciel reconnu et sa version, puis demande seulement ce qui manque :
- **Alfresco** : un compte. « Ne lire qu'un dossier » limite la lecture, par exemple à `Sites/rh/documentLibrary` ;
- **M-Files** : un compte M-Files, ou `DOMAINE\nom` pour un compte Windows. Le coffre est trouvé tout seul ; s'il y en a plusieurs, vous
  choisissez son nom ;
- **Nextcloud** : votre accord, dans la page de Nextcloud. Aucun mot de passe à taper.

La case « Me montrer tout de suite ce que ce compte peut lire » relie votre propre compte. Pour vos collègues, Ragoria affiche ensuite
les personnes reconnues par leur adresse ou leur identifiant : décochez les erreurs, puis confirmez en une fois. Avant cela, elles ne
voient rien.

**« Est-ce bien votre serveur ? » (ADR-0114).** Cet écran apparaît quand le certificat du serveur est signé par votre entreprise, fait
pour un autre nom, ou expiré. Comparez l'empreinte avec votre informaticien, puis « C'est notre serveur, continuer ». Ragoria
n'accepte que ce certificat, à cette adresse. S'il est renouvelé, la source l'indique : collez de nouveau son adresse. Dans
l'application Windows, cet écran n'apparaît pas si l'autorité de l'entreprise est déjà installée sur l'ordinateur.

**Une source qui n'est plus lue** dit pourquoi sous son nom (« Dernière lecture interrompue : … »). « Synchroniser » la relance tout
de suite. Les logos et photos sans texte sont marqués « Exclu » : ce n'est pas une erreur.

Un Ragoria hébergé en ligne ne peut pas entrer dans le réseau de l'entreprise : si la GED ne s'ouvre qu'au bureau, utilisez
Ragoria pour Windows sur un ordinateur du bureau. Pour un rendez-vous, suivez
[ESSAI-CHEZ-UN-PROSPECT.md](ESSAI-CHEZ-UN-PROSPECT.md).

**Comptes personnels (ADR-0092).** Paramètres → Connecteurs → « Autoriser » : chacun peut alors relier sa
boîte mail et son Nextcloud (cinq comptes au plus). Fermé par défaut sur un serveur.

**Slack (ADR-0076).** Sur api.slack.com/apps, créez une application « Ragoria » ; dans « OAuth &
Permissions », donnez au robot les portées `channels:read`, `channels:history`, `groups:read`,
`groups:history`, `users:read` et `users:read.email` ; installez-la et copiez le jeton `xoxb-…` dans
« Ajouter Slack » (jamais dans une conversation). Tapez ensuite `/invite @Ragoria` dans chaque canal à
indexer. Chaque fil devient un document, et les messages hors fil d'une journée en forment un autre.
Avec une application Slack distribuée déclarée dans Administration → Connexion, la carte « Slack » se
connecte en un clic (aucun jeton à recopier) ; Ragoria dit au retour combien de canaux il lit.
Une application non publiée sur la Marketplace Slack ne lit qu'une page d'historique par minute : la
première synchronisation d'un gros canal peut prendre plusieurs heures.

**M-Files (ADR-0085).** Connecteur développé mais **pas encore validé sur un vrai coffre** : essayez-le
d'abord sur un coffre de test. Le plus simple est de coller son adresse, comme ci-dessus. Deux voies existent :
- **en un clic**, si le coffre utilise une connexion d'entreprise (M-Files Login Service ou Microsoft
  Entra ID) : tapez l'adresse du serveur (443 pour M-Files Cloud), connectez-vous sur la page
  habituelle ; l'administrateur du coffre doit avoir autorisé une fois l'adresse de retour affichée ;
- **avec un compte technique** M-Files ou Windows : adresse (`hôte:port`, 7766 par défaut sur site),
  compte et mot de passe ; le coffre se choisit dans une liste.
Donnez au compte technique la lecture de tout le coffre ; avec le droit « gérer les utilisateurs »,
Ragoria lit aussi les adresses électroniques et propose les correspondances. Le bouton « Tester » dit ce
que le compte peut vraiment lire. Synchronisation toutes les 15 minutes, contrôle complet chaque nuit.

**Connexion en un clic (ADR-0071).** Quand l'application d'un service est déclarée (Administration →
Connexion → « Applications des connecteurs »), sa carte porte « En un clic » :
1. cliquez sur la carte : Ragoria vous conduit chez Notion, Microsoft ou Google ;
2. donnez votre accord (pour Notion, choisissez les pages à partager) ;
3. de retour sur Connecteurs, un bandeau confirme, la synchronisation est lancée et la ligne de la
   nouvelle source s'illumine.

Ragoria trouve seul ce qu'il peut lire (pages racines Notion, sites SharePoint hors OneDrive
personnels, Drive vus par le compte Google). La source est fermée par défaut ; pour Notion, le bouton
« Choisir qui voit ces pages » ouvre son réglage. Reconnecter le même espace met la source à jour sans
doublon. « Ajouter manuellement », sous la carte, garde le formulaire classique.

Déclarer une application (une fois, administrateur de l'organisation) : copier l'**adresse de retour**
affichée chez le service, puis saisir l'identifiant et le secret de l'application dans Ragoria. Le
secret est chiffré et jamais réaffiché. Pour Google, l'application de « Connexion avec Google » sert
aussi, si elle est déclarée.

Tout en haut, le **ruban** fait défiler les connecteurs :
- le pouls de chaque connecteur relié, par un point coloré :
  - noir (blanc en thème sombre) : à jour ;
  - vert : relié ;
  - rouge : en erreur ;
- ceux de la feuille de route, marqués « Prévu ».

Le bouton à droite (au survol sur ordinateur) le met en pause, et ce choix est retenu.

Juste en dessous, le **catalogue** : une carte par service, avec son logo et son état
(« 3 reliés », « Disponible », « Bientôt »). Dans la liste des sources, l'**anneau de fraîcheur**
autour de chaque logo se vide à mesure que les données vieillissent (plein : à jour ; orange :
mise à jour imminente ; rouge : en retard ou en erreur) ; le survol dit l'âge exact.

**En un clic** (Notion, Microsoft 365, Google Drive ; ADR-0071) : quand l'application du service est
déclarée (§11.4), sa carte porte « En un clic ». Cliquez : le service vous demande votre accord,
puis vous ramène ici. Ragoria crée la source, trouve seul ce qu'il peut lire et lance la première
synchronisation ; un bandeau dit ce qui s'est passé et la nouvelle ligne est mise en évidence.

- **Notion** : dans la fenêtre de Notion, cochez les pages à partager. Leurs sous-pages suivent.
  Notion ne dit pas qui peut lire chaque page : la source n'ouvre ses documents à **personne**
  tant que vous n'avez pas choisi l'espace et coché la case (bouton « Choisir qui voit ces pages »
  dans le bandeau).
- **Microsoft 365** : un administrateur du locataire accepte les autorisations. Ragoria lit alors
  tous les sites SharePoint (pas les OneDrive personnels). Si le bandeau dit que l'autorisation
  n'est pas encore active, réessayez une minute plus tard : Microsoft la propage.
- **Google Drive** : connectez-vous avec un compte **administrateur** Google Workspace. Ragoria lit
  tout ce que voit ce compte et applique les partages de chaque fichier.

Recliquer sur une carte déjà reliée met à jour la même source (nouveaux identifiants, contenus
retrouvés) au lieu d'en créer une seconde. Sous chaque carte, **Ajouter manuellement** ouvre le
formulaire décrit ci-dessous. Dans l'application de bureau, seuls les formulaires sont proposés.

**Ajouter un dossier** : nom, espace, dossiers à indexer (un par ligne). Seuls les dossiers
autorisés par l'installation sont acceptés (serveur : sous `/documents` ; application Windows :
bouton **Parcourir…**). « Créer et synchroniser » lance la première indexation.

**Ajouter un Google Drive** (Workspace) : compte de service Google Cloud avec délégation au niveau
du domaine, administrateur Google Workspace délégué, fichier de clé JSON (chiffré, jamais
réaffiché), identifiants des Drive partagés (vide : tout ce que voit le compte délégué).

**Ajouter SharePoint / OneDrive** (Microsoft 365) : à préparer une fois dans le centre
d'administration Microsoft Entra, par un administrateur du locataire.

1. **Inscriptions d'applications → Nouvelle inscription** : nom « Ragoria », comptes de cet
   annuaire uniquement, sans adresse de redirection.
2. **Autorisations d'API → Ajouter → Microsoft Graph → Autorisations d'application** :
   `Sites.Read.All`, `Files.Read.All`, `User.Read.All`, `GroupMember.Read.All`, puis
   **Accorder le consentement administrateur**.
3. **Certificats et secrets → Nouveau secret client** : copiez la **valeur** (elle n'est affichée
   qu'une fois) et notez sa date d'expiration.
4. Dans Ragoria : locataire (identifiant ou domaine `….onmicrosoft.com`), identifiant de
   l'application, secret, puis les **sites** (`contoso.sharepoint.com/sites/Juridique`) et/ou les
   **OneDrive** (adresse de connexion de la personne). Ragoria ne lit que ce qui est nommé.

Réglages avancés : limiter à certaines bibliothèques ; relier un groupe SharePoint à un groupe
Entra (« Membres de Juridique = identifiant ») — un groupe SharePoint non relié n'ouvre aucun droit.
Les liens anonymes sont toujours ignorés ; les liens « toute l'organisation » le sont aussi, sauf
case cochée. Avant l'expiration du secret, créez-en un nouveau dans Entra et saisissez-le dans
**Modifier** (l'ancien reste utilisé tant que le champ est vide). « Tester la connexion » affiche
les bibliothèques trouvées.

**Ajouter Notion** : à préparer une fois dans Notion, par un propriétaire de l'espace de travail.

1. Dans le tableau de bord des intégrations de Notion (voir « Authorization » sur
   developers.notion.com), créez une intégration **interne** ; capacités : **Lire le contenu**
   seulement.
2. Copiez le **jeton** de l'intégration (secret interne).
3. Partagez chaque page racine à indexer avec l'intégration (menu de la page, connexions). Ses sous-pages
   suivent ; une page non partagée reste invisible pour Ragoria.
4. Dans Ragoria : nom, **espace réservé aux bonnes personnes**, jeton, liens des pages racines
   (un par ligne). Cochez « Les personnes autorisées sur l'espace voient… » pour ouvrir les
   documents : Notion ne dit pas qui peut lire chaque page, la case est donc décochée par défaut.

Un bloc synchronisé répété dans plusieurs pages n'est indexé qu'une fois, dans sa page d'origine.
Les bases de données ne sont pas encore lues. « Tester la connexion » affiche les pages racines.

**Radiographie** (bouton sur chaque source) : combien de documents sont visibles par personne,
une personne, 2 à 10, plus de 10 ; pourquoi les autres restent invisibles (comptes non reliés →
« Relier les comptes », droits non retenus, source non ouverte à l'espace, espace sans personne autorisée) ; partages écartés (liens anonymes, groupes SharePoint
non reliés…). Pour un groupe SharePoint, Ragoria propose le groupe Entra au nom voisin : vérifiez,
puis **Relier** ; les droits sont recalculés. La radiographie n'ouvre jamais rien d'elle-même.

Actions sur une source :

| Action | Effet |
|---|---|
| Synchroniser | prend en compte ajouts, modifications et suppressions depuis la dernière fois |
| Tester la connexion | vérifie l'accès sans rien indexer |
| Modifier | change nom, dossiers, réglages ; une synchronisation complète recalcule documents et droits si nécessaire |
| Désactiver / Réactiver | plus de synchronisation ; les documents restent interrogeables |
| Supprimer | retire la source **et tous ses documents de l'index** ; les fichiers d'origine ne sont jamais touchés |

> **M-Files** : connecteur livré, à valider sur un vrai coffre avant de compter dessus (ADR-0085, ADR-0113).

### 5.3 Comptes liés (Administration → Comptes liés)

Pour une source qui a ses propres droits (Google Drive Workspace), chaque compte Ragoria doit être
**relié à son identité dans la source**. Une correspondance **proposée** automatiquement (même
adresse électronique) ne donne **aucun droit** avant d'être **confirmée**. Un compte sans
correspondance ne voit aucun document de la source. Les groupes de la source transmettent leurs
droits à leurs membres.

Quand des personnes attendent une confirmation, une carte s'affiche dans « Connecteurs » : liste, cases à cocher, un seul bouton
(ADR-0113).

Import en masse : fichier CSV, une ligne par compte `login_local;identifiant_externe`. **Tout ou
rien** : une seule ligne invalide et rien n'est importé.

### 5.4 Documents (menu Documents)

Recherche par nom, filtres par statut et par source. Pour chaque document : métadonnées,
historique des versions, droits (clés d'accès, refus explicites), nombre de fragments.

| Statut | Signification |
|---|---|
| En attente / Lecture en cours | dans la file de traitement |
| Lu | interrogeable |
| Lu, à vérifier | interrogeable, mais incomplet (ex. une page illisible) |
| Échec | non interrogeable ; voir l'erreur, corriger, puis **Relire** |
| Exclu | volontairement écarté des recherches et réponses |

Ragoria dit « lu » et non « indexé » : pour un archiviste, l'indexation est le choix des mots-clés (ADR-0131).

Actions : **Relire**, **Exclure / Réintégrer**, **Retirer de Ragoria** (fragments et vecteurs
supprimés ; le document d'origine n'est jamais touché), **Ouvrir l'original**.

Formats pris en charge : PDF (y compris scannés, par reconnaissance de caractères), Word, Excel,
PowerPoint, texte ; LibreOffice (ODT, ODS, ODP), scans TIFF, courriels EML ; formats anciens (DOC, XLS, PPT, RTF) si le service Apache Tika est
installé.

### 5.5 Renommage des documents (menu Renommage)

Ragoria lit chaque document et propose un nom conforme aux règles de votre organisation
(ADR-0040). **Rien n'est renommé sans votre autorisation.**

1. **Règle de nommage** : un modèle de champs entre accolades, par exemple
   `{date}_{type}_{tiers}_{objet}`. Pour chaque champ : son type (date, liste fermée, texte), ce
   que l'IA doit chercher, les valeurs autorisées (liste), le format (date), une valeur à
   utiliser s'il est absent du document (facultatif). Une règle peut être celle « par défaut ».
2. **Dossiers autorisés** : cochez « Autoriser le renommage » pour un dossier (fermé par
   défaut) et choisissez sa règle. Le service Ragoria doit pouvoir écrire dans ce dossier (en
   installation serveur, un montage en écriture dédié ; le dossier `/documents` habituel est en
   lecture seule).
3. **Proposer des noms** : Ragoria relève chaque champ dans le contenu et montre, sous
   « Justification », le passage exact d'où vient chaque valeur. Une valeur introuvable dans le
   document n'est jamais inventée : la proposition est alors « incomplète » et vous pouvez
   saisir le nom vous-même.
4. **Autoriser** : une fenêtre liste chaque « ancien nom → nouveau nom ». Rien n'est fait si vous
   refusez. Si un fichier a changé depuis la proposition, il n'est pas renommé (« fichier
   modifié ») ; un nom déjà pris n'écrase jamais un autre fichier.
5. **Annuler les renommages de ce lot** rend leur ancien nom aux fichiers restés inchangés.

Seul le nom change : contenu, emplacement et index sont conservés, sans réindexation. Chaque
renommage figure au journal d'audit (`document.rename`). L'IA utilisée suit la politique
d'IA de l'organisation (§6) : avec une IA en ligne, le texte des documents lui est envoyé.

## 6. Intelligence artificielle (Administration → Intelligence artificielle)

L'écran commence par une seule question : **« Qui répond à vos questions ? »** L'IA en ligne, ou, dans l'application
Windows, l'IA de cet ordinateur. Un dessin montre jusqu'où vont les questions. « Utiliser mon propre compte d'IA »
enregistre la clé d'un service que vous payez déjà. Tout le reste est replié sous **Réglages avancés**.

### 6.1 Politique d'IA de l'organisation (Réglages avancés)

| Mode | Effet |
|---|---|
| IA locale uniquement | rien ne quitte l'organisation : seuls les modèles locaux répondent ; dictée vocale indisponible |
| IA locale et en ligne | modèles locaux par défaut ; envois externes selon les cases ci-dessous |
| IA en ligne autorisée | les modèles externes peuvent recevoir questions et extraits |

Cases : autoriser l'envoi des **questions**, des **extraits de documents**, la **bascule** vers
l'externe si le modèle local est indisponible, **prévenir l'utilisateur** quand un modèle externe
répond. Effet immédiat.

### 6.2 IA en ligne Archivexa

Ragoria est livré avec l'**IA en ligne fournie par Archivexa** active par défaut (ADR-0035) : elle
répond sans installation de modèle sur la machine. Les questions et extraits passent par la
passerelle d'Archivexa par une connexion chiffrée, **sans y être conservés** ; l'utilisateur en est
informé dans la zone de saisie et chaque appel est tracé. Quotas d'essai, pendant 7 jours
(ADR-0059) : 10 questions par jour **pour chaque personne**, 50 pour un administrateur, et au plus
100 pour toute l'installation ; ensuite, selon la licence. Seule une empreinte anonyme de la personne
et son rôle sont transmis à la passerelle, pour ce décompte.

**La désactiver** : passer la politique en « IA locale uniquement », ou installer le serveur avec
`--ia-locale`, ou définir `URAG_ONLINE_AI=0`.

### 6.2 bis Recherche sur internet (ADR-0056)

Carte « Recherche sur internet » : **désactivée par défaut**. Cochée, elle permet à l'assistant de
chercher sur le web quand les documents ne contiennent pas la réponse ; chaque utilisateur choisit
ensuite, avec le bouton « Web » de la zone de saisie. Conditions : l'IA en ligne Archivexa est
configurée, et la politique d'IA autorise l'envoi des questions hors de l'installation (impossible
en « local uniquement »). Seule la question est envoyée, par la passerelle Archivexa, au moteur de
recherche ; jamais un document. Chaque recherche est inscrite au journal d'activité
(`ai.web_search`, sans contenu) ; l'activation l'est aussi (`settings.web_search`).

### 6.2 ter IA pour le code (ADR-0100)

Carte « IA pour le code » : l'IA qui écrit les scripts et les sites. Trois choix :

- **Votre IA habituelle** (par défaut) : rien à faire ;
- **un modèle déjà installé**, à choisir dans la liste, et que l'on peut réserver au code ;
- **un compte relié seulement pour le code** : Mistral, Claude, OpenAI, Gemini, Groq ou OpenRouter. La clé est essayée,
  puis chiffrée ; elle n'est jamais réaffichée. Un compte de ce type est facturé par le service, selon son tarif.

Si cette IA est en panne, l'IA habituelle prend le relais. Les règles d'envoi à l'extérieur s'appliquent comme partout.
Un petit modèle local n'a pas la place d'écrire un site complet : il garde alors la mise en page automatique.

Les exemples cherchés sur Internet avant d'écrire suivent la carte « Recherche sur internet » ci-dessus et comptent dans
le même quota du jour.

### 6.3 Fournisseurs et modèles

- **Fournisseurs** : Ollama (toujours local), serveur compatible OpenAI (vLLM, LM Studio… ; local
  ou externe selon votre choix), OpenAI, Gemini, Anthropic (Claude), OpenRouter, Groq, Mistral
  (toujours externes). Les clés d'API sont **chiffrées** et jamais réaffichées. Attention : les
  offres gratuites de certains fournisseurs peuvent conserver ou réutiliser les données.
- **Modèles** : nom exact du modèle chez le fournisseur, priorité (la plus basse est choisie par
  défaut), prix par million de jetons (pour l'estimation des coûts). Un modèle n'est proposé aux
  utilisateurs qu'après un **test de disponibilité réussi**.
- **Réponses simultanées** (colonne du tableau, 2 par défaut) : nombre de réponses que Ragoria
  demande en même temps à ce modèle, par processus de l'API ; au-delà, les questions attendent
  leur tour. Modifier la valeur puis valider (Entrée) : effet immédiat. Pour un modèle Ollama, ne
  pas dépasser le réglage `URAG_OLLAMA_NUM_PARALLEL` du serveur (`DEPLOYMENT.md` §2.4).
- Sans modèle configuré, le modèle local de l'installation répond.

### 6.4 Plafonds et consommation

Plafonds de jetons ou de coût estimé, **par jour** et **par mois**. Alerte à 80 % ; au-delà du
plafond, les modèles externes sont coupés jusqu'à la période suivante. Le tableau « Consommation du
mois » donne appels, jetons et coût estimé par modèle.

### 6.5 Qualité des réponses

| Réglage | Par défaut |
|---|---|
| Extraits transmis au modèle pour chaque question (2 à 12) | réglage de l'installation |
| Reconstituer le texte mal reconnu (scans, OCR), signalé en pointillés (ADR-0046) | oui |
| Conserver le texte des questions dans le journal d'audit | oui (le journal devient sensible) |

## 7. Activité (Administration → Activité)

En haut, **État de Ragoria** dit en une phrase si tout va bien : documents retrouvables, lectures en échec avec leur raison,
sources qui attendent un disque ou un partage, place libre. Dans l'application Windows, un bouton **Réparer** apparaît
s'il y a quelque chose à remettre en place.

Synchronisations et traitements de documents : état, nombre d'essais, dernière erreur. **Relancer**
une tâche en échec, **Annuler** une tâche en attente.

## 8. Sauvegardes (Administration → Sauvegardes)

Une sauvegarde complète (base et index) est faite **chaque nuit** et **vérifiée** par une
restauration d'essai. **Sauvegarder maintenant** : le serveur la lance dans la minute. L'historique
montre date, type, taille et état (demandée, en cours, terminée, vérifiée, en échec).

La **restauration** se fait sur le serveur, en deux étapes, et la **clé maîtresse** se sauvegarde à
part : voir [DEPLOYMENT.md §4](DEPLOYMENT.md#4-sauvegarde-et-restauration). Sans la clé maîtresse,
les secrets enregistrés (clés d'API, clés Google) ne sont pas récupérables.

Application Windows : une sauvegarde est faite automatiquement chaque semaine et avant chaque mise à jour (les 3 dernières
sont gardées, sur le même disque). Recopiez-les de temps en temps sur une clé USB : **Ouvrir le dossier**.

## 9. Dépôt et conservation (Administration → Dépôt et conservation)

| Réglage | Par défaut |
|---|---|
| « Mes documents » : dépôt de documents par chaque utilisateur, nombre par personne (1 à 100), taille par fichier (1 à 50 Mo) | fermé (5 documents, 20 Mo une fois ouvert) |
| Durée de conservation des conversations sans activité (30 jours au moins) | 365 jours |
| Durée de conservation du journal d'audit (30 jours au moins) | 365 jours |

Les réglages des réponses (extraits transmis, reconstitution, texte des questions au journal) sont
dans **Intelligence artificielle → Qualité des réponses** (§6.5) ; « Mot de passe oublié » est dans
**Connexion** (§11).

L'effacement au-delà des durées est automatique, chaque jour.

**Partage d'un site par un lien** (ADR-0101) : un site écrit par l'assistant peut être envoyé hors de l'organisation. Vous
choisissez qui peut le faire : personne, les administrateurs (réglage de départ) ou tous les utilisateurs. Resserrer la règle
arrête aussitôt les liens qu'elle ne permet plus. La carte montre les liens ouverts, leur auteur, leur date de fin et le
nombre de documents dont ils viennent ; « Arrêter » ferme un lien. Vous ne voyez pas l'adresse, qui donne la page à lire.

- La page est chiffrée par votre installation avant de partir vers la passerelle d'Archivexa, qui ne peut pas la lire.
- Un lien s'arrête seul à sa date de fin, quand le compte de son auteur est désactivé, ou quand l'auteur n'a plus accès à
  l'un des documents de la page. Le service de fond le vérifie toutes les cinq minutes.
- Création, mise à jour, prolongation et arrêt sont au journal d'audit (`share.*`, `settings.sharing`).
- Pour éteindre le partage sur toute l'installation : `URAG_SHARE_SITE=` (vide) dans la configuration, puis redémarrage. Les
  liens ouverts s'arrêtent.

**Mes documents** (ADR-0038) : chaque utilisateur dépose ses fichiers dans un espace « Mes documents ·
nom » qu'il est seul à voir ; il apparaît dans les espaces et les sources, mais n'est pas modifiable
(ni dossier ni héritage des droits) et ne compte pas dans la licence. Ne donnez pas d'autres
autorisations à ces espaces. Les dépôts sont conservés quand un compte est désactivé, et inclus dans
la sauvegarde ; pour les effacer, supprimez le dossier `depots/<organisation>/<utilisateur>` du
dossier de données. Le réglage est grisé si l'installation n'a pas de dossier de dépôt
(`URAG_UPLOADS_DIR`, prévu par défaut en mode Server).

**Bibliothèque publique** (ADR-0106) : 21 textes officiels ou sous licence libre, pour essayer Ragoria sans rien lui confier.
- **Installer** : accueil (si vous n'avez aucun document) ou **Mes documents** → « Essayer la bibliothèque publique ». Réservé aux
  administrateurs et aux gestionnaires de documents. 40 Mo sont téléchargés depuis GitHub, et chaque fichier est contrôlé.
- **Partager** : elle n'est d'abord visible que de vous. Ouvrez l'espace « Bibliothèque » à d'autres personnes comme tout espace.
- **Licence** : elle ne compte pas dans vos sources.
- **Retirer** : **Mes documents** → « Retirer la bibliothèque publique » efface les fichiers, l'espace et l'index. Vos documents ne
  changent pas.
- Ces textes portent leur année de publication. Ragoria ne dit pas s'ils ont été modifiés depuis : vérifiez auprès de l'éditeur
  avant de vous appuyer sur l'un d'eux.

## 10. Licence (Administration → Licence)

**Activer une licence** : choisir le fichier fourni par Archivexa. Sa signature est vérifiée **sur
place**, sans Internet. L'écran montre le type, l'organisation, l'échéance, les modules et les
limites (utilisateurs actifs, sources).

- Sans licence : l'installation fonctionne, signalée « non activée ».
- Licence expirée : signalée, le service **continue** ; importer la licence renouvelée.
- Les limites s'appliquent aux **ajouts** (nouveaux comptes, nouvelles sources).
- Le nom de l'organisation doit être exactement celui de la licence.

**Acheter ou renouveler en ligne** (ADR-0079) : paiement par Mobile Money ou carte sur la page
sécurisée de SasPay, au prix par utilisateur et par mois.

- Sur le site : https://ragoria.vercel.app/acheter/ ; la licence se télécharge dès le paiement confirmé
  (gardez le lien de reprise affiché), puis s'importe ici.
- Dans l'application (achat en ligne actif par défaut ; `URAG_BOUTIQUE_URL=` vide le désactive) : « Renouveler » propose au moins le nombre d'utilisateurs actifs, affiche les
  dates couvertes et le calcul avant de payer, puis active la licence **toute seule** au retour. Si la
  licence en cours court encore, la nouvelle période commence le lendemain de son échéance : aucun jour
  n'est payé deux fois. Une commande interrompue est reprise à la prochaine ouverture de l'onglet.
- Votre compte doit avoir une adresse électronique : le reçu y est envoyé.

## 10 bis. Assistance (Administration → Assistance)

Deux gestes, sans lien entre eux.

**Écrire à l'équipe Ragoria.** Choisissez le sujet, décrivez ce que vous avez fait et ce qui s'est affiché, laissez une adresse ou un
numéro WhatsApp. Une personne répond sous 24 heures. Sa réponse s'annonce en haut de votre écran et se lit dans « Vos demandes » ; dites
si elle a suffi, ajoutez un message, ou effacez tout, ici et chez l'équipe. N'écrivez jamais de mot de passe.

**Partager l'état de cette installation** (éteint par défaut). Quand quelque chose ne va pas, l'équipe voit ce qui est arrêté et vous dit
quoi faire, sans vous demander votre version ni la mémoire de l'ordinateur.

- Ce que l'équipe lira est affiché en entier avant que vous acceptiez : version, système, mémoire, place libre, ce qui marche ou non,
  nombre de documents lus et non lus par raison, licence, sauvegarde, sessions ouvertes (rôle et appareil, jamais qui), dernières erreurs.
- Ne partent jamais : vos documents et leurs noms, vos questions et les réponses, vos mots de passe, les noms et adresses des personnes.
- Le nom affiché à l'équipe et celui de l'ordinateur se changent, ou se vident.
- La fiche part toutes les six heures quand Ragoria est ouvert, et plus tôt si quelque chose change.
- « Arrêter et tout effacer » : l'équipe n'a plus rien de cette installation.
- Vous préférez ne rien partager ? « Copier la fiche », puis collez-la dans votre message.

L'équipe ne peut ni ouvrir, ni régler, ni lancer quoi que ce soit chez vous. Pour retirer la fonction de toute l'installation :
`URAG_ASSISTANCE=0`.

## 11. Connexion (Administration → Connexion)

### 11.1 Annuaire de l'entreprise : connexion unique (ADR-0064)

Vos collègues se connectent avec le compte de leur annuaire (Microsoft Entra ID, Okta, Google
Workspace, Keycloak… : tout annuaire **OpenID Connect**). Carte « Annuaire de l'entreprise » :

1. **Dans l'annuaire**, créez une application de type « Web » et déclarez comme adresse de
   redirection l'**adresse de retour** affichée sur la carte (bouton « Copier »). Notez
   l'identifiant de l'application (client ID) et créez un secret.
   - *Microsoft Entra ID* (libellés de la console en anglais) : « App registrations » →
     « New registration », plateforme « Web », « Redirect URI » = adresse de retour ; secret dans
     « Certificates & secrets ». Émetteur : `https://login.microsoftonline.com/<ID du locataire>/v2.0`.
   - *Okta* : « Applications » → « Create App Integration » → « OIDC - OpenID Connect » →
     « Web Application », « Sign-in redirect URIs » = adresse de retour. Émetteur :
     `https://<votre domaine Okta>` (ou celui du serveur d'autorisation que vous utilisez).
   - Autre annuaire : l'émetteur est l'adresse dont `/.well-known/openid-configuration` décrit
     l'annuaire (voir sa documentation).
2. **Dans Ragoria**, saisissez le nom du bouton (« Microsoft », « Okta »…), l'émetteur, puis
   **« Vérifier »** : Ragoria lit le document de découverte et confirme (ou dit ce qui ne va pas).
   Recopiez l'identifiant et le secret (chiffré, jamais réaffiché), les domaines autorisés.
3. Cochez **« Afficher le bouton sur l'écran de connexion »** et enregistrez.

Options :

- **Créer le compte à la première connexion** : sinon, seuls les comptes existants (même adresse)
  peuvent se connecter. Exige des domaines autorisés ; le compte créé a le rôle « utilisateur » et
  compte dans la licence.
- **Connexion par l'annuaire obligatoire** : le mot de passe est refusé aux utilisateurs. **Les
  administrateurs gardent le leur** : c'est l'accès de secours si l'annuaire est indisponible ou
  mal réglé (lien « Se connecter avec un identifiant et un mot de passe » sous le bouton).

Le badge **SSO** dans la liste des utilisateurs signale les comptes déjà rattachés à l'annuaire.

### 11.2 Provisionnement automatique : SCIM

L'annuaire crée les comptes, les tient à jour et les **désactive au départ** d'une personne ; ses
groupes deviennent des groupes Ragoria (les accès aux espaces donnés à ces groupes suivent donc
l'annuaire). Carte « Provisionnement automatique (SCIM) » :

1. **« Générer un jeton »** : le jeton est montré **une seule fois** ; copiez-le aussitôt.
2. Dans l'annuaire, configurez le provisionnement avec l'**adresse SCIM** de la carte et ce jeton :
   - *Microsoft Entra ID* : « Enterprise applications » → votre application → « Provisioning »,
     mode « Automatic », « Tenant URL » = adresse SCIM, « Secret Token » = jeton, puis
     « Test Connection ».
   - *Okta* : dans l'application, activez SCIM ; « SCIM connector base URL » = adresse SCIM,
     « Unique identifier field for users » = `userName`, authentification « HTTP Header » avec le
     jeton.
3. Assignez les personnes et les groupes à l'application dans l'annuaire.

À savoir : l'annuaire **ne donne aucun rôle** (les rôles se décident ici) et ne touche jamais aux
mots de passe ; il ne peut pas désactiver le dernier administrateur actif ; un groupe créé à la main
dans Ragoria n'est pas modifié, sauf si l'annuaire envoie un groupe du même nom. Le badge
**Annuaire** marque les comptes et groupes tenus par l'annuaire : faites-y vos changements (ceux
faits ici seraient remplacés au prochain passage). **Remplacer** le jeton arrête aussitôt l'ancien ;
**Révoquer** arrête le provisionnement sans toucher aux comptes existants.

### 11.3 Google, GitHub et mot de passe oublié

Connexion par **Google** ou **GitHub** : identifiant et secret client de l'application créée chez
le fournisseur, adresse de redirection affichée à déclarer chez lui, domaines autorisés
(facultatif). Par défaut, **aucun compte n'est créé** : la connexion n'aboutit que si un compte
actif existe déjà avec la même adresse électronique, vérifiée par le fournisseur.

**Créer le compte à la première connexion Google** (ADR-0075) : avec ce réglage et au moins un
domaine autorisé (obligatoire), une personne dont l'adresse Google vérifiée appartient à l'un de ces
domaines obtient un compte « Utilisateur » dès sa première connexion, dans la limite de la licence,
et reçoit un courriel de bienvenue. Une adresse hors domaine n'ouvre jamais rien.

**Mot de passe oublié** (même écran, carte « Récupération de compte ») : proposer « Mot de passe
oublié ? » sur l'écran de connexion, avec une consigne facultative (désactivé par défaut).

Même écran : **autoriser chaque utilisateur à connecter son Google Drive personnel**. Google classe
cet accès comme « restreint » : sans validation de l'application par Google, seuls les comptes de
test déclarés (100 au plus) peuvent l'utiliser. Application Windows : ID client de type
« Application de bureau » (procédure dans [DESKTOP.md](DESKTOP.md)).

### 11.4 Connecteurs en un clic (ADR-0071)

Carte « Connexion des connecteurs en un clic » : une ligne par service (Notion, Microsoft 365,
Google Drive). À faire une fois, chez le service, puis ici.

- **Adresse de retour** : affichée sur chaque ligne ; déclarez-la chez le service. Elle suppose
  que Ragoria est joignable à son adresse publique (`URAG_PUBLIC_URL`).
- **Notion** : dans le portail des développeurs de Notion (« Developer connections » →
  « New connection »), choisissez l'authentification **OAuth**, ajoutez cette adresse de retour,
  limitez l'installation à vos espaces de travail (ou faites-en une intégration publique), et
  gardez seulement la capacité « Lire le contenu ». Recopiez ici l'**OAuth client ID** et
  l'**OAuth client secret**.
- **Microsoft 365** : dans Microsoft Entra, inscrivez une application **multilocataire**
  (« comptes dans un annuaire organisationnel »), plateforme « Web » avec cette adresse de retour,
  autorisations d'application `Sites.Read.All`, `Files.Read.All`, `User.Read.All` et
  `GroupMember.Read.All`, puis un secret client. Recopiez ici l'identifiant et le secret.
- **Google Drive** : dans Google Cloud, activez Drive API et Admin SDK API, puis créez un
  identifiant client OAuth « Application Web » avec cette adresse de retour. Pour votre seule
  organisation, choisissez un écran de consentement « Interne ». Sans déclaration ici, Ragoria
  réutilise l'application Google de la connexion (§11.3), si elle existe.

Si Ragoria est ouvert à une autre adresse que celle de retour (un relais, par exemple), la carte
le signale : réglez `URAG_PUBLIC_URL` sur l'adresse utilisée. Dans l'application Android, la
connexion par lien se fait depuis Chrome.

Le secret est chiffré et jamais réaffiché : laissez le champ vide pour garder l'ancien.
**Retirer** efface l'application et son secret ; les sources déjà créées ne bougent pas. Une
application déclarée pour toute l'installation (variables `URAG_CONNECT_*`, voir DEPLOYMENT) sert
quand l'organisation n'en déclare pas ; la ligne indique d'où vient celle utilisée.

### 11.5 Courriels automatiques (ADR-0075)

Carte **Courriels automatiques** : serveur d'envoi (SMTP), port, chiffrement (STARTTLS, SSL, ou
aucun sur un réseau interne, sans mot de passe), identifiant et mot de passe du compte d'envoi (le
mot de passe est chiffré et jamais réaffiché), adresse et nom d'expéditeur. Exemples : Gmail
(`smtp.gmail.com`, 587, STARTTLS, avec un **mot de passe d'application** Google), Microsoft 365
(`smtp.office365.com`, 587), Brevo, Mailjet, OVH. **Envoyer un essai** vérifie le réglage
immédiatement et affiche l'erreur exacte du serveur en cas d'échec.

**Hébergeur qui bloque les envois SMTP** (message « … ne répond pas sur le port … ») : choisissez
le mode **« API Brevo (HTTPS) »** et collez une **clé API** Brevo (`xkeysib-…`, Brevo → SMTP et API
→ Clés API et MCP), pas une clé SMTP. L'envoi passe alors par HTTPS (port 443), jamais bloqué.
L'adresse d'expédition doit être validée dans Brevo.

Une fois activé, Ragoria envoie seul :
- le **courriel de bienvenue** à la création d'un compte (§3) ;
- le **lien « Mot de passe oublié »** depuis l'écran de connexion, si la récupération de compte est
  ouverte (§11.3) : 3 demandes par compte et par heure au plus ;
- le **courriel de bienvenue Google** à la création d'un compte par Google (§11.3) ;
- les **identifiants de démonstration** demandés sur le site (instance de démonstration).

**Le mot-sceau** : quand quelqu'un demande un lien, l'écran affiche un mot (par exemple RIVAGE) ;
le courriel porte le même mot dans son objet et en tête. Dites à vos utilisateurs : un courriel
sans ce mot, ou avec un autre, n'est pas de Ragoria.

Le journal d'audit trace chaque envoi (`mail.send`) avec le type et le **domaine** du destinataire,
jamais l'adresse complète ni le contenu. Sans réglage dans l'organisation, le serveur de
l'installation (`URAG_SMTP_*`) est utilisé ; désactiver la carte coupe tous les courriels de
l'organisation.

## 12. Tableau de bord (administrateurs documentaires)

Sources actives, documents indexés, fragments, tâches en cours, erreurs, part des réponses jugées
utiles (👍/👎 sur 30 jours), état des services, modèle de réponse, politique d'IA, consommation sur
30 jours et activité récente.

Surveillez en priorité : **erreurs** (documents en échec), **tâches** qui s'accumulent, réponses
jugées **à revoir**.

## 13. Journal d'audit (auditeurs et administrateurs)

Toutes les actions sensibles : connexions, questions, ouvertures de documents (et refus), pages affichées sous une réponse,
modifications de sources, de droits, de comptes, sauvegardes, appels aux IA externes (y compris les
transcriptions vocales, sans contenu), passages suspects écartés (tentatives d'injection dans un
document). Filtrage par action, par résultat (réussite ou refus) et par période.

Le journal ne contient **jamais** les réponses, les extraits de documents, le son ni les secrets. Le
texte des questions n'y figure que si le réglage est activé.

## 14. Bonnes pratiques de sécurité

- Un compte par personne ; pas de compte partagé. Rôles au plus juste.
- Désactiver immédiatement le compte d'une personne qui part.
- Vérifier les correspondances **proposées** avant de les confirmer.
- Ne cocher « visibles par l'espace » que pour des dossiers dont tout l'espace peut tout lire.
- Exporter la **clé maîtresse** et la ranger hors du serveur ; copier les sauvegardes hors du
  serveur.
- Fixer des **plafonds** de consommation externe ; choisir « IA locale uniquement » pour les
  documents qui ne doivent pas sortir.
