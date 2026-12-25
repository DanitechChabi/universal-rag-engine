# Feuille de route — Universal RAG Engine

Ordre adapté du cahier des charges (section 22) : la phase 7 (Server) passe avant
la phase 6 (Desktop), voir ADR-0013. Durées : ordres de grandeur pour un
développeur aidé de Claude Code (`AUDIT_FAISABILITE.md` §8).

| Phase | Contenu | Durée | Condition de sortie | État |
|---|---|---|---|---|
| 0 | Cadrage : architecture, base, sécurité, connecteurs, IA, API, déploiement, tests, ADR | 2–3 sem. | documents validés par le porteur du projet | **livrée** (PR #1) |
| 1 | Prototype RAG : socle Python (uv), FastAPI, authentification, migrations, ingestion locale PDF/DOCX, embeddings, Qdrant, recherche hybride filtrée, réponses avec citations | 3–5 sem. | scénarios 1, 2, 3, 5, 6 automatisés ; tests d'isolation et de permissions passés ; première mesure de qualité | **livrée** (`docs/reports/PHASE1.md`) ; comparatif du canal lexical reporté en phase 2 |
| 2 | Moteur documentaire : OCR, Excel/PowerPoint/anciens formats, versions, incrémental, erreurs, reprises | 4–6 sem. | scénarios 4, 8–11, 16 | **livrée** (`docs/reports/PHASE2.md`) ; formats anciens (Tika), reranker et comparatif du canal lexical reportés en phase 3 |
| 3 | Connecteurs : fichiers locaux complet ; M-Files contre un simulateur (pas de coffre disponible, Q8) ; droits ; correspondance des identités | 6–10 sem. | scénarios 7, 12, 13 ; suite de conformité sur le simulateur ; **validation M-Files réelle reportée** jusqu'à l'obtention d'un coffre | **livrée hors M-Files** (`docs/reports/PHASE3.md`) ; connecteur M-Files : **développé** le 20 déc. 2026 (ADR-0085, API gRPC officielle, testé contre un faux serveur) ; **validation sur un vrai coffre requise** avant de le déclarer opérationnel |
| 4 | Interface web : chat, conversations, sources, documents, tableau de bord, administration | 6–8 sem. | tests Playwright des parcours principaux | **livrée** (`docs/reports/PHASE4.md`) ; faits ensuite en phase 8 : export PDF/DOCX des réponses, gestion de l'historique (§8.4), récupération de compte et nom de l'organisation à la connexion (§10.2) |
| 5 | IA hybride : routeur, Ollama, premier fournisseur externe, politiques, quotas, coûts | 3–4 sem. | scénarios 14, 15 ; tests de politique | **livrée** (`docs/reports/PHASE5.md`) ; modèle local recommandé mesuré sur GPU (ADR-0024) ; adaptateurs Ollama, compatible OpenAI, Gemini et Anthropic (Claude) |
| 7 | Server : Docker Compose de production, HTTPS, supervision, sauvegarde/restauration, tests de charge | 4–6 sem. | installation sur serveur vierge ; restauration testée ; rapport de charge | **livrée sur serveur d'essai** (`docs/reports/PHASE7.md`) : installation de zéro, sinistre et restauration, mises à jour, rapport de charge sur CPU ; reste l'essai sur un **serveur GPU loué** (installation vierge et charge réelle) |
| 6 | Desktop : Tauri, services embarqués, installateur signé, mises à jour | 6–10 sem. | installation sur Windows 11 vierge sans prérequis | **livrée, préversion** (`docs/reports/PHASE6.md`) : installateur construit et test de fumée réel sous Windows dans la CI ; restent l'essai sur un Windows 11 vierge par une personne, la signature (certificat) et la clé de mises à jour |
| 8 | Validation : tests utilisateurs, sécurité, documentation, licences, installations pilotes | 4–8 sem. | critères de recette du MVP (section 21) | **en cours** (`docs/reports/PHASE8.md`) : licences des dépendances, revue de sécurité (7 défauts corrigés), fonctions manquantes du cahier (historique, exports, groupes, audit, sauvegardes, paramètres, récupération de compte) et licences du produit signées (§17) faites ; restent tests utilisateurs, test d'intrusion, installations pilotes |
| 10 | Agents et espaces : agents IA personnalisés et partagés (consignes, périmètre, modèles prêts à l'emploi), espaces typés (équipe, client, projet), limite « Dans » de l'assistant | 2–3 sem. | un agent ne voit jamais plus que la personne ; Playwright « créer, discuter, choisir un espace, supprimer » | **livrée** (`docs/reports/AGENTS-ET-ESPACES.md`, ADR-0060) |
| 11 | Analyses avancées : recherche approfondie (plan, recherches, rapport), contradictions entre documents, ce qui a changé entre deux versions d'un document | 2 sem. | relevé des versions calculé (jamais par l'IA) ; droits appliqués à chaque recherche ; Playwright « approfondie, contradictions, versions » | **livrée** (`docs/reports/ANALYSES-AVANCEES.md`, ADR-0061) |
| 12 | Workflows : tâches et affectation, validation humaine (approuver, corrections, refuser), circuits de 2 à 8 étapes (relecture, demande, procédure), actions suggérées sous une réponse | 2 sem. | seule la personne affectée décide ; document lié montré selon les droits de qui regarde ; échéance suggérée seulement si la date est dans la réponse ; Playwright « suggestions, tâche confiée, circuit corrigé puis approuvé » | **livrée** (`docs/reports/WORKFLOWS.md`, ADR-0062) |
| 13 | Entreprise : connexion unique par l'annuaire (OpenID Connect : Entra ID, Okta, Keycloak…), création à la première connexion, SSO obligatoire avec accès de secours des administrateurs ; provisionnement SCIM 2.0 des comptes et des groupes | 2 sem. | jeton d'identité contrôlé (émetteur, audience, nonce, expiration) ; aucun rôle par l'annuaire ; dernier administrateur protégé ; jeton SCIM haché et montré une fois ; Playwright « annuaire et jeton SCIM » | **livrée** (`docs/reports/ENTREPRISE.md`, ADR-0064) ; suite proposée : connecteurs, exécution de code |
| 14 | Connecteurs : Microsoft 365 (SharePoint et OneDrive par Microsoft Graph), Notion ; ensuite Slack | 2 sem. | périmètre nommé, droits fermés par défaut (groupe SharePoint non relié, lien anonyme : rien) ; secret chiffré jamais réaffiché ; jeton jamais envoyé hors de Graph ; Playwright « source SharePoint, connexion testée » | **Microsoft 365 livré** contre un faux Graph (`docs/reports/CONNECTEURS.md`, ADR-0066) ; **Notion livré** contre un faux Notion (ADR-0068, bloc synchronisé indexé une fois) ; **Slack livré** contre un faux Slack (ADR-0076, un fil = un document, droits des membres du canal) ; essais réels à faire |
| 15 | Une application pour tout le monde : comprendre un papier, accueil en quatre gestes, boîte mail et Nextcloud, IA de cet ordinateur, application Windows autonome | 1 sem. | une personne qui n'a jamais vu Ragoria comprend un courrier sans aide ; Playwright « comprendre un papier », « mes comptes », « choisir son IA » et parcours de la fenêtre Windows | **livrée en code** (`docs/reports/SIMPLICITE-DECEMBRE-2026.md`, ADR-0089 à 0095) ; reste l'essai sur un vrai PC Windows et avec de vrais comptes |
| 16 | Domaine professionnel, comptes reliés en un clic, thème « Blanc » et surligneur de preuve | quelques jours | un bouton, un accord, le compte est relié ; la phrase qui appuie la réponse est surlignée ; Playwright « mes comptes », « réponse et source » | **livrée en code** (`docs/reports/UN-CLIC-ET-THEME-BLANC-DECEMBRE-2026.md`, ADR-0096 et 0097) ; reste à déclarer les applications chez les fournisseurs (`docs/CONNEXIONS-EN-UN-CLIC.md`) |
| 17 | Calcul refait et prouvé, réponse sans source signalée, une question comptée une fois | 1 jour | un résultat faux de l'IA est corrigé avant l'affichage ; chaque chiffre ouvre sa phrase ; Playwright « calcul refait » ; essai avec l'IA en ligne | **livrée** (`docs/reports/CALCUL-PROUVE-DECEMBRE-2026.md`, ADR-0103) |
| 18 | Visite d'une nouvelle personne : un agent préparé en une phrase, aucune page sans issue, dépôt expliqué, IA hors ligne relancée | 1 jour | une phrase donne un agent dont chaque question a son document ; Playwright « une phrase », « adresse fausse » ; essai avec l'IA en ligne | **livrée** (`docs/reports/VISITE-NOUVELLE-PERSONNE.md`, ADR-0104, ADR-0105) |
| 19 | Bibliothèque publique et « Vos documents » : 21 documents réutilisables, documents privés fermés à la démonstration, liste de ce que la personne peut questionner | 1 jour | un visiteur ne voit aucun document privé ; chaque question prête annonce la page de sa réponse ; Playwright « une personne voit les documents », « bibliothèque publique » | **livrée en code** (`docs/reports/BIBLIOTHEQUE-PUBLIQUE-DECEMBRE-2026.md`, ADR-0106) |
| 20 | Une adresse suffit : logiciel reconnu sans compte, connecteur Alfresco, coffre M-Files trouvé tout seul, collègues confirmés ensemble | 1 jour | une adresse, un compte, un bouton ; droits identiques à ceux d'un vrai Alfresco pour chaque personne ; Playwright « une adresse suffit » | **livrée** (`docs/reports/CONNEXIONS-PROSPECT-DECEMBRE-2026.md`, `docs/reports/ALFRESCO.md`, ADR-0113, certificats d'entreprise : ADR-0114) ; restent un vrai coffre M-Files, un Alfresco Enterprise et les déclarations des services en ligne |
| 21 | Visite de l'administration : les vrais écrans, une entreprise fictive, un fil d'un écran à l'autre | 1 jour | aucune requête vers le serveur pendant la visite, toute modification retenue ; Playwright « visite de l'administration » sur téléphone | **livrée** (`docs/reports/VISITE-ADMINISTRATION-DECEMBRE-2026.md`, ADR-0115) |
| 22 | Tableaux des PDF en colonnes ; données personnelles masquées avant l'IA en ligne | 1 jour | même niveau que Docling complet sur ICDAR 2013, sans PyTorch ; 97 % des noms complets masqués ; Playwright « données personnelles » | **livrée en code** (`docs/reports/TABLEAUX-ET-DONNEES-MASQUEES-DECEMBRE-2026.md`, ADR-0116, ADR-0117), en ligne sur la démonstration ; installateur Windows à publier |

