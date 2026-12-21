# ADR-0088 — Code exécuté dans l'aperçu, comme un artefact

- Statut : proposée
- Date : 21 décembre 2026
- Complète : ADR-0086 (productions), ADR-0087 (aperçu)

## Contexte

Le porteur du projet a constaté (21 décembre 2026) que l'aperçu du code montrait seulement le texte, et
demandé une visualisation « comme les artefacts sur Claude » : voir le résultat du code en direct.

## Décision

1. **Onglets « Résultat » et « Code »** dans l'aperçu d'une production de code, « Résultat » d'abord quand
   le code s'exécute dans un navigateur (HTML, CSS, JavaScript, SVG). Une réponse ordinaire (discussion,
   question) qui contient un tel bloc de code a aussi un bouton « Voir le résultat ». Le code Python ou
   autre n'est jamais exécuté : il reste lisible, copiable et téléchargeable.
2. **Assemblage** (`livrables.runnable_page`) : la page HTML de la réponse (`index.html` d'abord) reçoit
   ses feuilles de style et scripts de la même réponse, intégrés ; les fichiers non appelés par la page
   sont ajoutés ; sans page HTML, une page d'accueil reçoit le SVG, le CSS et le JavaScript. Une
   ressource extérieure (CDN, feuille de style en ligne) n'est jamais chargée. Un contenu ne peut pas
   refermer sa balise `<script>` ou `<style>`.
3. **Isolement** : `GET /conversations/{id}/messages/{mid}/execution` (droits de `conversation_view`,
   409 / 404 comme le fichier, 422 `code.not_runnable`, audit `conversation.run`) répond avec
   `Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
   img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none';
   base-uri 'none'; frame-ancestors 'self'; sandbox allow-scripts`, et le cadre porte
   `sandbox="allow-scripts"` (jamais `allow-same-origin`). Le code tourne dans une origine opaque :
   pas de cookies ni de stockage de Ragoria, aucune requête réseau (ni vers l'installation ni ailleurs),
   ni formulaire, ni fenêtre, ni navigation de la page qui l'affiche. Une consigne cachée dans un
   document qui pousserait le modèle à écrire un script malveillant n'a donc rien à atteindre.
4. **Touche propre à Ragoria** : les erreurs du code s'affichent dans le résultat (bandeau « Erreur : …
   (ligne n) », texte seul), comme la console d'un éditeur ; « Relancer » exécute de nouveau.

## Conséquences

- Pas de React ni de bibliothèque externe dans le résultat (rien ne se charge depuis Internet) : le code
  doit être autonome. Une version ultérieure pourrait servir quelques bibliothèques depuis l'installation.
- Rendu vérifié par les tests (serveur, intégration, écran) ; pas encore dans un vrai navigateur ici.
