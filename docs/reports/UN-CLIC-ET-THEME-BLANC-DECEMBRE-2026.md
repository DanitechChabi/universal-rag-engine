# Un clic, et du blanc — compte rendu

Date : 22 décembre 2026. Branche `claude/phase-9-assistant`. Demandes du porteur du projet : rester strictement
professionnel, relier chaque service en un clic, et un design blanc, élégant, sans mélange de couleurs.

## Fait

| Domaine | Ce qui change | Fiche |
|---|---|---|
| WhatsApp | retiré partout : tuile, import, aide, documentation | ADR-0096 |
| Comptes personnels | Outlook, Gmail, OneDrive, SharePoint, Google Drive et Dropbox : une tuile, un accord, c'est relié | ADR-0096 |
| Comptes de l'organisation | Notion, Slack et Google Workspace par le même chemin, pour les administrateurs | ADR-0096 |
| Relais | sur le site d'Archivexa ; ne garde ni jeton, ni document, ni adresse | ADR-0096 |
| Téléphone et Windows | l'accord donné dans le navigateur ramène dans l'application | ADR-0096 |
| Design | blanc et encre partout : site, application, ouverture, Windows, Android, documents produits | ADR-0097 |
| Preuve | la phrase qui appuie la réponse est surlignée dans l'extrait, sans IA | ADR-0097 |

## Défauts trouvés en chemin et corrigés

| Défaut | Conséquence pour la personne |
|---|---|
| L'extrait montré pendant la réponse s'arrêtait à la moitié du passage | la phrase qui prouve pouvait manquer |
| Diaporama : les blancs à compléter s'affichaient avec des crochets doubles | document à nettoyer à la main |
| Documents Word aux titres bleus de Microsoft, tableaux à gros traits noirs | aspect brouillon |
| Bouton d'envoi rejeté sous la zone de saisie quand les sources étaient ouvertes | bouton perdu de vue |
| Téléphone : ombre grise au bord gauche, menu fermé | salissure visible sur chaque page |

## Tests exécutés le 22 décembre

| Suite | Résultat |
|---|---|
| Python, intégration comprise | 764 réussis, 24 ignorés |
| Interface : `tsc`, vitest | propre ; 130 réussis |
| Parcours dans un vrai navigateur (Playwright) | 79 réussis |
| Site : relais, boutique, démonstration | 14 réussis |
| Android, partie Java sans téléphone | réussie |
| Contrastes des deux thèmes | au moins 4,5 pour 1 partout |

Écrans relus un par un, en clair et en sombre, sur téléphone et sur ordinateur. Diaporama, classeur, document Word et page
web ouverts puis relus.

## Ce qui n'est pas prouvé

- **Aucune connexion n'a été essayée avec un vrai compte.** Il faut d'abord déclarer les applications chez les
  fournisseurs : [CONNEXIONS-EN-UN-CLIC.md](../CONNEXIONS-EN-UN-CLIC.md).
- Les écrans Android ont changé de couleur dans le code ; ils n'ont pas été vus sur un téléphone.
- Le surligneur a été essayé sur des extraits courts et bien écrits. Sur un scan mal lu, il surlignera moins souvent.

## Suite proposée

1. Publier le site : nouveau design et relais.
2. Déclarer Dropbox, puis Microsoft, et relier un vrai compte de chaque.
3. Publier l'installateur Windows et l'application Android au nouvel aspect.

## Suite du 22 décembre : dessins remis, ouverture refaite, publication

Demande : « Pourquoi la page est sans couleur, et pourquoi tu as enlevé les dessins ? Je voulais que tu travailles juste
sur le thème, l'animation. Travaille aussi sur l'animation du début. » Puis : « Publie tout ».

| Sujet | Réalisé |
|---|---|
| Dessins du site | Tous remis, avec leurs mouvements ; coloriés en or ; visibles aussi sur téléphone (ADR-0099) |
| Couleur | Fond blanc, or, bandes très claires, bouton principal doré ; plus de beige ni de gris brun |
| Ouverture | RAGORIA s'écrit, quatre documents plongent dans le O, l'or coule en un trait qui va souligner « page à l'appui » |
| Installateur Windows | 0.2.0 en ligne le 22 décembre : 253 Mo, envoyé en 16 parties par sa propre fabrication, sans secret (ADR-0098) ; lien signé vérifié (206, bon nom de fichier) |
| Passerelle et site | Lectures directes : les opérations limitées de l'offre gratuite ne sont plus gaspillées |
| Android 0.4.0 | Construite et testée, **non publiée** : les secrets de signature manquent dans le dépôt GitHub |

Essais : site 23 tests, passerelle 25, envoi de l'installateur contre un faux stockage (avec une panne au milieu), film de
l'ouverture image par image sur ordinateur et téléphone, page vérifiée à 360, 390, 640, 768, 1024 et 1240 pixels.

Mise à jour réelle : données créées par la version du 3 décembre (papiers, source, conversation), puis rouvertes par la
nouvelle. Sauvegarde automatique avant la mise à jour, 17 contrôles sur 17, rien de perdu.

Anomalies trouvées et corrigées :

- L'application Android fabriquée ce jour n'était pas signée, et rien dans son nom ne le disait. Elle s'appelle maintenant
  `NON-SIGNE-…`.
- Sur une connexion lente, deux logos manquaient pendant l'ouverture : ils sont maintenant dans la page.
- Des points apparaissaient avant le tracé des dessins.

## Textes du site : retirer les signes d'écriture automatique

Demande : « Va sur Wikipedia et cherche tous les éléments qui prouvent qu'un site est fait par IA. Et corrige. »
Référence : *Signs of AI writing* et sa sous-page *Style*, lues en entier le 22 décembre 2026.

| Signe décrit par Wikipédia | Trouvé sur le site | Correction |
|---|---|---|
| Phrases courtes au rythme régulier | Écart de 5,1 mots en français, 4,8 en anglais | 6,2 et 5,8 ; explications ajoutées là où il n'y avait qu'une affirmation |
| Texte de modèle à trous | Descriptions « drive partagés google workspace », même plan de phrase sur chaque page | 24 descriptions écrites une par une |
| Fausse opposition | « plutôt que de deviner », « des données, jamais des instructions » | Le fait seul |
| Règle de trois | « ne modifie, ne déplace et ne supprime jamais », répété de page en page | Une phrase propre à chaque page |
| Listes à titre gras | « Ce que montre une réponse » | Cinq phrases ordinaires |
| Éviter « est » et « a », ton de réclame | « deviennent interrogeables », « enfin », « fait le reste ! », « outils éprouvés » | Verbes simples |
| Sous-titre qui répète le titre | Section Sécurité | Supprimé |
| Tirets cadratins, apostrophes mélangées | Commentaires, tableau, descriptions | Une seule forme |

Anomalies trouvées en chemin : les douze pages de connecteurs disaient que la démo tourne « sur de vrais documents » alors
qu'ils sont fictifs ; une réponse de la FAQ et la page des connecteurs laissaient croire que les droits sont repris de toutes les sources, alors
que l'administrateur les choisit pour un dossier ou des pages Notion. Corrigé.

Essais : 33 réussis, dont 10 nouveaux sur l'écriture et le formulaire. Pages relues à l'écran sur ordinateur et téléphone.

Reste au porteur du projet : ce qu'aucune réécriture ne remplace, son histoire, une photo, un client qui accepte d'être cité.
