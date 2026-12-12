# ADR-0072 — Qualité des réponses : mise en page, canal plein texte, conversation, web de secours, inventaire

Statut : acceptée — décembre 2026.

## Contexte

Le porteur du projet constate que l'assistant « répond bizarrement et bêtement ». Une réponse RAG n'est
pas « entraînée » : sa qualité dépend de ce que la recherche trouve, de la consigne et du modèle. Lecture
du code et essais (docs/reports/QUALITE-REPONSES.md) :

1. **Mise en page détruite** : la vérification des citations (`citations.verify_support`, `attribute`)
   découpait la réponse en phrases puis les recollait avec une espace. Listes et paragraphes devenaient
   un seul bloc (« 1. … 2. … » sur une ligne), et l'interface remplace le texte affiché pendant la
   rédaction par ce texte validé, qui est aussi celui gardé dans l'historique.
2. **Canal plein texte presque muet** : `websearch_to_tsquery` relie tous les mots par ET. Une question
   naturelle (« Quel est le montant de la pénalité… ? ») exigeait « quel » dans le passage : sur dix
   questions types, une seule trouvait un passage. La recherche hybride se réduisait au canal dense.
3. **Consigne** : règles numérotées 1, 2, 3, 5, 5 ; rien ne disait d'ignorer les extraits hors sujet,
   alors que les six extraits sont toujours transmis (pas de seuil de pertinence).
4. **Raisonnement affiché** : certains modèles (Qwen3, DeepSeek-R1 selon le fournisseur) écrivent leur
   raisonnement entre `<think>` et `</think>` dans la réponse ; rien ne le retirait.
5. **Réponse partielle classée insuffisante** : la phrase « ne permettent pas de répondre », écrite pour
   un seul point, faisait classer toute la réponse comme insuffisante (et la remplaçait par la recherche
   web quand elle est active).

Le porteur du projet a ensuite montré de vraies conversations de l'application web (recherche web activée) :

6. **Web au moindre doute** : le bouton web reste allumé d'une visite à l'autre ; toute réponse
   « insuffisante » partait alors sur internet, y compris « Hello rago », une remarque agacée,
   « Pourquoi ? » ou « Qui est le chargé de chacun des dossiers ? » (offres d'emploi sans rapport).
7. **Échanges ordinaires mal reconnus** : une faute de frappe (« hzllo »), le nom de l'assistant
   (« rago ») ou un message vide de sens (« . ») faisaient lancer une recherche documentaire.
8. **Questions de suite perdues** : seules les questions de six mots au plus, ou avec un pronom, étaient
   reformulées ; « chacun des dossiers », « le dernier », « pourquoi… » ne l'étaient pas.
9. **Inventaire impossible** : « Quels sont mes dossiers ? » recevait six extraits, souvent d'un seul
   dossier ; le modèle ne pouvait pas savoir quels documents existent.
10. **« Qui suis-je ? »** : le modèle répondait par l'identité d'une personne citée dans un document.
11. **Dates mal lues par l'OCR** présentées comme sûres.

## Décision

1. Le découpage en phrases garde les séparateurs d'origine (`citations._pieces`) : la réponse validée a
   exactement la mise en page rédigée par le modèle.
2. Canal plein texte : `retrieval.lexical_query` relie par « or » les mots significatifs de la question
   (mots outils français et anglais retirés) ; `ts_rank_cd` place devant les passages qui en contiennent
   le plus, la fusion RRF fait le reste. Une recherche entre guillemets garde la syntaxe d'origine.
3. Consigne `2026-12-p9` : numérotation continue, réponse directe d'abord, extraits hors sujet ignorés.
4. `ai.strip_reasoning` retire les blocs `<think>…</think>` de tout flux de modèle (routeur), y compris
   quand une balise est coupée entre deux morceaux.
5. Une réponse n'est « insuffisante » que si elle ne cite aucun extrait.
6. Web de secours (`rag.web_fallback_ok`) : sans demande explicite (« sur le net »), seulement pour une
   question autonome de connaissance générale, avec au moins deux mots significatifs, qui ne parle ni de
   « mes / nos » documents ou dossiers, ni de la personne, et qui n'a pas été reformulée d'après la
   conversation. La demande explicite garde le comportement de l'ADR-0063.
7. Échanges ordinaires : une faute de frappe sur une salutation ou un remerciement est tolérée, le nom de
   l'assistant est ignoré, un message sans lettre ni chiffre est un échange ; deux natures s'ajoutent
   (mécontentement, message sans question), traitées par la conversation sans recherche ni web.
8. Questions de suite : reformulées jusqu'à vingt mots dès qu'un mot renvoie à la conversation (chacun,
   chaque, dernier, précédent, cités, pourquoi en tête…).
9. Inventaire (`rag.inventory_request`) : le serveur joint le CATALOGUE des documents visibles (droits
   appliqués, 60 titres au plus, avec leur nombre) et des extraits de documents différents ; consigne 15.
10. « Qui suis-je ? » : réponse établie par le serveur (nom, identifiant, rôles, organisation du compte
    connecté), sans modèle ni recherche. La consigne précise que « je » désigne la personne qui écrit.
11. Consigne 11 : une date ou un chiffre manifestement mal lu n'est jamais présenté comme sûr.

## Alternatives écartées

- **Seuil de score sur les extraits** : les scores RRF ne sont pas comparables d'une question à l'autre ;
  sans reclassement (démonstration hébergée), un seuil fiable n'existe pas. La consigne demande d'ignorer
  les extraits hors sujet ; le reclassement reste le bon levier là où le processeur le permet.
- **Changer le modèle local par défaut** (`qwen2.5:1.5b`) : un modèle plus grand ne tient pas sur tous
  les postes. Il est signalé dans le compte rendu (mesures du dépôt : 55 % de réponses exactes en 1,5 B,
  95 % en 7 B).

## Conséquences

- Les réponses gardent listes et paragraphes ; l'historique aussi pour les nouvelles réponses.
- Le canal plein texte apporte de nouveau des passages contenant les mots de la question (noms,
  termes métier), là où le canal dense seul pouvait les manquer.
- Le canal plein texte renvoie plus de candidats qu'avant ; ils restent filtrés par les droits et
  fusionnés avec le canal dense, comme avant.
- La recherche web, activée par la personne, ne répond plus à la place des documents pour une question
  sur ses dossiers ; elle reste disponible par une demande explicite.
- Une question dans une conversation coûte plus souvent un appel de reformulation (modèle autorisé par
  la politique), en échange d'une recherche sur le bon sujet.
- Les titres du catalogue partent vers le modèle comme les extraits (même politique d'IA, DataKind
  DOCUMENTS) ; aucun contenu supplémentaire n'est transmis.
