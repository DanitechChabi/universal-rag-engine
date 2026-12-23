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
| Passerelle IA | En ligne, avec le nouveau stockage depuis 21 h 01 |
| Page de lecture | En ligne : `https://ragoria-partage.vercel.app` |
| Installateur Windows | 0.3.0 publié à 20 h 15 (254 Mo, ADR-0098) ; téléchargement fermé depuis 20 h 24, voir ci-dessous |
| Serveur de démonstration | À jour depuis 20 h 28, bouton « Partager » compris |

### Stockage Vercel suspendu

Le 22 décembre à 20 h 24 (heure du serveur), Vercel a suspendu les deux espaces de stockage du compte : état
`limits-exceeded-suspended`, offre gratuite dépassée. D'après sa documentation, l'accès revient au bout de 30 jours
(<https://vercel.com/docs/vercel-blob/usage-and-pricing>). Vercel ne dit pas ici quel plafond est franchi. Le plus probable
est celui des 2 000 écritures par mois : la passerelle en fait au moins deux par question posée, essais compris.

| Touché | Toujours ouvert |
|---|---|
| Créer, lire ou mettre à jour un lien de partage | Site, démonstration pour les comptes existants |
| Téléchargement Windows | Téléchargement Android |
| Nouveaux accès à la démonstration, demandes de contact | Réponses de l'IA |
| Compteurs de questions de l'essai (plus de limite par jour) | |
| Recherche sur Internet, dont la clé est gardée dans cet espace | |

Corrigé aussitôt : la passerelle ne confond plus un lien absent et un stockage fermé. Avant, un destinataire lisait
« Aucune page à cette adresse », et l'application aurait noté comme arrêté un lien mis à jour pendant la coupure. Le
site annonce la fermeture avant le formulaire, et remet toujours l'application Android.

### Déplacement du stockage, le même soir (ADR-0102)

Demande du porteur du projet : « Déplace le stockage vers Supabase et l'installateur vers GitHub ».

| Vérifié sur les adresses publiques | Résultat |
|---|---|
| Lien créé, ouvert dans un navigateur, mis à jour, arrêté | Réussi ; fermé au plus tard une minute après l'arrêt |
| Page de 1,9 Mo (2,5 millions de caractères chiffrés) | Créée en 1,9 s, relue à l'identique en 1,2 s |
| Compteur d'essai | 30, puis 28 après deux questions, réponses en 0,8 s |
| Demande sans identité, envoyée depuis un ordinateur quelconque | Refusée (401) |
| Clés publiques de la démonstration et de la boutique | Tirées et servies par le site |

| Anomalie trouvée | Correction |
|---|---|
| Un ancien réglage du site proposait la version 0.1.0, dans l'espace fermé : lien mort pendant quelques minutes | Secours retiré, essai ajouté |
| `/admin` n'affichait jamais l'état de la clé de recherche au chargement | L'état et la jauge se chargent avec la page |
| L'essai du ménage échouait une fois sur cinquante environ | L'essai ne dépend plus du hasard |
| Un essai d'écran échouait parfois dans GitHub Actions : composants laissés ouverts | Chaque essai referme ce qu'il affiche |
| Les trois parcours de partage échouaient dans GitHub Actions depuis le déplacement : leur stockage de remplacement ignorait un geste ajouté à la passerelle. Le service en ligne n'était pas touché | Les parcours utilisent le même stockage de remplacement que les essais de la passerelle |
| Un message bref (« Agent supprimé. ») pouvait être effacé aussitôt par le minuteur du message précédent, dans trois écrans | Le minuteur n'efface que son propre message ; un essai reproduit le défaut (`apps/web/src/toast.ts`) |

### Installateur Windows dans un dépôt public

Ragoria 0.3.1 est publiée le 22 décembre 2026 dans `ragoria-telechargements`, un dépôt sans code de Ragoria.

| Vérifié | Résultat |
|---|---|
| Fabrication et essais sous Windows dans GitHub Actions | Réussis |
| Envoi en six morceaux, assemblage, contrôle de l'empreinte, création de la version | Réussi |
| Téléchargement depuis le site, dans un navigateur, formulaire compris | 253 567 710 octets, empreinte identique à celle du fichier fabriqué |
| Ouverture du formulaire, ordinateur et téléphone, français et anglais | 12 sur 12 |
| Parcours de l'application, tous lots | 81 sur 82 ; l'échec restant, pendant une surcharge de la machine d'essai, passe ensuite 6 fois sur 6 |

Non vérifié : l'installation de la version téléchargée sur un ordinateur de particulier. L'installateur n'est pas signé : Windows
affiche un avertissement au premier lancement. La correction des messages brefs arrivera avec la prochaine version Windows.

Reste à faire par le porteur du projet : la nouvelle clé du site dans les variables du serveur de démonstration, et la clé de
recherche web dans `/admin` (ou attendre la réouverture de l'ancien espace, vers le 21 janvier 2027 : elle reviendra seule).

## Suite proposée

Selon les demandes : mot de passe en plus du lien, nombre de visites montré à l'auteur.
