# ADR-0081 — Revue de décembre 2026 : espaces personnels fermés, dossiers locaux réservés, question jamais orpheline

- Statut : acceptée
- Date : 19 décembre 2026
- Complète : ADR-0038 (Mes documents), ADR-0066 (Drive personnel), ADR-0058 (discussion libre), §8.4

## Contexte

Une revue complète de l'application (droits, API, interface, consignes) a mis en évidence des chemins
par lesquels un administrateur pouvait lire ce qu'une personne garde pour elle, et des erreurs qui
laissaient des traces incohérentes.

## Décision

1. **Un espace personnel ne se partage pas** : « Mes documents » et le Drive personnel (désormais de
   type `personnel`, migration 0029) refusent les droits (409), les sources ajoutées par un
   administrateur (422) et les changements de paramètres. Les identités d'un Drive personnel ne se
   rattachent qu'à son propriétaire. L'administration des documents ne montre pas les dépôts
   personnels des autres.
2. **Un dossier local appartient à une seule organisation** : un dossier déjà indexé par une autre
   organisation (lui, un parent ou un enfant) est refusé. La RLS masquant les autres organisations, la
   vérification passe par `urag_local_roots_elsewhere(org)` (SECURITY DEFINER, chemins seulement).
3. **Une question sans réponse ne reste pas** : si la réponse n'aboutit pas (modèle indisponible,
   refus de la politique, coupure), la question enregistrée est retirée, et la conversation qu'elle
   avait ouverte aussi si elle reste vide. Le message montré est fixe et lisible ; le détail technique
   ne va qu'au journal du serveur. La raison rédigée par la passerelle Archivexa (quota) reste transmise.
4. **Historique transmis au modèle** : une réponse masquée (§8.4) n'est jamais renvoyée au modèle ; une
   réponse tirée des documents compte comme contenu de documents pour la politique d'IA.

## Alternatives écartées

- Une racine de dossiers par organisation imposée par l'installation (`<racine>/<org_id>`) : plus sûr
  encore, mais casse les installations existantes ; à reconsidérer pour le mode multi-organisation hébergé.
- Garder la question et enregistrer une « réponse d'erreur » : l'historique et les reformulations
  l'auraient reprise comme un vrai échange.

## Conséquences

- Tests : `tests/integration/test_revue_securite.py`.
- Une installation à une seule organisation ne voit aucun changement pour les dossiers locaux.
