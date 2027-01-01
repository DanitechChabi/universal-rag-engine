# Assistant et service client — compte rendu, 2 janvier 2027

Demandes du porteur, le 1er janvier au soir : un assistant IA pour les questions fréquentes, une vraie personne sous 24 heures, un
excellent service après-vente, et le suivi de chaque poste client pour aider plus vite.

## 1. Fonctions réalisées

| Fonction | Où | Fiche |
|---|---|---|
| Assistant sur chaque page : réponse toute prête, sinon l'IA avec la phrase qui le prouve, sinon une personne | site | ADR-0135 |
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
| Site (`node --test site/tests/*.test.mjs`) | 106 réussis |
| Parcours complet dans Chromium, téléphone et ordinateur : question, IA, demande, réponse de l'équipe, « pas encore », nouvelle réponse, « réglé » | réussi |
| WebKit, moteur de Safari : pages à trois largeurs, assistant ouvert, formulaire | rien à signaler |
| Accessibilité (axe) : page Assistance, fenêtre ouverte, réponse, formulaire ; clavier seul, Échap | aucun défaut |

## 4. Anomalies trouvées et corrigées pendant le travail

- La fenêtre restait ouverte, sur téléphone, par-dessus la demande qu'on venait d'ouvrir.
- Après « pas encore », une nouvelle réponse de l'équipe ne redemandait pas l'avis.
- Échap ne fermait pas la fenêtre sur ordinateur.
- Le petit programme des notifications n'était pas toujours en marche au moment de l'abonnement.

## 5. Limites connues

- L'équipe envoie elle-même ses réponses, depuis sa messagerie : le texte est prêt, mais le site n'envoie pas de courriel.
- L'assistant ne sait que ce que dit le site. Une question bien posée sur un sujet absent reçoit « je ne l'ai pas trouvé ».
- 250 réponses de l'IA par jour pour tout le site, tant que nous sommes sur des offres gratuites.
