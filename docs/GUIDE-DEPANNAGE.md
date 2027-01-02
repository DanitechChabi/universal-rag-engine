# Ragoria — guide de dépannage

Classé par symptôme. Chaque fiche donne la cause probable et la marche à suivre. Pour les
fonctions elles-mêmes, voir le [guide de l'utilisateur](GUIDE-UTILISATEUR.md) et le
[guide de l'administrateur](GUIDE-ADMINISTRATEUR.md) ; pour l'installation,
[DEPLOYMENT.md](DEPLOYMENT.md) et [DESKTOP.md](DESKTOP.md).

## 0. Où regarder

| Installation | Journaux | État des services |
|---|---|---|
| **Serveur** (Docker) | `cd infrastructure && sudo docker compose logs --tail 200 api worker caddy` | `sudo docker compose ps` ; `curl -k https://<site>/api/v1/admin/health` |
| **Application Windows** | icône de la zone de notification → **Journal** (dossier `%LOCALAPPDATA%\app.ragoria.desktop\logs`) | même menu → **En cas de souci** → **Redémarrer Ragoria** |
| **Dans l'application** | Administration → **Tâches** (dernière erreur de chaque tâche) ; Documents, filtre « Échec » | **Tableau de bord** → Plateforme / Services |

Les journaux sont en JSON et ne contiennent ni contenu de document, ni question, ni secret : on peut
les transmettre au support. **Ne transmettez jamais** le fichier `.env`, la clé maîtresse ni une clé
d'API.

`/api/v1/admin/health` vérifie PostgreSQL et Qdrant : `"status": "ok"`, ou `"degraded"` avec le
service en cause dans `services`.

## 1. Connexion

| Symptôme | Cause probable | Que faire |
|---|---|---|
| « Identifiant ou mot de passe incorrect » | faute de frappe, majuscules, mauvais identifiant | vérifier ; sinon « Mot de passe oublié ? » ou code de récupération demandé à l'administrateur |
| « Compte temporairement verrouillé » | plusieurs échecs de suite | attendre quelques minutes |
| « Trop d'essais de connexion depuis ce poste » | limite par adresse | attendre 15 minutes |
| « Le service est indisponible » | API arrêtée ou injoignable | voir §0 : état des services |
| « Continuer avec Google » : « Aucun compte actif n'est associé à cette adresse » | aucun compte Ragoria avec cette adresse (aucun compte n'est créé automatiquement) | l'administrateur crée le compte avec la même adresse électronique |
| Google : « adresse… pas un domaine autorisé » | domaines autorisés restreints dans Connexion Google / GitHub | utiliser une adresse du domaine, ou élargir la liste |
| Google : `redirect_uri_mismatch` sur la page de Google | adresse de redirection non déclarée chez Google | copier l'adresse affichée dans Administration → Connexion dans la console Google Cloud (à l'identique, `https://` compris) |
| Déconnecté sans raison | session expirée, mot de passe changé ailleurs, compte désactivé | se reconnecter ; sinon voir l'administrateur |
| Navigateur : avertissement de certificat | certificat de l'autorité interne du serveur non installé sur le poste | installer `…/caddy/pki/authorities/local/root.crt` sur les postes (DEPLOYMENT §2.3), ou utiliser le certificat de l'entreprise |
| Windows : « Windows a protégé votre ordinateur » à l'installation | installateur pas encore signé | **Informations complémentaires** → **Exécuter quand même** |

## 2. Réponses

