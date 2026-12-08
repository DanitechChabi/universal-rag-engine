# ADR-0039 — Fournisseur Amazon Bedrock (modèle Amazon Ergo)

- Statut : **acceptée** (8 décembre 2026, choix du porteur du projet : brancher Amazon Ergo
  par AWS Bedrock ; essai réel dès l'ouverture du compte AWS)
- Complète : ADR-0012 (secrets chiffrés), ADR-0035 (IA en ligne par défaut), migration 0007
  (OpenRouter, Groq, Mistral)

## Contexte

Le porteur du projet souhaite proposer Amazon Ergo, modèle d'Amazon servi par AWS Bedrock.
D'après la fiche officielle du modèle (documentation AWS « Amazon Ergo-1.0 », lue le
8 décembre 2026) :

- identifiants : `global.amazon.ergo-1.0` (inférence mondiale) et `us.amazon.ergo-1.0`
  (régions des États-Unis) ; l'inférence dans une seule région n'est pas proposée ;
- API disponibles sur le point d'accès `bedrock-runtime` : Converse, InvokeModel, Responses et
  **Chat Completions compatible OpenAI**, à l'adresse
  `https://bedrock-runtime.<région>.amazonaws.com/openai/v1` ;
- prix (mondial, niveau standard) : 1 $ par million de jetons lus, 3 $ par million de jetons
  générés ; fenêtre de 1 million de jetons, 128 000 jetons générés au plus ;
- « Zero Data Retention » et « Zero Operator Access » : données ni conservées ni utilisées pour
  l'entraînement.

La documentation « Chat Completions API » d'AWS précise que ce point d'accès accepte une **clé
d'API Amazon Bedrock** en `Authorization: Bearer`, mais **n'offre pas `GET /models`**
(404 `UnknownOperationException`).

## Décision

1. Nouveau type de fournisseur **`bedrock`** (migration 0017), **toujours externe**, comme les
   autres services en ligne : il n'est utilisé que si la politique de l'organisation autorise
   l'externe, et il est soumis aux plafonds de consommation.
2. Adaptateur `BedrockAdapter`, dérivé de l'adaptateur compatible OpenAI : même requête en flux
   `POST /chat/completions`, clé d'API Bedrock chiffrée comme les autres clés (ADR-0012).
   Adresse par défaut : `https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1`,
   modifiable pour une autre région. Le nom du modèle est saisi par l'administrateur
   (pour Ergo : `global.amazon.ergo-1.0`) ; Ragoria n'invente aucun identifiant.
3. **Test de disponibilité** : faute de liste des modèles, une requête minimale (« ping »,
   1 jeton généré au plus, aucun contenu de document) vérifie la clé et le modèle. Coût
   négligeable (quelques jetons).
4. Les messages d'erreur d'AWS (`{"message": …}`) sont affichés tels quels, tronqués, sans
   jamais recopier la clé.

## Alternatives écartées

- **API Converse avec signature SigV4 (boto3)** : demande une clé d'accès IAM (identifiant et
  secret) et une dépendance de plus ; la clé d'API Bedrock suffit pour Chat Completions.
- **Point d'accès `bedrock-mantle`** (qui offre `GET /models`) : la fiche d'Ergo ne le mentionne
  pas ; seul `bedrock-runtime` est documenté pour ce modèle.

## Conséquences

- La conservation des données dépend aussi du compte AWS : la documentation « Data retention »
  décrit des modes (`none`, `default`, `aws_review`…) ; le mode `none` (aucune conservation)
  peut être imposé au niveau du compte. L'administrateur le vérifie dans son compte AWS.
- Non encore vérifié sur le vrai service (pas de compte AWS à la date de la décision) :
  acceptation de `stream_options.include_usage` par Bedrock et format exact des erreurs. Les
  tests utilisent un faux point d'accès conforme à la documentation ; l'essai réel se fera avec
  la clé du porteur du projet, saisie dans l'écran d'administration, jamais dans le dépôt.
