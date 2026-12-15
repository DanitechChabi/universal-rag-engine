# ADR-0077 — Compte de service de la démonstration tenu à jour au démarrage, demande jamais perdue

- Statut : acceptée
- Date : 15 décembre 2026
- Complète : ADR-0037 (démonstration publique), ADR-0045 (mode hébergé)

## Contexte

Le 15 décembre 2026, le formulaire « Essayer Ragoria » du site répondait « La création du compte a
échoué ». Journaux Vercel : `connexion du compte de service refusée (401)`, puis `(423)`. Le serveur
de démonstration (Altare) avait été réinstallé : le compte `site-demo` n'y avait plus le mot de passe
connu du site, et chaque essai d'un visiteur prolongeait le verrouillage du compte.

Le compte de service se créait jusqu'ici avec `preparer-demo-publique.sh`, qui demande une console
dans le conteneur. Altare n'en offre pas, et le porteur du projet travaille depuis un téléphone.

## Décision

1. **Variable `URAG_DEMO_SERVICE_PASSWORD` du mode hébergé** (24 caractères au moins ; identifiant
   `URAG_DEMO_SERVICE_LOGIN`, `site-demo` par défaut). À chaque démarrage, `urag_api.demo_service`
   remet tout en état, directement dans la base :
   - compte créé s'il manque ; sinon mot de passe aligné, verrou levé, compte réactivé, rôle
     d'administrateur de l'organisation assuré ; sessions fermées si le mot de passe change ;
   - groupe « Démonstration » créé s'il manque et ouvert aux espaces dont toutes les sources sont
     des dossiers du serveur (règle du script, jamais un espace personnel) ;
   - « Mes documents » ouvert à 2 documents de 10 Mo, seulement si l'administrateur n'a rien réglé.

   Le travail est idempotent : un redémarrage sans changement n'écrit rien. Chaque changement est
   tracé dans le journal (`demo.service_account`), sans le mot de passe. La variable est retirée de
   l'environnement avant le lancement des services, comme `URAG_ADMIN_PASSWORD`. Une erreur est
   journalisée et ne bloque jamais le démarrage.
2. **Même valeur des deux côtés** : `URAG_DEMO_SERVICE_PASSWORD` chez l'hébergeur et
   `RAGORIA_DEMO_SERVICE_PASSWORD` dans Vercel. Le porteur la choisit et la colle lui-même dans les
   deux réglages. Elle ne passe jamais par une conversation ni par Git.
3. **Connexion signée, sans mot de passe partagé** (préférée) : le site tire lui-même une clé
   Ed25519 à la première demande et la garde dans l'espace privé Vercel Blob (`demo/cle-site.json`) ;
   aucune personne ne la voit. Sa clé **publique** s'affiche sur `/api/demo-cle` et se colle dans la
   variable `URAG_DEMO_SITE_KEY` du serveur. `POST /api/v1/auth/site-demo` accepte alors une
   signature de `ragoria-site-demo\n<login>\n<ts>\n<nonce>` : seulement pour le compte de service
   (`URAG_DEMO_SERVICE_LOGIN`, `site-demo`), valable 2 minutes, nombre à usage unique, route absente
   sans clé. Avec la clé seule, le compte est créé au démarrage avec un mot de passe aléatoire jamais
   montré : il ne s'ouvre que par signature. Le site essaie d'abord la signature, puis le mot de passe
   si le serveur ne connaît pas encore la route (ancienne image).
4. **Une demande n'est jamais perdue** (touche propre à Ragoria) : si la démonstration ne peut pas
   ouvrir le compte (serveur arrêté, compte de service refusé ou verrouillé, création refusée), la
   fonction du site enregistre le visiteur comme prospect `acces_a_ouvrir`, avec la cause technique.
   Elle répond 202, et le formulaire affiche « Demande reçue : nous ouvrons votre accès et vous
   écrivons à … dans la journée ». L'adresse n'est pas marquée comme servie : le visiteur peut
   réessayer. L'export des prospects affiche les colonnes `demande`, `compte` et `acces_a_ouvrir`.

## Conséquences

- Réparer la démonstration ne demande plus de console ni de secret à recopier : une clé publique à
  coller une fois chez l'hébergeur, puis redéployer.
- Le site ne détient plus de mot de passe d'administrateur de la démonstration. Une clé publique qui
  fuit n'ouvre rien. Si la clé privée devait changer, il suffit de supprimer `demo/cle-site.json`
  puis de recoller la nouvelle clé publique.
- Le script `preparer-demo-publique.sh` reste utile sur une installation à console (Compose, codespace).
- Le compte de service reste administrateur de l'organisation : sa valeur doit rester longue et tirée
  au hasard. Si elle fuit, il suffit d'en changer des deux côtés.
