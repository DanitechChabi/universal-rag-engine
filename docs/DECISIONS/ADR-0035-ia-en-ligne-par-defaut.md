# ADR-0035 — IA en ligne fournie par Archivexa, par défaut

- Statut : **acceptée** (2 décembre 2026, décision du porteur du projet)
- Remplace en partie : cahier des charges §27 « API externes désactivées par défaut » (décision du
  porteur du projet, 2 décembre 2026) ; ADR-0012 (fournisseurs externes) reste valable pour les clés
  propres d'un client
- Références : ADR-0029 (licences signées), ADR-0033 (Desktop)

## Contexte

Le porteur du projet veut que Ragoria réponde **dès l'installation**, sans installer de modèle local
ni saisir de clé : l'IA en ligne devient le choix par défaut, dans les éditions Windows et Serveur ;
l'IA locale reste disponible par configuration. La clé du fournisseur d'IA est celle d'**Archivexa**,
éditeur de Ragoria : elle ne peut donc pas être livrée dans le logiciel (elle serait extraite et
utilisée par n'importe qui, aux frais d'Archivexa).

## Décision

### Passerelle IA Archivexa

Un petit service en ligne, hébergé par Archivexa (Vercel, projet séparé du site), placé entre les
installations Ragoria et le fournisseur d'IA :

```
Ragoria (poste ou serveur du client) ──HTTPS──► passerelle Archivexa ──► fournisseur (OpenRouter)
   question + extraits nécessaires               clé Archivexa (réglage Vercel, jamais dans le code)
```

- Interface compatible OpenAI (`/v1/chat/completions`, réponses au fil de l'eau) : Ragoria la
  joint avec son adaptateur existant, sans nouveau code de génération.
- **Aucun contenu conservé** par la passerelle : seuls des compteurs (installation ou licence, date,
  nombre de questions et de jetons) pour les quotas et la facturation.
- **Plusieurs fournisseurs en relais** (liste ordonnée, un compte Archivexa par fournisseur :
  OpenRouter, Groq, Mistral, Gemini…) : si l'un refuse (quota atteint, panne, lenteur), la passerelle
  passe au suivant avant que la réponse ne commence ; le client ne voit pas de coupure. Modèles et
  ordre changeables sans mise à jour des clients.
- **Pas de comptes multiples chez un même fournisseur** pour cumuler des quotas gratuits : contraire à
  leurs conditions d'utilisation, avec un risque de blocage de tous les comptes à la fois. Pour
  augmenter un quota : crédit sur le compte (OpenRouter : 10 $ portent les modèles gratuits de 50 à
  1 000 requêtes par jour) ou offre payante.
- **Confidentialité selon l'usage** : les offres gratuites peuvent conserver ou exploiter les requêtes.
  Essai : modèles gratuits admis, avec avertissement. Clients sous licence : uniquement des
  fournisseurs ou modèles qui s'engagent à ne pas conserver ni entraîner sur les données (réglage de
  confidentialité OpenRouter, offres payantes).

### Qui a le droit de l'utiliser

- **Installation sous licence** : elle présente sa licence signée (ADR-0029) ; la passerelle vérifie
  la signature avec la clé publique d'Archivexa ; quota mensuel selon le type de licence.
- **Essai** (application téléchargée, pas encore de licence) : au premier lancement, Ragoria demande
  un jeton d'essai lié à un identifiant d'installation ; quota journalier réduit, durée limitée,
  inscriptions limitées par adresse IP.

### Garde-fous de coût

Quota par installation et par jour (essai), quota par licence et par mois, longueur maximale des
réponses, et **plafond global mensuel** : au-delà, la passerelle refuse poliment ; Ragoria bascule
alors sur l'IA locale si elle est configurée, sinon affiche un message clair.

### Côté Ragoria

- Nouveau fournisseur intégré « IA en ligne Archivexa », actif par défaut.
- Politique IA par défaut des nouvelles organisations : IA en ligne autorisée (questions et extraits),
  **avec information de l'utilisateur** (badge « IA en ligne » visible en permanence) et traçage dans
  le journal d'audit de chaque envoi (sans contenu).
