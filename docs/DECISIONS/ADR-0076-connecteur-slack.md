# ADR-0076 — Connecteur Slack : canaux où l'application est invitée, un fil = un document, droits des membres du canal

Statut : acceptée — décembre 2026.

## Contexte

Troisième connecteur de la phase « Connecteurs » (après Microsoft 365, ADR-0066, et Notion,
ADR-0068). Dans beaucoup d'équipes, les décisions se prennent dans Slack et ne sont écrites nulle
part ailleurs. Tout ce qui suit a été vérifié dans la documentation officielle de l'API Web Slack
(docs.slack.dev, pages des méthodes, du guide OAuth v2 et des limites de débit) :

- `https://slack.com/api/<méthode>`, jeton dans `Authorization: Bearer`. Une erreur répond
  `{"ok": false, "error": "<code>"}` (souvent avec HTTP 200) : `ok` doit toujours être vérifié.
- `conversations.list` (`types`, `exclude_archived`, champ `is_member`) ; `conversations.history`
  (`channel`, `oldest`) ; `conversations.replies` (`channel`, `ts` du message parent) ;
  `conversations.members` (identifiants seuls) ; `users.info` (`deleted`, `is_bot`,
  `profile.email`) ; `chat.getPermalink` (`channel`, `message_ts`).
- Portées : `channels:read`, `groups:read`, `channels:history`, `groups:history`, `users:read`, et
  **`users:read.email`** pour l'adresse (le texte de la page `users.info` l'exige, même si son
  tableau des portées ne la cite pas : nous la demandons).
- Pagination `cursor` / `response_metadata.next_cursor` (vide = fin).
- Dépassement : HTTP 429 et `Retry-After` en secondes. **Depuis le 29 mai 2025, une application
  non publiée sur la Marketplace Slack ne lit qu'une page d'historique par minute (15 messages au
  plus)** pour `conversations.history` et `conversations.replies`.
- Un jeton de robot ne lit que les canaux où l'application a été **invitée** (`not_in_channel`).

Non documenté sur la page de `conversations.history` (mais sur celle des réponses et des
événements « message ») : `thread_ts`, `reply_count`, `subtype`. Ils servent seulement à
reconnaître un message parent et les messages de service ; en leur absence, un message est traité
comme un message ordinaire de la journée (rien n'est perdu).

## Décision

1. **Périmètre explicite** : les canaux où l'administrateur a invité l'application (`/invite
   @Ragoria`), éventuellement restreints à une liste (`channels`). Un canal nommé mais non joint est
   refusé avec la commande à taper. Historique borné (`days`, 365 par défaut), plafond
   `max_documents` (5 000). Messages directs et groupes de messages directs : jamais lus.
2. **Unité documentaire (touche propre à Ragoria)** : un **fil de discussion** (message et
   réponses) est un document ; les messages hors fil d'un canal sont regroupés **par journée**. Une
   réponse cite « #direction — fil de Alice Martin : Prime de fin d'année… », c'est-à-dire l'endroit
   où l'équipe a tranché, au lieu d'un message isolé ou d'un canal entier. Les mentions `<@U…>`
   deviennent `@Nom`, un message modifié est marqué « (modifié) », les messages de service
   (arrivées, départs, sujet) sont ignorés, les fichiers joints sont cités par leur nom.
3. **Droits = membres du canal** : chaque document porte le groupe `channel:<id>`, dont les membres
   sont les comptes Slack rapprochés par leur adresse (correspondances proposées puis confirmées,
   comme Google Drive et Microsoft 365). Robot, compte désactivé, adresse illisible : n'ouvre rien.
   Liste des membres illisible : document « droits incomplets », ouvert à personne. La case
   « hériter de l'espace » n'est pas proposée : un canal privé reste privé dans Ragoria.
4. **Débit** : 429 → attente de `Retry-After` jusqu'à 90 s (niveau 1 : une minute), au plus 5 fois ;
   au-delà, erreur transitoire et reprise à la prochaine synchronisation. Synchronisation complète
   toutes les 60 min (migration 0028) ; version d'un document = empreinte de son texte. L'écran et le
   test de connexion **annoncent** la lenteur d'une application non publiée.
5. **Jeton** : `xoxb-…` (ou `xoxp-…`), chiffré, jamais renvoyé, jamais envoyé ailleurs qu'à
   `slack.com`. Le lien permanent d'une citation vient de `chat.getPermalink`.

6. **Connexion en un clic (ADR-0071)** : avec une application Slack distribuée déclarée une fois
   (Administration → Connexion), la carte conduit à `https://slack.com/oauth/v2/authorize` avec les
   portées du robot ; au retour, `POST https://slack.com/api/oauth.v2.access` (authentification
   Basic, corps `application/x-www-form-urlencoded`, `ok` vérifié). Toute portée retirée dans la
   fenêtre de Slack refuse la connexion (« scope ») ; l'espace de travail (`team.id`) identifie la
   source, une reconnexion la met à jour sans doublon. Ragoria compte aussitôt les canaux déjà
   rejoints : s'il n'y en a aucun, l'écran de retour donne la commande `/invite @Ragoria` au lieu
   d'annoncer une synchronisation qui ne lirait rien.

## Alternatives écartées

- **Un message = un document** : passages trop courts, sans contexte ; la réponse citerait « ok »
  ou « d'accord ».
- **Un canal = un document** : un seul passage pertinent noyé dans des mois de messages, et un
  document réindexé en entier à chaque nouveau message.
- **Ouvrir un canal public à tout l'espace** : un canal public Slack n'est pas forcément destiné à
  tous les membres d'un espace Ragoria ; fermé par défaut, la liste des membres fait foi.

## Conséquences

- Nouveau paquet `connectors/slack` (faux Slack et tests de conformité), type `slack`
  (migration 0028), formulaire d'ajout avec les quatre étapes de création de l'application.
- Première synchronisation lente pour les gros canaux avec une application non publiée : annoncée,
  jamais bloquante.
- **Développé et testé contre un faux Slack ; non déclaré opérationnel avant un essai sur un vrai
  espace de travail.**