| Symptôme | Cause probable | Que faire |
|---|---|---|
| « Les documents accessibles ne permettent pas de répondre » alors que le document existe | l'utilisateur n'y a pas droit ; document pas encore indexé, en échec ou exclu ; question trop vague | vérifier dans Documents (statut, droits) ; vérifier l'espace et la case « visibles par l'espace » de la source ; reformuler plus précisément |
| Un utilisateur ne trouve **rien** | aucun espace ouvert ; correspondance des comptes **proposée** mais pas **confirmée** ; source avec case « visibles par l'espace » décochée | Administration → Accès aux documents / Comptes liés (fermé par défaut : c'est voulu) |
| « Aucun modèle de réponse n'est autorisé par la politique » | politique « IA locale uniquement » sans modèle local disponible | installer Ollama et un modèle, ou assouplir la politique (Administration → Intelligence artificielle) |
| « Le modèle de réponse est indisponible » | Ollama arrêté, modèle non téléchargé, fournisseur externe en panne ou clé refusée | Administration → Intelligence artificielle → **Tester** chaque modèle ; serveur : `sudo docker compose logs ollama` et `sudo docker compose exec ollama ollama list` |
| Windows : la recherche marche mais aucune réponse n'est rédigée | pas d'accès à l'IA en ligne, et IA de l'ordinateur non installée | Administration → Intelligence artificielle → **L'IA de cet ordinateur** → Installer ; ou rétablir la connexion Internet |
| « Plafond de consommation externe atteint » | plafond jour/mois atteint | attendre la période suivante, ou relever le plafond (Administration → Intelligence artificielle → Plafonds) |
| IA en ligne Archivexa : quota atteint | quota de la personne (essai : 10 questions par jour, 50 pour un administrateur, pendant 7 jours), plafond de l'installation (100) ou quota de la licence | attendre le lendemain ; activer une licence ; ajouter un modèle local |
| « Le serveur traite déjà beaucoup de questions » | file de questions pleine | réessayer dans un instant ; si fréquent : dimensionnement (DEPLOYMENT §2.4, GPU) |
| Réponses très lentes | modèle local sur processeur, mémoire insuffisante, trop d'extraits par question | GPU ; modèle plus petit ; réduire les extraits (Paramètres, 2 à 12) ; fermer d'autres applications |
| « La réponse a été interrompue avant la fin » | coupure réseau ou redémarrage du service pendant la rédaction | reposer la question |
| Message « documents… n'ont pas pu être lus ou sont en cours d'indexation » | documents de la source en échec ou en file | attendre la fin de l'indexation ; traiter les échecs (§3) |
| Une citation pointe sur un passage qui ne dit pas ce que dit la réponse | erreur de résumé du modèle | 👎 « Réponse à revoir » ; essayer un modèle plus capable ; toujours vérifier dans la source |

## 3. Indexation et sources

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Ajout d'un dossier refusé : racine non autorisée | dossier hors des dossiers permis par l'installation | serveur : placer les documents sous `/documents` (dossier monté) ; Windows : utiliser **Parcourir…** |
| Serveur : source créée mais 0 document | dossier illisible par le service (uid 10001) | `sudo setfacl -R -m u:10001:rX /srv/documents`, puis **Synchroniser** |
| **Tester la connexion** échoue | chemin erroné ; Google : clé JSON, délégation de domaine ou administrateur délégué incorrects | corriger dans **Modifier** ; Google Workspace : vérifier la délégation au niveau du domaine dans la console d'administration Google |
| Document en **Échec** | fichier protégé par mot de passe, corrompu, format non pris en charge, trop volumineux | voir l'erreur dans Documents ou Tâches ; corriger le fichier puis **Relire** |
| Ancien format (DOC, XLS, PPT, RTF) en échec | service Apache Tika absent | installer/activer Tika (service `tika` du Compose) ; ou convertir en format récent |
| Scan « Lu, à vérifier » ou texte manquant | qualité de numérisation faible (reconnaissance de caractères partielle) | renumériser (300 dpi, droit, contrasté) puis Relire |
| Tâches qui s'accumulent « en attente » | worker arrêté ou surchargé | serveur : `sudo docker compose ps worker` et `logs worker` ; Windows : Redémarrer Ragoria |
| Source « introuvable : disque débranché, partage éteint ou dossier déplacé » | la clé, le disque ou le partage n'est pas là | rebrancher : la lecture reprend seule, aucun document n'a été retiré ; dossier déplacé : corriger dans **Modifier** |
| « Le dossier est vide. Par prudence… » | dossier non monté, ou vraiment vidé | rien à faire : ses documents sont gardés 24 h, puis retirés si le dossier est toujours vide |
| Une modification ou suppression de fichier n'apparaît pas | pas encore synchronisée | **Synchroniser** la source |
| Document supprimé de la source toujours cité | synchronisation pas encore passée | Synchroniser ; en urgence : Documents → **Retirer de Ragoria** |
| Google Drive personnel : « La lecture de votre Drive n'a pas été autorisée » | case d'accès à Google Drive non cochée sur l'écran de Google | recommencer en cochant l'accès |
| Google Drive personnel : refus de Google « accès bloqué » / application non validée | compte non déclaré comme utilisateur test | console Google Cloud → écran de consentement → Audience : ajouter l'adresse (100 au plus) |
| Windows : Google Drive bloqué sur « Terminez la connexion dans votre navigateur » | page Google fermée ou refusée | « Annuler », puis recommencer |

