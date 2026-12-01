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
