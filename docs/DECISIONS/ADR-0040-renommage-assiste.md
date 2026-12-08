# ADR-0040 — Renommage assisté des documents selon les règles de nommage de l'organisation

- Statut : **acceptée** (8 décembre 2026, demande du porteur du projet : « Ragoria prend un
  dossier, indexe et renomme les pièces en fonction du contenu et des règles de nommage de
  chaque institution » ; « il demandera l'autorisation de l'utilisateur » ; fiche validée le
  même jour). Première version livrée : voir « Mise en œuvre ».
- Complète : ADR-0006 (droits, fermé par défaut), ADR-0026 (dossiers autorisés), ADR-0038
  (« Mes documents »)

## Contexte

Les organisations visées (cabinets, banques, administrations) imposent des règles de nommage
(date, type de pièce, tiers, objet, numéro de dossier…). Les dossiers réels les respectent mal :
noms comme `scan0034.pdf` ou `Document final v2 (1).docx`. Ragoria lit et comprend déjà le
contenu de ces fichiers ; il peut donc proposer le nom conforme.

Aujourd'hui, Ragoria **ne modifie jamais** les fichiers d'une source : les connecteurs sont en
lecture seule et le dossier `/documents` du serveur est monté en lecture seule (ADR-0038). Le
renommage est la première fonction qui écrit chez le client : elle doit rester sous contrôle
humain à chaque étape.

## Décision

1. **Règles de nommage par organisation** (réglage de l'administrateur) :
   - un modèle composé de champs : `{date:AAAA-MM-JJ}_{type}_{tiers}_{objet}` ;
   - pour chaque champ : description pour l'IA, liste fermée de valeurs (ex. `PV`, `CONTRAT`,
     `FACTURE`) ou format, abréviations, valeur à utiliser quand l'information manque ;
   - contraintes : caractères interdits, longueur maximale, casse, séparateur ;
   - plusieurs règles possibles, chacune rattachée à des espaces ou sources.
2. **Extraction** : pour chaque document indexé, l'IA (selon la politique de l'organisation :
   locale par défaut) relève les champs du modèle **à partir du contenu**, chaque valeur
   accompagnée du passage qui la justifie. Le nom est assemblé et vérifié par le serveur
   (format, liste fermée, longueur, doublons dans le dossier), jamais laissé tel quel à l'IA.
   Un champ introuvable n'est pas inventé : la proposition est marquée « incomplète ».
3. **Autorisation demandée à l'utilisateur, à la manière d'un assistant de code** : Ragoria
   n'agit jamais seul. Avant tout renommage, il présente la liste « nom actuel → nom proposé »,
   avec les passages justificatifs, et demande :
   - **Autoriser** (ce fichier), **Autoriser tout ce lot** (les propositions affichées, pas les
     suivantes), **Modifier** (l'utilisateur corrige le nom), **Refuser** ;
   - aucune autorisation permanente : chaque nouveau lot redemande l'accord ;
   - l'autorisation porte sur le nom exact affiché ; si le fichier a changé entre-temps
     (taille, date, empreinte), le renommage est annulé et reproposé.
4. **Deux verrous, fermés par défaut** :
   - **installation / administrateur** : l'écriture est activée explicitement, source par
     source (« autoriser Ragoria à renommer dans ce dossier ») ; sans cela, la fonction se
     limite aux propositions ;
   - **utilisateur** : seuls ceux qui ont le droit de modification sur l'espace (nouveau droit
     `documents.rename`) peuvent autoriser ; les autres voient les propositions, sans plus.
5. **Traçabilité et retour arrière** : chaque renommage est inscrit au journal d'audit (ancien
   nom, nouveau nom, qui a autorisé, quand, règle appliquée). Un lot peut être annulé tant que
   les fichiers n'ont pas été modifiés depuis. L'index de Ragoria suit le nouveau nom sans
   réindexation complète.
6. **Périmètre de la première version** : dossiers locaux et « Mes documents ». Google Drive
   ensuite (API officielle de renommage). M-Files et Alfresco seulement après essai sur un
   coffre de test et lecture de leur documentation officielle (règle du projet). Le
   déplacement ou le classement en sous-dossiers est hors périmètre.

## Alternatives écartées

- **Renommage automatique sans validation** : rapide, mais une erreur d'IA renommerait des
  centaines de pièces d'un dossier juridique ; contraire au principe « fermé par défaut ».
- **Laisser l'IA produire directement le nom** : formats non garantis, valeurs inventées ;
  le serveur assemble et contrôle le nom à partir de champs justifiés.
- **Intégrer un agent externe (ex. Claude Cowork)** : impossible à embarquer dans le produit,
  et les documents sortiraient du périmètre maîtrisé par l'organisation.

## Conséquences

- Nouvelles tables (règles de nommage, propositions, lots, autorisations) avec `org_id` et
  RLS ; nouveau droit `documents.rename` ; modification du schéma tenue au vert par
  `database/tests/test_schema.sh`.
- Le dossier de la source doit être accessible en écriture au processus de Ragoria quand le
  renommage y est activé (Server : montage dédié ; Desktop : dossiers de l'utilisateur).
- Coût IA : une extraction par document, à la première indexation ou à la demande ; avec
  l'IA en ligne, soumise aux plafonds de consommation.
- Tests prévus : règles et assemblage du nom (unitaires), propositions sans invention,
  refus et autorisation partielle, fichier modifié entre proposition et accord, annulation,
  droits (utilisateur sans `documents.rename`, source non autorisée en écriture), interface
  Playwright du parcours d'autorisation.

## Mise en œuvre (première version, 8 décembre 2026)

- Moteur : `core/src/urag_core/renommage.py` (règle, contrôle des valeurs contre le texte du
  document, assemblage). Une valeur n'est retenue que si son passage figure dans le document et
  la porte (date lisible dans le passage, mots du texte libre présents, valeur de la liste
  fermée) ; sinon le champ est « absent », ou prend la valeur par défaut de la règle.
- Schéma : migration 0018 (`naming_rules`, `rename_batches`, `rename_proposals`,
  `sources.rename_enabled`, `sources.naming_rule_id`), RLS par organisation.
- Connecteur « fichiers locaux » : `rename` dans le même dossier, sans écrasement (lien puis
  suppression sous POSIX, refus natif sous Windows), contenu et date de modification
  inchangés ; la synchronisation suivante reconnaît le document sans le réindexer.
- API (`docs/API.md`) : règles, verrou par source, lots, proposition **document par document**
  (appel de l'IA dans l'API, avec la politique d'IA, les plafonds et la traçabilité des appels
  externes de l'organisation ; l'interface affiche l'avancement), décisions, retour arrière.
- Droit de décider (précision du point 4) : **administrateur documentaire** sur une source
  « fichiers locaux » dont le renommage est activé ; pour « Mes documents », le
  **propriétaire** seul, sur ses propres dépôts, selon la règle par défaut de l'organisation (écran « Mes documents »). Pas
  de nouveau rôle.
- Interface : menu **Renommage** (règles, dossiers autorisés, propositions avec justification,
  fenêtre d'autorisation listant chaque « ancien nom → nouveau nom », retour arrière).
- Limite connue : le titre rappelé en tête des passages déjà indexés (`document_versions.context`)
  garde l'ancien nom jusqu'à la prochaine réindexation du document.
