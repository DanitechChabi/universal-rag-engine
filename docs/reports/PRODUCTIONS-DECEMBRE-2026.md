# Compte rendu — Productions (ADR-0086), 21 décembre 2026

Demande du porteur du projet : « Je veux que l'application soit capable de faire du code, d'écrire et
de créer un site en se servant des documents présents, de faire des classeurs Excel, des
présentations, etc. »

## Fonctions réalisées

- Cinq productions : texte rédigé (Word), classeur Excel, présentation PowerPoint, page web (à publier
  et de relecture), code (zip). Choix dans le menu des modes (groupe « Produire un fichier »), ou
  demande reconnue en toutes lettres (« Fais-moi un classeur Excel des fournisseurs »).
- « Fais-en une présentation » / « mets cette réponse dans un Excel » : la réponse précédente et ses
  sources sont reprises, sans nouvelle recherche.
- Fichier fabriqué au téléchargement avec les droits du moment ; toute réponse peut aussi être
  téléchargée en Excel ou en PowerPoint depuis le menu d'export.
- Traçabilité dans chaque fichier : extraits en commentaires de cellules et en notes de diapositives,
  feuille ou fiche « Traçabilité », métadonnées du fichier.
- Corrections faites en chemin : vérification des renvois ligne par ligne (une ligne de tableau ou une
  puce sans point final n'est plus mêlée à la suivante) ; formule venue d'un document neutralisée dans
  le classeur ; caractères de contrôle retirés.

## Fichiers

- `core/src/urag_core/productions.py` (formes, reconnaissance, sujet, reprise)
- `core/src/urag_core/rag/__init__.py` (branchement, `PROMPT_VERSION` 2026-12-p11)
- `core/src/urag_core/citations/__init__.py` (`validate(keep_code=…)`, `_pieces` par ligne, rattachement
  d'une ligne de chiffres)
- `core/src/urag_core/ai/__init__.py` (`min_output_tokens`)
- `services/api/src/urag_api/livrables.py` (fabrication des fichiers), `routes/chat.py` (route `…/fichier`)
- `apps/web/src/components/modes.tsx`, `icons.tsx`, `pages/Assistant.tsx`, `pages/Agents.tsx`,
  `chat.ts`, `i18n.ts`, `help.ts`, `styles.css`
- `docs/DECISIONS/ADR-0086-productions.md`, `docs/API.md`
- Tests : `core/tests/test_productions.py` (17), `services/api/tests/test_livrables.py` (5),
  `tests/integration/test_productions.py` (7)

## Tests exécutés

Pile locale : PostgreSQL 16, Qdrant 1.15.5, modèle factice (pas d'Ollama ni de modèle réel).

- Productions : 17 unitaires, 5 fichiers sans base, 7 d'intégration (droits compris) : tous verts, 4
  passages successifs de la suite d'intégration sans échec.
- Interface : `tsc -b` vert, 87 tests vitest verts, `vite build` vert.
- `ruff check` vert ; fichiers modifiés formatés.
- Suite complète (`pytest`, pile locale) : 561 passés, 17 sautés, 2 échecs connus (OCR : modèle non téléchargeable ici, réseau).
- Fichiers ouverts dans LibreOffice : présentation (couverture, diapositives, tableau, sources) et
  classeur (total recalculé par formule : 2 150 000,5).

## Anomalies et limites

- Non vérifié avec un vrai modèle : la qualité dépend du modèle (respect de la forme, tableaux bien
  formés). La passerelle Archivexa peut avoir sa propre limite de longueur de sortie.
- Rendu de l'interface non vérifié dans un navigateur (aucun compte de démonstration accessible ici).
- Le serveur de démonstration (Altare) ne recevra ces changements qu'à la reconstruction de son image
  (minutes GitHub Actions indisponibles : problème de paiement du compte GitHub).

## Suite possible

- Production par l'API publique (ADR-0084).
- Charte graphique de l'organisation (modèle PowerPoint ou Word fourni par l'administrateur).
- Images et graphiques dans les présentations et classeurs (graphique Excel natif depuis un tableau).

## Suite le même jour : aperçu dans l'application (ADR-0087)

Ajout des productions à la version principale le 21 décembre sur le oui du porteur du projet
(`claude/phase-9-assistant` avancée de d4a3942 à 4c8e625). Puis, à sa demande, aperçu sans
téléchargement (branche `claude/apercu-productions`) :

- Bouton « Aperçu » sous chaque production : classeur façon Excel, diapositives 16:9, page web isolée
  (à publier / relecture), code numéroté avec copie, texte rédigé en page ; toucher une valeur ou un
  renvoi montre l'extrait source.
- Route `GET …/messages/{mid}/apercu` (données) et `…/fichier?…&apercu=1` (page web isolée).
- Tests : écran 7 (vitest, 94 au total), contrat de données vérifié côté serveur, intégration 8 (droits, page isolée) ; suite complète 563 passés, 2 échecs OCR réseau connus.
- Non vérifié : rendu dans un vrai navigateur (aucun navigateur installable ici).

## Suite : code exécuté dans l'aperçu (ADR-0088)

- Onglets « Résultat » / « Code » pour le HTML, CSS, JavaScript et SVG ; « Voir le résultat » sous toute
  réponse qui contient un tel code ; erreurs affichées dans le résultat ; « Relancer ».
- Route `GET …/messages/{mid}/execution` : origine opaque (`sandbox allow-scripts`), aucun réseau, rien
  de l'extérieur ; fichiers CSS et JavaScript de la réponse intégrés.
- Tests : intégration 9 (dont exécution, isolement, droits), écran 95 (vitest) ; suite complète 564 passés, 2 échecs OCR réseau connus.