## 4. Conversation vocale

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Pas de bouton micro | navigateur sans enregistrement audio, ou page non sécurisée (`http://` autre que la machine locale) | navigateur récent (Edge, Chrome, Firefox, Safari) ; adresse en `https://` |
| Micro grisé, avec une raison au survol | politique « IA locale uniquement » ; IA en ligne non activée ; plafond externe atteint | selon la raison : Administration → Intelligence artificielle |
| « Le micro n'est pas accessible » | autorisation refusée dans le navigateur ou par Windows ; micro utilisé par une autre application | cadenas de la barre d'adresse → Micro → Autoriser ; Windows : Paramètres → Confidentialité → Microphone |
| Serveur : micro toujours refusé malgré l'autorisation | en-tête `Permissions-Policy` d'un relais HTTPS de l'entreprise interdisant le micro | le relais doit autoriser `microphone=(self)` (c'est le réglage de Caddy fourni) |
| « Je n'ai rien entendu » | micro coupé, trop faible ou mauvais micro par défaut | vérifier le micro choisi dans le navigateur ; parler plus près |
| L'écoute ne s'arrête pas après la phrase | bruit de fond élevé | bouton **J'ai fini** |
| « La dictée en ligne est momentanément indisponible » | passerelle Archivexa sans modèle de transcription, ou fournisseurs saturés | réessayer plus tard ; prévenir Archivexa ; taper la question |
| La réponse n'est pas lue à voix haute | aucune voix française de synthèse installée sur l'appareil, ou son coupé | installer une voix française dans les paramètres de langue / de synthèse vocale du système ; vérifier le volume |

## 5. Serveur

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Site injoignable | Caddy arrêté, pare-feu, nom DNS | `sudo docker compose ps` ; ports 80/443 ouverts ; résolution du nom |
| `health` en erreur PostgreSQL | base arrêtée, disque plein | `sudo docker compose logs postgres` ; `df -h` sur le dossier des données |
| `health` en erreur Qdrant | index arrêté ou corrompu | `logs qdrant` ; en dernier recours restauration de la sauvegarde (instantané Qdrant) |
| Disque plein | sauvegardes locales, modèles, journaux | `backup.sh --keep N` ; déplacer les sauvegardes avec `--dest` ; les journaux tournent seuls (5 × 20 Mo) |
| `upgrade.sh` refuse de continuer | sauvegarde vérifiée impossible | corriger d'abord la sauvegarde (§6) : la mise à jour ne se fait jamais sans elle |
| Construction des images échoue derrière un proxy d'entreprise | autorité du proxy inconnue | `docker build --secret id=extra_ca,src=<autorité>` (DEPLOYMENT §2.3) |
| Modèle Ollama absent après installation | téléchargement échoué (« ATTENTION : téléchargement du modèle échoué ») | `sudo docker compose exec ollama ollama pull <modèle>` (nom dans `infrastructure/urag.env`, `URAG_CHAT_MODEL`) |
| Mémoire saturée, services redémarrés | modèle trop gros pour la machine | modèle plus petit dans `urag.env`, ou GPU (DEPLOYMENT §2.4) |

