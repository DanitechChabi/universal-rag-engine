# Compte rendu — Qualité des réponses de l'assistant (décembre 2026)

Demande du porteur du projet : « l'IA n'est pas assez entraînée et répond bizarrement et bêtement ».
Décision : [ADR-0072](../DECISIONS/ADR-0072-qualite-des-reponses.md).

## Ce qui fait une réponse

Ragoria n'entraîne aucun modèle. Pour chaque question : recherche des passages (canal dense BGE-M3 +
canal plein texte PostgreSQL, fusion RRF, reclassement facultatif), consigne + 6 extraits envoyés au
modèle, puis vérification des citations. Une mauvaise réponse vient donc de la recherche, de la consigne,
du modèle ou du traitement de la réponse.

## Causes trouvées et corrections

| Cause | Effet visible | Correction |
|---|---|---|
| Vérification des citations : phrases recollées avec une espace | listes et paragraphes écrasés en un bloc, une fois la rédaction finie | séparateurs d'origine conservés |
| `websearch_to_tsquery` : ET entre tous les mots | canal plein texte vide sur 9 questions types sur 10 | mots significatifs reliés par « or » |
| Consigne : règles 1, 2, 3, 5, 5 ; extraits hors sujet non mentionnés | réponses qui mélangent des extraits sans rapport | consigne `2026-12-p9` |
| Raisonnement `<think>` de certains modèles | raisonnement affiché dans la réponse | retiré du flux par le routeur |
| « ne permettent pas de répondre » écrit pour un seul point | réponse correcte affichée comme insuffisante | insuffisante seulement sans citation |
| Bouton web resté allumé : toute réponse insuffisante part sur internet | « Hello rago », « Pourquoi ? », « chargé de chacun des dossiers » donnent des pages web sans rapport | web de secours réservé aux questions générales autonomes |
| Salutations reconnues mot pour mot seulement | « hzllo », « Hello rago », « . » lancent une recherche | fautes de frappe, nom de l'assistant, message vide, mécontentement |
| Reformulation limitée aux pronoms | question de suite cherchée hors contexte | « chacun », « dernier », « pourquoi »… reformulés |
| Six extraits pour « Quels sont mes dossiers ? » | liste partielle, d'un seul dossier | catalogue des documents visibles joint |
| « Qui suis-je ? » envoyé au modèle avec des extraits | identité d'une personne citée dans un document | réponse du serveur à partir du compte connecté |
| Dates mal lues par l'OCR | date impossible présentée comme sûre | consigne 11 |

## Mesure du canal plein texte (avant / après)

PostgreSQL 16, configuration `urag_fr` du schéma, 9 passages types (bail, règlement intérieur,
procédures), 10 questions rédigées comme un utilisateur. Critère : bon passage en tête du canal.

| Question | Avant | Après |
|---|---|---|
| Quel est le montant de la pénalité de retard prévue dans le contrat ? | aucun résultat | bon passage |
| Combien de jours de congé a un salarié ? | aucun résultat | bon passage |
| Qui signe les bons de commande ? | bon passage | bon passage |
| Quel est le préavis pour résilier le bail ? | aucun résultat | bon passage |
| Quelles sont les heures d'ouverture des bureaux ? | aucun résultat | bon passage |
| Combien de temps garde-t-on les pièces comptables ? | aucun résultat | bon passage |
| Quand verse-t-on les dossiers clos aux archives ? | aucun résultat | bon passage |
| Quelles sanctions peut-on recevoir ? | aucun résultat | bon passage |
| Le loyer est de combien ? | aucun résultat | bon passage |
| What is the notice period? (document en français) | aucun résultat | aucun résultat |
| **Total** | **1 / 10** | **9 / 10** |

La question en anglais sur un document français reste du ressort du canal dense (BGE-M3 multilingue).

## Parcours complet (vraies conversations, données inventées)

`RagOrchestrator.answer` exécuté sur le schéma réel (PostgreSQL 16 local), recherche et modèle simulés,
recherche web activée par la personne et autorisée par l'organisation :

| Message | Avant | Après |
|---|---|---|
| Qui suis-je ? | identité d'une personne citée dans un document | « Vous êtes connecté en tant que … », sans modèle |
| Hello rago / . / t'es nul | recherche puis web | conversation, ni recherche ni web |
| Quels sont mes dossiers ? | six extraits | catalogue (nombre et titres) transmis au modèle |
| Qui est le chargé de chacun des dossiers ? | non reformulée, puis web | reformulée d'après la conversation, jamais de web |
| Pourquoi ? | web | reformulée, jamais de web |
| (Entreprise) est spécialisée dans quoi ? | web | web si les documents ne suffisent pas |
| recherche (entreprise) sur le net | web | web (demande explicite) |

## Ce qui reste hors du code

- **Modèle** : les mesures du dépôt (docs/reports/eval-*.json) donnent 55 % de réponses exactes et
  aucune abstention correcte avec `qwen2.5:1.5b` (modèle local par défaut), 95 % avec `qwen2.5:7b`,
  100 % avec Gemini flash-lite. La passerelle Archivexa relaie vers les modèles choisis dans sa page
  `/admin` : un petit modèle, ou un modèle à raisonnement plafonné à 1 024 jetons de réponse
  (`MAX_JETONS_REPONSE`), donne des réponses pauvres ou coupées.
- **Reclassement** : désactivé sur la démonstration hébergée (`URAG_RERANK_BACKEND=none`, coût CPU).
- **Historique** : les réponses déjà enregistrées gardent leur mise en page écrasée ; seules les
  nouvelles réponses sont corrigées.

## Tests

`core/tests/test_qualite_reponses.py` : mise en page conservée (citations gardées, corrigées ou
déduites), réponse partielle, requête plein texte, retrait du raisonnement (flux et routeur),
numérotation de la consigne, échanges ordinaires, questions de suite, inventaire, web de secours.
Suite complète hors intégration : 324 réussis ; un test d'OCR échoue ici faute de pouvoir télécharger
son modèle (réseau), sans lien avec ces changements. Les tests d'intégration demandent Qdrant et Ollama.
