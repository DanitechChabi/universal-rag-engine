# Compte rendu — Connecteurs : Microsoft 365 (ADR-0066) et Notion (ADR-0068)

Date : décembre 2026. Branche : `claude/phase-9-assistant`. Format de la directive 27.7.

Objet : cinquième phase de la liste « Fonctionnalités de Ragoria AI ». Premier connecteur de la
phase : **Microsoft 365** (sites SharePoint et OneDrive) par Microsoft Graph. Tout ce qu'appelle le
connecteur a été vérifié sur la documentation officielle Microsoft Learn ; rien n'est supposé.
Principe directeur : Ragoria ne lit que ce que l'administrateur **nomme**, et un droit qu'il ne sait
pas traduire avec certitude **n'ouvre rien**.

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Preuve |
|---|---|
| Jeton d'application Entra ID (*client credentials*), renouvelé à expiration ; 401 → erreur d'authentification, 403 → accès refusé, 404 → introuvable, 429/5xx → erreur temporaire (une nouvelle tentative si `Retry-After` ≤ 30 s) | `connectors/microsoft365/test_microsoft365.py` |
| Périmètre nommé : sites (`hôte/chemin`) et OneDrive d'utilisateurs ; configuration refusée sans l'un ni l'autre ; limitation possible à certaines bibliothèques | tests du connecteur, `tests/integration/test_microsoft365.py` (422), Playwright |
| Inventaire paginé (`@odata.nextLink`) ; une énumération interrompue n'est jamais appliquée (pas de suppression à tort) | tests du connecteur |
| Changements par requête `delta` (lien conservé par bibliothèque), suppressions détectées, 410 → reprise de l'énumération ; synchronisation toutes les 15 min | tests du connecteur, `test_schema.sh` (section 23), test d'intégration (document supprimé disparu des réponses) |
| Téléchargement : redirection 302 suivie **sans** jeton ; jeton jamais envoyé hors de `graph.microsoft.com` ; taille plafonnée | tests du connecteur (le faux serveur échoue si un jeton arrive) |
| Droits : utilisateurs et groupes Entra ; groupe SharePoint seulement s'il est relié ; lien anonyme toujours ignoré ; lien « organisation » ignoré sauf option ; permission expirée ignorée ; aucun droit retenu ⇒ invisible | tests du connecteur, test d'intégration (Alice voit le bail, Bob la note par son groupe, le document à lien anonyme n'est visible de personne) |
| Annuaire : utilisateurs actifs, groupes, membres transitifs | tests du connecteur, test d'intégration (identités confirmées) |
| Secret client chiffré, jamais renvoyé ni écrit dans l'audit ; refusé s'il figure dans la configuration ; rotation par « Modifier » | test d'intégration, Playwright (champ vide et facultatif en modification) |
| Interface : bouton « Ajouter SharePoint / OneDrive », étapes Entra rappelées, aide sous chaque champ, réglages avancés repliés (bibliothèques, groupes SharePoint → Entra), erreurs claires avant tout envoi ; « Tester la connexion » liste les bibliothèques | Playwright, capture à 390 px |
| **Radiographie des droits** (ADR-0067, touche propre à Ragoria) : audience réelle de chaque document (personne, 1, 2 à 10, plus de 10) avec la règle de la recherche ; causes des invisibilités ; titulaires sans compte relié ; partages écartés ; groupe SharePoint relié depuis la radiographie, groupe Entra suggéré par le nom et choisi dans l'annuaire lu (jamais un identifiant tapé) | test d'intégration (avant et après correspondances, suggestion, groupe inconnu refusé, Bob lit le compte rendu une fois le groupe relié, 403 pour un utilisateur), Playwright, captures à 390 px |
| Suite de conformité commune des connecteurs | `ConformanceSuite` dans les tests du connecteur |

### Notion (ADR-0068)

| Fonctionnalité | Preuve |
|---|---|
| Jeton d'intégration interne (`Bearer`, `Notion-Version` 2026-12-01), refusé s'il manque, s'il est trop court ou s'il figure dans la configuration ; jamais envoyé hors de `api.notion.com` ; chiffré, jamais renvoyé | `connectors/notion/test_notion.py`, `tests/integration/test_notion.py` (422, stockage chiffré), Playwright (champ vide en modification) |
| Pages racines nommées (lien ou identifiant) ; page non partagée avec l'intégration signalée clairement ; sous-pages parcourues par les blocs enfants paginés, jamais par la recherche ; plafonds de pages et de profondeur, troncature signalée | tests du connecteur |
| Rendu Markdown : titres, listes, bascules et leurs enfants, citations, encadrés, code, cases ; sous-page = document à part, citée par son titre ; base de données comptée, non lue | tests du connecteur |
| Limitation 429/529 respectée (`Retry-After`) ; 5xx relancé une fois pour une lecture | tests du connecteur |
| Version = empreinte du contenu : un changement de texte change la version, rien d'autre | tests du connecteur |
| **Bloc synchronisé indexé une seule fois** (touche propre à Ragoria) : texte dans la page d'origine, renvoi dans chaque copie ; original hors périmètre : lu une fois par la première copie | tests du connecteur, test d'intégration (« 90 jours » une seule fois dans le contexte, « Charte informatique » cité) |
| Droits : espace seulement, fermé par défaut ; ouvert par la case de l'espace ; Léa ne lit rien, puis lit le wiki une fois la source ouverte | test d'intégration, Playwright |
| Radiographie : cause « source non ouverte à l'espace » ; nouvelle cause « l'espace n'a aucune personne autorisée » (distincte d'un compte non relié), avec le lien « Gérer les accès aux espaces » | test d'intégration (espace vidé puis rétabli), Playwright |
| Interface : « Ajouter Notion », étapes rappelées, encadré sur les droits, case de l'espace décochée par défaut, « Tester la connexion » cite les pages racines | Playwright « Notion : pages racines, jeton chiffré, fermé par défaut puis ouvert à l'espace » |

