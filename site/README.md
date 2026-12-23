# Site vitrine de Ragoria

Page de présentation statique (`index.html`, `style.css`, `app.js`, sans bibliothèque ni service externe), distincte de
l'application : à héberger sur le domaine public de Ragoria (n'importe quel hébergement de fichiers
statiques : Netlify, GitHub Pages, un serveur web).

- **Contact** : renseigner l'adresse des demandes de démonstration dans `index.html`
  (`window.RAGORIA_CONTACT = "..."`).
- **Charte** : thème clair « Encre et or », mêmes jetons que l'application (ADR-0073).
- **Contenu** : `fonts/` (Inter, licence OFL jointe), logos SVG, `media/og.jpg` (1200×630, réseaux
  sociaux). Les maquettes de l'application sont en HTML dans `index.html` (aucune capture) ; les
  exemples de la démonstration et leurs pages de documents fictifs sont dans `app.js`.
- **Interactions** : démonstration (4 exemples, renvois survolables, panneau de source), modes
  d'analyse en onglets, apparition douce des blocs, menu suivant la section active, menu mobile ;
  animations coupées si le visiteur réduit les animations.
- `media/posts/` sert les médias des publications programmées : ne pas déplacer.
- Vidéos libres de droits, fournies par le porteur du projet (`docs/LICENCES.md` §5).
- Hébergement : Vercel, projet « ragoria » (équipe archivexa), déployé depuis le dossier `site/`.

Aperçu local : `python3 -m http.server -d site 8765`, puis http://127.0.0.1:8765/.

## Formulaire avant téléchargement

Le bouton « Télécharger » ouvre un formulaire en trois étapes (nom, e-mail, organisation, profil,
pays, usage, accord). Les réponses sont gardées dans le stockage en ligne d'Archivexa (`services/stockage`, ADR-0102), puis
l'adresse de l'installateur est remise. L'installateur est la dernière version du dépôt public
`ragoria-telechargements` : GitHub ne limite pas ces téléchargements. `GET /api/telechargement` donne les versions proposées ;
la page affiche la version et la taille réelles. Rien de publié ou GitHub en panne : la page dit que le téléchargement est
fermé, avant le formulaire. Le stockage en panne n'empêche pas de télécharger.

Le bouton **Android** ouvre le même formulaire (champ `plateforme: "android"`). Il remet
`site/android/ragoria-android.apk` (0.2.0, ≈ 73 Mo, sous la limite de 100 Mo par fichier de
GitHub), servi avec le type MIME Android (`vercel.json`). On peut aussi définir
`RAGORIA_ANDROID_URL` (et `RAGORIA_ANDROID_VERSION`) pour servir le fichier ailleurs. Mise à jour : voir `apps/android/README.md`.

