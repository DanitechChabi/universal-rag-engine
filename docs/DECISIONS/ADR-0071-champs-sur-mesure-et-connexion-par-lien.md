# ADR-0071 — Champs sur mesure et connexion des connecteurs par un lien

Statut : acceptée — décembre 2026.

## Contexte

Le porteur du projet demande :
- des champs personnalisés partout (réglages, formulaires), sans les cases à cocher du navigateur ;
- une connexion des connecteurs simplifiée : « on clique juste sur un lien et le reste se fait ».

Jusqu'ici, relier Notion, Microsoft 365 ou Google Drive demandait de recopier un jeton, un secret
client ou une clé de compte de service (ADR-0032, ADR-0066, ADR-0068).

## Décision

### 1. Champs « sur mesure » (`styles.css`, bloc ADR-0071)

- Sélecteurs `:where()` (spécificité nulle) : aucun composant existant n'est cassé.
- **Case à cocher** : 20 px, coins arrondis ; la coche apparaît de gauche à droite comme un trait de
  plume (`clip-path`), fond encre et filet d'or en bas.
- **Bouton radio** : point d'or qui grandit.
- **Interrupteur** : les cases isolées d'un formulaire (`label.check`, hors listes et tableaux)
  deviennent des interrupteurs 38 × 22 à bouton d'or. Les listes de choix multiples restent des cases.
- **Saisie, liste, date, fichier, curseur** : anneau d'or au focus, chevron d'or, icône teintée,
  bouton de fichier en pilule pointillée ; `:user-invalid` ne rougit qu'après une saisie.
- Mouvement réduit respecté.

### 2. Connexion par lien (`routes/connect.py`)

L'organisation déclare **une fois** l'application de chaque service (Administration → Connexion →
« Applications des connecteurs »). Ensuite, un administrateur documentaire clique sur la carte du
connecteur, donne son accord chez le service, et revient avec une source créée et synchronisée.

| Service | Mécanisme officiel | Ce que Ragoria trouve seul |
|---|---|---|
| Notion | OAuth d'intégration publique (`/v1/oauth/authorize`, `owner=user`, échange en Basic) | les pages partagées par la personne ; racines = pages dont le parent n'est pas partagé (≤ 200) |
| Microsoft 365 | consentement administrateur (`/adminconsent`), puis jeton d'application (client credentials) | les sites par `GET /sites/getAllSites` (pages `@odata.nextLink`), sites personnels exclus |
| Google Workspace | OAuth web avec PKCE, `access_type=offline`, `prompt=consent`, 4 portées en lecture | tout ce que voit le compte administrateur ; groupes et membres par l'annuaire |

Règles de sécurité :
- l'état OAuth est un cookie signé de 10 minutes (service, utilisateur, organisation, état,
  vérificateur PKCE) ; au retour, le rôle de la personne est **vérifié à nouveau** ;
- le code est à usage unique ; un état ou un service différent est refusé (« expired ») ;
- jetons et secrets chiffrés (`store_source_secret`, purpose par service) ;
- la source créée est **fermée par défaut** (`inherit_space_access=false`) : pour Notion, qui ne
  dit pas qui lit chaque page, rien n'est visible avant que l'administrateur choisisse ;
- reconnecter le même espace de travail, locataire ou domaine met à jour la source (clé
  `connect_key`), sans doublon ;
- l'application peut venir de l'organisation, de l'application de connexion Google (ADR-0031) ou
  de l'installation (`URAG_CONNECT_*`) ; dans l'application de bureau, seuls les formulaires
  manuels sont proposés ;
- chaque connexion est tracée (`source.connect`, `connect.app_update`).

La variante Google « par lien » ajoute au connecteur Google Drive le mode `auth: oauth` (jeton de
rafraîchissement de l'administrateur), sans délégation de compte de service.

### Touche originale

- La carte devient un lien « En un clic » ; pendant le départ vers le service, un **trait d'or**
  file sous la carte (le navigateur ne montre rien pendant une redirection).
- Au retour, un bandeau dit ce qui s'est passé en langage simple (sept cas), propose pour Notion
  « Choisir qui voit ces pages », et la **ligne de la source arrivée s'illumine une fois** dans la
  liste ; l'adresse redevient propre, recharger ne rejoue pas le message.

## Limites

- Notion : le renouvellement automatique du jeton (`refresh_token`) n'est pas encore fait ; le
  jeton de rafraîchissement est conservé chiffré. Si l'accès expire, l'administrateur reclique.
- Google : tout ce que voit le compte administrateur est lu ; pas encore de filtre de Drive partagés
  dans le parcours par lien (le formulaire manuel le permet).
- Microsoft : juste après le consentement, le jeton peut être refusé quelques instants (« pending »).

## Références

- Notion : Authorization (intégrations publiques), Create a token, Refresh a token.
- Microsoft identity platform : admin consent endpoint ; Microsoft Graph : `sites: getAllSites`.
- Google Identity : OAuth 2.0 for Web Server Applications (PKCE, accès hors ligne).
