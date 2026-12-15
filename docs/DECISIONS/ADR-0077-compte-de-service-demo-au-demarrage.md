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
3. **Une demande n'est jamais perdue** (touche propre à Ragoria) : si la démonstration ne peut pas
   ouvrir le compte (serveur arrêté, compte de service refusé ou verrouillé, création refusée), la
   fonction du site enregistre le visiteur comme prospect `acces_a_ouvrir`, avec la cause technique.
   Elle répond 202, et le formulaire affiche « Demande reçue : nous ouvrons votre accès et vous
   écrivons à … dans la journée ». L'adresse n'est pas marquée comme servie : le visiteur peut
   réessayer. L'export des prospects affiche les colonnes `demande`, `compte` et `acces_a_ouvrir`.

## Conséquences

- Réparer la démonstration ne demande plus de console : il suffit de changer une variable et de
  redéployer.
- Le script `preparer-demo-publique.sh` reste utile sur une installation à console (Compose, codespace).
- Le compte de service reste administrateur de l'organisation : sa valeur doit rester longue et tirée
  au hasard. Si elle fuit, il suffit d'en changer des deux côtés.
