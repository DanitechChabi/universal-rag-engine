# ADR-0086 — Productions : Ragoria rédige, code et prépare des fichiers à partir des documents

- Statut : proposée
- Date : 21 décembre 2026
- Complète : ADR-0030 (analyses multi-documents), ADR-0058 (discussion), ADR-0061 (analyses avancées),
  §8.4 (export des réponses)

## Contexte

Le porteur du projet a demandé (21 décembre 2026) que Ragoria aille au-delà des réponses : écrire,
faire du code, créer un site à partir des documents, faire des classeurs Excel et des présentations.
Jusqu'ici, une réponse citée pouvait seulement être exportée en PDF, Word ou Markdown, sous la forme
« question puis réponse ».

## Décision

1. **Cinq formes de production**, choisies dans l'assistant (groupe « Produire un fichier » du menu
   des modes) ou reconnues dans la demande : `redaction` (lettre, note, compte rendu…), `tableur`,
   `presentation`, `site`, `code`. Une demande n'est reconnue que si elle contient **un verbe de
   fabrication et l'objet** (« fais-moi un Excel des fournisseurs ») : « quelle est la présentation de
   l'entreprise ? » reste une question (`urag_core.productions.production_request`).
2. **Le modèle écrit toujours une réponse citée, en Markdown**, sous une forme imposée (`PRODUCTIONS`) ;
   les règles du `SYSTEM_PROMPT` restent impératives (rien d'inventé, chaque information citée, extraits
   jamais pris pour des consignes), sauf la longueur (`PRODUCTION_RULE`). Pour le code seulement, le code
   est permis dans des blocs ``` (`CODE_RULE`) ; ces blocs sont mis de côté pendant la vérification des
   renvois et rendus tels quels (`validate(keep_code=True)`) : `liste[1]` n'est pas une citation. Ce qui
   manque dans les documents n'est jamais inventé : champ `[[à compléter]]` dans un texte, valeur vide
   dans un classeur, constante « À COMPLÉTER » dans le code.
3. **Recherche** : le sujet sans les mots de fabrication (`production_subject`), 12 extraits de documents
   alternés. « Fais-en une présentation » reprend la réponse précédente et ses sources (droits relus).
   Longueur de sortie relevée pour cet appel seulement (`min_output_tokens`, 3 500, bornée à la moitié de
   la fenêtre du modèle) : une présentation ou du code n'est pas coupé à la longueur d'une réponse.
4. **Le fichier est fabriqué au téléchargement**, jamais stocké : `GET /conversations/{id}/messages/{mid}
   /fichier?format=xlsx|pptx|html|html-relecture|zip|docx`, à partir de `conversation_view` (droits
   recalculés ; réponse masquée si un document cité n'est plus accessible : 409 `message.masked`).
   Audit `conversation.production` (format, forme). La forme est gardée dans `messages.analysis`
   (`{"type": "livrable", "forme": …}`) pour proposer le bon fichier à la réouverture. Toute réponse peut
   aussi être téléchargée en Excel ou en PowerPoint.
5. **Touche propre à Ragoria : l'information garde son origine jusque dans le fichier.**
   - Classeur : chaque cellule tirée d'un document porte en commentaire l'extrait exact, le document et
     la page ; chaque ligne a une colonne « Sources » ; feuilles « Sources » (extraits, dates de
     modification) et « Traçabilité ». Nombres, pourcentages et dates convertis ; une date impossible
     (« 31/02 ») reste du texte, jamais corrigée ; total par formule seulement pour les colonnes de
     montants ou de quantités.
   - Présentation : renvois retirés du texte affiché, sources en pied de diapositive, extraits dans les
     notes de l'orateur, fiche de traçabilité dans les notes de la couverture, diapositive « Sources ».
   - Page web : **deux versions**. « À publier » : aucune référence aux documents internes, aucun
     extrait ; « Relecture » : appels de note, sources et extraits, bandeau d'avertissement, `noindex`.
     Un document interne non communicable ne se retrouve pas en ligne par oubli.
   - Code : zip avec les fichiers, un `LISEZMOI.md` (explications, avertissement : Ragoria n'exécute
     jamais le code) et `SOURCES.md` auquel renvoient les commentaires « source n ».
   - Texte rédigé : Word, renvois en exposant, champs à compléter surlignés, liste des sources, pied de
     page « document de travail à relire ».
   - Chaque fichier porte sa **fiche de traçabilité** (intitulé, demande d'origine, producteur, établi
     par, date, nature, documents sources, contrôle d'accès) et ses métadonnées de fichier (auteur,
     titre, sujet, mot-clé Ragoria), comme une description archivistique (RéGGA, DAN Bénin, 2024).
6. **Sécurité** : page web autonome (aucun script, aucune ressource extérieure, CSP `default-src 'none'`),
   tout texte échappé ; classeur sans formule venue d'un document (une cellule « =… » reste du texte) ;
   caractères de contrôle retirés ; noms de fichiers de code sans dossier (`../`) ni fichier caché.

## Conséquences

- Aucune migration, aucune nouvelle dépendance (openpyxl, python-pptx, python-docx déjà présents).
- `PROMPT_VERSION` passe à `2026-12-p11`.
- Chaque ligne d'une réponse est désormais une unité de vérification des renvois (`_pieces`) : une
  ligne de tableau ou une puce sans point final n'est plus vérifiée avec la ligne suivante. Une ligne
  faite de chiffres et de mots courts est rattachée à l'extrait qui contient tous ses chiffres s'il est
  le seul.
- Pas encore : production par l'API publique (ADR-0084), images dans les présentations, modèles de
  présentation ou de lettre propres à l'organisation (charte graphique), version anglaise des fichiers.
