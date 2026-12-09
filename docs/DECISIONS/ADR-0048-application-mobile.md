# ADR-0048 — Application mobile : Ragoria installable et pensé pour le téléphone

- Statut : **acceptée** (9 décembre 2026, choix du porteur du projet : application installable depuis
  le navigateur d'abord, application Android plus tard)
- Références : ADR-0023 (interface web), ADR-0032 (Drive personnel), ADR-0038 (Mes documents),
  ADR-0045 (mode hébergé)

## Contexte

Beaucoup d'utilisateurs visés n'ont qu'un téléphone. L'interface s'adapte déjà aux petits écrans, mais
elle reste une page web : pas d'icône sur l'écran d'accueil, pas de moyen simple d'y envoyer une
photo de document, un fichier reçu sur WhatsApp ou un document du Drive.

Le moteur (indexation, recherche, modèles) reste sur le serveur : un téléphone n'a ni la mémoire ni
la puissance nécessaires. L'application est une porte d'entrée vers un serveur Ragoria.

## Décision

1. **Application installable** (Progressive Web App), Android et iPhone, sans boutique ni compte
   développeur : manifeste, icônes, écran de démarrage, plein écran, couleurs de l'identité.
   - *Service worker* : interface mise en cache pour un démarrage rapide ; **jamais** de mise en
     cache de `/api` (réponses, documents, comptes) ; écran « hors connexion » soigné.
   - Invitation discrète à installer : bouton Android (`beforeinstallprompt`), explication pour
     iPhone (« Partager → Sur l'écran d'accueil »). Refusée une fois, elle ne revient pas.
   - Désactivé dans l'application de bureau et en développement.
2. **Scanner un document** dans « Mes documents » : photographier une ou plusieurs pages (ou les
   choisir dans la galerie). Les photos sont réduites (2000 px, JPEG) puis assemblées **dans le
   navigateur** en un seul PDF, envoyé comme tout autre document : l'OCR et, si l'organisation l'a
   accepté, la lecture du manuscrit (ADR-0046) s'appliquent. Aucun format nouveau côté serveur ;
   moins de données mobiles consommées.
3. **Partager vers Ragoria** (Android, application installée) : Ragoria apparaît dans le menu
   « Partager » du téléphone. Un fichier ou une photo partagés arrivent dans « Mes documents » ; un
   texte ou un lien devient une question à l'assistant. Le service worker reçoit le partage et le
   remet à la page ; rien n'est envoyé sans que l'utilisateur confirme.
4. **Plusieurs fichiers à la fois** depuis le stockage du téléphone.
5. **Google Drive** : raccourci depuis « Mes documents » vers la connexion du Drive personnel
   (ADR-0032), quand l'administrateur l'a autorisée.
6. **Partager une réponse** (feuille de partage du téléphone : WhatsApp, courriel…), avec ses
   sources en texte.

## Alternatives écartées

- Application native (Kotlin, Swift) : deux codes à maintenir, comptes développeur payants.
- Application Android empaquetée (Tauri mobile ou Capacitor) dès maintenant : utile pour le Play
  Store, mais apporte peu de plus que l'application installable ; reportée.
- Bibliothèque PDF côté navigateur : un PDF d'images JPEG s'écrit en quelques dizaines de lignes,
  sans dépendance.

## Conséquences

- Le partage vers Ragoria n'existe que sur Android (Chrome, Edge, Samsung Internet) : iPhone ne le
  permet pas aux applications installées depuis le navigateur.
- « Mes documents » doit être ouvert par l'administrateur pour le scanner et le partage de fichiers ;
  sinon ces boutons ne sont pas proposés.
- Une nouvelle version de l'interface s'applique au lancement suivant de l'application.
