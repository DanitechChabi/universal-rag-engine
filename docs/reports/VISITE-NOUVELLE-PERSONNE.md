# Visite d'une nouvelle personne — compte rendu

23 décembre 2026. ADR-0104 et ADR-0105.

## Pourquoi

Tous les écrans ont été ouverts comme le ferait une personne qui découvre Ragoria, sur un téléphone de 390 pixels et sur un
ordinateur. Aucun ne débordait, mais plusieurs laissaient la personne sans solution. En parallèle, l'essai Windows de GitHub a
montré une IA hors ligne qui s'éteignait à sa première réponse.

## Ce qui change

| Avant | Maintenant |
|---|---|
| « Créer un agent » ouvrait un formulaire d'une douzaine de réglages | Une phrase suffit : Ragoria propose le nom, les consignes et des questions, chacune avec le document qui en parle ; ce qui manque est annoncé |
| Adresse fausse : « Page introuvable. », sans bouton | Une explication, la page la plus proche parmi celles que la personne peut ouvrir, « Revenir à l'accueil » |
| Page réservée : une ligne, sans bouton | Une explication, et le même bouton |
| « Ouvrir le dépôt » proposé même quand le serveur ne le permet pas, puis erreur `URAG_UPLOADS_DIR` | Le bouton n'apparaît plus ; l'écran dit pourquoi et propose de relier un dossier ou un service |
| Modèles de circuits collés au bord sur téléphone | Marge gardée pendant le défilement |
| « IA externe autorisée » | « IA en ligne autorisée », comme partout ailleurs |
| Profil : « Utilisateur » affiché à côté d'« Administrateur » | Le rôle qui compte seulement |
| IA hors ligne : abandon au premier arrêt du moteur, sans trace | Deux essais, puis un mode prudent retenu pour la suite ; code d'arrêt et journal gardés |

## Fichiers

- Moteur : `core/src/urag_core/agent_express.py`, `rag/__init__.py` (`prepare_agent`), route `POST /agents/prepare`.
- Écrans : `components/AgentExpress.tsx`, `pages/Agents.tsx`, `components/DeadEnd.tsx`, `pages.ts`, `components/OpenUploads.tsx`.
- Bureau : `urag_desktop/local_ai.py`, `local_ai_server.py`, journal affiché par `.github/workflows/desktop.yml`.

## Essais exécutés

| Essai | Résultat |
|---|---|
| Suites Python | 559 essais unitaires et 257 d'intégration réussis ; 6 ignorés (modèles ou services absents ici, ou compte root) |
| Écrans (vitest) | 172 réussis |
| Parcours dans le navigateur | 85 réussis, dont 2 nouveaux ; 2 anciens adaptés, car le formulaire complet s'ouvre maintenant par « Tout remplir moi-même » |
| IA en ligne réelle, dix demandes sur quatre documents inventés | 10 propositions lisibles sur 10, une à deux secondes chacune |
| IA en ligne réelle : agent créé, puis première question | traduction rendue sans refus ; prix juste, avec sa source |
| Contrôles GitHub de l'envoi `7c9d216` | essais, image hébergée et installateur Windows réussis |
| Vrai modèle hors ligne (Qwen3 1,7B) en mode prudent, trois questions | 3 réponses justes, quatre à six secondes chacune |

## Anomalies trouvées et corrigées

| Constat | Correction |
|---|---|
| L'IA en ligne écrivait le titre « CONSIGNES » de travers trois fois sur onze, et toute la proposition était perdue | Autre mot dans la demande (« ORDRES »), titres abrégés ou mal écrits reconnus, réponse illisible redemandée une fois sans compter une question de plus |
| Question sur le parking pour un agent de contrats | La demande exclut les extraits sans rapport : moins de questions plutôt qu'une question hors sujet |
| Consigne « ne cite aucun extrait », contraire à la règle de Ragoria | Retirée avant d'être montrée |
| Un agent « traduire nos courriers » s'ouvrait en mode « Question », qui refuse de répondre sans source | Mode « Discussion » pour un agent qui écrit, traduit ou relance |
| Prix d'aujourd'hui recopié dans les consignes | Ligne retirée : l'agent relit le document |

## Ce qui n'est pas prouvé

- La cause de l'arrêt du moteur sur la machine de GitHub est inconnue : son journal n'avait pas été gardé. L'essai Windows de cet
  envoi a réussi avec le moteur habituel (IA installée en 19 secondes, 10,5 mots par seconde, deux réponses justes), donc sans
  passer par le mode prudent. Celui-ci reste prouvé contre un moteur d'essai qui s'éteint, pas contre cet arrêt-là.
- Un document qui parle d'un sujet ne répond pas toujours à la question proposée.
- La proposition de l'IA hors ligne la plus légère est moins bonne : quand elle recopie l'exemple, Ragoria l'écarte et donne un
  point de départ.

## Suite

Ces changements atteignent le serveur de démonstration avec l'envoi, et les ordinateurs avec la prochaine version Windows
après la 0.3.1.
