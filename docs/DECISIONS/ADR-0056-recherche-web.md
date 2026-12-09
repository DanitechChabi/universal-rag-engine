# ADR-0056 — Recherche web de l'assistant, en option

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « je veux que
  l'assistant recherche en ligne aussi quand il le faut, et que ça soit en option »)
- Références : ADR-0035 (IA en ligne Archivexa, passerelle), ADR-0055 (aide intégrée),
  cahier des charges §8.3 (citations vérifiées), §27 (API externes désactivables)

## Contexte

L'assistant ne répond qu'à partir des documents de l'organisation. Pour une question générale
(un taux légal, une actualité, une définition), il répond donc « les documents ne permettent pas
de répondre ». Le porteur du projet veut que l'assistant cherche aussi sur internet quand c'est
nécessaire, **en option**.

Contraintes : sécurité d'abord, API externes désactivées par défaut, rien d'inventé, aucune
dépendance AGPL/SSPL, aucune clé dans le code ni dans Git, coût nul pour démarrer.

## Décision

1. **Moteur : Tavily**, appelé par la **passerelle Archivexa** (`POST /v1/recherche`), jamais
   directement par les installations. La clé Tavily reste côté passerelle : réglage Vercel
   `TAVILY_API_KEY` (« Sensitive ») ou page `/admin` de la passerelle, où elle est chiffrée
   comme les clés des fournisseurs d'IA. Recherche « basic » (1 crédit), 5 résultats au plus,
   extraits nettoyés et tronqués. Quotas par jour : 10 recherches en essai, 30 avec licence
   (`ESSAI_RECHERCHES_PAR_JOUR`, `LICENCE_RECHERCHES_PAR_JOUR`). Crédits épuisés ou clé refusée :
   le moteur est mis de côté jusqu'au lendemain. Ni question ni résultat ne sont conservés.
   L'offre gratuite de Tavily donne 1 000 crédits par mois, sans carte bancaire (documentation
   officielle, « API credits » ; point d'accès décrit dans « Search endpoint »).
2. **Deux interrupteurs**, tous deux coupés par défaut :
   - l'**organisation** (Administration → Intelligence artificielle → « Recherche sur
     internet »), refusé si la politique d'IA interdit l'envoi des questions hors de
     l'installation (« local uniquement ») et inutilisable sans l'IA en ligne Archivexa ;
   - l'**utilisateur**, avec le bouton « Web » de la zone de saisie, retenu par navigateur.
3. **Seulement quand il le faut** : les documents sont toujours interrogés d'abord. La recherche
   web n'a lieu que s'ils ne donnent aucun passage, ou si la réponse tirée des documents est
   « insuffisante ». Jamais pour une analyse multi-documents, une question avec pièce jointe ou
   une reprise de la réponse précédente.
4. **Seule la question part** (par la passerelle) ; jamais un document ni un extrait.
5. **Les résultats sont des données** : encadrés et neutralisés comme les extraits de documents,
   filtrés par le même détecteur de consignes adressées à une IA, adresses http(s) seulement.
   Consigne dédiée : répondre uniquement à partir des résultats, citer [n], sinon la phrase
   « Les documents disponibles et la recherche en ligne ne permettent pas de répondre… ». Les
   citations sont validées comme pour les documents (numéros inexistants retirés, liens retirés
   du texte).
6. **Toujours visible** : la réponse porte la mention « Réponse tirée du web : vos documents ne
   contenaient pas la réponse », chaque source est marquée « Source web » avec son site, sa date
   et le lien « Ouvrir la page » (`noopener`, `noreferrer`). Les sources web sont gardées avec le
   message (colonne `messages.web_sources`, migration 0021, 5 au plus) pour la conversation
   rouverte et les exports.
7. **Traçage sans contenu** : événement `ai.web_search` (nombre de résultats, résultats écartés,
   erreur éventuelle), en plus de `ai.external_call` pour la génération ; activation tracée par
   `settings.web_search`.

## Alternatives écartées

- **Brave Search API** : l'offre gratuite a été retirée ; une carte bancaire est exigée.
- **SearXNG auto-hébergé** : licence AGPL, exclue du produit.
- **Moteur appelé directement par chaque installation** : il faudrait distribuer une clé par
  client ou la demander à chacun ; la passerelle garde la clé, les quotas et la confidentialité
  au même endroit que l'IA en ligne.
- **Recherche web systématique** : coût, bruit et fuite de questions inutiles ; les documents
  de l'organisation restent la source première.
- **Mélanger documents et web dans une même réponse** : l'utilisateur ne saurait plus ce qui
  vient de son organisation. La réponse est l'une ou l'autre, et le dit.

## Conséquences

- Sans clé Tavily enregistrée sur la passerelle, la recherche répond « pas encore activée »
  et l'assistant garde la réponse « documents insuffisants » (mention discrète).
- Quand la réponse sur les documents est insuffisante, l'utilisateur la voit s'écrire, puis
  être remplacée par l'étape « recherche sur le web » : quelques secondes de plus.
- Nouveaux tests : passerelle (`services/gateway/tests`, 20 tests sans réseau), intégration
  (`tests/integration/test_recherche_web.py`, fausse passerelle), schéma (`web_sources`),
  parcours navigateur (bouton « Web », note, sources, réglage d'administration).
