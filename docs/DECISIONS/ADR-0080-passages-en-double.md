# ADR-0080 — Passages en double : une seule place, les autres documents nommés

- Statut : acceptée
- Date : 19 décembre 2026
- Complète : ADR-0007 (recherche hybride filtrée), ADR-0021 (reclassement), ADR-0044 (couverture)

## Contexte

Le porteur du projet a demandé de vérifier que Ragoria a bien toutes les caractéristiques d'un RAG,
et d'intégrer celles qui manqueraient. L'inventaire (`docs/reports/RAG-CARACTERISTIQUES.md`) montre
qu'elles sont toutes présentes sauf une : la **suppression des passages en double** dans le contexte.

Dans une organisation, le même texte est souvent indexé plusieurs fois : contrat copié dans un
dossier d'archives, note diffusée dans deux espaces, modèle repris d'un document à l'autre, pied de
page répété. Sans dédoublonnage, ces copies prennent plusieurs des 6 places transmises au modèle,
chassent des passages utiles, coûtent du reclassement, et la réponse cite deux fois la même chose.

## Décision

1. **Après le contrôle des droits, avant le reclassement** (`retrieval.deduplicate`) : les passages
   déjà autorisés sont comparés dans leur ordre de fusion ; le premier de chaque groupe est gardé, à
   sa place. Rien n'est ajouté, aucun droit n'est élargi.
2. **Même passage** : texte identique à la casse, aux accents, à la ponctuation et aux espaces près,
   ou presque identique (≥ 90 % de mots communs, longueurs voisines). Sous 12 mots, seul le texte
   identique compte : deux titres courts peuvent se ressembler sans dire la même chose.
3. **Double du même document** : simplement retiré. **Double d'un autre document** : retiré, et ce
   document est noté dans le passage gardé (`also_in`).
4. **Comparaison de documents désignés** (plusieurs pièces jointes) : seuls les doubles d'un même
   document sont retirés ; un passage identique dans deux versions comparées est une information.
5. **Touche propre à Ragoria : la corroboration visible**. Le modèle lit « même passage aussi dans :
   … » dans l'en-tête de l'extrait (titres neutralisés comme le reste) ; la carte de la source affiche
   « Même passage aussi dans : » avec un lien vers chaque document. L'utilisateur sait que
   l'information figure dans plusieurs documents, sans lire deux fois le même extrait.
6. **Droits jusque dans l'historique** : la citation enregistre les identifiants
   (`citations.also_in`, migration 0029), jamais les titres ; à la relecture d'une conversation, les
   titres sont relus avec les droits du moment, et un document devenu inaccessible disparaît de la
   liste. Un lecteur sans accès à la copie ne la voit jamais nommée : elle n'est pas parmi ses
   passages.

## Alternatives écartées

- **Dédoublonner à l'indexation** (refuser un document déjà connu) : deux copies peuvent avoir des
  droits différents ; supprimer l'une priverait ses seuls lecteurs. Le dédoublonnage se fait par
  lecteur, au moment de la recherche.
- **Comparaison par vecteurs** : dépend du modèle d'encodage et rapproche des textes seulement
  proches de sens (deux clauses aux montants différents). La comparaison de mots est exacte et
  explicable.
- **Seuil de pertinence du reclassement** et **ajout des passages voisins** : écartés tant qu'ils
  n'ont pas été mesurés sur le corpus d'évaluation (`eval/reclassement.py`) ; un réglage non mesuré
  peut faire perdre des réponses justes.

## Conséquences

- Plus de passages distincts dans les 6 places transmises au modèle ; moins de calcul de
  reclassement quand il y a des copies.
- Coût : comparaison deux à deux de moins de 40 passages par recherche, négligeable.
- Schéma : colonne `citations.also_in uuid[]` (défaut vide), `test_schema.sh` au vert.
