# Une copie de sécurité que l'on sait remettre — compte rendu, 2 janvier 2027

Décision : [ADR-0149](../DECISIONS/ADR-0149-une-copie-de-securite-que-l-on-sait-remettre.md). Concerne les services en ligne d'Archivexa (site et
passerelle), pas l'application installée chez les clients, qui a ses propres sauvegardes.

## 1. Fonctions réalisées

| Fonction | Où |
|---|---|
| Ce qui serait perdu aujourd'hui, et ce qui manque à la dernière copie | `/equipe`, Réglages ; `services/gateway/api/_lib/copie.js` |
| Un fichier fermé par une phrase de sept mots, écrite sur papier puis recopiée | `public/equipe/copie.js`, `_lib/sceau.js` |
| La part du site, scellée par le site lui-même | `site/api/_copie.js`, `POST /api/prospects` |
| Vérifier une copie sur le téléphone, sans l'envoyer | `public/equipe/copie.js` |
| Remettre ce qui manque, sans rien écraser | les deux services |
| Rappel sur le téléphone après trente jours | `api/v1/etat.js` |

## 2. Essais

| Essai | Résultat |
|---|---|
| `services/gateway/tests/copie.test.js` : accès, inventaire, fichier illisible, phrase mal tapée, tout perdu puis tout remis, fiche effacée ou périmée, fichier touché, identité de la passerelle, rappel | 9 réussis |
| Passerelle, site, stockage | 81, 135 et 7 réussis |
| La vraie page, au téléphone et à l'ordinateur, clair et sombre : faire, enregistrer, se tromper de phrase, ouvrir, vider la base, remettre | 21 fiches sur 21 remises |

## 3. Trouvé en chemin

- Une commande et un visiteur remis doivent garder leur date d'effacement d'origine, pas repartir pour dix ans ou trois ans.
- Remettre une copie aurait fait revenir une demande que son auteur avait effacée. Son empreinte est maintenant retenue.
- Après une perte totale, le site tire une nouvelle clé de licences à la première visite. Sans règle particulière, l'ancienne n'aurait pas été
  remise, et les licences vendues ensuite auraient été refusées par les applications.

## 4. Limites

- La copie se fait à la main. Le rappel aide à ne pas l'oublier.
- Après une perte totale, les effacements demandés depuis la dernière copie sont à refaire : la page le rappelle.

## 5. Suite

- Première vraie copie par le porteur du projet, après la mise en ligne.
- Selon les ventes : offre payante de Supabase, ou copie automatique.
