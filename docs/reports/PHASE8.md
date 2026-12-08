# Compte rendu — Phase 8 : validation (partie réalisable sans serveur GPU ni client pilote)

Date : novembre 2026. Branche : `claude/phase-8-licences-securite`, empilée sur la phase 7
(PR #7). Format de la directive 27.7. Décisions : ADR-0026 à ADR-0029.

Objet : licences, sécurité, et **fonctions du cahier des charges encore manquantes** relevées en
comparant le cahier, `docs/API.md` et le code. Les tests utilisateurs, le test d'intrusion et les
installations pilotes restent à faire (§5).

## 1. Fonctionnalités réalisées (exécutées et testées)

| Fonctionnalité | Cahier | Preuve |
|---|---|---|
| Audit des licences des dépendances, contrôle automatique en CI (aucune AGPL/SSPL/GPL livrée) | livrable 29 | `tools/verifier_licences.py`, `docs/LICENCES.md` |
| Revue de sécurité : 7 défauts corrigés (dossiers indexables fixés par l'installation, blocage de connexion contourné en parallèle, limite par adresse, bombe de décompression, super-administrateur protégé, cookies de déconnexion, en-têtes d'erreur) | §12 | `docs/reports/SECURITE-PHASE8.md`, ADR-0026, `test_phase8` |
| Essai gratuit dans GitHub Codespaces ; mode derrière un relais HTTPS ; mise à jour automatique à chaque démarrage | — | `docs/ESSAI-CODESPACES.md`, essai réel du porteur du projet |
| Réponse naturelle aux échanges ordinaires (salutations, remerciements), sans document ni fait | §8 | ADR-0027, tests unitaires et d'intégration |
| Conversations : renommer, supprimer, rechercher | §8.4 | Playwright, intégration |
| Export d'une réponse ou d'une conversation en PDF, Word, Markdown, avec les sources | §8.4, §10.4 | Playwright, intégration |
| Récupération de compte par code émis par un administrateur ; nom de l'organisation à la connexion | §10.2 | ADR-0028, migration 0011, Playwright |
| Documents illisibles ou incomplets signalés dans les réponses | §8.2 | intégration |
| Modèles préchargés au démarrage (1re recherche 30,5 s → 3,7 s) ; page de test de l'API fermée par défaut | §14.4 | serveur d'essai, test |
| Retravailler la réponse précédente avec les mêmes sources | §8.4 | Playwright, intégration |
| Purge automatique des conversations et de l'audit (12 mois, réglable ; audit ≥ 30 jours) | Q3, Q4 | migration 0012, test du schéma |
| Changer son propre mot de passe | §11.3 | Playwright |
| Groupes et autorisations d'espace par groupe | §10.7, §11 | Playwright, intégration |
| Journal d'audit consultable, filtré, exportable en CSV ; l'auditeur y arrive directement | §10.7, §12.5 | Playwright, intégration |
| Sources créées et modifiées depuis l'interface ; tâches relancées ou annulées | §10.5, §10.7 | Playwright, intégration |
| Paramètres de l'assistant par organisation (texte des questions dans l'audit, nombre de passages) | §10.7, Q5 | intégration |
| Sauvegardes dans l'administration : historique et sauvegarde à la demande | §10.7, §16 | migration 0013, intégration, serveur d'essai |
| **Licences** : fichier signé Ed25519 vérifié hors ligne, limites d'utilisateurs et de sources, historique, onglet « Licence », outil de l'éditeur | §17 | ADR-0029, tests unitaires, d'intégration et Playwright |
| `docs/API.md` aligné sur les routes réellement livrées (comparaison automatique avec OpenAPI) ; routes non livrées listées avec leur raison | — | `docs/API.md` §2.1 |
| Guides de l'utilisateur, de l'administrateur et de dépannage (livrables 22 à 24) | §23 | `docs/GUIDE-UTILISATEUR.md`, `docs/GUIDE-ADMINISTRATEUR.md`, `docs/GUIDE-DEPANNAGE.md` (relus contre le code ; liens vérifiés) |
| Charge réelle de la génération sur GPU (Tesla T4, Ollama du produit, 1 à 8 utilisateurs) : réponses rédigées une par une avec le réglage par défaut ; 14b ≈ 6,5 réponses/min, 7b ≈ 12,5 ; aucun échec, aucune réponse inventée | §14.4, §20.5 | `docs/reports/CHARGE-GPU.md`, `charge-gpu-t4.json` |
| Deuxième mesure GPU, 4 réponses simultanées : attente avant la réponse divisée par 2 à 4 jusqu'à 4 utilisateurs, débit presque inchangé ; réglage `URAG_OLLAMA_NUM_PARALLEL` (défaut 1) suivi par le modèle de l'installation ; « réponses simultanées » par modèle dans l'écran IA | §14.4, §20.5 | `docs/reports/CHARGE-GPU.md` §4–5, `charge-gpu-t4-parallele-4.json`, tests d'intégration et Playwright |
| Fournisseur **Amazon Bedrock** (modèle Amazon Ergo), clé d'API Bedrock, test par requête minimale ; essai réel en attente du compte AWS | §9 | ADR-0039, migration 0017, `core/tests/test_bedrock.py`, `test_phase5::test_09` |
| **Renommage assisté** selon les règles de nommage de l'organisation : champs relevés dans le contenu avec leur passage, aucune valeur inventée, autorisation explicite de l'utilisateur, aucun écrasement, audit, retour arrière ; écriture fermée par défaut | — | ADR-0040, migration 0018, `core/tests/test_renommage.py`, `tests/integration/test_renommage.py`, Playwright |
| Assistant : **Réessayer** la dernière réponse et **Modifier** la dernière question (la question et sa réponse sont retirées, la suite repart de l'historique antérieur ; audit `conversation.rewind`) ; correction d'un aperçu de citation en HTML invalide ; écran IA : la case « Réponses simultanées » n'efface plus une saisie en cours (cause d'un échec aléatoire du parcours « IA hybride ») | §8.4 | `test_phase8::test_36`, Playwright |
| Renommage assisté dans **Mes documents** : la personne renomme ses seuls dépôts, selon la règle par défaut de l'organisation | — | ADR-0040, `test_renommage::test_renommage_de_ses_propres_documents` |

