# Client JavaScript de l'API Ragoria

Un fichier (`ragoria.mjs`), aucune dépendance : Node 18 ou plus, Deno, Bun. **Côté serveur seulement** :
la clé ne doit jamais partir dans une page web. Guide complet de l'API : `docs/API_PUBLIQUE.md`.

```js
import { Ragoria, RagoriaError } from "./ragoria.mjs";

const rg = new Ragoria("https://mon-ragoria.example", process.env.RAGORIA_KEY);

const r = await rg.ask("Quelle est la procédure pour une demande d'achat ?");
console.log(r.answer);
for (const c of r.citations) console.log(`[${c.rank}] ${c.title} (${c.pages ?? "sans page"})`);

// Question de suite
await rg.ask("Et au-delà d'un million ?", { conversationId: r.conversation_id });

// Réponse au fil de l'eau
for await (const { event, data } of rg.askStream("Résume le règlement intérieur", { task: "synthese" })) {
  if (event === "token") process.stdout.write(data.text);
}

// Passages, documents
await rg.search("délai de conservation des factures", { limit: 5 });
for await (const doc of rg.documents({ ready: true })) console.log(doc.title);

try {
  await rg.ask("…");
} catch (e) {
  if (e instanceof RagoriaError && e.code === "api.quota_exceeded") console.log("Quota du mois atteint");
}
```

- Chaque question ou recherche porte une `Idempotency-Key` : renvoyée après une coupure, elle n'est
  comptée qu'une fois. Sur `429 api.rate_limited`, le client attend `Retry-After` puis réessaie.
- `rg.lastQuota` : en-têtes de quota et de débit du dernier appel.
- Testé avec Node contre le serveur : `tests/integration/test_api_publique.py::test_client_javascript`.
