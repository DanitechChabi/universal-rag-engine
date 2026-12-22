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
