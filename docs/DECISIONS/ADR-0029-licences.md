# ADR-0029 — Licences : fichier signé, vérification hors ligne, limites sur les ajouts

- Statut : **acceptée** (phase 8, novembre 2026)
- Références : cahier des charges §17.1 et §17.2 ; `core/src/urag_core/licensing.py`,
  `services/api/src/urag_api/routes/license.py`, `tools/licences_editeur.py`

## Contexte

Le §17 demande une activation par clé ou fichier de licence signé, **hors ligne** pour les sites
isolés, sans que l'indisponibilité d'un serveur de licence rende l'installation inutilisable ; il
liste les informations à gérer (identifiant, organisation, type, dates, nombres maximaux
d'utilisateurs et de sources, fonctionnalités, statut, historique). La table `licenses` existe
depuis la phase 1.

## Décision

1. **Fichier JSON signé** `{"payload": {...}, "signature": "<base64>"}` : signature **Ed25519**
   de l'éditeur sur le contenu canonique (clés triées, sans espaces, UTF-8). Champs obligatoires :
   `license_id`, `organization`, `license_type` (`desktop`, `server`, `entreprise`, `evaluation`),
   `issued_at` ; facultatifs : `expires_at`, `max_users`, `max_sources`, `features`.
2. **Vérification locale uniquement**, avec la clé publique de l'éditeur livrée avec le produit
   (`core/src/urag_core/licence_editeur.pub`). Aucun serveur de licence : l'activation hors ligne
   est le cas normal et aucune coupure réseau ne peut bloquer une installation.
3. **Activation** par un administrateur d'organisation (onglet « Licence », `POST /admin/license`) :
   signature, champs et **nom d'organisation** (sans tenir compte de la casse) contrôlés ; une
   licence déjà importée est refusée (409) ; la licence précédente passe « remplacée » ; audit
   `license.activate`. L'historique reste consultable.
4. **Sans licence** : installation signalée « non activée » aux administrateurs, **sans limite
   technique** (développement, essai, licence pas encore reçue).
5. **Avec licence** : les limites s'appliquent aux **ajouts** seulement (création ou réactivation
   d'un utilisateur, création d'une source : 403 `license.limit`). Rien n'est supprimé ni désactivé
   si une limite est dépassée après le remplacement d'une licence.
6. **Licence expirée** : signalée, garde ses limites ; la recherche et les réponses ne sont
   **jamais** coupées.
7. **Clé privée de l'éditeur** : créée et utilisée sur le poste de l'éditeur avec
   `tools/licences_editeur.py`, qui refuse de l'écrire dans le dépôt ou d'écraser une clé
   existante (droits 600). Seule la clé publique est livrée.

## Alternatives écartées

- **Serveur d'activation en ligne** : contraire aux sites isolés (§17.2) et point de panne.
- **Mode d'évaluation bridé sans licence** : aurait cassé les installations de développement et
  d'essai ; reste possible commercialement par une licence de type `evaluation` avec limites et
  échéance.
- **Coupure à l'expiration** : un service documentaire arrêté du jour au lendemain est un risque
  pour le client, contraire à l'esprit du §17.2.
- **Clé HMAC partagée** : la clé de vérification permettrait aussi de signer ; Ed25519 sépare les
  deux.

## Conséquences

- Un client qui modifie le fichier (limites, échéance) invalide la signature.
- La protection repose sur l'intégrité du code installé : un administrateur système capable de
  modifier le produit peut contourner la vérification (comme pour tout contrôle hors ligne) ; la
  licence est un moyen contractuel, pas une protection contre la copie.
- Tant que `licence_editeur.pub` n'est pas livrée, aucune licence ne peut être importée
  (l'interface l'indique). L'éditeur génère sa paire de clés une fois et ne publie que la clé
  publique.
- Perte de la clé privée : les licences émises restent valides, mais de nouvelles ne peuvent être
  signées qu'avec une nouvelle clé, livrée dans une mise à jour.