## 6. Sauvegarde et restauration

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Sauvegarde « en échec » | disque plein, base arrêtée, destination non montée | voir `/var/log/urag-backup.log` ; corriger ; **Sauvegarder maintenant** |
| Sauvegarde « terminée » mais pas « vérifiée » | restauration d'essai en cours ou échouée | attendre ; si elle échoue, ne pas compter sur cette sauvegarde : en refaire une |
| « Sauvegarder maintenant » sans effet | tâche planifiée `backup.sh --if-requested` absente du serveur | vérifier `/etc/cron.d/urag-backup` (créé par `install-server.sh`) |
| `restore.sh prepare` : clé maîtresse différente | sauvegarde faite avec une autre clé | `master-key.sh import` de la bonne clé, puis recommencer |
| Clé maîtresse perdue | — | données restaurables, mais **secrets enregistrés perdus** : ressaisir les clés d'API, clés Google, secrets OAuth |
| `restore.sh confirm` refusé | plus d'une heure après `prepare` | relancer `prepare` |

## 7. Application Windows

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Premier lancement : « Connexion perdue » | Internet coupé pendant le téléchargement (≈ 1,3 Go) | attendre : Ragoria réessaie seul pendant environ huit minutes et reprend où il en était ; ensuite, **Réessayer** |
| Premier lancement bloqué au téléchargement | pas d'accès à huggingface.co, ou proxy de l'entreprise | autoriser huggingface.co, puis **Réessayer** |
| La fenêtre ne s'ouvre pas, Ragoria tourne en arrière-plan | fenêtre fermée : l'application reste dans la zone de notification | icône de la zone de notification → Ouvrir |
| Service en panne après une mise à jour | migration échouée | une sauvegarde est faite avant chaque mise à jour (`…\backups`, 3 dernières) ; transmettre le Journal au support |
| « Remettre la sauvegarde du… » au démarrage | la base est abîmée (coupure de courant, disque) | accepter : Ragoria revient à ce jour-là, la base abîmée est mise de côté ; les fichiers ajoutés depuis sont relus seuls |
| « Sur batterie, N documents attendent le courant » | l'ordinateur est débranché : les longues lectures attendent, pour garder la batterie (ADR-0151) | brancher l'ordinateur, ou « Étudier quand même » au-dessus de 20 % |
| « Demander à Ragoria » absent du clic droit | Windows 11 le range ailleurs | « Afficher plus d'options », ou Maj + clic droit |
| Le raccourci clavier ne fait rien | un autre logiciel utilise ces touches | Paramètres → Cet ordinateur l'indique ; fermer l'autre logiciel, puis réactiver le réglage |
| Des fichiers OneDrive ne sont pas lus | ils sont restés en ligne | clic droit sur le dossier → « Toujours conserver sur cet appareil » |
| Données à déplacer sur un autre PC | secrets chiffrés pour le compte Windows (DPAPI) | une copie du dossier n'est lisible que par le même compte Windows ; sinon réinstaller et ressaisir les secrets |

## 8. Avant de contacter le support

Le plus simple : Administration → Assistance. « Écrire à l'équipe Ragoria » envoie votre demande et garde la réponse ; « Copier la fiche »
donne en un geste la version, la mémoire, la place libre et ce qui ne marche pas.

Sinon, notez : la version (Paramètres → Cet ordinateur → « Pour le dépannage », ou image du serveur), l'heure du problème,
le message exact affiché, et joignez les journaux (§0). **Jamais** de mot de passe, de clé d'API,
de fichier `.env` ni de clé maîtresse.
