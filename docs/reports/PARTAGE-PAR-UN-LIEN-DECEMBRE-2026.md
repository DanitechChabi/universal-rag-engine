# Partage d'un site par un lien — compte rendu

Date : 22 décembre 2026. Branche `claude/phase-9-assistant`. Fiche : ADR-0101.

Demande du porteur du projet : « Oui, mais il faut aussi un moyen de partage. Un lien pour partager le site créé. » Le
« oui » répond à la question de publier la passerelle IA, le serveur de démonstration et un nouvel installateur Windows.

## Fait

| Sujet | Ce qui existe maintenant |
|---|---|
| Partager | Bouton sous un site ou un code qui s'exécute, et dans « Voir le résultat ». Le lien s'ouvre sans compte |
| Avant l'envoi | Chaque document et le nombre d'informations qui en viennent, ce qui reste à compléter, ce qu'aucun document ne confirme |
| Confidentialité | Page chiffrée par l'installation ; la clé n'est que dans le lien. Archivexa héberge sans pouvoir lire |
| Après l'envoi | Mise à jour à la même adresse, changement de durée, arrêt. Paramètres → Liens partagés |
| Droits | Le lien s'arrête seul avec le compte de l'auteur, son accès aux documents, la règle de l'organisation ou sa date de fin |
| Administration | Personne, les administrateurs (départ) ou tous ; liens ouverts avec auteur et fin, sans l'adresse ; journal d'audit |
| Application Windows | Un lien vers l'extérieur s'ouvre dans le navigateur de la personne |

Fichiers principaux : `core/src/urag_core/sharing.py`, `services/api/src/urag_api/routes/sharing.py`,
`services/gateway/api/_lib/partages.js`, `services/partage/`, `apps/web/src/components/ShareLink.tsx`, migration 0037.

## Essai réel, sur les adresses publiques

Dans l'application d'essai, un site a été demandé à l'IA en ligne à partir de trois documents : 19 informations relevées
(8, 6 et 5). Lien créé, page ouverte dans un autre navigateur au format téléphone, sans compte, puis lien arrêté. Six
secondes après l'arrêt, la page s'ouvrait encore ; dans un essai séparé, elle était fermée
au cinquième contrôle, environ une minute après l'arrêt. C'est le délai du réseau de l'hébergeur, annoncé à l'écran.

## Tests exécutés

| Suite | Résultat |
|---|---|
| Python, unitaires | 402 réussis, 5 ignorés (PostgreSQL embarqué, lancement en root) |
| Python, intégration | 243 réussis, 1 ignoré (pas de modèle local) ; 2 essais corrigés puis rejoués, voir plus bas |
| Interface, unitaires | 146 réussis |
| Parcours dans le navigateur | 82 réussis, dont 3 nouveaux pour le partage, avec le vrai code de la passerelle et la vraie page de lecture |
| Passerelle ; page de lecture ; site ; Windows (Rust) | 40 ; 6 ; 33 ; 4 réussis |
| Schéma de la base, licences | passés |

## Anomalies trouvées et corrigées

| Constat | Correction |
|---|---|
| Déploiement de la passerelle refusé : 15 fonctions, 12 permises | Regroupées en 10, un test garde la limite |
| Une demande servait de titre : « Crée un site web sur les congés » | Le titre est le sujet : « Les congés » |
| Deux alertes rouges sur le menu fourni par Ragoria quand la page n'a pas d'en-tête | Ce code n'est plus signalé |
| La page demandait de compléter « année actuelle » | L'année est écrite |
| Échap fermait aussi l'aperçu placé derrière le partage | Seul le panneau du dessus se ferme |
| Chez GitHub, deux essais de partage échouaient après les autres : un modèle trop petit pour coder un site restait en place | Les essais règlent d'abord les modèles |
| Un essai de partage prenait le document d'une autre organisation quand les suites tournent ensemble | Essai limité à son organisation |
| L'essai du compte de démonstration ignorait le partage ouvert à tous | Essai mis à jour |

## Ce qui n'est pas prouvé

- L'ouverture des liens dans le navigateur sous Windows est compilée et relue ; elle n'a pas été cliquée sur un vrai poste.
- Aucun lien n'a encore été créé avec une vraie licence : durée d'un an et quota de 100 par jour sont vérifiés par les tests.
- Une page déjà ouverte ou enregistrée par son destinataire reste chez lui : le guide le dit, rien ne peut l'empêcher.

## Décisions

ADR-0101. Aucune dépendance ajoutée.

## Publication

| Élément | État le 22 décembre 2026 |
|---|---|
| Passerelle IA | En ligne, avec l'hébergement des pages partagées |
| Page de lecture | En ligne : `https://ragoria-partage.vercel.app` |
| Installateur Windows | 0.3.0 en ligne, 254 Mo, publié par sa fabrication après tous ses essais (ADR-0098) |
| Serveur de démonstration | Image publiée ; l'hébergeur la prend de lui-même |

## Suite proposée

Selon les demandes : mot de passe en plus du lien, nombre de visites montré à l'auteur.