## 2. Tests exécutés et résultats (fin de phase)

| Suite | Résultat |
|---|---|
| Schéma PostgreSQL | **60 vérifications passées** |
| Python : unitaires, connecteurs, intégration | **249 passés**, 3 sautés (fonctions absentes des fichiers locaux) |
| Interface : Vitest / Playwright | **2 / 18 passés** |
| Licences des dépendances, vulnérabilités connues (pip-audit, pnpm audit) | aucune refusée, aucune vulnérabilité (revue de sécurité) |
| ruff, TypeScript | sans erreur |

## 3. Anomalies et limites connues

- Les petits modèles locaux suivent mal certaines consignes (avertissements, citations après
  traduction) : le serveur ajoute lui-même les avertissements et rattache les citations.
- La licence ne protège pas contre un administrateur système qui modifierait le code installé
  (limite de tout contrôle hors ligne, ADR-0029).
- `licence_editeur.pub` n'est pas encore livrée : aucune licence ne peut être importée tant que
  l'éditeur n'a pas créé sa paire de clés.
- Connecteur M-Files toujours non validé sur un vrai coffre (décision Q8).
- Retours sur les réponses (`/messages/{id}/feedback`) différés (`docs/API.md` §2.1).

## 4. Décisions

ADR-0026 (dossiers indexables, limites de connexion), ADR-0027 (échanges ordinaires),
ADR-0028 (récupération de compte), ADR-0029 (licences). Sans licence, l'installation
fonctionne **sans limite** et est signalée « non activée » : un mode d'évaluation bridé reste
possible par une licence de type `evaluation` (choix commercial du porteur du projet).

## 5. Suite

1. Éditeur : créer la paire de clés (`tools/licences_editeur.py cle`) sur son poste, conserver la
   clé privée hors du dépôt, livrer la clé publique.
2. Essai sur un **serveur GPU loué** ou sur le PC du porteur du projet : installation vierge,
   indexation d'un vrai corpus, charge réelle.
3. Tests utilisateurs, test d'intrusion par un tiers, installation pilote.
4. Phase 6 (Desktop) : PC Windows, certificat de signature.
