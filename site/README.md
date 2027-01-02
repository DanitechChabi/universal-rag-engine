# Site vitrine de Ragoria

Pages statiques en français (racine) et en anglais (`en/`), sans service externe, distinctes de l'application. Une seule
bibliothèque, pdf.js, demandée quand un visiteur touche « Choisir un fichier » (voir plus bas).
Hébergement : Vercel, projet « ragoria » (équipe archivexa), déployé depuis le dossier `site/`.

- **Contact** : l'adresse des demandes est dans `index.html` et `en/index.html` (`window.RAGORIA_CONTACT = "..."`).
- **Charte** : thème clair « Encre et or », mêmes jetons que l'application (ADR-0073, ADR-0099).
- **Contenu** : `fonts/` (Inter, licence OFL jointe), logos SVG, `media/og.jpg` (1200×630, réseaux sociaux),
  `media/app-*.webp` (l'application, photographiée avec les papiers de l'essai : voir plus bas).
- `media/posts/` sert les médias des publications programmées : ne pas déplacer.
- Vidéos libres de droits, fournies par le porteur du projet (`docs/LICENCES.md` §5).

## Parties communes et pages fabriquées (ADR-0123)

```bash
node tools/site/pages.mjs              # écrit tout ce qui a changé
node tools/site/pages.mjs --verifier   # dit seulement ce qui n'est plus à jour
```

À lancer après chaque changement de style, de script, d'exemple ou de texte commun ; `site/tests/pages.test.mjs` échoue sinon.

| Fichier | Ce qu'il contient |
|---|---|
| `tools/site/gabarit.mjs` | en-tête et menus, pied de page, tête du document, dans les deux langues |
| `tools/site/metiers.mjs` | textes des pages mairies, notaires et avocats, banques, ressources humaines, écoles, cliniques, ONG |
| `tools/site/archivistes.mjs`, `tools/site/securite.mjs` | textes de ces deux pages |
| `tools/site/pictogrammes.html` | tous les pictogrammes ; chaque page ne reçoit que les siens |

L'accueil, les connecteurs, les pages des développeurs, la confidentialité et l'achat gardent leur contenu écrit à la main entre
`<main>` et `</main>`. Les versions `?v=` viennent du contenu des fichiers : rien à changer à la main.

## Essai sans inscription

`essai-fr.js` et `essai-en.js` donnent, par métier, trois documents fictifs et les questions auxquelles ils répondent ; `essai.js`
retrouve la réponse à partir des mots du visiteur. Rien n'est envoyé. Pour ajouter une question : une entrée dans `faits`, avec la
page et les passages à surligner, puis `node --test site/tests/essai.test.mjs` et `node tools/site/pages.mjs`.

Lien à envoyer à une personne : `https://ragoria.vercel.app/?metier=notaire` (`archives`, `mairie`, `notaire`, `banque`, `rh`,
`ong`, `ecole`, `sante`), avec une question facultative : `&question=Quel préavis pour quitter le local`.

Images de l'application (ADR-0146), à refaire à chaque version, sans quoi `site/tests/captures.test.mjs` échoue :
`uv run python tools/site/captures.py --dossier /tmp/captures --publier`, puis `node tools/site/pages.mjs`. Il faut PostgreSQL et
Qdrant d'essai, comme pour les parcours de l'interface.

Images des liens partagés (WhatsApp, LinkedIn) : `python tools/site/apercus.py`, puis `node tools/site/pages.mjs`.

Film de présentation (ADR-0125) : `python tools/site/film/filmer.py fr film.mp4`, puis une version de 720 pixels de large dans
`media/film/`.

Fiches d'une page (ADR-0127) : `python tools/site/fiches.py` après tout changement d'une page de métier, puis
`node tools/site/pages.mjs`.

## « Et avec un document à vous ? » (ADR-0132)

`votre.js` lit dans le navigateur un PDF, un Word ou un texte choisi par le visiteur, retrouve les passages de sa question et relève
les dates, les montants et les délais. `essai.js` ne le charge que pour qui touche « Choisir un fichier ». Il n'a le droit d'appeler aucune adresse. Le
bloc commun aux pages est `votre()` dans `tools/site/gabarit.mjs`, entre les marques `<!-- votre -->`. Essais :
`node --test site/tests/votre.test.mjs`.

