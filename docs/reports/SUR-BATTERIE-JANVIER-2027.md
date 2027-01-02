# Sur batterie, les longues lectures attendent le courant — compte rendu (2 janvier 2027)

Décision : [ADR-0151](../DECISIONS/ADR-0151-sur-batterie-les-longues-lectures-attendent-le-courant.md). Point laissé ouvert par l'ADR-0144.

## 1. Ce qui est fait

| Fonction | Fichiers |
|---|---|
| Ragoria sait s'il est branché, et la charge de la batterie | `services/desktop/…/courant.py` |
| Sur batterie : documents courts lus et interrogeables, ce que la personne ajoute étudié tout de suite, longs scans et étude du sens en attente | `core/…/jobs`, `services/worker/…/main.py` |
| Coupure au milieu d'un long scan : arrêt après la page en cours, reprise à la suivante | `Pace.step` |
| Carte « Sur batterie, 63 %. 21 documents attendent le courant. » et « Étudier quand même » | `Indexing.tsx`, `GET /indexing`, `POST /indexing/battery` |
| Réserve de 20 % gardée quoi qu'il arrive | `RESERVE` |
| Une question sans réponse pendant ce temps dit de brancher l'ordinateur | `Assistant.tsx` |
| Aide, guide de l'utilisateur, guide de dépannage | `help.ts`, `docs/` |

Touche propre à Ragoria : il dit ce que la coupure change, et laisse la personne choisir entre sa batterie et ses documents.

## 2. Essais

| Essai | Résultat |
|---|---|
| `services/desktop/tests/test_courant.py` : le câble, la décision, la réserve, une charge inconnue, un Windows muet | 5 réussis |
| `tests/integration/test_sur_batterie.py` : file, scan coupé à la troisième page, étude coupée, papier ajouté à 9 %, « Étudier quand même », droits | 5 réussis |
| `tests/integration/test_premier_jour.py`, `test_indexation_visible.py` : la lecture sur secteur n'a pas changé | 22 réussis |
| `Indexing.test.tsx` : la carte, le choix, la batterie faible | réussis ; 350 essais d'interface |
| La vraie application, câble simulé : carte, batterie faible, choix | vue, aucune erreur |
| Vrai Windows | à vérifier sur la construction de la demande de fusion |

## 3. Anomalies trouvées et corrigées

- **Un long scan parti seul gardait le rang des documents courts** : la coupure ne l'arrêtait pas. Il est reconnu long à sa troisième page.
- **La carte coupait sa phrase** (« attendent le cour… ») : elle passe à la ligne.
- **Deux parcours fragiles** sur une machine chargée : ils regardaient trop large.

## 4. Limites connues

- Un long scan que la personne vient d'ajouter elle-même est lu en entier sur batterie : elle l'a demandé.
- Une photo seule compte comme une longue lecture quand elle vient d'un dossier surveillé, pas quand elle est ajoutée à la main.

## 5. Suite

- Publication avec la prochaine version, après l'accord du porteur du projet.
