# Revue complète de Ragoria — 28 décembre 2026

Demande : « travaille sur chaque connecteur, sur chaque élément existant dans l'app […] évite aussi de créer des problèmes dans
l'app ainsi que des failles de sécurité ». Aucune fonction nouvelle à l'écran : ce qui existait devient plus fiable.

## Fonctions réalisées

- **Connecteurs et synchronisation** ([ADR-0120](../DECISIONS/ADR-0120-lecture-des-sources-sans-perte.md)) : coupures reprises, tâches
  longues protégées, organisations servies à tour de rôle, Notion et Slack parcourus une seule fois, droits retirés appliqués
  sans attendre le lendemain, serveurs hostiles bornés.
- **Lecture des documents** ([ADR-0121](../DECISIONS/ADR-0121-lecture-fidele-des-documents.md)) : textes oubliés dans Word, Excel,
  PowerPoint, CSV et pages web ; ODT, ODS, ODP, TIFF et EML ajoutés.
- **Usage** ([ADR-0122](../DECISIONS/ADR-0122-robustesse-de-l-usage.md)) : session partagée entre onglets, gardien de l'application
  Windows, fournisseur d'IA muet abandonné, SCIM et API publique, renommage sans état à moitié fait.

## Sécurité

- Annuaire obligatoire : il ne peut plus être contourné par Google ou GitHub.
- Adresses internes déguisées (NAT64, 6to4, Teredo) refusées ; réponses et fichiers piégés bornés.
- Droits et contenu changés ensemble : l'index reçoit aussi les droits.
- Dépendances web : aucune faille connue. Python : une seule, CVE-2026-137940 de Pillow (`ImageMath`), module que Ragoria
  n'appelle pas ; pas de version corrigée publiée le 28 décembre 2026. À surveiller.
- Aucun secret trouvé dans le code ni dans l'historique Git.

## Essais exécutés

| Batterie | Résultat |
|---|---|
| Python (cœur, connecteurs, API, worker, bureau, intégration) | 1 380 réussis, 38 ignorés, 0 échec |
| Interface web | 224 réussis, compilation correcte |
| Passerelle d'IA | 51 réussis |
| Stockage et site | 45 réussis |
| Licences | 106 dépendances conformes |

Les 38 essais ignorés demandent un service absent ici (vrais serveurs, modèles, Windows). Avant la revue : 1 310 réussis, 1 échec.
Windows (Rust), Android et navigateur de bout en bout : vérifiés seulement par l'intégration continue.

## Anomalies et limites

- **Aucun compte réel n'a été relié pendant cette revue** : les connecteurs ont été essayés contre de faux serveurs. À faire :
  un essai par service avec un vrai compte.
- Microsoft 365 : certains changements de droits sur un dossier ne sont vus qu'au contrôle complet quotidien.
- Slack : l'historique d'une application non publiée est limité par Slack à une page par minute.
- Première synchronisation après la mise à jour plus longue : les fichiers bureautiques sont relus une fois.
- **Relu en partie seulement** : administration de l'IA, agents, enchaînements, livrables, atelier, masquage, tableaux des PDF,
  détail des pages web, écran de numérisation Android, fichiers d'infrastructure. Leurs essais passent ; ils n'ont pas été relus
  ligne à ligne.

## Ajouts du 31 décembre

- Le nouveau site (PR n° 15 à 17) est repris ici, avec la mention de propriété sur ses fichiers.
- Premier écran de l'application (ADR-0129) : tant que la personne n'a rien demandé, un document est déjà ouvert sur ses questions, et
  la phrase d'accueil dit quoi faire. Essais : 226 réussis pour l'interface, trois parcours de bout en bout rejoués ici.
- « Réessayer » puis « Modifier » en deux gestes rapprochés laissait deux questions dans la conversation enregistrée. C'était aussi la
  cause d'un essai qui échouait une fois sur plusieurs dans l'intégration continue. Un seul retrait à la fois désormais, l'ancienne
  réponse part au clic, et elle revient si le serveur refuse.
- Un essai du site refuse désormais une marque de fusion oubliée : elle avait échappé aux autres pendant la reprise.

## Suite

1. Essai de chaque connecteur avec un vrai compte.
2. Relecture des parties listées ci-dessus.
3. Nouvelle version Windows et Android une fois la revue acceptée ; le paquet déjà envoyé à Microsoft n'est pas modifié.
