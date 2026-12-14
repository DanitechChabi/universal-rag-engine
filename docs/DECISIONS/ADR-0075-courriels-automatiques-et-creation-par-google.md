# ADR-0075 — Courriels automatiques et création du compte à la première connexion Google

Statut : acceptée — décembre 2026.

## Contexte

Le porteur du projet demande :
- la connexion par Google ;
- l'envoi automatique des courriels de bienvenue, de réinitialisation du mot de passe et des
  identifiants de démonstration.

Jusqu'ici :
- la connexion Google (ADR-0031) n'ouvrait que des comptes déjà créés ;
- la récupération de compte passait par un code remis de vive voix par un administrateur (§10.2) ;
- les identifiants de démonstration n'étaient affichés qu'une fois sur le site (ADR-0037).

## Décision

### 1. Envoi par SMTP standard, fermé par défaut

- Module `urag_core/mail.py`, bibliothèque standard (`smtplib`, `email`) : aucune dépendance nouvelle.
- Serveur déclaré par l'organisation (Administration → Connexion → Courriels automatiques), mot de
  passe chiffré (`mail:smtp`), jamais renvoyé ; sinon serveur de l'installation (`URAG_SMTP_*`).
  Une organisation qui coupe ses courriels n'est pas reprise silencieusement par l'installation.
- Chiffrement STARTTLS ou SSL ; « aucun » est réservé au réseau interne et refuse tout mot de passe.
- Aucun courriel dans l'application de bureau.
- Mode **API Brevo (HTTPS)** pour les hébergeurs qui bloquent les ports SMTP (constaté en
  production : 587 et 2525 filtrés) : `POST https://api.brevo.com/v3/smtp/email`, en-tête `api-key`,
  selon la documentation officielle de Brevo ; clé chiffrée comme le mot de passe SMTP.
- Un serveur SMTP muet est signalé en 10 s (« … bloque sans doute les envois SMTP »), avant qu'un
  relais ne coupe la requête ; un échec d'essai répond 422 (un 502 serait remplacé par le relais).
- Courriel d'essai envoyé tout de suite, avec l'erreur exacte en cas d'échec.
- Les autres courriels partent **après** la réponse HTTP (tâche d'arrière-plan du processus) : aucun
  lien ni code n'est écrit dans la file des tâches. Le journal (`mail.send`) garde le type, le domaine
  du destinataire et le serveur, jamais l'adresse complète ni le contenu.
- Messages doubles texte/HTML, `Auto-Submitted: auto-generated`, mise en page « Encre et or »
  lisible sans images, et une phrase « pourquoi vous recevez ce courriel ».

### 2. Aucun mot de passe dans un courriel

- **Bienvenue** : identifiant + lien à usage unique « Choisir mon mot de passe » (72 h). Le mot de
  passe initial devient facultatif quand le courriel peut partir : personne ne connaît le mot de passe
  de quelqu'un d'autre.
- **Identifiants de démonstration** : même courriel, variante « Vos accès à la démonstration »
  (`demo_days`), demandée par la fonction du site ; le mot de passe reste affiché une seule fois à
  l'écran.
- Le lien porte le code **après « # »** (`/connexion#recuperation=…&code=…`) : il n'atteint jamais le
  serveur ni ses journaux, et l'écran l'efface de l'adresse dès la lecture.

### 3. Mot de passe oublié par lien

- `POST /auth/forgot {login}` répond toujours de la même façon (on ne révèle pas qui a un compte) ;
  limite par adresse IP (comme la connexion) et 3 courriels par compte et par heure.
- Proposé seulement si un serveur est actif et que la récupération de compte est ouverte.

### 4. Création du compte à la première connexion Google

- Réglage « Créer le compte à la première connexion Google », exigeant des **domaines autorisés**.
- Adresse vérifiée par Google, domaine autorisé, aucun compte existant : compte « Utilisateur » créé
  (limite de licence respectée), session ouverte, courriel de bienvenue « Continuer avec Google ».
- Fermé par défaut ; une adresse hors domaine n'ouvre jamais rien.

### Touche originale : le mot-sceau

À la demande « Mot de passe oublié », l'écran affiche un mot tiré au hasard (ex. RIVAGE), dont les
lettres se posent une à une comme un cachet. Le courriel porte le même mot, en tête et dans son
objet. Un courriel sans ce mot, ou avec un autre, n'est pas de Ragoria : c'est une protection contre
l'hameçonnage compréhensible par tous, sans rien installer.

## Conséquences

- L'administrateur règle un serveur une fois (Gmail avec mot de passe d'application, Brevo, Mailjet,
  OVH, Microsoft 365…) ; tout le reste est automatique.
- Sans serveur, rien ne change : code remis par l'administrateur, identifiants affichés à l'écran.

## Limites

- Les courriels partent depuis le processus de l'API : si celui-ci s'arrête juste après la réponse, un
  courriel peut être perdu (l'utilisateur redemande ; l'essai, lui, est synchrone).
- Pas encore de modèles de courriel personnalisables par l'organisation.
