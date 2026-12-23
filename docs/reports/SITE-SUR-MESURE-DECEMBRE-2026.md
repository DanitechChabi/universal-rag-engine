# Site sur mesure avec images — compte rendu

Date : 23 décembre 2026. Branche `claude/phase-9-assistant`. Fiche : ADR-0111.

Demande du porteur du projet : « Créer un site sur mesure avec image avec ragoria. Un site parfait avec tout ce qui doit etre
prevu pour un site ».

## Ce qui change

| Avant | Maintenant |
|---|---|
| Un site ne pouvait venir que de documents | La personne décrit son activité : un nom et un métier suffisent |
| Aucune image | 135 photos libres de droits livrées avec Ragoria, et les photos de la personne, placées en premier |
| Page codée en trois appels à l'IA, résultat inégal | Un appel pour les textes ; la page est construite par Ragoria, en cinq styles et neuf couleurs |
| Une page | Accueil, mentions légales, confidentialité, page d'erreur, icônes, image de partage, plan du site, marche à suivre |
| Un changement de couleur se faisait dans la palette, le reste par une nouvelle demande | Toucher un texte ou une photo le change ; style, couleur et coordonnées se règlent sans l'IA |
| Doutes listés à côté de l'aperçu | Onglet « Contrôle » : ce qui manque se remplit sur place, le reste est un conseil |

## Fichiers

- Moteur : `site_brief`, `site_styles`, `site_socle`, `site_page`, `site_redaction`, `site_finitions`, `site_controle`,
  `site_images`, `site_un_fichier`, `phototheque/`, `site_polices/` et `rag/tailored.py` dans `core/src/urag_core`.
- Interface de programmation : `routes/sites.py`, `livrables.py`, `routes/chat.py`, `routes/sharing.py`.
- Base : table `site_images`, migration 0038.
- Écrans : `site.ts`, `SiteForm`, `SitePhotos`, `SiteStudio`, `SiteNote`, et l'aperçu `ProductionPreview`.
- Préparation des photos : `tools/preparer_phototheque.py`.

## Essais exécutés

| Suite | Résultat |
|---|---|
| Python | 1 176 réussis, dont 277 d'intégration ; 25 ignorés (modèles ou services absents ici) |
| Interface, unitaires | 195 réussis |
| Parcours dans le navigateur | 88 réussis, dont 1 nouveau ; un ancien parcours visait un bouton dont le libellé n'était plus unique, il a été précisé |
| Schéma de la base | passé, avec l'isolement et les refus de `site_images` |
| Site, stockage, page de lecture (Node) | 50 réussis |
| Licences des dépendances | 106 contrôlées |

Le nouveau parcours remplit le formulaire sur un écran de téléphone, envoie une photo, retouche un titre et une photo, complète
une mention, télécharge le dossier, crée un lien et l'ouvre sur la vraie page de lecture.

## Anomalies trouvées et corrigées

| Constat | Correction |
|---|---|
| Une photo envoyée par la personne pouvait ne pas être reprise par l'IA | Toutes ses photos sont placées par programme |
| Une adresse « 12 rue… » justifiait « 12 personnes » dans un texte | Un horaire, une adresse ou un téléphone ne prouvent plus qu'eux-mêmes |
| La progression annonçait une recherche d'exemples sur Internet, qui n'a pas lieu pour un site décrit | Étape retirée |
| Sans le modèle local, un cabinet comptable recevait une photo de pelotes de laine : « création d'entreprise » rejoignait « loisirs créatifs » | Le métier compte double, un mot rare pèse plus, les mots passe-partout sont ignorés ; vérifié sur dix métiers |
| « 1 photos », « 0 grands titres » | Accords corrigés |
| Un nom accentué donnait un fichier « download » | Nom de dossier sans accent : `site-les-epis-d-akpakpa.zip` |
| Cette dernière correction cassait le téléchargement ; le parcours du navigateur l'a montré avant l'envoi | Corrigé, avec un essai |

## Ce qui n'est pas prouvé

- Les obligations légales de chaque pays : la page « Mentions légales » est un cadre à relire.
- Le formulaire de contact dépend de la messagerie du visiteur ; un ordinateur sans messagerie réglée ne prépare rien. Le
  téléphone et l'adresse restent affichés.
- Un site de plusieurs pages de contenu n'est pas prévu dans cette version.

## Décisions

ADR-0111. Aucune image fabriquée par une IA, aucune banque d'images en ligne, aucun service extérieur dans le site produit.
