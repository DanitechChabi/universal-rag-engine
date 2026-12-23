# Le calcul refait et prouvé — compte rendu

Date : 23 décembre 2026. Branche `claude/phase-9-assistant`. Fiche : ADR-0103.

Demande du porteur du projet : « Continue d'améliorer l'application ». Le choix du sujet vient d'une visite de l'application
comme nouvel utilisateur, sur un téléphone, avec cinq questions ordinaires posées à l'IA en ligne.

## Constats de la visite

| Constat | Risque |
|---|---|
| « Combien pour former 12 personnes sur Excel ? » : 969 000 FCFA, juste, mais sans source ni détail | Un montant faux se serait affiché de la même façon |
| Une question à moitié couverte par les documents recevait un refus complet | L'utilisateur croit que ses documents ne disent rien |
| Cinq questions posées en ont retiré sept du quota | Le compteur ne correspond pas à ce que la personne a fait |

## Fait

| Sujet | Ce qui existe maintenant |
|---|---|
| Fiche « Le calcul » | Chaque opération sous la réponse, refaite par Ragoria sans IA : prix, remise, acompte, date limite, durée |
| Erreur de l'IA | Corrigée avant l'affichage, dans la fiche et dans la réponse ; la fiche dit ce que l'IA avait écrit |
| Origine des chiffres | Un chiffre surligné ouvre le document à la phrase qui le contient |
| « Vérifié » ou « À vérifier » | Vérifié seulement si tout a été refait et si chaque chiffre a une origine |
| « Refaire avec » | Changer 12 en 8 et reposer la question : la remise suit ce que dit le document |
| Réponse sans preuve | « Aucun passage de vos documents ne confirme cette réponse » |
| Question couverte à moitié | La partie connue, puis ce qui manque |
| Compteur | Une question posée retire une question, même avec une reformulation et une deuxième lecture |
| Exports et partage | Le calcul et l'avertissement suivent la réponse en Word, PDF et Markdown |
| Mots de l'écran | « IA locale » et « IA en ligne » remplacent « Modèle local » et « Modèle externe » |

Fichiers principaux : `core/src/urag_core/calculs.py`, `core/src/urag_core/rag/__init__.py`,
`core/src/urag_core/citations/__init__.py`, `apps/web/src/components/Calculation.tsx`, `apps/web/src/calcul.ts`,
`services/api/src/urag_api/export.py`, `services/gateway/api/_lib/passerelle.js`. Aucun changement du schéma de la base.

## Essai réel, avec l'IA en ligne

Quatre documents d'une entreprise inventée, questions tapées dans l'application.

| Question | Réponse | Contrôle |
|---|---|---|
| Former 12 personnes sur Excel | 969 000 FCFA, remise de 15 % | Vérifié |
| La même, « Refaire avec 8 » | 684 000 FCFA, remise de 10 % | Vérifié |
| Acompte et date limite en secourisme, session du 15 mars 2027 | 18 000 FCFA avant le 5 mars 2027, deux documents | Vérifié |

Le compteur affiché est passé de 50 à 49, puis à 48, pour deux questions posées. Relu à la main : les trois montants et la
date sont justes.

Sur la passerelle publiée : une question, sa suite, une autre question. Il restait 2, puis 2, puis 1 : la suite ne compte pas.

## Essai réel, avec l'IA hors ligne de l'application Windows

Les deux modèles proposés par l'application, avec le même moteur, sur ce serveur (4 cœurs, sans carte graphique). Douze
questions, dont onze ont une réponse attendue.

| IA | Première version de la consigne | Sans consigne | Version retenue |
|---|---|---|---|
| Légère (Qwen3 1,7B) | 1 sur 6 questions essayées | 8 sur 11 | 10 sur 11 |
| Précise (Qwen3 4B) | 3 sur 4 questions essayées | 3 sur 4 | 10 sur 11 |

Le seul échec restant est le même pour les deux : « former 12 personnes sur Excel » donne 1 140 000 FCFA, sans la remise de
15 %. La fiche montre l'opération, donc l'oubli se voit, mais la petite IA ne le signale pas.

## Tests exécutés

| Suite | Résultat |
|---|---|
| Python, unitaires | 534 réussis, 5 ignorés (PostgreSQL embarqué, lancement en root) |
| Python, intégration | 255 réussis, 1 ignoré (pas de modèle local) |
| Interface, unitaires | 159 réussis |
| Parcours dans le navigateur | 83 réussis, dont un nouveau où l'IA simulée se trompe exprès |
| Passerelle ; site, stockage et page de lecture | 50 ; 47 réussis |
| Construction de l'interface, contrôle des types, licences | passés |

## Anomalies trouvées et corrigées

| Constat | Correction |
|---|---|
| L'IA en ligne ignorait la consigne placée à la fin des règles générales | Consigne placée après la question ; suivie par les trois modèles en ligne |
| Un modèle oubliait la balise d'ouverture : les lignes brutes s'affichaient | Un calcul posé en tête de réponse est reconnu sans sa balise |
| « Prix de la formation : 150 000 FCFA », posé en tête du calcul, faisait sortir du bloc | Un fait chiffré n'est plus pris pour une phrase de la réponse |
| Un modèle écrivait son calcul entre parenthèses, au milieu d'une phrase | Les opérations justes d'une phrase sont lues aussi |
| « Combien faut-il payer… » passait pour la suite de la question précédente et était réécrite | Le « il » impersonnel n'est plus un indice de suite |
| L'essai Windows de GitHub a échoué après le premier envoi : la consigne complète faisait répéter la question à l'IA légère, ou recopier l'exemple (« 513 000 FCFA » pour un loyer) | Une consigne d'une phrase pour l'IA d'un ordinateur, seulement si la question contient un nombre |
| Une petite IA répond parfois en répétant la question | Ce n'est plus affiché comme une réponse : relecture plus large, puis refus |
| Une opération fausse dans une phrase s'affichait telle quelle | Corrigée avant d'être vue, si chaque chiffre a une origine |
| PDF exporté : « 969?000 » | Espace fine remplacée par une espace que le PDF sait écrire |
| Une réponse faite de milliers d'espaces (modèle en boucle) bloquait la lecture 5 secondes | 0,02 seconde |

## Ce qui n'est pas prouvé

- L'IA peut choisir la mauvaise opération (oublier une remise, surtout hors ligne). Ragoria vérifie les résultats et l'origine des chiffres, pas
  le raisonnement : c'est pour cela que chaque ligne est montrée.

- Le nouvel essai Windows de GitHub, sur l'envoi qui corrige la consigne, a échoué pour une autre raison : le moteur de l'IA
  hors ligne s'est arrêté tout seul sur cette machine (ADR-0105). La suite est dans `VISITE-NOUVELLE-PERSONNE.md`.

## Décisions

ADR-0103. Aucune question en attente pour le porteur du projet sur ce sujet.

## Suite

Poursuivre la visite d'un nouvel utilisateur : Mes documents, Tâches, Agents, Paramètres. Le changement arrivera sur Windows
avec la version qui suit la 0.3.1.
