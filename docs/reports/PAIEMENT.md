# Compte rendu — Paiement en ligne par SasPay (ADR-0079, décembre 2026)

## Fonctions réalisées

- **Boutique Archivexa** (fonctions Vercel du site) : tarif, création de la page de paiement SasPay
  (montant calculé par la boutique), suivi de commande, notification signée, clé de signature des
  licences tirée par le site dans Vercel Blob. Boutique fermée tant que la clé SasPay et le prix ne
  sont pas réglés ; bac à sable par défaut.
- **Confirmation** : uniquement par `GET /checkout-sessions/{id}/status/` = `PAID` ; la notification
  (HMAC-SHA256 vérifié en temps constant, 5 minutes) ne fait que déclencher cette vérification.
- **Licence de boutique bornée** : type `server`, échéance et nombre d'utilisateurs obligatoires ;
  une commande = une licence (identifiant et contenu déterminés par la commande).
- **Page `/acheter/`** du site : formulaire, reçu daté, retour de SasPay, téléchargement de la
  licence, lien de reprise ; lien depuis la carte « Particulier » des tarifs.
- **Application** (onglet Licence) : achat ou renouvellement, nombre d'utilisateurs proposé = actifs
  réels (jamais moins), reçu daté avant paiement, activation automatique au retour, reprise d'une
  commande interrompue, renonciation. Actif par défaut sur décision du porteur (`URAG_BOUTIQUE_URL=https://ragoria.vercel.app`) ; vide = désactivé ; toujours coupé en démonstration.
- **Touche propre** : « des jours qui se suivent » — un renouvellement anticipé commence au lendemain
  de l'échéance en cours ; aucun jour n'est payé deux fois, et l'écran le dit avant le paiement.

## Fichiers

- Site : `site/api/_saspay.js`, `_boutique.js`, `boutique.js`, `achat.js`, `commande.js`,
  `saspay-notification.js`, `licence-cle.js` ; `site/acheter/` ; `site/tests/boutique.test.mjs`.
- Produit : `core/src/urag_core/licensing.py` (clé de boutique bornée), `config.py`
  (`boutique_url`), `services/api/src/urag_api/routes/license.py` (routes `/admin/license/shop*`).
- Interface : `apps/web/src/components/LicenseShop.tsx`, `pages/Admin.tsx`, `i18n.ts`, `styles.css`.
- Tests : `tests/integration/test_paiement.py`, `apps/web/tests/e2e/parcours.spec.ts`.
- Docs : ADR-0079, `GUIDE-ADMINISTRATEUR.md` §10, `API.md`, `site/README.md`.

## Tests exécutés

| Test | Résultat |
|---|---|
| `node --test site/tests/*.test.mjs` (faux SasPay et faux Blob : prix, notification falsifiée ou trop vieille sans effet, test d’adresse SasPay accepté, signature unique, enveloppe présente ou absente, session expirée, périodes) | 6/6 |
| `tests/integration/test_paiement.py` (fausse boutique signant avec le vrai code du site exécuté par Node : fermé par défaut, adresse requise, plafond ≥ actifs, jeton chiffré, activation automatique, audit, renouvellement au lendemain, licence de boutique non bornée refusée, démonstration exclue) | réussi |
| Tests de licences existants (`test_licences_produit.py`, `test_phase8 -k licen`) | 3/3 |
| Playwright : achat dans l'application (reçu, plancher d'utilisateurs, retour, activation) et test licence existant | 2/2 |
| Page `/acheter/` de bout en bout dans Chromium (fonctions réelles, faux SasPay) : reçu, paiement, retour, licence téléchargée et signée, lien de reprise dans un autre navigateur | réussi |
| Rendu téléphone (393 px) : onglet Licence et page Acheter | vérifié |
| Site déployé : `/api/boutique` répond (fermée tant que la clé et le prix manquent), `/api/licence-cle` sert une clé publique stable, livrée dans `core/src/urag_core/licence_boutique.pub` ; l'import d'un fichier de licence est désormais actif (Playwright licence 2/2, tests de licence 23 passés) | réussi |

## Anomalies et points ouverts

- La documentation SasPay ne dit pas si le bac à sable envoie des notifications : le suivi par le
  retour du client et par l'application couvre ce cas.
- L'enveloppe `{success, data}` est présente dans certains exemples et absente dans d'autres : les deux
  formes sont acceptées ; à confirmer au premier appel réel en bac à sable.
- Essai réel en bac à sable : en attente de la clé `sk_test_…` posée par le porteur sur Vercel.

## Suite

1. Le porteur pose les variables Vercel et crée la notification dans SasPay.
2. Essai complet en bac à sable (numéro se terminant par 0 = succès).
3. Passage en réel (`SASPAY_API`) après validation.
