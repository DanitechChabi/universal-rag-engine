# ADR-0079 — Paiement en ligne par SasPay : boutique Archivexa, licence signée, jours qui se suivent

- Statut : acceptée
- Date : 17 décembre 2026
- Complète : ADR-0029 (licences signées, vérification hors ligne)
- Documentation suivie : https://docs.saspay.me/ (sessions de paiement hébergées, statut de session,
  notifications signées, bac à sable)

## Contexte

Le porteur du projet veut encaisser avec SasPay (Mobile Money et carte, en FCFA), de deux façons :
**achat sur le site vitrine** par un nouveau client, et **renouvellement dans l'application** par
l'administrateur d'une organisation. Le prix est **par utilisateur et par mois**.

Contraintes : une installation Ragoria peut être isolée (ADR-0029) ; la clé secrète SasPay ne doit
jamais quitter Archivexa ; un paiement ne doit être validé que sur une confirmation fiable ; la
licence reste vérifiable hors ligne.

## Décision

1. **Une seule boutique, côté Archivexa** : les fonctions Vercel du site (`site/api/`). Elles seules
   détiennent la clé SasPay (variable Vercel `SASPAY_SECRET_KEY`, posée par le porteur, jamais dans
   le code ni dans une conversation). Une installation Ragoria ne parle jamais à SasPay.
2. **Page de paiement hébergée par SasPay** (`POST /checkout-sessions/`) : le client choisit son
   opérateur ou sa carte chez SasPay ; Ragoria ne voit aucun numéro ni aucune carte. Le montant est
   **calculé par la boutique** (prix × utilisateurs × mois), jamais reçu du navigateur.
3. **Confirmation par une seule voie** : la boutique interroge
   `GET /checkout-sessions/{id}/status/`, qui revérifie le paiement auprès de l'opérateur, et
   n'accepte que `PAID`. Cette vérification est déclenchée par la notification SasPay (signature
   HMAC-SHA256 de `horodatage.corps` vérifiée en temps constant, horodatage à moins de 5 minutes),
   par le retour du client ou par l'application qui demande où en est sa commande. Le contenu de la
   notification n'est jamais cru tel quel : elle ne sert qu'à « aller vérifier ».
4. **Licence signée par une clé de boutique** : paire Ed25519 tirée par le site dans son espace privé
   Vercel Blob (même principe qu'ADR-0077) ; seule la clé publique est livrée dans le produit
   (`licence_boutique.pub`). Une licence de boutique est **bornée** : type `server`, `max_users` et
   `expires_at` obligatoires, `issuer: "boutique"`. La clé de l'éditeur (ADR-0029) reste la seule à
   pouvoir signer une licence sans échéance ou d'un autre type.
5. **Une commande, une licence** : `license_id = RAG-<commande>` et contenu entièrement déterminé
   par la commande ; Ed25519 étant déterministe, deux confirmations simultanées produisent le même
   fichier. Une commande payée n'est jamais signée deux fois différemment.
6. **Touche propre à Ragoria : « des jours qui se suivent »**. Si la licence en cours court encore,
   la nouvelle période commence **le lendemain de son échéance** : le client ne paie jamais deux
   fois les mêmes jours, et peut renouveler en avance sans rien perdre. Le nombre d'utilisateurs
   proposé est celui des **utilisateurs actifs réels**, jamais en dessous (sinon la licence
   bloquerait des ajouts dès son activation) ; l'écran affiche avant paiement les dates exactes
   couvertes et le calcul du prix.
7. **Dans l'application** : **actif par défaut** (`URAG_BOUTIQUE_URL=https://ragoria.vercel.app`),
   sur décision du porteur du projet (décembre 2026), exception au principe des services externes
   désactivés par défaut, comme l'IA en ligne (ADR-0035) ; `URAG_BOUTIQUE_URL=` (vide) le coupe, et
   il est toujours coupé en démonstration. À l'ouverture de l'onglet Licence, seul le tarif public
   est lu ; aucune donnée de l'organisation n'est envoyée tant que l'administrateur n'a pas cliqué. Le jeton de
   la commande reste **côté serveur** ; au retour de SasPay, la licence est récupérée, vérifiée et
   **activée toute seule** (audit `license.order`, puis `license.activate` avec la commande). Si le
   navigateur a été fermé, la commande en attente est reprise à la prochaine ouverture de l'onglet.
8. **Sur le site** : page `/acheter` ; le jeton est gardé dans le navigateur et dans un lien de
   reprise affiché à l'acheteur ; la licence se télécharge dès la confirmation (et part par
   courriel si un envoi Brevo est réglé sur Vercel).
9. **Boutique fermée par défaut** : sans clé SasPay ni prix (`RAGORIA_PRIX_UTILISATEUR_MOIS`), le
   site affiche « Achat en ligne bientôt disponible » ; l'adresse SasPay vaut le **bac à sable** tant
   que `SASPAY_API` n'est pas réglé sur l'adresse réelle.

## Alternatives écartées

- **Appeler SasPay depuis chaque installation** : la clé secrète serait copiée chez tous les clients.
- **Croire la notification ou le retour du navigateur** : falsifiables ou rejouables ; la
  vérification `status/` est la seule source de vérité.
- **Signer avec la clé de l'éditeur sur Vercel** : la clé maîtresse quitterait le poste de
  l'éditeur ; une clé de boutique bornée limite les dégâts en cas de fuite (licences datées et
  plafonnées seulement, clé remplaçable par mise à jour).
- **Abonnement prélevé automatiquement** : non documenté par SasPay pour le Mobile Money ; le
  renouvellement reste un geste de l'administrateur, prévenu avant l'échéance.

## Conséquences

- Le porteur règle sur Vercel : `SASPAY_SECRET_KEY`, `SASPAY_WEBHOOK_SECRET`,
  `RAGORIA_PRIX_UTILISATEUR_MOIS` (et `SASPAY_API` pour passer en réel), puis crée la notification
  dans le tableau de bord SasPay vers `/api/saspay-notification`.
- Une fuite de la clé de boutique permettrait de fabriquer des licences datées : on la remplace en
  supprimant le fichier dans Blob et en livrant la nouvelle clé publique dans une mise à jour.
- Les remboursements se font depuis le tableau de bord SasPay ; la licence déjà activée n'est pas
  retirée à distance (vérification hors ligne, ADR-0029).
