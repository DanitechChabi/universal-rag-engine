# Site vitrine de Ragoria

Page de présentation statique (`index.html`, `style.css`, `app.js`, sans bibliothèque ni service externe), distincte de
l'application : à héberger sur le domaine public de Ragoria (n'importe quel hébergement de fichiers
statiques : Netlify, GitHub Pages, un serveur web).

- **Contact** : renseigner l'adresse des demandes de démonstration dans `index.html`
  (`window.RAGORIA_CONTACT = "..."`) ; sans adresse, les boutons mènent à la section « Démonstration ».
- **Contenu** : `media/` (vidéos ré-encodées 720p sans son, images fixes, captures de l'application),
  `fonts/` (Inter, licence OFL jointe), `logo.svg`.
- **Interactions** : démonstration interactive (4 scénarios sur des documents fictifs), récit au
  défilement avec panneau fixe, schéma animé, cartes à halo, comparateur, onglets d'offres, FAQ,
  barre de progression, menu suivant la section active, menu mobile ; tout est désactivé si le
  visiteur réduit les animations.
- **Partage** : image `media/og.jpg` (1200×630) déclarée pour les réseaux sociaux.
- Vidéos libres de droits, fournies par le porteur du projet (`docs/LICENCES.md` §5).
- Hébergement : Vercel, projet « ragoria » (équipe archivexa), déployé depuis le dossier `site/`.

Aperçu local : `python3 -m http.server -d site 8765`, puis http://127.0.0.1:8765/.

## Formulaire avant téléchargement

Le bouton « Télécharger » ouvre un formulaire en trois étapes (nom, e-mail, organisation, profil,
pays, usage, accord). Les réponses sont enregistrées dans l'espace **privé** Vercel Blob
`ragoria-prospects` (relié au projet, clé `BLOB_READ_WRITE_TOKEN` gérée par Vercel), puis l'adresse
de l'installateur est remise. Cette adresse n'est écrite nulle part dans le code : réglage
`RAGORIA_DOWNLOAD_URL` du projet Vercel (et `RAGORIA_DOWNLOAD_VERSION`).

- **Voir les téléchargements** : vercel.com → Storage → `ragoria-prospects` → dossier `prospects/`
  (une fiche par personne) et `telechargements/` (chaque nouveau téléchargement d'un visiteur connu).
- **Export tableur (CSV)** : créer dans le projet Vercel la variable `PROSPECTS_PASSWORD`
  (12 caractères au moins), redéployer, puis ouvrir `/api/prospects` (identifiant `admin`).
  Tant que la variable n'existe pas, l'export n'existe pas (404).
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
