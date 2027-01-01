# Assistant et service client — compte rendu, 2 janvier 2027

Demandes du porteur, le 1er janvier au soir : un assistant IA pour les questions fréquentes, une vraie personne sous 24 heures, un
excellent service après-vente, et le suivi de chaque poste client pour aider plus vite.

## 1. Fonctions réalisées

| Fonction | Où | Fiche |
|---|---|---|
| Assistant sur chaque page, visible à l'arrivée : réponse toute prête, sinon l'IA ; la vraie page s'ouvre dans la conversation, phrase surlignée | site | ADR-0135 |
| « Écrire à l'équipe » : sujet, questions utiles selon le sujet, heure limite, numéro, suivi dans la même fenêtre | site | ADR-0135 |
| Questions proposées selon la page et le métier, en français et en anglais | site | ADR-0135 |
| Page « Assistance » : 19 pannes courantes avec le geste à faire, demande, suivi, avis | site | ADR-0135 |
| Demande avec numéro, heure limite et lien de suivi ; le client ajoute, dit si c'est réglé, ou efface tout | site, passerelle | ADR-0135 |
| Page de l'équipe pour téléphone : demandes par urgence, réponses modèles, courriel ou WhatsApp, notes, notifications | passerelle | ADR-0135 |
| État des postes, avec l'accord du client : vue d'ensemble, fiche détaillée, quoi faire, message à l'administrateur | passerelle | ADR-0136 |

L'application n'envoie pas encore l'état des postes : ce sera la version 0.5.0.

## 2. Fichiers principaux

- Passerelle : `api/_lib/{aide,alertes,coffre,demandes,equipe,identite,postes}.js`, `api/v1/aide/[action].js`, `public/equipe/`.
- Site : `api/aide.js`, `api/_recherche.js`, `assistant.js`, `assistance.js`, `tools/site/savoir.mjs`, `tools/site/assistance.mjs`.

## 3. Essais

| Essai | Résultat |
|---|---|
| Passerelle (`npm test`) | 66 réussis |
| Site (`node --test site/tests/*.test.mjs`) | 107 réussis |
| Arrivée, défilement, clavier seul, changement de page, sept tailles d'écran de 320 à 1920 pixels | réussi |
| Les 53 réponses toutes prêtes, dans chaque langue : la page s'ouvre à la phrase exacte, avec ce qui l'entoure | réussi |
| Sans réseau, sans mise en page, sans script ; connexion lente (240 kbit/s) | le visiteur n'est jamais bloqué |
| Parcours complet dans Chromium, téléphone et ordinateur : question, IA, demande, réponse de l'équipe, « pas encore », nouvelle réponse, « réglé » | réussi |
| WebKit, moteur de Safari : pages à trois largeurs, assistant ouvert, formulaire | rien à signaler |
| Accessibilité (axe) : carte d'arrivée, accueil, réponse, suites, formulaire, erreur, reçu, suivi, sur téléphone et ordinateur | aucun défaut |

## 4. Anomalies trouvées et corrigées pendant le travail

- La fenêtre restait ouverte, sur téléphone, par-dessus la demande qu'on venait d'ouvrir.
- Après « pas encore », une nouvelle réponse de l'équipe ne redemandait pas l'avis.
- Échap ne fermait pas la fenêtre sur ordinateur.
- Le surlignage dans la page couvrait toute la ligne : il ne couvre plus que la phrase.
- « Mon équipe » dans une question menait au formulaire de contact : seule une vraie demande de parler à quelqu'un y mène.
- Le petit programme des notifications n'était pas toujours en marche au moment de l'abonnement.

## 5. Limites connues

- L'équipe envoie elle-même ses réponses, depuis sa messagerie : le texte est prêt, mais le site n'envoie pas de courriel.
- L'assistant ne sait que ce que dit le site. Une question bien posée sur un sujet absent reçoit « je ne l'ai pas trouvé ».
- 250 réponses de l'IA par jour pour tout le site, tant que nous sommes sur des offres gratuites.