## 2. Fichiers

- Décisions : `docs/DECISIONS/ADR-0066-connecteur-microsoft-365.md`, `ADR-0067-radiographie-des-droits.md`.
- Connecteur : `connectors/microsoft365/` (paquet `urag-connector-microsoft365`, faux Graph
  `fake_graph.py`, tests).
- Base : `database/migrations/sql/0026_source_microsoft365.sql`,
  `database/migrations/versions/0026_source_microsoft365.py`, `database/schemas/schema.sql`,
  `database/tests/test_schema.sql` (section 23).
- API : `services/api/src/urag_api/routes/admin.py` (type `microsoft365`, secret `client_secret`,
  `GET /sources/{id}/xray`, `POST /sources/{id}/site-groups`).
- Web : `src/components/RightsXray.tsx` (nouveau), `src/pages/SourceForm.tsx`, `src/pages/Sources.tsx`, `src/i18n.ts`, `src/help.ts`,
  `src/styles.css`.
- Tests : `tests/integration/test_microsoft365.py`, `apps/web/tests/e2e/parcours.spec.ts`,
  `tests/e2e/serveur_de_test.py` (faux Graph local, rien ne sort vers Microsoft).
- Notion : `docs/DECISIONS/ADR-0068-connecteur-notion.md`, `connectors/notion/` (faux Notion
  `fake_notion.py`, tests), migration `0027_source_notion` (type `notion`, cadence 60 min),
  `database/tests/test_schema.sql` (section 24), `tests/integration/test_notion.py`.
- Documentation : `docs/CONNECTORS.md` §6 et §7, `docs/GUIDE-ADMINISTRATEUR.md` §5.2 (étapes Entra),
  `docs/API.md`, `docs/ROADMAP.md`.

## 3. Tests exécutés et résultats

| Suite | Résultat |
|---|---|
| `pytest` (toute la suite, avec Notion) | 430 réussis, 11 ignorés (Ollama absent, initdb en root, capacités optionnelles absentes de la source simulée et de Notion) |
| `pytest connectors/notion` | 18 réussis, 3 ignorés (pas de droits par document, pas d'incrémental, pas de refus explicite) |
| `pytest connectors/microsoft365` | 21 réussis, 1 ignoré (Graph n'a pas de refus explicite) |
| `database/tests/test_schema.sh` | tous les tests passés, dont les sections 23 (Microsoft 365) et 24 (Notion) |
| vitest | 67 réussis |
| Playwright (toute la suite) | 54 réussis (dernière exécution, scanner Android compris), dont « Notion : pages racines, jeton chiffré, fermé par défaut puis ouvert à l'espace », « Microsoft 365 : source SharePoint, secret chiffré, connexion testée » et sa radiographie (voir l'anomalie ci-dessous) |
| ruff check / format, tsc, construction Vite | sans erreur |

## 4. Anomalies et limites

- **Non déclaré opérationnel** tant qu'un essai sur un vrai locataire Microsoft 365 n'a pas été
  fait (même règle que M-Files et Google Drive). Le faux Graph ne reproduit que ce que la
  documentation décrit.
- Si un locataire restreint l'application, les documents dont elle ne lit pas les permissions
  restent invisibles (fermé par défaut, jamais ouverts à tort).
- Test Playwright « application Android : scanner » intermittent sur la suite complète (1 échec sur
  la dernière exécution, 3 réussites sur 3 relancé seul) ; sans lien avec cette phase, à surveiller.
- **Notion non déclaré opérationnel** avant un essai sur un vrai espace de travail. Notion n'expose
  aucun droit par page : tout repose sur le choix de l'espace et de sa case. Bases de données et
  tableaux non lus. Plusieurs comportements non documentés ne sont volontairement pas utilisés
  (identifiant d'un bloc `child_page`, propagation de `last_edited_time`).
- Les autorisations `Sites.Selected` (accès site par site) ne sont pas encore proposées.

## 5. Décisions

ADR-0067 : radiographie des droits, en lecture seule, un seul geste d'écriture (relier un groupe
SharePoint choisi dans l'annuaire lu). ADR-0066 : périmètre nommé, autorisations d'application en lecture seule, groupes SharePoint
reliés à la main, liens anonymes jamais retenus, liens « organisation » sur option.

ADR-0068 : Notion lu par pages racines nommées, droits de l'espace seulement (case décochée par
défaut), bloc synchronisé indexé une fois.

## 6. Suite

Connecteur Slack, d'après leur documentation officielle ; ensuite l'exécution de code
isolée (Code Interpreter). Essai sur un vrai locataire Microsoft 365 dès qu'un locataire de test
est disponible.
