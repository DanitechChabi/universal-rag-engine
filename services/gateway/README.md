# Passerelle IA en ligne d'Archivexa

Service placé entre les installations Ragoria et les fournisseurs d'IA (décision :
[ADR-0035](../../docs/DECISIONS/ADR-0035-ia-en-ligne-par-defaut.md)). Les clés des fournisseurs
restent chez Archivexa ; Ragoria ne reçoit qu'un jeton d'essai ou présente sa licence signée.

## Points d'accès (compatibles OpenAI)

| Méthode | Adresse | Rôle |
|---|---|---|
| `POST` | `/v1/essai` | `{"installation": "<uuid>"}` → jeton d'essai (7 jours) |
| `POST` | `/v1/chat/completions` | question, avec `Authorization: Bearer <jeton d'essai ou licence>` |
| `POST` | `/v1/vision/transcription` | page manuscrite mal lue par l'OCR local (ADR-0046) : `{image (base64), type: image/png\|image/jpeg, langue}` → `{text}` |
| `POST` | `/v1/recherche` | recherche web de l'assistant (ADR-0056) : `{question (400 caractères au plus), langue}` → `{resultats: [{titre, url, extrait, date?}]}` (5 au plus) |
| `POST` | `/v1/partages` | page partagée par un lien (ADR-0101) : `{contenu (chiffré, base64url), jours}` → `201 {id, gestion, fin}` |
| `GET` | `/v1/partages/<id>` | public : `{contenu, fin}` ; `404` inconnu, `410` `fin`, `arrete` ou `retire` |
| `PUT`, `DELETE` | `/v1/partages/<id>` | avec l'en-tête `x-ragoria-gestion` : nouvelle page ou nouvelle durée ; arrêt (possible même après la fin de l'essai) |
| `POST` | `/v1/aide/question` | assistant du site (ADR-0135) ; réservé au projet Vercel du site, reconnu à son identité signée |
| `POST` | `/v1/aide/demande`, `/v1/aide/suivre` | demande à l'équipe, puis son suivi ; le site, ou une application avec son jeton (même terminé) |
| `POST` | `/v1/aide/poste` | état technique d'une installation, avec l'accord de son administrateur (ADR-0136) → `{id, message}` ; ou un geste : `message` (l'équipe a-t-elle écrit ?), `lu`, `retirer` (tout est effacé) |
| `GET` | `/v1/etat` | passerelle prête, fournisseurs actifs (aucun secret) |
| `GET` | `/v1/models` | modèle présenté à Ragoria (jeton exigé) |
| — | `/admin` | page d'administration des clés (voir plus bas) |
| — | `/equipe` | page de l'équipe : demandes des clients, état de leurs postes (voir plus bas) |

Jeton de licence (ADR-0140) : `licence.` suivi du fichier de licence signé (`{payload, signature}`) encodé en
base64url. La signature Ed25519 est vérifiée avec les clés publiques de `api/_lib/cles.js`, les mêmes que dans
l'application (`ARCHIVEXA_CLE_BOUTIQUE` et `ARCHIVEXA_CLE_PUBLIQUE` les remplacent au besoin). Une licence de la boutique
doit avoir une échéance et un nombre de personnes. `LICENCES_RETIREES` : numéros de licences remboursées ou annulées,
séparés par des virgules ; l'IA en ligne leur est fermée, pas l'assistance.

En-tête `x-ragoria-installation` (avec une licence, sur `/v1/aide/…`) : l'identifiant de l'installation, pour que chaque
ordinateur garde sa fiche, la même avant et après l'achat.

En-têtes facultatifs de `/v1/chat/completions` (ADR-0100) : `x-ragoria-usage: code` demande une longue réponse et le modèle
de code du fournisseur ; `x-ragoria-suite: 1` désigne une autre étape de la même demande (reformulation, deuxième lecture,
reprise, correction). Elle n'est pas décomptée, dans la limite de trois étapes par question du quota (ADR-0103).
`/v1/recherche` accepte `"usage": "code"` : sites techniques d'abord, extraits réduits aux exemples de code.

Réponse : en-têtes `x-ragoria-fournisseur` (fournisseur qui a répondu) et `x-ragoria-restant`
(questions restantes aujourd'hui). Quota atteint : `429` ; essai terminé ou jeton invalide : `401` ;
tous les fournisseurs épuisés : `503` avec un message en français. Si l'un d'eux revient dans moins de 90 secondes (limite
par minute), l'en-tête `retry-after` donne l'attente en secondes, et Ragoria patiente au lieu d'échouer.

## Fonctionnement

- **Relais** : les fournisseurs de `PASSERELLE_FOURNISSEURS` sont essayés dans l'ordre. Un refus
  pour quota (`429`, `402`) écarte le fournisseur jusqu'au lendemain ; une panne ou une erreur fait
  passer au suivant pour cette question. La bascule a lieu avant le début de la réponse.
- **Quotas** : par personne et par jour, avec un plafond par installation (essai) ou par licence. Sous licence :
  `LICENCE_QUESTIONS_PAR_JOUR` (100), `LICENCE_QUESTIONS_ADMIN_PAR_JOUR` (200), `LICENCE_QUESTIONS_INSTALLATION_PAR_JOUR`
  (1 000, ou la part de l'essai multipliée par le nombre de personnes si elle est plus grande). Aucune limite d'une
  licence ne descend sous celle de l'essai, même si l'on n'allonge que l'essai. Une question qui échoue partout
  n'est pas décomptée. Longueur des réponses plafonnée (`MAX_JETONS_REPONSE`).
- **Code** (ADR-0100) : les fournisseurs dont le « Modèle de code » (`modele_code`) est renseigné passent
  d'abord. Réponse de `MAX_JETONS_CODE` jetons au plus (6 000 par défaut). Les étapes `suite` ne comptent
  pas comme des questions, dans la limite de `SUITES_PAR_QUESTION` (3) fois le quota de l'installation.
- **Démonstration publique** : les installations listées dans `ESSAI_INSTALLATIONS_SANS_FIN`
  (identifiants séparés par des virgules) gardent leur essai sans date de fin, avec les quotas de
  l'essai. Pour retrouver l'identifiant de sa démonstration : poser une question une fois l'essai
  terminé ; le journal de la passerelle (Vercel → Logs) affiche `essai terminé : installation <id>`.
- **Rien n'est conservé** : ni question, ni extrait, ni réponse, à part les pages partagées, chiffrées. Seuls des compteurs, dont les clés
  sont des empreintes (installation, licence, adresse IP jamais en clair), dans le stockage en ligne d'Archivexa
  (`services/stockage`, ADR-0102). Un compteur s'efface le surlendemain. Stockage en panne : les questions continuent, les
  pages partagées attendent.

- **Pages partagées** (ADR-0101) : Ragoria chiffre la page avant l'envoi et la clé reste dans le lien, après « # ». La
  passerelle garde un texte illisible jusqu'à la date de fin. Réglages : `ESSAI_PARTAGES_PAR_JOUR` (20), `LICENCE_PARTAGES_PAR_JOUR`
  (100), `ESSAI_PARTAGE_JOURS` (30), `LICENCE_PARTAGE_JOURS` (365), `PARTAGE_MAX_CARACTERES` (2 800 000, soit 2 Mo). Une lecture
  est gardée une minute au plus par le réseau de Vercel. Un contenu signalé se retire dans `/admin`, à partir de son adresse.
- **Manuscrit** (ADR-0046) : seuls les fournisseurs dont le « Modèle de vision » (`modele_vision`)
  est renseigné reçoivent les pages, avec une consigne de transcription fidèle (`[illisible]` plutôt
  qu'une invention). Image de 3 Mo au plus (PNG ou JPEG vérifiés). Quota de pages par jour :
  `ESSAI_PAGES_MANUSCRITES_PAR_JOUR` (20 par défaut) et `LICENCE_PAGES_MANUSCRITES_PAR_JOUR` (200).
  Aucun modèle de vision : `503`. L'image n'est pas conservée.

## Mise en ligne (Vercel)

1. Nouveau projet Vercel relié au dépôt, dossier racine `services/gateway`.
2. Stockage : ajouter l'identifiant du projet Vercel à la fonction `services/stockage` (son README). Aucune clé à régler.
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

## Page d'administration des clés (`/admin`)

Ajouter, modifier, retirer et ordonner les fournisseurs sans passer par Vercel.

1. Vercel → Settings → Environment Variables : `ADMIN_MOT_DE_PASSE` (« Sensitive », 12 caractères au
   moins), puis redéployer. Sans ce réglage, la page et ses routes répondent `404`.
2. Ouvrir `https://<passerelle>/admin`, se connecter. « Tester la clé » interroge `GET <adresse>/models`
   du fournisseur : le modèle se choisit dans la liste renvoyée, jamais au hasard. Le « Modèle de
   vision » (lecture du manuscrit) se renseigne de même, d'après la documentation du fournisseur ;
   vide, le fournisseur ne reçoit aucune page. Le « Modèle de code », vide, laisse le modèle habituel
   écrire le code.
3. « Enregistrer » : la liste est stockée **chiffrée** (AES-256-GCM, clé dérivée de
   `PASSERELLE_SECRET`) dans le stockage en ligne et remplace `PASSERELLE_FOURNISSEURS`. Prise en
   compte en moins d'une minute.
4. « Stockage en ligne » : place prise et contenus envoyés dans le mois, face à nos plafonds. La jauge passe au rouge à
   80 %, avant que l'offre gratuite ne coupe quoi que ce soit.

Sécurité : session de 2 heures (cookie `HttpOnly`, `Secure`, `SameSite=Strict`, signé) ; 5 essais de
mot de passe par adresse et par quart d'heure ; en-tête `x-ragoria-admin` exigé pour toute
modification ; les clés ne sont jamais renvoyées au navigateur (4 derniers caractères seulement) ;
champ de clé vide = clé inchangée. Changer `ADMIN_MOT_DE_PASSE` ferme les sessions ouvertes ; changer
`PASSERELLE_SECRET` rend la liste enregistrée illisible (retour à `PASSERELLE_FOURNISSEURS`).

## Page de l'équipe (`/equipe`)

Même mot de passe que `/admin`. Pensée pour un téléphone.

1. **Demandes** : celles qui attendent d'abord, avec le temps restant sur 24 heures. « Répondre par courriel » ou « sur WhatsApp » garde
   la réponse, puis ouvre votre messagerie avec le texte prêt ; le client la voit aussi sur son suivi.
2. **Clients** : les postes dont l'administrateur a donné son accord, ceux qui vont mal en premier, et pour chacun ce qu'il faut faire
   selon la cause. La fiche d'un poste mène aux autres postes du même client et à ses demandes. Un message laissé ici s'affiche chez
   l'administrateur dans les dix minutes si son écran est ouvert, sinon à sa prochaine visite ; la fiche dit quand il est arrivé, puis lu.
3. **Me prévenir sur ce téléphone** : une notification à chaque demande, et quand un poste tombe en panne (une par poste et par jour, dix
   en tout), six appareils au plus. Elle ne dit ni qui, ni quoi : un seul mot, « demande » ou « poste », chiffré pour l'appareil
   (Web Push, RFC 8291). Un rappel part
   avec les passages planifiés de `/v1/etat` quand une demande approche de sa limite. Aucune clé à régler : la paire VAPID est tirée une
   fois et gardée chiffrée.

4. **Copie de sécurité** (ADR-0149), dans Réglages : visiteurs, commandes, demandes, postes et clé des licences, dans un fichier fermé par
   une phrase de sept mots. « Vérifier une copie » l'ouvre sur le téléphone ; « Remettre ce qui manque » le rend à la base. Un rappel part
   après trente jours sans copie. Le site (`/api/prospects`, POST) donne sa part, scellée, à cette seule passerelle ;
   `RAGORIA_SITE_URL` change son adresse au besoin.

Demandes et postes sont rangés chiffrés (`api/_lib/coffre.js`). Changer `PASSERELLE_SECRET` les rend illisibles, comme les clés.
Réglages facultatifs : `SITE_QUESTIONS_PAR_JOUR` (250) et `SITE_QUESTIONS_PAR_VISITEUR` (25) pour l'assistant du site.

## Fournisseurs gratuits

Avant d'ajouter une offre gratuite : vérifier ses conditions (usage commercial, non-entraînement
sur les données). Une seule inscription par fournisseur.

## Recherche web (ADR-0056)

Moteur : **Tavily** (`POST https://api.tavily.com/search`, recherche « basic » = 1 crédit ; offre
gratuite de 1 000 crédits par mois, sans carte bancaire). La clé (« tvly-… ») se crée sur
app.tavily.com et s'enregistre, au choix :

- sur la page `/admin`, carte « Recherche web de l'assistant » (« Tester la clé » consomme 1 crédit),
  stockée chiffrée comme les clés des fournisseurs ;
- ou dans Vercel → Settings → Environment Variables : `TAVILY_API_KEY` (« Sensitive »), puis
  redéployer.

Quotas par jour et par installation : `ESSAI_RECHERCHES_PAR_JOUR` (10), `LICENCE_RECHERCHES_PAR_JOUR`
(30). Sans clé : `503` code `non_configuree`. Crédits du mois épuisés ou clé refusée : moteur mis de
côté jusqu'au lendemain, `503`. `GET /v1/etat` indique `"recherche": true` quand une clé est en place.
Ni question ni résultat ne sont conservés. Chaque organisation Ragoria décide ensuite d'activer ou
non la recherche web (Administration → Intelligence artificielle), puis chaque utilisateur, question
par question (bouton « Web »).

## Tests

```bash
cd services/gateway && npm test   # node:test, faux fournisseurs, aucun réseau
```
