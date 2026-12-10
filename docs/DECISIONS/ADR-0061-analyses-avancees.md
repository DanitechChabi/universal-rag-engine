# ADR-0061 — Analyses avancées : recherche approfondie, contradictions, versions

- Statut : **acceptée** (10 décembre 2026 ; liste « Fonctionnalités de Ragoria AI » du porteur du
  projet, phase 2 « Analyses avancées », choix délégué : « Décide, mais je veux que tout soit très
  bien réalisé »)
- Références : §8.3 (citations), §8.5 et ADR-0030 (types d'analyse), ADR-0044 (périodes),
  ADR-0060 (agents et espaces), `docs/ANALYSES.md` (architecture détaillée)

## Contexte

La liste demande une « Deep Research », la comparaison de documents **et de versions** et la
détection de **contradictions**. Ragoria sait déjà faire une synthèse, une comparaison, une
chronologie et une extraction, toutes à partir d'une seule recherche. Il manque :

- une recherche en plusieurs temps pour une question large (« Que disent nos documents sur la
  sous-traitance ? ») : une seule recherche ramène les passages les plus proches de la formulation,
  pas tous les angles ;
- un relevé des oppositions entre documents (un chiffre, une date, une règle qui diffèrent) ;
- la réponse à « qu'est-ce qui a changé dans ce contrat ? » : chaque nouvelle version d'un document
  est déjà indexée et l'ancienne conservée (`document_versions`, `chunks`), mais rien ne les compare.

## Décision

### 1. Recherche approfondie (`task = "approfondie"`)

1. **Plan** : le modèle propose de 2 à 4 sous-questions à partir de la seule question (aucun
   extrait n'est envoyé à cette étape ; donnée `QUESTION` pour la politique d'IA). Le plan est
   contrôlé par le serveur : lignes courtes, dédoublonnées, sans consigne suspecte ; la question
   d'origine est toujours recherchée en premier (5 recherches au plus). Échec ou plan inutilisable :
   la recherche se fait sur la question seule, sans erreur.
2. **Recherches** : une recherche par sous-question, avec les droits de la personne, les filtres et
   le périmètre de l'agent, exactement comme une question ordinaire. Passages fusionnés et
   dédoublonnés, au plus 6 par sous-question et 18 au total.
3. **Rapport** : une synthèse, une section par sous-question, les points que les documents ne
   couvrent pas, une conclusion ; chaque affirmation citée et vérifiée comme d'habitude.
4. **Progression visible** : évènements `etape` (`plan`, `recherche` pour chaque sous-question avec
   le nombre de passages trouvés, `redaction`). La démarche est gardée avec la réponse
   (`messages.analysis`) et réaffichée à la réouverture.
5. Coût : deux appels au modèle (plan, rapport), tous deux comptés et tracés. Pas de recherche web.

### 2. Contradictions (`task = "contradictions"`)

1. Recherche élargie (14 passages), puis **diversité** : les passages sont réordonnés pour alterner
   les documents, afin que deux sources différentes soient face à face.
2. Le modèle dresse un tableau « point, ce que dit une source, ce que dit l'autre, nature de
   l'écart », chaque cellule citée. Sans opposition réelle, il le dit et cite les documents
   consultés : « aucune contradiction relevée » n'est jamais une affirmation sans source.

### 3. Comparaison de versions (`task = "versions"`)

1. Porte sur **un** document désigné (`filters.document_ids`, un seul) que la personne peut lire.
   Par défaut : la version courante face à la précédente **de contenu différent** (une
   réindexation du même fichier n'est pas une version) ; une version plus ancienne peut être
   choisie (`base_version_id`).
2. Les différences sont calculées **par le serveur, sans IA** (phrases comparées, `difflib`) :
   ajouts, retraits, modifications. Elles sont envoyées à l'interface (évènement `versions`) et
   gardées avec la réponse. Ce relevé ne dépend d'aucun modèle et ne peut rien inventer.
3. Le modèle reçoit les passages concernés des deux versions, chacun étiqueté « version
   antérieure » ou « version actuelle », et explique les changements importants, cité. Une citation
   peut donc renvoyer à l'ancienne version : elle est marquée comme telle.
4. Droits : ceux du document aujourd'hui. Une ancienne version n'est jamais lisible par quelqu'un
   qui ne peut pas lire le document actuel. Les passages suspects (consignes adressées à une IA)
   restent exclus, dans les deux versions.
5. Une seule version de contenu : réponse immédiate « rien à comparer », sans appel au modèle.

### 4. Commun

- Les trois analyses s'ajoutent au choix du type d'analyse (et au mode par défaut des agents).
- Audit : `ai.query` avec `tache`, plus `sous_questions` (approfondie) ou `versions` (identifiants
  des deux versions comparées). Jamais le contenu des extraits.
- Les citations indiquent combien de versions de contenu a le document (`versions`) : l'interface
  propose « Comparer avec la version précédente » à partir des sources et de « Pour aller plus
  loin ».

## Alternatives écartées

- **Agent autonome qui enchaîne librement les recherches** : coût et durée imprévisibles,
  démarche difficile à vérifier. Un plan borné, visible, puis un rapport cité suffit à l'usage.
- **Différences calculées par le modèle** : il peut omettre ou inventer un changement. Le relevé
  est exact parce qu'il est calculé ; le modèle ne fait que l'expliquer.
- **Comparer des fichiers d'origine** : seules les versions indexées sont conservées ; comparer
  leur texte suffit et respecte les mêmes droits que la recherche.

## Conséquences

- Migration 0023 : `messages.analysis` (jsonb, démarche ou relevé de versions) et nouvelles valeurs
  permises pour `agents.default_task`.
- Une recherche approfondie consomme deux appels au modèle et compte deux fois dans les quotas
  d'IA en ligne.
- Le texte des anciennes versions reste nécessaire : il est déjà conservé ; sa purge éventuelle
  rendra simplement la comparaison indisponible pour ces versions.
- Une version est désignée par le numéro que donne la source quand il est lisible (« version 3 »),
  sinon par sa date et son heure d'indexation : les identifiants techniques ne sont jamais montrés.
- Une question « qu'est-ce qui a changé ? » n'est pas reformulée d'après la conversation : le
  document est désigné, aucune recherche n'est faite sur la question.
