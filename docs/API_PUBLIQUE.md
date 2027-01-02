# API publique de Ragoria — guide du développeur

Branchez vos logiciels (intranet, CRM, application métier, robot de messagerie) sur Ragoria : ils posent
une question et reçoivent une réponse **tirée des documents de l'organisation**, avec ses **sources**
(document, pages, extrait). Décision : ADR-0084. Le schéma OpenAPI publié par l'installation fait foi :
`https://<votre-ragoria>/api/public/v1/openapi.json`, page de test `…/api/public/v1/docs`.

## 1. Obtenir une clé

Dans Ragoria : **Administration → API → Nouvelle clé** (administrateur de l'organisation).

- **Droits de la clé** : la clé lit exactement ce que ce compte peut lire, jamais plus, relu à chaque
  appel. Un compte dédié aux logiciels limite ce qu'une clé perdue exposerait.
- **Espaces** : aucun coché, tous les espaces partagés du compte ; « Mes documents » n'est jamais lu.
- **Permissions** : `questions`, `search`, `documents:read`.
- **Portée** : avant de créer la clé, l'écran affiche le nombre de documents et les espaces qu'elle
  pourra lire.

La clé (`rgr_…`) n'est affichée qu'une fois. Gardez-la côté serveur : jamais dans une page web ou une
application mobile distribuée. L'API n'autorise pas les appels directs depuis un navigateur d'une autre
origine (pas d'en-têtes CORS) : passez par votre serveur.

## 2. Authentification

```
Authorization: Bearer rgr_votre_cle
```

L'en-tête `X-API-Key: rgr_votre_cle` est accepté aussi.

## 3. Poser une question

```bash
curl -X POST https://<votre-ragoria>/api/public/v1/questions \
  -H "Authorization: Bearer $RAGORIA_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "Combien de jours de congés annuels prévoit le règlement intérieur ?"}'
```

Réponse :

```json
{
  "id": "6f1c…",
  "conversation_id": "a2b9…",
  "answer": "Le règlement prévoit trente jours ouvrables de congés par an [1].",
  "insufficient": false,
  "citations": [
    {
      "rank": 1,
      "document_id": "0d4e…",
      "title": "Règlement intérieur 2026",
      "source": "Serveur RH",
      "pages": "page 12",
      "excerpt": "Congés annuels : trente jours ouvrables par an et par salarié.",
      "version": null,
      "warning": null,
      "inferred": false,
      "web": false,
      "url": null,
      "content_url": "/api/public/v1/documents/0d4e…/content"
    }
  ],
  "removed_citations": 0,
  "incomplete": false,
  "model_locality": "local",
  "notices": [],
  "usage": { "used": 41, "limit": 2000, "remaining": 1959, "resets_at": "2027-01-01T00:00:00Z" }
}
```

- Les numéros `[n]` de `answer` et le `rank` des `citations` suivent l'ordre de la réponse : 1, 2, 3.
- `insufficient: true` : les documents ne permettent pas de répondre (Ragoria ne devine pas).
- Question de suite : renvoyez `conversation_id`.
- Limiter la recherche : `space_ids` (10 au plus), `document_ids` (5 au plus).
- Analyses : `task` ∈ `synthese`, `comparaison`, `chronologie`, `extraction`, `approfondie`,
  `contradictions`.
- `web: true` : recherche sur internet si les documents ne suffisent pas, seulement si l'organisation
  l'a autorisée.

### Renvoyer une requête sans la payer deux fois

Ajoutez l'en-tête `Idempotency-Key: <valeur unique>` (200 caractères au plus) à `POST /questions` ou
`POST /search`. Si la connexion coupe et que votre logiciel renvoie la même requête avec la même valeur
dans les 24 heures, il reçoit la même réponse (en-tête `Idempotent-Replayed: true`) et la requête n'est
comptée qu'une fois. Même valeur pour une autre requête : `422 idempotency.mismatch` ; requête encore en
cours : `409 idempotency.in_progress`. Non pris en charge avec `"stream": true`.

### Réponse progressive (SSE)

Avec `"stream": true`, la réponse arrive en Server-Sent Events : `progression` (étape en cours),
`meta` (`message_id`, `conversation_id`), `sources`, `token` (morceaux de texte, répétés),
`citations`, puis `done` (réponse complète et quota). En cas d'erreur : `error` (`code`, `detail`).
La réponse de `done` fait foi : un renvoi que rien ne justifie en a été retiré.

## 4. Rechercher sans réponse rédigée

```bash
curl -X POST https://<votre-ragoria>/api/public/v1/search \
  -H "Authorization: Bearer $RAGORIA_KEY" -H "Content-Type: application/json" \
  -d '{"query": "délai de conservation des factures", "limit": 5}'
```

Renvoie les passages autorisés avec leur document, pages, extrait et score.

## 5. Documents

| Route | Rôle |
|---|---|
| `GET /spaces` | Espaces que la clé peut interroger |
| `GET /documents?q=&space_id=&ready=&limit=&cursor=` | Documents lisibles, les plus récents d'abord ; `next_cursor` pour la page suivante |
| `GET /documents/{id}` | Métadonnées (titre, source, espace, état, version, dates). `ready` : il peut être cité. `refining` : il vient d'être lu, et n'est encore trouvé que par ses mots ; son sens se calcule |
| `GET /documents/{id}/content` | Le fichier, ou une redirection vers la source ; droits revérifiés |
| `GET /conversations/{id}` | Questions et réponses d'une conversation de cette clé |
| `GET /me`, `GET /usage` | La clé, son compte, son offre et la consommation du mois |

## 6. Exemples

### Python

```python
import os
import httpx

RAGORIA = "https://<votre-ragoria>/api/public/v1"
headers = {"Authorization": f"Bearer {os.environ['RAGORIA_KEY']}"}

r = httpx.post(f"{RAGORIA}/questions", headers=headers, timeout=120,
               json={"question": "Quelle est la procédure pour une demande d'achat ?"})
r.raise_for_status()
data = r.json()
print(data["answer"])
for c in data["citations"]:
    print(f"[{c['rank']}] {c['title']} ({c['pages'] or 'sans page'})")
```

Des clients prêts à l'emploi, d'un seul fichier, sont dans `clients/python/` (dépendance `httpx`) et
`clients/javascript/` (aucune dépendance, Node 18 ou plus) : ils ajoutent eux-mêmes l'`Idempotency-Key`
et attendent `Retry-After` quand le débit est dépassé.

### JavaScript (Node 18 ou plus)

```js
const RAGORIA = "https://<votre-ragoria>/api/public/v1";
const r = await fetch(`${RAGORIA}/questions`, {
  method: "POST",
  headers: { Authorization: `Bearer ${process.env.RAGORIA_KEY}`, "Content-Type": "application/json" },
  body: JSON.stringify({ question: "Qui valide une demande de congé ?" }),
});
if (!r.ok) throw new Error((await r.json()).title);
const { answer, citations } = await r.json();
console.log(answer, citations.map((c) => c.title));
```

## 7. Offres, quotas et débit

Chaque question ou recherche compte pour une requête du mois, toutes clés de l'organisation
confondues. **Une question qui n'aboutit pas est rendue au quota.**

| Offre | Requêtes par mois | Appels par minute | Clés actives |
|---|---|---|---|
| Gratuit | 100 | 5 | 2 |
| Particulier | 2 000 | 30 | 5 |
| Entreprise | sur devis (50 000 par défaut) | sur devis (120) | sur devis (50) |

L'offre de l'organisation est posée par l'exploitant de l'installation (commande
`urag-admin offre-api`), ou vient de la licence ; sinon, Gratuit.

En-têtes renvoyés : `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (secondes avant la
minute suivante), `X-Quota-Limit`, `X-Quota-Remaining`, `X-Quota-Reset` (date de remise à zéro), et
`X-Quota-Warning: 80` à partir de 80 % du quota du mois (aussi `usage.warning` dans le corps).

Une clé qui a pu fuiter se **renouvelle** dans l'onglet API : nouvelle valeur, mêmes réglages et même
consommation ; l'ancienne valeur est refusée dès l'appel suivant.

## 8. Erreurs

Format `application/problem+json` : `{"type", "status", "code", "title"}`.

| Statut | `code` | Signification |
|---|---|---|
| 401 | `api.invalid_key` | Clé absente, invalide, expirée, révoquée, ou compte de la clé désactivé |
| 403 | `api.scope` | La clé n'a pas la permission demandée |
| 403 | `ai.policy` | La politique d'IA de l'organisation refuse l'opération |
| 404 | `document.not_found`, `space.not_found`, `conversation.not_found` | Absent, ou hors de portée de la clé (on ne distingue pas) |
| 409 | `idempotency.in_progress` | La même requête (même `Idempotency-Key`) est encore en cours |
| 422 | `request.invalid` | Données invalides ; `fields` liste les champs en cause |
| 422 | `idempotency.mismatch`, `idempotency.stream` | `Idempotency-Key` déjà utilisée pour une autre requête, ou avec un flux |
| 429 | `api.rate_limited` | Trop d'appels dans la minute ; attendre `Retry-After` secondes |
| 429 | `api.quota_exceeded` | Quota du mois atteint ; repart à `X-Quota-Reset` |
| 503 | `ai.unavailable`, `search.busy` | IA ou recherche momentanément indisponible ; la question n'est pas décomptée |
