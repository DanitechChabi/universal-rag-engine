# Passerelle IA en ligne d'Archivexa

Service placé entre les installations Ragoria et les fournisseurs d'IA (décision :
[ADR-0035](../../docs/DECISIONS/ADR-0035-ia-en-ligne-par-defaut.md)). Les clés des fournisseurs
restent chez Archivexa ; Ragoria ne reçoit qu'un jeton d'essai ou présente sa licence signée.

## Points d'accès (compatibles OpenAI)

| Méthode | Adresse | Rôle |
|---|---|---|
| `POST` | `/v1/essai` | `{"installation": "<uuid>"}` → jeton d'essai (7 jours) |
| `POST` | `/v1/chat/completions` | question, avec `Authorization: Bearer <jeton d'essai ou licence>` |
| `GET` | `/v1/etat` | passerelle prête, fournisseurs actifs (aucun secret) |

Jeton de licence : `licence.` suivi du fichier de licence signé (`{payload, signature}`) encodé en
base64url ; la signature Ed25519 est vérifiée avec `ARCHIVEXA_CLE_PUBLIQUE`.

Réponse : en-têtes `x-ragoria-fournisseur` (fournisseur qui a répondu) et `x-ragoria-restant`
(questions restantes aujourd'hui). Quota atteint : `429` ; essai terminé ou jeton invalide : `401` ;
tous les fournisseurs épuisés : `503` avec un message en français.

## Fonctionnement

- **Relais** : les fournisseurs de `PASSERELLE_FOURNISSEURS` sont essayés dans l'ordre. Un refus
  pour quota (`429`, `402`) écarte le fournisseur jusqu'au lendemain ; une panne ou une erreur fait
  passer au suivant pour cette question. La bascule a lieu avant le début de la réponse.
- **Quotas** : par installation (essai) ou par licence, par jour. Une question qui échoue partout
  n'est pas décomptée. Longueur des réponses plafonnée (`MAX_JETONS_REPONSE`).
- **Rien n'est conservé** : ni question, ni extrait, ni réponse. Seuls des compteurs, dont les clés
  sont des empreintes (installation, licence, adresse IP jamais en clair), dans un magasin Vercel
  Blob **privé**.

## Mise en ligne (Vercel)

1. Nouveau projet Vercel relié au dépôt, dossier racine `services/gateway`.
2. Storage → créer un magasin Blob **privé** et le relier au projet (`BLOB_READ_WRITE_TOKEN`).
3. Settings → Environment Variables (cocher « Sensitive ») : `PASSERELLE_SECRET`, puis pour chaque
   fournisseur gratuit retenu sa clé (`GROQ_API_KEY`…) et `PASSERELLE_FOURNISSEURS`, par exemple :

   ```json
   [
     {"nom": "groq", "url": "https://api.groq.com/openai/v1", "cle": "GROQ_API_KEY", "modele": "<modèle gratuit indiqué par Groq>"},
     {"nom": "openrouter", "url": "https://openrouter.ai/api/v1", "cle": "OPENROUTER_API_KEY", "modele": "<modèle « :free » indiqué par OpenRouter>"}
   ]
   ```

   Les clés ne se collent **jamais** dans une conversation ni dans Git.
4. Vérifier : `GET https://<passerelle>/v1/etat` doit répondre `"pret": true`.

Avant d'ajouter une offre gratuite : vérifier ses conditions (usage commercial, non-entraînement
sur les données). Une seule inscription par fournisseur.

## Tests

```bash
cd services/gateway && npm test   # node:test, faux fournisseurs, aucun réseau
```
