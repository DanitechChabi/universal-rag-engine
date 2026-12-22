# ADR-0095 — L'application Windows se débrouille seule

- Statut : proposée
- Date : 22 décembre 2026
- Complète : ADR-0033 (application Windows), ADR-0090 (papiers et échéances), ADR-0094 (IA de cet ordinateur)

## Contexte

Demande du porteur du projet : une application de bureau « très complète, sans faille, facile à utiliser même
pour des gens lambda ». Une relecture complète a montré l'inverse sur plusieurs points :

- la personne devait savoir ce qu'est une source et retrouver ses dossiers elle-même ;
- un dossier ajouté n'était **jamais relu** : un nouveau papier restait invisible ;
- une clé USB débranchée, un partage éteint ou un dossier non monté **faisait oublier tous ses documents** (vrai
  aussi sur la version serveur) ;
- « Sauvegarder maintenant » ne faisait rien sur le poste, et aucune sauvegarde n'était régulière ;
- un arrêt brutal pouvait empêcher de redémarrer, et une base abîmée laissait un message technique sans issue ;
- glisser un fichier dans la fenêtre ne marchait pas, et les dossiers d'un autre disque étaient refusés.

## Décision

1. **« Où sont vos papiers ? »** À la première ouverture, Ragoria montre les dossiers habituels de Windows qui
   contiennent des papiers, décrits comme on en parlerait : « 214 papiers · surtout des PDF · le dernier hier ». Un
   seul bouton. Le comptage ne lit que les noms, les tailles et les dates, et rien n'est lu avant l'accord.
2. **Relus toutes les trois minutes.** Une empreinte de la liste des fichiers évite tout travail quand rien n'a
   changé. Une relecture complète a lieu chaque jour.
3. **Un disque absent n'efface rien.** Dossier introuvable : les documents restent, la source « attend » et l'écran
   dit pourquoi. Dossier soudain vide : ses documents sont gardés vingt-quatre heures avant d'être retirés.
4. **Les fichiers restés dans le nuage ne sont pas téléchargés** à la place de la personne. Ceux qui avaient déjà
   été lus restent consultables ; les autres sont comptés à part, sans être présentés comme des erreurs.
5. **Depuis l'Explorateur** : « Demander à Ragoria » sur un papier, « Lire ce dossier avec Ragoria » sur un dossier, et
   « Envoyer vers ». Jusqu'à cinq fichiers arrivent joints à la question. Un papier déjà lu est interrogé tel
   quel, sans copie. Un dossier demande toujours l'accord.
6. **Un raccourci clavier** ouvre Ragoria prêt à écrire. S'il est pris par un autre logiciel, l'écran le dit.
7. **Un seul rappel par jour**, à partir de huit heures : échéance du jour, du lendemain ou dans trois jours.
8. **« État de Ragoria »** : un verdict en une phrase, le plus grave en premier, et un seul bouton « Réparer ». Il
   remet dans l'index ce qui manque sans relire les fichiers, et retente ce qui avait échoué. Rien n'est supprimé
   des documents de la personne.
9. **Sauvegarde chaque semaine**, trois copies gardées. Si la base ne s'ouvre plus, l'écran de démarrage propose
   de remettre la dernière, avec sa date ; la base abîmée est mise de côté, jamais effacée.
10. **Les réglages de la fenêtre s'appliquent à l'instant**, et un refus de Windows remet l'interrupteur à sa place.
11. **L'IA en ligne ne répond plus** (connexion coupée, questions du jour épuisées) et celle de l'ordinateur n'est pas
    installée : elle est proposée sous le message d'erreur. L'installation avance sur place, puis « Reposer ma question »
    reprend là où la personne s'était arrêtée. Muet si l'ordinateur n'a pas assez de mémoire.

## Touche propre à Ragoria

La petite pile de papiers à côté de chaque dossier grandit avec ce qu'il contient : on voit où sont ses papiers avant
même de lire les chiffres.

## Sécurité

- Les routes `/api/v1/desktop/*` n'existent qu'en mode poste. Annoncer un fichier demande un secret tiré au
  hasard à chaque démarrage, connu de la fenêtre seule. La page ne reçoit que des identifiants opaques.
- Les dossiers de Windows, des logiciels, de leurs réglages et de Ragoria lui-même ne sont jamais lus. Ceux d'un autre
  compte de l'ordinateur sont protégés par Windows.
- La politique de contenu de la page n'autorise que l'adresse interne de la fenêtre en plus du service local.
- Les menus de l'Explorateur sont écrits pour le compte courant, et retirés à la désinstallation.

## Alternatives écartées

- **Surveiller les dossiers en continu** : fragile sur les partages réseau et OneDrive ; trois minutes suffisent.
- **Lire tout l'ordinateur d'office** : contraire à l'accord demandé.
- **Menu principal de Windows 11** : il demande un paquet signé. Les commandes sont dans « Afficher plus d'options ».
- **Sauvegarde en ligne** : les documents quitteraient l'ordinateur sans demande explicite.

## Conséquences

- **Les copies restent sur le même disque** : elles ne protègent ni d'un vol ni d'une panne. L'écran le dit et
  propose de les recopier sur une clé USB.
- **Les fichiers déposés dans « Mes documents » ne sont pas dans la sauvegarde** de la base (dossier `depots`).
- Testé sous Linux (vrai lanceur, vraies pannes provoquées), menus d'installation sous Wine, code Windows
  compilé seulement. **À essayer sur un vrai PC** avant diffusion.