---

## Décisions du porteur du projet (novembre 2026)

| # | Question | Décision | Conséquence |
|---|---|---|---|
| Q1 | LDAP / Active Directory dans le MVP | **Non** : table de correspondance, saisie ou import CSV (ADR-0016) | LDAP/AD après le MVP |
| Q2 | Plusieurs organisations dans l'interface | **Non** : une organisation visible ; `org_id` + RLS partout (ADR-0015) | Gestion multi-organisations via l'API seulement |
| Q3 | Conservation des conversations | **12 mois**, réglable par organisation | Purge quotidienne par le worker (`urag_retention_purge`, migration 0012, phase 8) |
| Q4 | Conservation de l'audit | **12 mois**, réglable (minimum 30 jours) | Même purge quotidienne, plancher de 30 jours imposé par la base (phase 8) |
| Q5 | Texte des questions dans l'audit | **Oui par défaut**, désactivable par organisation | Le journal devient sensible : lecture réservée aux auditeurs et administrateurs, purge à 12 mois, jamais les réponses ni les extraits (`SECURITY.md` §7) |
| Q6 | Volume du premier client type | **50 000 à 500 000 documents**, **20 à 60 % de scans** | Dimensionnement et durée d'indexation à mesurer en phase 2 (`DEPLOYMENT.md` §2.4) |
| Q7 | Langues | **Français et anglais** | Plein texte `urag_fr` + `english` (déjà dans le schéma) |
| Q8 | Coffre M-Files de test | **Pas d'accès pour l'instant** | Connecteur développé (ADR-0085) contre un faux serveur gRPC fidèle ; **non déclaré opérationnel** tant qu'il n'est pas validé sur un vrai coffre |
| Q9 | Visibilité par défaut des dossiers locaux | **Personne** tant que l'administrateur n'ouvre pas le dossier à l'espace | `inherit_space_access = false` par défaut (déjà dans le schéma) |
| Q10 | Nom commercial | **Ragoria**, décembre 2026 (moteur : Universal RAG Engine) | Identité bleu nuit et or, logo « R » ; marque à vérifier à l'OAPI (nom proche de « Ragora ») (ADR-0030) |

## Prochaine étape immédiate : phase 1

1. Socle Python : espace de travail uv, paquets `urag-core`, `urag-connectors-base`,
   `urag-api`, `urag-worker` ; ruff, mypy, Pytest ; intégration continue.
2. Migration Alembic initiale reproduisant `database/schemas/schema.sql`, avec test
   de comparaison.
3. Authentification (Argon2id, jetons, verrouillage) et contexte d'organisation
   par transaction.
4. Connecteur fichiers locaux minimal + extraction PDF/DOCX avec pages.
5. Découpage, embeddings BGE-M3 (ONNX), Qdrant avec filtres de sécurité.
6. Recherche hybride + orchestrateur RAG avec un petit modèle Ollama + citations
   vérifiées.
7. Comparatif du canal lexical (ADR-0007) et première mesure de qualité sur un
   petit corpus.
