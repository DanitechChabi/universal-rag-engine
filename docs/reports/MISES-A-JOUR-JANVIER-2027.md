# Passer à une nouvelle version sans rien perdre — compte rendu, 2 janvier 2027

Objet : préparer la version Windows 0.5.0. Décisions : [ADR-0141](../DECISIONS/ADR-0141-mises-a-jour-sans-rien-perdre.md),
[ADR-0142](../DECISIONS/ADR-0142-relire-sans-perdre.md) et [ADR-0143](../DECISIONS/ADR-0143-dossi-dans-l-application.md).

Le passage d'une version à l'autre n'avait jamais été vécu comme un client le vit : une version installée, des papiers lus, des
conversations, puis l'installateur de la suivante par-dessus. C'est ce qui a été fait, ici et sous Windows, et c'est ce qui a montré les
défauts corrigés plus bas.

## 1. Fonctions réalisées

| Fonction | Où |
|---|---|
| Annonce d'une version plus récente, avec ce qu'elle apporte ; « Plus tard » donne une semaine de calme | en haut de l'écran, Paramètres, menu près de l'horloge |
| Une fois à jour, chacun lit ce qui a changé ; l'administrateur en lit un peu plus | accueil |
| Installateur en français qui remplace sur place, attend que Ragoria soit fermé, puis le rouvre ; il refuse de revenir en arrière | Windows |
| Même adresse locale d'une ouverture à l'autre : thème, menu et visite retenus | application |
| Fenêtre à la taille de l'écran ; discrète quand elle est lancée avec Windows | application |
| Documents mieux lus relus tout seuls, sans jamais manquer aux réponses | arrière-plan |
| « Aide » sur chaque écran : Dossi répond avec des fiches rédigées, sans IA, puis entoure le vrai bouton | application, F1 |
| « Comment mettre à jour ? » : une fiche et l'endroit montré dans l'application, une réponse toute prête sur le site | application, site |
| Une version sans phrase disant ce qu'elle apporte ne peut pas être publiée | `tools/publier_installateur.py` |

Ce qui n'existe pas ailleurs, à notre connaissance : la construction installe la version que les clients ont aujourd'hui, lui fait lire des
papiers, puis appuie sur les vrais boutons du nouvel installateur et vérifie que chaque papier répond encore.

## 2. Fichiers principaux

- Cœur : `core/src/urag_core/mises_a_jour.py`, `nouveautes.json`, `ingestion/__init__.py` ; base : migration `0043_relecture_des_documents`.
- API : `routes/mises_a_jour.py` ; écran : `components/Updates.tsx`, `settingsIndex.ts`.
- Windows : `apps/desktop/src-tauri/installer-hooks.nsh`, `src/lib.rs`, `icons/installateur.bmp` ; `services/desktop/…/launcher.py`.
- Aide : `guide.ts`, `help.ts`, `components/{Help,Dossi,pointing}.tsx` ; site : `questions-{fr,en}.js`, pages Installer et Confidentialité.
- Essais Windows : `tools/desktop_maj.py`, `tools/fenetres.py`, `.github/workflows/desktop.yml`.
- Réglage : `URAG_UPDATE_SITE` (vide : aucune demande).

## 3. Essais

| Essai | Résultat |
|---|---|
| Suite Python complète | 1 519 réussis, 40 ignorés (services absents ici) |
| Interface (`vitest`) | 339 réussis |
| Parcours dans Chromium | 114 réussis, dont chaque « Me montrer » sur ordinateur et sur téléphone |
| Site, passerelle, base du site | 133, 72 et 5 réussis |
| De la 0.4.0 à la 0.5.0 sur cette machine, douze papiers de sept formats, fermeture normale puis arrêt brutal | tout répond ; quatre papiers que la 0.4.0 lisait mal sont lus en entier |
| De la 0.3.1 à la 0.5.0, mêmes papiers | tout répond |
| Installateur sous Wine : première installation, mise à jour, réparation, version plus ancienne refusée | réussi |
| Vrai Windows : première installation, mise à jour par-dessus la version en ligne | voir la section 6 |

## 4. Anomalies trouvées et corrigées pendant le travail

- **Un fichier mieux lu disparaissait des réponses** : refusé par la base, puis déclaré « en échec » (ADR-0142).
- **Un document manquait pendant sa relecture**, alors que la lecture d'avant était juste.
- **Un document retiré puis remis à sa place** n'était plus trouvé par le sens.
- **L'installateur proposait de désinstaller**, puis d'effacer les données, et copiait pendant que la base tournait encore.
- **Personne n'était prévenu** d'une nouvelle version.
- **Thème, menu et visite oubliés** à chaque ouverture.
- **Le bas de la fenêtre passait sous la barre des tâches** sur un petit écran.
- **Lancé avec Windows, Ragoria s'affichait** si sa fenêtre était ouverte au dernier arrêt.
- **Une IA en ligne coupée par l'administrateur pouvait servir trente secondes de plus**, si une autre page lisait les réglages à cet instant.

## 5. Limites connues

- Les clients en 0.4.0 ne sont pas prévenus par l'application : ils trouvent la 0.5.0 sur le site.
- Windows affiche encore « éditeur inconnu » au téléchargement : l'installateur n'est pas signé (docs/DESKTOP.md).
- Le fichier se télécharge dans le navigateur : il n'est pas lancé par Ragoria, tant qu'il n'est pas signé.

## 6. Vrai Windows

Construction `53287120394` (commit `b110b2f`), celle qui est publiée, entièrement verte, captures relues une à une.

| Ce qui a été vécu | Résultat |
|---|---|
| Une journée : dossiers lus, recherche, clé USB retirée puis remise, sauvegarde, arrêt brutal, IA sans Internet | réussi |
| Première installation, fenêtre de 1024 × 720 sur un écran de 1024 × 768 | la fenêtre tient |
| Lancement avec Windows | aucune fenêtre affichée |
| La 0.4.0 publiée, installée et remplie de quatre papiers, puis « Suivant », « OK », « Fermer » du nouvel installateur | mise à jour en 48 secondes |
| Après la mise à jour | les quatre papiers répondent, la conversation est là, la base a été copiée avant, ce qui a changé est annoncé en trois lignes |
| Paquet du Microsoft Store, installé et ouvert | réussi |
| Vitesse de lecture sur cet ordinateur à quatre cœurs (`tools/mesurer_lecture.py`) | de 30 à 98 pages tapées et de 10 à 19 pages scannées par minute, selon la machine reçue |

Vu sur les captures et corrigé avant de publier : six nouveautés d'un coup cachaient la question sur un petit écran, avec deux barres de
défilement côte à côte. Trois s'affichent, les autres s'ouvrent d'une touche ; l'accueil n'a plus qu'une barre. Ce qui attendait un
client le premier jour a été corrigé aussi : [PREMIER-JOUR-JANVIER-2027.md](PREMIER-JOUR-JANVIER-2027.md).

## 7. Suite

- Publication de la 0.5.0, accordée par le porteur du projet le 2 janvier 2027, puis mise en ligne des pages du site qui la décrivent.