- **Voir les téléchargements** : l'export ci-dessous, ou dans Supabase (projet `ragoria-stockage`, schéma `rangement`, tableau
  `fiches`) : `prospects/` (une fiche par personne) et `telechargements/` (chaque nouveau téléchargement d'un visiteur connu).
- **Export tableur (CSV)** : créer dans le projet Vercel la variable `PROSPECTS_PASSWORD`
  (12 caractères au moins), redéployer, puis ouvrir `/api/prospects` (identifiant `admin`).
  Tant que la variable n'existe pas, l'export n'existe pas (404). Les fiches d'avant le 22 décembre 2026 sont dans l'ancien
  espace Vercel, fermé jusqu'au 21 janvier 2027 environ : le premier export qui suit sa réouverture les recopie. D'ici là, le
  nom du fichier se termine par « sans-les-fiches-anciennes ».
- Limite : quelqu'un qui a reçu le lien peut le partager ; le formulaire sert à connaître les
  personnes, pas à protéger le fichier.

## Lien court vers la démonstration en ligne

`https://ragoria.vercel.app/demo` (`api/demo.js`, réécriture dans `vercel.json`) renvoie vers la
démonstration en ligne (aujourd'hui l'essai Codespaces, plus tard le serveur). Son adresse n'est pas
dans le code : réglage `RAGORIA_DEMO_URL` du projet Vercel (adresse `https://`), puis redéployer.

- Avant de rediriger, la fonction vérifie que la démonstration répond (`/api/v1/admin/health`, 6 s
  au plus). Sinon (codespace arrêté, port 8443 resté privé, réglage absent), le visiteur voit une
  page « Démonstration arrêtée pour le moment » avec le contact, au lieu d'une erreur de GitHub.
- Pour que les visiteurs y accèdent, le port 8443 du codespace doit être **public**.

## Demande de démonstration : compte créé pour le visiteur (ADR-0037)

Les boutons « Demander une démo » (et l'adresse `/#essayer`) ouvrent le même formulaire que le
téléchargement. À l'envoi, `api/demande-demo.js` crée un compte dans l'instance de démonstration et
affiche **une seule fois** l'identifiant (`demo-AAMMJJ-xxxx`) et le mot de passe (16 caractères),
avec un bouton vers `/demo`. Le compte (rôle `user`, groupe « Démonstration ») est désactivé après
7 jours ; le visiteur garde le mot de passe donné.

Mise en service, une seule fois :

1. Port 8443 du codespace **public** et `RAGORIA_DEMO_URL` réglé (section précédente).
2. Dans le codespace : `bash infrastructure/scripts/preparer-demo-publique.sh`. Il crée le groupe
   « Démonstration » et crée le compte de service `site-demo`, dont il affiche le mot de passe une seule
   fois. Aucun espace existant n'est ouvert aux visiteurs (ADR-0106) ; pour en ouvrir un qui ne contient
   que des documents publics : `--espace "Nom"`.
3. Dans Vercel (projet `ragoria` → Settings → Environment Variables, type **Sensitive**) :
   `RAGORIA_DEMO_SERVICE_LOGIN` et `RAGORIA_DEMO_SERVICE_PASSWORD`. Jamais dans Git ni dans une
   conversation. Puis redéployer.

Facultatifs : `RAGORIA_DEMO_JOURS` (7), `RAGORIA_DEMO_PAR_IP` (3 demandes par adresse IP et par
jour), `RAGORIA_DEMO_GROUPE` (« Démonstration »). Un compte par adresse électronique.

- Avant chaque création de compte, la fonction retire au groupe « Démonstration » les espaces du serveur tant que la
  bibliothèque publique n'est pas en place : un serveur resté sur une ancienne version ouvrait ses dossiers aux visiteurs
  (ADR-0106).
- Tant que ces réglages manquent, ou si la démonstration est arrêtée, le formulaire répond que la
  démonstration n'est pas ouverte et n'enregistre rien.
- Pour fermer la création de comptes : retirer `RAGORIA_DEMO_SERVICE_PASSWORD` et redéployer, ou
  désactiver `site-demo` dans Ragoria (Administration → Utilisateurs).
- Les fiches des visiteurs vont dans `prospects/` (champ `demande: "demonstration"`, sans mot de
  passe), comme celles des téléchargements.

## Boutique : achat de licence avec SasPay (ADR-0079)

Page `/acheter/` et fonctions `api/boutique.js` (tarif), `api/achat.js` (page de paiement SasPay),
`api/commande.js` (suivi et licence), `api/saspay-notification.js` (notification signée),
`api/licence-cle.js` (clé publique de la boutique, à livrer dans `core/src/urag_core/licence_boutique.pub`).

Réglages du projet Vercel (jamais dans le code ni dans une conversation) :

| Variable | Rôle |
|---|---|
| `SASPAY_SECRET_KEY` | clé secrète SasPay (`sk_test_…` en essai, `sk_live_…` en réel), portée PAYIN |
| `SASPAY_WEBHOOK_SECRET` | secret de signature de la notification, montré une fois par SasPay |
| `RAGORIA_PRIX_UTILISATEUR_MOIS` | prix en FCFA par utilisateur et par mois (ex. 12000) |
| `SASPAY_API` | vide = bac à sable ; `https://api.saspay.me/api/v1` pour encaisser réellement |
| `BREVO_API_KEY`, `RAGORIA_COURRIEL_EXPEDITEUR` | facultatifs : licence envoyée aussi par courriel |

Sans clé ni prix, la boutique est fermée (« bientôt disponible »). Dans le tableau de bord SasPay
(Webhooks), créer une notification vers `https://ragoria.vercel.app/api/saspay-notification` pour les
événements `transaction.success`, `transaction.failed` et `transaction.cancelled`.

Le paiement n'est accepté que sur `GET /checkout-sessions/{id}/status/` = `PAID` ; la notification sert
seulement à déclencher cette vérification. Tests : `node --test site/tests/*.test.mjs`.

## Écrire pour le site

Source : [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), la page où Wikipédia décrit
les tournures qui trahissent un texte de machine. `site/tests/ecriture.test.mjs` vérifie ce qui peut l'être.

- Dire ce que Ragoria fait, avec un fait vérifiable. Pas de « pas X, mais Y » ni de « plutôt que ».
- Mélanger phrases courtes et phrases longues. Expliquer la raison quand elle est utile.
- Employer « est » et « a ». Éviter « devient une base de réponses » et les mots de réclame.
- Trois arguments seulement s'il y en a trois.
- Ne pas recopier une phrase d'une page à l'autre. Chaque page a sa description, écrite pour elle.
- Ni point d'exclamation, ni tiret cadratin, ni émoji. Apostrophe typographique (’) partout.
- Ne rien inventer : ni chiffre, ni client, ni témoignage.