- L'administrateur peut à tout moment passer en IA locale seule (mode actuel « local_only ») ;
  un client sensible peut donc rester fermé, comme aujourd'hui.
- Les installations existantes ne changent pas de mode sans action de leur administrateur.

## Conséquences

- Les extraits de documents utilisés pour répondre quittent l'organisation du client, vers
  Archivexa puis le fournisseur d'IA : à écrire dans le contrat de licence et la page
  confidentialité (Archivexa devient sous-traitant au sens de la protection des données).
- Coût d'exploitation à la charge d'Archivexa, maîtrisé par les quotas et le plafond.
- La passerelle a besoin d'une petite base pour ses compteurs (Postgres gérée gratuite via la
  place de marché Vercel) et de la clé OpenRouter d'Archivexa, saisie par le porteur du projet dans
  les réglages Vercel.

## Paramètres validés (2 décembre 2026)

Capacité attendue avec les seules offres gratuites : quelques centaines de questions par jour au
total (OpenRouter sans crédit : environ 50 par jour). Les conditions de chaque offre gratuite
(usage commercial autorisé ou non) sont à vérifier par Archivexa avant de l'ajouter au relais.
Pour un client sensible, l'administrateur passe en IA locale.


| Paramètre | Valeur |
|---|---|
| Essai | **10 questions par jour pendant 7 jours** par installation (remplacé par ADR-0059 : par personne, 50 pour un administrateur, plafond de 100 par installation) |
| Plafond global | **0 $** : offres gratuites uniquement (décision du 2 décembre 2026) ; quand toutes les offres du jour sont épuisées, refus poli jusqu'au lendemain |
| Éditions | Windows et Serveur : IA en ligne par défaut ; locale par configuration |
| Fournisseurs | offres gratuites de plusieurs fournisseurs en relais (un compte Archivexa gratuit chacun : OpenRouter, Groq, Mistral, Cerebras…), retenus seulement s'ils déclarent ne pas entraîner sur les données ; OpenRouter : réglage excluant les fournisseurs qui conservent ou entraînent |
| Fournisseurs retenus (2 décembre 2026, choix du porteur du projet) | dans l'ordre du relais : **Groq, Cerebras, Mistral, Gemini** ; **DeepSeek** seulement s'il existe un accès gratuit (son API directe est payante : exclue par le plafond de 0 $). Mistral (offre gratuite) et Gemini (offre gratuite) peuvent exploiter les requêtes pour améliorer leurs modèles : acceptés par le porteur du projet pour l'essai, placés en fin de relais ; à mentionner dans la page confidentialité et le contrat de licence |
| Quota par licence | à fixer avec la grille tarifaire (en attendant : celui de l'essai, sans limite de durée) |

## Mise en œuvre (3 décembre 2026)

- Passerelle : `services/gateway` (projet Vercel « ragoria-ia », https://ragoria-ia.vercel.app/v1),
  relais Groq sur trois modèles gratuits (`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`,
  `openai/gpt-oss-20b`), un seul compte Groq. Une limite par minute ne met un modèle de côté que
  quelques secondes ; un quota du jour, jusqu'au lendemain.
- Ragoria : `urag_core.ai.online`. À la création de l'espace (lanceur Windows, `urag-admin bootstrap`),
  l'organisation est marquée « en attente » ; l'inscription à l'essai et l'ajout du fournisseur
  « IA en ligne Archivexa » se font dès que la passerelle répond (lancement suivant si hors ligne ;
  serveur : `urag-admin ia-en-ligne`, appelé par le script d'installation).
- Désactivation : `--ia-locale` à l'installation serveur, `URAG_ONLINE_AI=0` partout, ou passage en
  « IA locale uniquement » dans l'administration.
- Pas encore fait : jeton de licence (en attente de la clé publique d'Archivexa), bascule automatique
  vers l'IA locale (l'administrateur l'obtient en ajoutant un modèle Ollama au catalogue).
