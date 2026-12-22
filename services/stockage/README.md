# Stockage en ligne d'Archivexa (ADR-0102)

Petite base Supabase (projet `ragoria-stockage`, Paris) où le site et la passerelle IA gardent leurs fiches : compteurs du jour,
demandes des visiteurs, commandes, réglages chiffrés, pages partagées chiffrées. Les applications installées chez les clients ne
s'en servent pas : leurs documents n'y passent jamais.

| Fichier | Rôle |
|---|---|
| `supabase/migrations/` | Le tableau `rangement.fiches`, les plafonds et la fonction `rangement.traiter` |
| `supabase/functions/stockage/service.js` | La porte d'entrée : vérifie l'identité signée par Vercel, puis transmet |
| `supabase/functions/stockage/index.ts` | Le branchement : équipe et projets autorisés, connexion à la base |
| `tests/` | Essais de la base, de la porte d'entrée et du client |

Le client existe en deux exemplaires identiques, car Vercel publie chaque dossier séparément :
`site/api/_stockage.js` et `services/gateway/api/_lib/stockage.js`. Un essai vérifie qu'ils restent les mêmes.

## Opérations

`POST {"operations": [...]}`, soixante au plus, toutes ou aucune. Réponse : `{"resultats": [...]}`, dans l'ordre.

| Opération | Réponse |
|---|---|
| `{op: "lire", cle}` | `{valeur}`, `null` si absente ; `{plein: true}` au plafond de lecture du mois |
| `{op: "ecrire", cle, valeur, fin?, ensuite?, neuf?}` | `{ecrit}` ; `fin` en secondes, `ensuite` remplace la valeur après la fin |
| `{op: "ajouter", cle, fin?}` | `{valeur}` : un de plus, juste même en simultané |
| `{op: "lister", prefixe, apres?}` | `{fiches, suite}` : 500 fiches ou 2 Mo au plus par page |
| `{op: "effacer", cle}` | `{efface}` |
| `{op: "menage"}` | `{effaces}` : enlève ce qui a pris fin |
| `{op: "etat"}` | Place prise, contenus envoyés dans le mois, plafonds, pages partagées en cours |

## Essayer

```bash
node --test services/stockage/tests/*.test.mjs
PGUSER=postgres bash services/stockage/tests/test_rangement.sh
```

## Mettre en service

1. Projet Supabase neuf, puis la migration, puis la fonction `stockage` **sans** la vérification de jeton de Supabase
   (`verify_jwt = false`) : c'est `service.js` qui vérifie l'identité.
2. Dans `index.ts`, l'identifiant de l'équipe Vercel et ceux des projets autorisés. Ce ne sont pas des secrets.
3. L'adresse de la fonction dans les deux exemplaires du client, ou le réglage `RAGORIA_STOCKAGE_URL`.

Supabase signale deux « tables avec RLS sans règle » : c'est voulu. Personne n'y accède, sauf la fonction.

Offre gratuite : 500 Mo de base et 5 Go envoyés par mois. Nos plafonds (`rangement.plafonds`) sont en dessous ; la page `/admin`
de la passerelle montre où l'on en est.
