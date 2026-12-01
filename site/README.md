# Site vitrine de Ragoria

Page de présentation statique (un seul fichier `index.html`, sans dépendance externe), distincte de
l'application : à héberger sur le domaine public de Ragoria (n'importe quel hébergement de fichiers
statiques : Netlify, GitHub Pages, un serveur web).

- **Contact** : renseigner l'adresse des demandes de démonstration dans `index.html`
  (`window.RAGORIA_CONTACT = "..."`) ; sans adresse, les boutons mènent à la section « Démonstration ».
- **Contenu** : `media/` (vidéos ré-encodées 720p sans son, images fixes, captures de l'application),
  `fonts/` (Inter, licence OFL jointe), `logo.svg`.
- **Animations** : apparition au défilement, bandeau des secteurs, réponse de démonstration écrite
  progressivement ; tout est désactivé si le visiteur réduit les animations.
- Les vidéos ont été fournies par le porteur du projet : confirmer leur licence d'usage commercial
  avant la mise en ligne (`docs/LICENCES.md` §5).

Aperçu local : `python3 -m http.server -d site 8765`, puis http://127.0.0.1:8765/.
