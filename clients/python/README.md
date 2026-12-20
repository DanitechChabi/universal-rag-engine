# Client Python de l'API Ragoria

Un fichier (`ragoria.py`), une dépendance (`httpx`). Guide complet de l'API : `docs/API_PUBLIQUE.md`.

```python
from ragoria import Ragoria, RagoriaError

with Ragoria("https://mon-ragoria.example", "rgr_…") as rg:
    r = rg.ask("Quelle est la procédure pour une demande d'achat ?")
    print(r["answer"])
    for c in r["citations"]:
        print(f"[{c['rank']}] {c['title']} ({c['pages'] or 'sans page'})")

    # Question de suite
    rg.ask("Et pour un montant de plus d'un million ?", conversation_id=r["conversation_id"])

    # Réponse au fil de l'eau
    for event, data in rg.ask_stream("Résume le règlement intérieur", task="synthese"):
        if event == "token":
            print(data["text"], end="", flush=True)

    # Passages, documents
    rg.search("délai de conservation des factures", limit=5)
    for doc in rg.documents(ready=True):
        print(doc["title"], doc["source"])
```

- Chaque question ou recherche porte une `Idempotency-Key` : en cas de coupure, le client la renvoie sans
  qu'elle soit comptée deux fois.
- Sur `429 api.rate_limited`, il attend `Retry-After` puis réessaie ; un quota du mois épuisé
  (`api.quota_exceeded`) lève tout de suite `RagoriaError`.
- `rg.last_quota` : en-têtes de quota et de débit du dernier appel.
- Testé contre le serveur : `tests/integration/test_api_publique.py::test_client_python`.
