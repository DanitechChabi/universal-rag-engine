# ADR-0053 — Démonstration : relais par une adresse vercel.app

- Statut : **acceptée** (9 décembre 2026, retour d'essai du porteur du projet : « quand je clique
  sur essayer la démo… adresse introuvable »)
- Références : ADR-0045 (mode hébergé tout-en-un, démo sur Altare), ADR-0050 (application Android)

## Contexte

La démonstration tourne sur Altare, à l'adresse `ragoria.go.altare.global`. Elle répond
normalement depuis nos tests. Pourtant, sur un téléphone Android 11 connecté par un opérateur
mobile, le bouton « Essayer la démonstration » affichait « Adresse introuvable ». Le téléphone n'a
donc pas réussi à résoudre le nom. Les causes probables sont un DNS d'opérateur ou un « DNS privé »
qui ignore ce domaine récent. Le même téléphone atteint sans difficulté `ragoria.vercel.app` (le
site et la mise à jour de l'application).

## Décision

1. Un projet Vercel `ragoria-demo` sert la démonstration à l'adresse
   `https://ragoria-demo.vercel.app`. Il se contente de relayer toutes les requêtes vers Altare,
   par réécriture (`site-demo/vercel.json`). Il n'a ni code, ni secret, ni stockage.
2. Dans l'application Android, « Essayer la démonstration » essaie d'abord le relais, puis
   l'adresse directe. Chaque adresse a droit à deux essais. Si toutes échouent, l'application
   affiche un message simple qui parle de la connexion internet, au lieu d'un message technique.
3. L'adresse saisie à la main reste vérifiée telle quelle, avec deux essais.

## Alternatives écartées

- **DNS par HTTPS dans l'application.** Plus lourd, et il faudrait choisir un fournisseur DNS
  tiers. Le relais règle le problème pour le site, l'application et les navigateurs.
- **Domaine personnalisé.** Il faudrait l'acheter (carte prépayée). À reconsidérer plus tard.
- **Connexion Google comme remède.** Elle ne change rien au problème : la page de connexion
  elle-même était injoignable. Elle est traitée à part.

## Conséquences

- Les cookies de session sont posés pour `ragoria-demo.vercel.app`. Les deux adresses de la
  démo ont donc des sessions distinctes, ce qui est sans conséquence.
- Le trafic de la démo passe par Vercel (offre gratuite). Les réponses en continu de l'assistant
  traversent le relais. Si une limite de durée apparaît, l'adresse directe reste en secours.
- La démo reste hébergée chez Altare : un redéploiement d'Altare ne change pas le relais.