## Dans Safari

`tools/site/safari.py` ouvre toutes les pages dans WebKit, le moteur de Safari, à trois largeurs, puis y lit un document. À lancer après
un changement de style : Safari dessine les lettres un peu plus larges que Chrome, et un menu qui tient dans l'un passe parfois à la
ligne dans l'autre. Les commandes sont en tête du fichier.

## « Posez votre question sur Ragoria » (ADR-0128)

`questions-fr.js` et `questions-en.js` : une fiche par question, avec les mots par lesquels on la pose, la réponse, et la phrase du
site qui la prouve. Pour ajouter une réponse, écrire d'abord la phrase sur une page, puis la fiche. Les questions restées sans
réponse se lisent dans l'export des avis (`/api/avis`), précédées de « Question : ».

## « Cette page est-elle claire ? » (ADR-0124)

En bas de l'accueil, des pages de métier et de la page Sécurité. Réponses anonymes gardées un an dans le stockage en ligne
(`avis/fiches/`). Pour les lire : `/api/avis` (tableur, identifiant `admin`, mot de passe `PROSPECTS_PASSWORD`) ou Supabase.

Aperçu local : `python3 -m http.server -d site 8765`, puis http://127.0.0.1:8765/.

## Formulaire avant téléchargement

Le bouton « Télécharger » ouvre un formulaire en deux étapes (nom, e-mail, organisation ; métier,
pays, usage, accord). Le métier choisi dans l'essai et le pays du fuseau horaire sont proposés d'avance. Sur un téléphone, le
bouton Windows propose d'envoyer le lien vers l'ordinateur. Les réponses sont gardées dans le stockage en ligne d'Archivexa (`services/stockage`, ADR-0102), puis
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

Page `/acheter/` et fonctions `api/boutique.js` (tarif ; aussi `/api/licence-cle`, la clé publique de la boutique, à livrer dans
`core/src/urag_core/licence_boutique.pub`), `api/achat.js` (page de paiement SasPay), `api/commande.js` (suivi et licence),
`api/saspay-notification.js` (notification signée). L'offre gratuite de Vercel accepte douze fonctions par projet : elles sont toutes prises.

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

## Assistant et assistance (ADR-0135)

Le bouton « Une question ? » est posé sur chaque page par `tools/site/gabarit.mjs`, avec les questions à proposer (`data-idees`). À la
première page d'une visite, `assistant.js` montre une carte d'accueil, qui se range dès qu'on lit ; sans script, le bouton mène à
`/assistance/`. L'essai de l'accueil attend qu'elle se soit rangée (événement `ragoria:libre`). Pour ouvrir la fenêtre depuis une page :
`data-assistant`, `data-assistant="personne"`, avec au besoin `data-question` ou `data-sujet`.

1. Une réponse toute prête (`questions-fr.js`, `questions-en.js`) se trouve sur l'appareil. `idees` donne les questions proposées selon la page.
2. Sinon, `api/aide.js` cherche dans `api/_savoir.js`, fait rédiger la réponse par la passerelle, puis la contrôle : un passage cité, et
   aucun nombre absent des passages. Sinon, l'assistant dit qu'il ne sait pas.
3. Sinon, une demande à l'équipe. `/assistance/#suivi/<numéro>/<clé>` en montre la suite ; l'équipe répond depuis `/equipe` sur la
   passerelle (`services/gateway/README.md`).

`api/_savoir.js` est écrit par `node tools/site/pages.mjs` à partir des pages : ne jamais le modifier à la main. Une partie à tenir hors du
savoir (exemple fictif, calculette) porte la classe `sans-savoir`. Sur une version d'essai du site, `/api/aide?essai=<question>|<question>`
montre les réponses et ce que l'IA avait écrit avant le contrôle ; en ligne, cette adresse n'existe pas.

La page qui prouve une réponse est lue au moment de répondre, dans le site lui-même : `assistant.js` la demande, y retrouve la phrase et en
montre le passage. Une phrase citée dans `questions-*.js` doit donc rester mot pour mot sur sa page (`site/tests/questions.test.mjs`).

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
