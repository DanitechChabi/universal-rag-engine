# Suivi des postes et assistance dans l'application — compte rendu, 2 janvier 2027

Demande du porteur, le 1er janvier au soir : « Que l'admin suive aussi chaque poste où Ragoria est installé pour faciliter une
assistance, qu'il soit capable d'avoir une vue d'ensemble et détaillée de chaque client, de sa session, de son Ragoria. En détail
précis. » Décision : [ADR-0136](../DECISIONS/ADR-0136-etat-des-postes-avec-accord.md).

La passerelle savait déjà recevoir l'état d'un poste. Il manquait l'application, qui n'envoyait rien. C'est l'objet de ce travail.

## 1. Fonctions réalisées

| Fonction | Où |
|---|---|
| « Écrire à l'équipe Ragoria » : sujet, message, adresse ou WhatsApp ; demande suivie dans l'application, avis, effacement | Administration, Assistance |
| « Partager l'état de cette installation » : la fiche se lit avant l'accord, avec le texte exact ; noms modifiables ; arrêt qui efface tout | Administration, Assistance |
| « Copier la fiche » : aider sans rien partager automatiquement | Administration, Assistance |
| Message de l'équipe et réponses annoncés en haut de chaque écran de l'administrateur, dans les dix minutes | application |
| Envoi toutes les six heures, et au contrôle suivant quand quelque chose s'arrête, repart ou change de version | arrière-plan |
| Cause de chaque échec ramenée à un code, sans la phrase qui pourrait citer un fichier | lecture, sources, IA, sauvegardes |
| Page de l'équipe : chaque code dit en mots, avec le geste qui convient à sa cause ; message envoyé, arrivé, puis lu | `/equipe` |
| Fiche d'un poste reliée aux autres postes du même client et à ses demandes | `/equipe` |
| Fiche d'aide « Écrire à l'équipe Ragoria et suivre sa réponse » quand la question porte sur l'assistance | application |
| Page Confidentialité : ce que contient la fiche, quand elle part, comment l'arrêter, combien de temps elle est gardée ; licence présentée à la passerelle | site, français et anglais |

Ce qui n'existe pas ailleurs, à notre connaissance : la fiche montrée est la fiche envoyée, champ par champ, et un essai casse la
construction si l'une des deux change sans l'autre.

## 2. Fichiers principaux

- Cœur : `core/src/urag_core/assistance.py` (état, accord, envoi, demandes), `motifs.py` (phrase → code), `memoire.py`.
- API : `services/api/src/urag_api/routes/assistance.py`, cause d'une IA muette dans `routes/chat.py`.
- Arrière-plan : `services/worker/src/urag_worker/main.py` (`tell_team`), `services/desktop/src/urag_desktop/launcher.py`.
- Écran : `apps/web/src/components/Assistance.tsx`, `assistance.ts`, `i18n.ts`, `help.ts`.
- Base : migration `0042_assistance` (une fonction qui rend des identifiants d'organisations, rien d'autre).
- Passerelle : `api/_lib/{postes,equipe}.js`, `public/equipe/`.
- Réglage : `URAG_ASSISTANCE` (1 par défaut ; 0 retire l'onglet et tout envoi).

## 3. Essais

| Essai | Résultat |
|---|---|
| Passerelle (`npm test`) | 70 réussis |
| Application et passerelle avec leur vrai code (`tests/integration/test_assistance.py`) | 10 réussis |
| Une installation remplie de noms, d'adresses et de fichiers : aucun n'apparaît dans la fiche ni dans ce que l'équipe garde | réussi |
| Codes des causes : phrases réelles de PDFium, de la base, du réseau et de l'OCR (`core/tests/test_motifs.py`) | 35 réussis |
| Interface (`vitest`) | 253 réussis |
| Parcours dans Chromium, ordinateur et téléphone : accepter, recevoir un mot, écrire, lire la réponse, « pas encore », régler, arrêter | 2 réussis |
| Accessibilité (axe) de l'onglet, clair et sombre, ordinateur et téléphone | aucun défaut |
| Schéma et migration (`database/tests/test_schema.sh`) | réussi |
| Site (`node --test site/tests/*.test.mjs`) | 133 réussis |
| Page de l'équipe à 360, 390 et 1280 pixels, claire et sombre, avec des clients inventés | aucun débordement, aucune erreur |

## 4. Anomalies trouvées et corrigées pendant le travail

- **Une licence achetée perdait l'IA en ligne au bout de l'essai** : l'application ne la présentait jamais (ADR-0140, corrigé à part).
- Un fichier Office protégé par un mot de passe était dit « abîmé » : il est maintenant reconnu, et la personne sait quoi faire.
- Le message de l'équipe n'arrivait qu'avec l'envoi suivant de la fiche, jusqu'à six heures plus tard : il arrive dans les dix minutes.
- Une tablette Android était prise pour un téléphone quand elle utilisait l'application Ragoria.
- « J'ai lu » sans réseau faisait revenir le message : il est retenu sur place, et redit à l'équipe à l'échange suivant.
- La langue et le type de licence partaient sans être montrés à l'écran : ils ne partent plus.

## 5. Limites connues

- Seuls apparaissent les postes dont l'administrateur a accepté. La page de l'équipe le dit.
- Un ordinateur éteint ne donne pas de nouvelles : il est signalé après trois jours de silence.
- L'équipe ne prend pas la main à distance, et ne le pourra pas : c'est un choix (ADR-0136).
- La fonction arrive chez les clients Windows avec la version 0.5.0, et sur les serveurs avec la prochaine image.

## 6. Suite

- Version Windows 0.5.0, puis sa publication après accord du porteur.
