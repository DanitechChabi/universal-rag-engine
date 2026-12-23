# Bibliothèque publique et « Vos documents » — compte rendu

23 décembre 2026. ADR-0106.

## Pourquoi

Le porteur du projet a demandé trois choses : une vingtaine de documents pour Ragoria, des documents privés qui ne servent plus à
la démonstration, et un accueil qui montre à chaque personne ce qu'elle peut questionner.

En vérifiant, nous avons constaté que **les visiteurs de la démonstration pouvaient lire les documents privés du serveur** : chaque
démarrage ouvrait d'office au groupe « Démonstration » les espaces alimentés par un dossier (ADR-0077). Un compte d'essai en
voyait 25 à 10 h 14 (UTC). L'accès a été retiré depuis le site le même jour ; à 10 h 16, le même compte n'en voyait plus aucun.
Aucun fichier n'a été supprimé.

## Ce qui change

| Avant | Maintenant |
|---|---|
| Démonstration : espaces du serveur ouverts aux visiteurs à chaque démarrage | Aucun espace ouvert d'office ; accès anciens retirés une fois ; seul un administrateur en ouvre |
| Rien de public à questionner | 21 documents officiels ou sous licence libre, en six thèmes, avec éditeur, licence et adresse d'origine |
| L'accueil ne disait pas quels documents la personne a | « Vos documents » : le nombre, six exemples variés, la liste complète et la recherche d'un titre |
| Des questions à inventer | Deux questions prêtes par document, avec la page où se trouve la réponse |
| Compte sans document : aucun point de départ | « Ajouter un document », ou « Essayer la bibliothèque publique » |
| Page blanche d'un PDF : lue comme une image et signalée comme illisible | Ni lue ni signalée |

## Fichiers

- Moteur : `core/src/urag_core/library.py` et `bibliotheque.json` (catalogue), `extraction` (pages blanches), `ingestion` (petits
  fichiers d'abord), lecteur de dossiers (`only_names`), worker (tâche `fetch_library`).
- Interface de programmation : `routes/library.py` (`/me/readable`, `/library`).
- Écrans : `components/ReadableDocuments.tsx`, `pages/Assistant.tsx`, `pages/MyDocuments.tsx`.
- Démonstration : `demo_service.py`, `site/api/demande-demo.js`.
- Installation : `compose.yml`, `install-server.sh`, `upgrade.sh`, `codespaces-maj.sh`, `preparer-demo-publique.sh`.
- Documents : dépôt public `ragoria-telechargements`, dossier `bibliotheque`.

## Essais exécutés

| Essai | Résultat |
|---|---|
| Suites Python | 1 071 essais réussis, dont 260 d'intégration ; 25 ignorés (modèles ou services absents ici) |
| Écrans (vitest) | 180 réussis |
| Parcours dans le navigateur | 87 réussis, dont 2 nouveaux |
| Vrai téléchargement des 21 fichiers par le code livré | 21 reçus, empreintes conformes |
| Lecture des 21 documents dans une application d'essai | 21 prêts, 31 secondes |
| 42 questions prêtes : page annoncée relue dans le texte | 42 sur 42 |
| 42 questions prêtes : page annoncée parmi les 10 passages trouvés, recherche limitée au document | 42 sur 42 (31 sur 42 dans toute la bibliothèque, avec le moteur d'essai, moins fin que le vrai) |
| Site | 38 réussis |

## Anomalies trouvées et corrigées pendant le travail

- La liste de noms du lecteur de dossiers cassait la lecture de « Mes documents » : vu par les suites, corrigé avant tout envoi.
- L'état « attend la connexion » ne s'affichait pas pendant l'attente entre deux essais : corrigé.
- Une sauvegarde restaurée ailleurs aurait retiré la bibliothèque de l'index : les fichiers sont maintenant redemandés d'abord.

- **Bonne source retirée** : à la première question posée sur la démonstration, la réponse était juste (22 000 FCFA) mais annoncée
  sans preuve, car le document écrit « 22.000 ». Les nombres sont maintenant comparés par leur valeur (ADR-0107). Sur les 547
  montants et décimales des 21 documents, 248 étaient dans ce cas ; plus aucun maintenant.

- **Lecture trop lourde pour un petit serveur** : la démonstration n'avait pas fini de lire la bibliothèque au bout
  d'une heure, et elle a été interrompue deux fois pendant cette lecture (vers 11 h 25 pour dix-huit minutes, puis vers 11 h 54 pour
  deux minutes, UTC). La bibliothèque est maintenant livrée déjà calculée
  (ADR-0108). Dans l'application hébergée complète, bridée à 1,25 cœur et 4 Gio : 21 documents prêts en 31 secondes, 3 278
  passages repris, aucun calculé. Avant, sur quatre cœurs : 12 minutes.
- **Boîte noire** : après un arrêt brutal provoqué exprès, l'application est repartie et sa console a donné l'heure, la mémoire et
  le disque du dernier état connu.

- **Questions prêtes posées à la démonstration**, une par document, avec l'IA en ligne : 21 réponses sur 21, dont 19 justes avec
  la bonne page. Les deux autres ont servi à corriger Ragoria (ADR-0110) : congés payés, réponse juste annoncée sans source, car
  la loi écrit « trente jours » ; arbitrage, délai d'un cas particulier donné comme règle générale.
- **IA occupée** : la question était abandonnée pour deux secondes d'attente. Elle attend maintenant et repart seule.
- **Image publiée sans avoir démarré** : GitHub la démarre désormais pour de bon, la tue et la relance avant de la publier
  (ADR-0109).

## Ce qui n'est pas prouvé

- La cause de ces interruptions : ici, la même lecture n'a jamais dépassé 2,1 Go de mémoire sur 4. Une troisième, vers 12 h 19, a duré
  vingt-trois minutes et s'est terminée avec la nouvelle version en place : au moins une partie vient des mises à jour chez
  l'hébergeur. La boîte noire le dira si cela se reproduit.
- La deuxième question prête de chaque document n'a pas été posée à l'IA en ligne : seules sa page et la recherche sont vérifiées.
- Ragoria ne sait pas si un texte officiel a été modifié depuis sa publication. L'année et l'adresse d'origine sont affichées.
