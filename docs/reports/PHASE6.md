# Compte rendu — Phase 6 : application Desktop Windows (et identité « ardoise et craie »)

Décembre 2026. Décisions : [ADR-0033](../DECISIONS/ADR-0033-application-desktop.md) (Desktop),
[ADR-0034](../DECISIONS/ADR-0034-identite-ardoise.md) (identité). Guide : [DESKTOP.md](../DESKTOP.md).

## 1. Fonctions réalisées

**Services embarqués (`services/desktop`, paquet `urag_desktop`)**
- PostgreSQL 16 (initdb, scram, 127.0.0.1, port aléatoire, sans socket local) et Qdrant (clé
  aléatoire, 127.0.0.1) démarrés comme processus enfants ; API et worker dans un même processus.
- Premier lancement : base, migrations Alembic (les mêmes qu'en Server), organisation, espace
  « Mes documents », administrateur local au mot de passe aléatoire jamais affiché.
- Démarrages suivants : sauvegarde `pg_dump` automatique avant toute migration (3 gardées).
- Secrets du profil chiffrés par DPAPI sous Windows (fichier 600 ailleurs, refusé s'il est lisible
  par d'autres).
- Modèles ONNX : téléchargement repris, empreintes SHA-256 vérifiées, copie hors ligne possible.
- Événements JSON pour l'écran de démarrage ; arrêt propre (worker, API, Qdrant, PostgreSQL) dès
  que l'entrée standard se ferme, y compris si la fenêtre est tuée.

**Session locale (API)** : `POST /api/v1/desktop/handoff` (secret de démarrage, comparaison à
temps constant) → code à usage unique de 60 s → `GET /api/v1/desktop/session` pose les cookies
habituels et inscrit la connexion à l'audit. Routes inexistantes en Server ou sans secret.
L'API sert l'interface (`web_dir`) avec la même politique de sécurité du contenu que Caddy.

**Application Tauri 2 (`apps/desktop`)** : écran de démarrage (progression, erreur, Réessayer,
Journal), instance unique, zone de notification (Ouvrir, Dossier des données, Journal, Démarrer
avec Windows, Mises à jour, Redémarrer le service, Quitter), fenêtre masquée à la fermeture avec
notification, position mémorisée, liens externes ouverts dans le navigateur, sélecteur de dossier
natif, mises à jour signées (actives quand la clé est fournie), commandes accessibles à la page
en liste fermée et limitées à `http://127.0.0.1`.

**Interface web en Desktop** : « Ouvrir ma session », « Parcourir… » pour les dossiers, carte
« Application de bureau » (version, données, journal), message clair sans modèle de réponse.

**Identité** : logo à la craie en SVG, ouverture animée (R, lampe, lettres, le A écrase la
feuille), palette noir, blanc et gris chauds, barre de chargement, avatar « R qui se retrace »,
squelette de réponse, nouvelle vidéo et accroche de connexion.

**CI Windows (`.github/workflows/desktop.yml`)** : Python autonome et paquets figés par
`uv.lock`, PostgreSQL 16.16 et Qdrant 1.15.4 vérifiés par empreinte, test de fumée réel,
installateur NSIS en artefact.

## 2. Tests exécutés

| Test | Résultat |
|---|---|
| Python : `uv run pytest` (toute la suite) | 286 réussis, 5 ignorés |
| Lanceur de bout en bout, utilisateur non root (vrais PostgreSQL 16 et Qdrant) : démarrage, secret refusé, session, code à usage unique, interface, CSP, chemin `../` refusé, arrêt, redémarrage sans recréation, sauvegarde | réussi |
| Schéma : `database/tests/test_schema.sh` | vert |
| Interface : Vitest | 6 réussis |
| Interface : Playwright (dont ouverture animée et chargement de réponse) | 22 réussis |
| Rust : `cargo clippy`, `cargo build` | sans avertissement |
| Fenêtre Tauri réelle (Linux, écran virtuel) : session ouverte automatiquement, carte Application de bureau, déconnexion puis « Ouvrir ma session », ajout d'un dossier, indexation avec le vrai modèle ONNX, question sans Ollama (message clair), écran d'erreur puis « Réessayer », fenêtre tuée → services arrêtés proprement | réussi |
| `tools/desktop_smoke.py` sur une disposition de ressources équivalente | réussi |
| CI Windows (installateur, test de fumée Windows) | voir § 3 |

## 3. Anomalies et limites

- Essai réel trouvé et corrigé : un profil neuf n'avait aucun espace, l'ajout d'un dossier
  était bloqué → espace « Mes documents » créé au premier lancement, case de visibilité cochée
  par défaut en Desktop.
- Trouvé par le test de fumée **sous Windows** et corrigé : le lanceur est lancé avec `-I`,
  qui ignore `PYTHONUTF8` ; ses événements sortaient en cp1252 et la lecture s'arrêtait au
  premier accent (la fenêtre aurait cru le service arrêté). Événements en JSON ASCII, sortie
  forcée en UTF-8, lecture tolérante côté Tauri. Par précaution, `pg_ctl` n'écrit plus dans des
  tubes (le serveur en hériterait sous Windows).
- Message d'erreur des modèles précisé (disque plein, fichier illisible, réseau absent).
- Échec intermittent connu, antérieur à cette phase, du parcours Playwright en CI (réponse
  inachevée, 3 occurrences sur les exécutions « push ») : traces désormais conservées pour le
  diagnostic.
- Installateur **non signé** (pas de certificat) : avertissement SmartScreen.
- Ollama non installé automatiquement (options d'installation silencieuse non documentées
  officiellement) ; lien et message dans l'application.
- Google Drive personnel non proposé dans l'application de bureau.
- Vérification finale sur un Windows 11 vierge, par une personne : à faire par l'éditeur.
- Provenance de la nouvelle vidéo de connexion à confirmer (LICENCES §5).
- Le site vitrine garde l'ancienne palette.

## 4. Suite

Essai de l'installateur sur un PC Windows ; clé de mise à jour Tauri ; harmonisation du site
vitrine avec l'identité ardoise ; signature de code quand le budget le permet.
