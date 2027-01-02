# Premiers pas et essai avec son document — compte rendu, 1er janvier 2027

Suite du message d'une archiviste : « je ne comprends rien à l'application », ni à la page d'accueil. Le compte rendu du
31 décembre (`SITE-CLARTE-DECEMBRE-2026.md`) traitait l'accueil. Celui-ci traite ce qui vient après : installer, ouvrir
l'application, essayer avec ses propres papiers.

## 1. Ce qui arrêtait les gens

| Constat | Ce qui a changé |
|---|---|
| Installer : trois écrans de Windows font peur, et rien ne les annonce | Une page « Installer » où chaque écran est dessiné, avec le bouton à toucher |
| « Indexé » : pour un archiviste, c'est choisir des mots-clés | « Lu », partout dans l'application |
| Une visite en huit étapes cachait le premier écran | Elle ne s'impose plus ; une bulle montre la preuve après la première réponse |
| 1,3 Go à télécharger au premier lancement, puis une erreur à la première coupure | Taille reçue, temps restant, reprise seule |
| « Et avec mes documents à moi ? » demandait un formulaire et un envoi | Un PDF ou un Word lu dans le navigateur, jamais envoyé |
| Une école ou une clinique ne se reconnaissait dans aucun exemple | Deux métiers de plus, avec leur essai, leur page et leur fiche |
| Toucher une source montrait un extrait de texte, parfois plein de fautes de lecture | La vraie page du document, la phrase surlignée, même sur un scan |

## 2. Fonctions réalisées

| Fonction | Fiche | PR |
|---|---|---|
| Page « Installer », dessinée étape par étape (Windows, Android, navigateur, équipe) | ADR-0130 | 18 |
| Application : mots simples, bulle de la preuve, page écrite sous la réponse, téléchargement qui reprend seul | ADR-0131 | 19 |
| Site : « Et avec un document à vous ? » | ADR-0132 | 20 |
| Site : écoles et universités, cliniques et centres de santé ; menu « Essayer avec votre document » | ADR-0123 | 22 |
| Application : « vos documents » à la personne seule, menu « Agents IA » | ADR-0131 | 23 |
| Site : lecteur de PDF chargé pendant le choix du fichier, menu sur une ligne dans Safari | ADR-0132 | 24 |
| Application : la vraie page sous chaque source, en grand au toucher ; « Lire » un PDF page à page | ADR-0133 | 25 |
| Site : le PDF choisi s'ouvre en vraie page, sa première page dès le choix, la phrase surlignée | ADR-0134 | 26 |

## 3. Fichiers principaux

- Application : `apps/web/src/i18n.ts`, `components/Tour.tsx`, `pages/Assistant.tsx`, `proof.ts` ;
  `components/PageProof.tsx`, `pageProof.ts`, `core/src/urag_core/page_image.py`, `services/api/src/urag_api/routes/documents.py` ;
  `services/desktop/src/urag_desktop/models.py`, `launcher.py`, `local_ai.py` ; `apps/desktop/ui/splash.js`.
- Site : `site/votre.js`, `site/lib/` (pdf.js et ses décodeurs d'images), `site/installer.css`, `site/installer.js`, `tools/site/installer.mjs`,
  `tools/site/metiers.mjs`, `tools/site/gabarit.mjs`, `site/essai-fr.js`, `site/essai-en.js`.
- Essais : `site/tests/votre.test.mjs`, `site/tests/essai.test.mjs`, `apps/web/src/vocabulaire.test.ts`,
  `apps/web/tests/e2e/parcours.spec.ts`, `services/desktop/tests/`.

## 4. Essais exécutés

| Essai | Résultat |
|---|---|
| Site, `node --test site/tests/*.test.mjs` | 92 réussis, 0 échec |
| Site dans WebKit, le moteur de Safari, `tools/site/safari.py` : 51 pages, trois largeurs, un texte et un PDF lus, encre sous le surligneur | rien à signaler |
| Interface de l'application, `vitest run` | 244 réussis |
| Python, toute la suite (moteur, API, connecteurs, essais de bout en bout) | 1406 réussis, 40 ignorés (services absents ici) |
| Application Windows, `services/desktop/tests` | 27 réussis |
| Parcours complets dans un navigateur | 104 réussis |
| La phrase retrouvée sur sa page : 888 phrases de 20 textes officiels | 887 retrouvées ; aucune surlignée à tort sur 365 témoins |
| La même chose sur le site, dans le navigateur : 1299 phrases des mêmes textes | 1297 retrouvées, 1262 au signe près selon un second moteur |
| Page scannée relue pour y trouver la phrase | 7 sur 7, en 2 à 6 secondes selon la machine |
| Installateur construit, installé et ouvert sous Windows par l'intégration continue | réussi |
| « Document à vous » : 12 fichiers, dont protégés, scannés et abîmés ; 8 largeurs d'écran | conforme |
| « Document à vous » : demandes réseau après le choix du fichier | les fichiers du lecteur, rien d'autre ; connexion coupée, tout marche |
| Lighthouse, téléphone : accueil français, accueil anglais, page de métier | vitesse 99 ou 100, le reste 100 |
| Fichiers en ligne comparés au dépôt après publication | identiques |

La recherche du « document à vous » est mesurée dans l'ADR-0132 : environ trois questions sur quatre du premier coup sur des documents
jamais vus.

## 5. Anomalies trouvées et corrigées

- Une coupure pendant le premier téléchargement perdait jusqu'à 1 Mo déjà reçu : la reprise repart de l'octet exact.
- Une phrase de l'écran de connexion disait l'IA « locale par défaut » : fausse depuis l'ADR-0035.
- Le guide parlait d'un bouton « Connecter mon Google Drive » disparu de l'écran : le chemin réel est « Mes comptes ».
- Dans Safari, le menu du site passait sur deux lignes, à toutes les largeurs d'ordinateur. Corrigé, et vérifié par un outil.
- Deux essais de parcours échouaient parce que le code changeait pendant leur exécution ; relancés seuls, ils passent.

## 6. Décisions

ADR-0130 à 0134. Restent au porteur du projet : publier l'installateur 0.5.0 (il arrivera chez toutes les personnes déjà équipées),
enregistrer l'application Android chez Google, régler `PROSPECTS_PASSWORD` pour lire les avis, rendre le dépôt GitHub privé.

## 7. Limites connues

- L'installateur Windows n'est pas signé : le contrôle intelligent de Windows 11 le bloque sur certains ordinateurs. La page le dit.
- Le « document à vous » a été essayé dans Chrome et dans le moteur de Safari, pas dans Firefox. Il cherche des mots ; il ne remplace
  pas une réponse de Ragoria, et le dit.
