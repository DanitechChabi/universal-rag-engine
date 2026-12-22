# ADR-0092 — Boîte mail, Nextcloud et comptes personnels

- Statut : proposée
- Date : 22 décembre 2026

## Contexte

Les papiers des gens arrivent par courriel : factures, convocations, devis, contrats. Les connecteurs
existants visaient l'entreprise (SharePoint, Slack, M-Files) et demandaient un administrateur. Demande du
porteur du projet : de meilleurs connecteurs, et une application utilisable « même pour des gens lambda ».

## Décision

1. **Boîte mail par IMAP** (`connectors/imap`, bibliothèque standard, aucune dépendance) : Gmail, Yahoo,
   iCloud, La Poste, Zoho reconnus à l'adresse, les autres trouvés aux noms habituels ou saisis.
   Lecture seule par construction : `EXAMINE` et `BODY.PEEK`, connexion chiffrée obligatoire.
2. **Une conversation est un document**, pas un message : la réponse cite l'échange où un prix a été
   convenu. Une ligne dit qui a écrit en dernier : « À qui n'ai-je pas encore répondu ? » trouve donc une
   réponse. Une pièce jointe est un document à part, avec son expéditeur et sa date.
3. **Nextcloud et WebDAV** (`connectors/webdav`) : adresse, accord dans la page Nextcloud de la personne
   (*Login Flow v2*), et c'est relié. Ragoria ne voit jamais son mot de passe ; le mot de passe
   d'application reçu est révoqué quand elle retire le compte.
4. **« Mes comptes »** (Paramètres → Connecteurs) : chacun relie les siens, cinq au plus. Fermé par défaut
   sur un serveur (`personal_connections`), ouvert dans l'application de bureau. L'administrateur l'ouvre
   d'un geste, à l'endroit où il découvre la fonction.
5. **Un compte personnel n'est visible que de la personne qui l'a relié.** Règle unique
   (`urag_core.sources.personal_sql`) : ni l'adresse, ni les noms de fichiers, ni les réglages ne sont
   montrés à un administrateur ; il ne peut ni modifier, ni tester, ni remplacer les identifiants.
6. **Un mot de passe refusé arrête tout** : la source passe en erreur, aucun nouvel essai automatique.
   Un compte se bloque après quelques échecs ; ce n'est pas à Ragoria de le provoquer.
7. **Adresse saisie par un utilisateur = adresse surveillée** (`urag_connectors_base.net`) : pour un compte
   personnel sur un serveur, seules les adresses publiques sont jointes, et la connexion se fait vers
   l'adresse vérifiée (pas de second appel au DNS).
8. **Un courriel est un texte non fiable** : n'importe qui peut en envoyer un. Les passages qui s'adressent
   à une IA sont déjà écartés à l'indexation (`SECURITY.md` §6) ; rien de nouveau n'est donné au modèle.

## Alternatives écartées

- **API Gmail** : portée « restreinte », audit de sécurité annuel payant avant toute mise en service publique.
- **Outlook.com / Hotmail par mot de passe** : Microsoft l'a supprimé le 16 septembre 2024. L'écran le dit
  dès l'adresse tapée et propose le transfert vers une autre boîte.
- **Un document par message** : dix réponses recopient dix fois le même texte, et l'accord se perd.

## Conséquences

- Migration 0035 (types de source `imap` et `webdav`, comptes personnels isolés par RLS).
- Testé contre de faux serveurs IMAP et Nextcloud ; **à essayer sur une vraie boîte et un vrai Nextcloud**
  avant de le déclarer opérationnel. Réglages d'Orange, Free, SFR, OVH, GMX non confirmés sur leurs pages
  officielles : Ragoria essaie les noms habituels, puis demande le serveur.
