# Page de lecture des liens partagés

Page statique, en ligne sur `https://ragoria-partage.vercel.app`, qui ouvre un site partagé depuis Ragoria (décision :
[ADR-0101](../../docs/DECISIONS/ADR-0101-partage-d-un-site-par-un-lien.md)).

Adresse d'un lien : `https://ragoria-partage.vercel.app/<identifiant>#<clé>`. La page demande le contenu chiffré à la
passerelle (`GET /v1/partages/<identifiant>`), le déchiffre dans le navigateur avec la clé placée après « # », puis l'affiche
dans un cadre isolé (`cadre.html`, sans réseau ni accès au reste du navigateur). La clé n'est envoyée à aucun serveur.

| Fichier | Rôle |
|---|---|
| `index.html`, `lecteur.js`, `lecteur.css` | ouverture, déchiffrement, messages (lien incomplet, fini, arrêté, retiré, panne), en français ou en anglais |
| `cadre.html` | cadre isolé où s'exécute la page partagée |
| `vercel.json` | adresses et règles de sécurité (CSP) |
| `tests/serveur.mjs` | page et passerelle réunies sur un poste, stockage en mémoire : `node tests/serveur.mjs 8099` |

## Essais

    node --test tests/*.test.mjs

Les essais ouvrent la vraie page dans Chromium, avec les règles de `vercel.json` et le vrai code de la passerelle.

## Mise en ligne

Projet Vercel relié au dépôt, dossier racine `services/partage`, sans construction ni variable. Une installation qui utilise
une autre adresse la déclare dans `URAG_SHARE_SITE` ; vide, le partage est éteint.
