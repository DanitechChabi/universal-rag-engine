# ADR-0106 — Bibliothèque publique, documents privés fermés à la démonstration, et « Vos documents » à l'accueil

- Statut : acceptée
- Date : 23 décembre 2026
- Demande du porteur du projet : « Telecharge une vingtaine de documents pour Ragoria. Ceux qui sont là sont privés […]. À
  l'ouverture du compte l'utilisateur doit voir les documents qu'il a et qu'il peut questionner. »
- Modifie : ADR-0077 (préparation de la démonstration au démarrage)

## Contexte

1. À chaque démarrage, le serveur de démonstration ouvrait aux visiteurs tout espace alimenté par un dossier du serveur
   (ADR-0077). Ce dossier contenait des documents privés : jusqu'au 23 décembre 2026, un visiteur pouvait les lire.
2. Sans eux, un visiteur n'a plus rien à questionner. Une personne qui installe Ragoria non plus.
3. L'accueil ne disait pas quels documents la personne peut questionner : elle devait le deviner.

## Décision

### Aucun espace ouvert d'office

- Le démarrage n'ouvre plus aucun espace existant au groupe « Démonstration ». Les accès donnés par les versions précédentes
  sont retirés **une fois** (réglage `demo_acces_fermes`) ; ensuite, seul un administrateur en ouvre.
- En attendant que le serveur prenne cette version, le site retire lui-même ces accès avant chaque création de compte
  (`site/api/demande-demo.js`).
- Aucun document n'est supprimé : l'administrateur les voit toujours et en dispose.

### Une bibliothèque publique de 21 documents

- Textes officiels (OHADA, Bénin, UMOA, BCEAO, OAPI) et publications sous licence libre (OIT, ANSSI, Banque mondiale), rangés
  en six thèmes. Les textes officiels ne sont pas protégés (Accord de Bangui, annexe VII, « Objets non protégés »). Chaque
  document porte son éditeur, son adresse d'origine, sa licence et ce qui a été modifié.
- **Les fichiers ne sont ni dans Git ni dans l'image** : ils sont dans le dépôt public de téléchargement, à une version figée.
  Ragoria livre seulement leur catalogue (`bibliotheque.json`), avec taille et empreinte SHA-256. Un fichier différent est
  refusé et n'est jamais gardé.
- **Rien n'est téléchargé sans un geste** (40 Mo), sauf sur une démonstration publique, où elle est préparée au démarrage.
- **Droits ordinaires** : un espace « Bibliothèque » et une source, visibles de la seule personne qui l'installe, puis de ceux à
  qui un administrateur l'ouvre. Le lecteur de dossiers n'accepte ce dossier qu'avec la liste des noms du catalogue : un autre
  fichier rangé là par erreur n'est jamais lu.
- **À part** : hors du compte des sources de la licence et des « documents à soi ». Retirée, elle disparaît en entier et ne
  revient pas d'elle-même.
- **Réseau coupé** : les petits fichiers viennent d'abord, ce qui est arrivé se lit déjà, le reste reprend seul.
- **Fichiers disparus** (sauvegarde restaurée sur une autre machine) : ils sont redemandés avant toute lecture du dossier, pour
  qu'aucun document ne quitte l'index.

### « Vos documents » à l'accueil

- Un bloc sous la zone de question dit combien de documents la personne peut questionner, en montre six choisis dans des
  groupes différents, et ouvre chacun sur : deux questions prêtes, « Poser ma question », « Résumer », « Lire ».
- La liste vient de `GET /me/readable`, qui applique les mêmes droits que la recherche : ce qu'on y voit se questionne, et ce
  qu'on ne voit pas n'est ni compté ni nommé.
- **La touche propre à Ragoria** : pour la bibliothèque, chaque question prête annonce **la page où se trouve la réponse**. La
  personne vérifie Ragoria dès sa première question, document en main.
- Rien encore : le bloc propose d'ajouter un document, ou la bibliothèque si la personne gère les documents.

### Pages blanches

Un PDF publié contient souvent des pages blanches. Elles passaient par la lecture d'image, puis par la relecture
du second moteur (environ 0,8 Go de mémoire, ADR-0074), et faisaient signaler le document comme incomplet. Une page dont l'image n'a qu'une teinte n'est plus ni lue ni
signalée ; un simple numéro de page suffit pour qu'elle soit lue.

## Alternatives écartées

- **Documents dans l'image du serveur** : 40 Mo de plus pour tous, y compris pour qui n'en veut pas.
- **Téléchargement direct chez chaque éditeur** : adresses qui changent, sites qui refusent les programmes, contenu non
  contrôlé.
- **Documents inventés** : une réponse ne pourrait être vérifiée nulle part.
- **Supprimer les documents privés du serveur** : ils appartiennent au porteur du projet.
- **Bibliothèque installée d'office partout** : un cabinet n'attend pas des textes qu'il n'a pas choisis au milieu des siens.

## Conséquences

- 40 Mo dans le dossier de données et un accès à `raw.githubusercontent.com` pour qui la demande. Dossier fixé par
  `URAG_LIBRARY_DIR` ; sans lui, la bibliothèque n'existe pas.
- Ajouter ou remplacer un document : dépôt public, puis nouveau catalogue avec une version de plus. Les installations suivent à
  la mise à jour sans que les accès changent.
- Ces textes sont figés à leur date de publication. L'année et la page d'origine sont affichées ; Ragoria ne dit pas si un
  texte est encore en vigueur.
