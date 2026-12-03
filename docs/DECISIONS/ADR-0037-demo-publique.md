# ADR-0037 — Démonstration publique : comptes créés depuis le site vitrine

- Statut : **acceptée** (3 décembre 2026, choix du porteur du projet : formulaire puis identifiant et
  mot de passe remis au visiteur ; comptes actifs 7 jours ; mot de passe donné conservé)
- Références : ADR-0025 (mode Server), `docs/ESSAI-CODESPACES.md`, `site/README.md`

## Contexte

Le site vitrine (`ragoria.vercel.app`) doit permettre à un visiteur d'essayer Ragoria en ligne sans
attendre Archivexa : il remplit un formulaire, reçoit un identifiant et un mot de passe, puis ouvre la
démonstration (`/demo`, aujourd'hui l'essai Codespaces, plus tard un serveur). C'est la première
création de comptes **par des inconnus** : elle doit rester limitée et réversible.

## Décision

```
site vitrine ─ formulaire ─► POST /api/demande-demo (fonction Vercel)
   1. contrôles : saisie, champ piège, temps de remplissage, 3 demandes par adresse IP et par jour,
      un compte par adresse électronique (empreintes, espace privé Vercel Blob)
   2. démonstration joignable ? sinon « arrêtée », aucun compte créé
   3. connexion du compte de service ─► POST /users (rôle « user ») ─► ajout au groupe « Démonstration »
   4. comptes de démonstration de plus de 7 jours désactivés (au passage, au plus une fois par heure)
   5. fiche du visiteur enregistrée (même espace privé que les téléchargements)
   ◄── identifiant + mot de passe, affichés une seule fois ; bouton vers /demo
```

- **Droits du visiteur** : rôle `user` seulement ; il ne voit que les espaces autorisés au groupe
  « Démonstration » (documents publics de l'essai). Aucun accès à l'administration.
- **Identifiant** `demo-AAMMJJ-xxxx` : la date de création est lisible dans l'identifiant, ce qui
  permet la désactivation après 7 jours sans changer le schéma de la base. Les comptes sont
  **désactivés**, jamais supprimés (règle du produit : l'audit les référence).
- **Mot de passe** : 16 caractères tirés au hasard (générateur cryptographique), conservé par le
  visiteur (pas de changement imposé), jamais enregistré par le site.
- **Compte de service** : compte Ragoria `org_admin` dédié (`site-demo`), créé par
  `infrastructure/scripts/preparer-demo-publique.sh` dans l'instance de démonstration. Son mot de
  passe n'apparaît qu'une fois dans le terminal du porteur du projet, qui le colle dans les réglages
  **sensibles** du projet Vercel (`RAGORIA_DEMO_SERVICE_LOGIN`, `RAGORIA_DEMO_SERVICE_PASSWORD`) :
  jamais dans Git, jamais dans une conversation. Sans ces réglages, le formulaire répond que la
  démonstration n'est pas ouverte.
- **Désactivable** : retirer `RAGORIA_DEMO_SERVICE_PASSWORD` du projet Vercel ferme la création de
  comptes ; désactiver le compte `site-demo` dans Ragoria la coupe côté instance.

## Conséquences

- Le compte de service a les droits d'un administrateur de l'organisation de démonstration : une
  fuite des réglages Vercel exposerait cette instance (documents publics uniquement). C'est pourquoi
  la démonstration ne doit contenir **aucun document client**.
- L'adresse électronique n'est pas vérifiée : un robot peut obtenir des comptes avec des adresses
  inventées, dans la limite de 3 par adresse IP et par jour.
- Les questions des visiteurs consomment l'IA de l'instance de démonstration : les plafonds de
  consommation externe de l'écran IA s'appliquent (à régler avant d'ouvrir largement).
- Les membres du groupe sont remplacés en bloc par l'API (`PUT /groups/{id}/members`) : la fonction
  relit la liste et réessaie si une demande simultanée l'a modifiée.
