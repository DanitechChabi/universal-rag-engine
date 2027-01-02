# Fiches de décision (ADR)

Une fiche par décision structurante : contexte, décision, alternatives écartées, conséquences. Une décision n'est jamais modifiée : on la remplace par une nouvelle fiche qui la cite.

| N° | Décision | Statut |
|---|---|---|
| [ADR-0001](ADR-0001-monorepo-outillage-et-versions.md) | Monorepo, outillage et versions | acceptée |
| [ADR-0002](ADR-0002-orchestration-rag-interne-plutot-que-llamaindex.md) | Orchestration RAG interne plutôt que LlamaIndex | acceptée |
| [ADR-0003](ADR-0003-file-de-taches-dans-postgresql-pas-de-celery-ni-de-redis.md) | File de tâches dans PostgreSQL (pas de Celery ni de Redis) | acceptée |
| [ADR-0004](ADR-0004-meme-socle-de-donnees-en-desktop-et-en-server.md) | Même socle de données en Desktop et en Server | acceptée |
| [ADR-0005](ADR-0005-repartition-postgresql-qdrant.md) | Répartition PostgreSQL / Qdrant | acceptée |
| [ADR-0006](ADR-0006-modele-de-permissions-cles-d-acces-ferme-par-defaut-verifica.md) | Modèle de permissions : clés d'accès, fermé par défaut, vérification tardive | acceptée |
| [ADR-0007](ADR-0007-recherche-hybride-et-canal-lexical.md) | Recherche hybride et canal lexical | acceptée |
| [ADR-0008](ADR-0008-extraction-bibliotheques-python-tika-pour-les-formats-ancien.md) | Extraction : bibliothèques Python, Tika pour les formats anciens, pas de PyMuPDF | acceptée |
| [ADR-0009](ADR-0009-ocr-rapidocr-modeles-paddleocr-en-onnx.md) | OCR : RapidOCR (modèles PaddleOCR en ONNX) | acceptée |
| [ADR-0010](ADR-0010-generation-locale-ollama-vllm-en-option-serveur.md) | Génération locale : Ollama, vLLM en option serveur | acceptée |
| [ADR-0011](ADR-0011-authentification-et-sessions.md) | Authentification et sessions | acceptée |
| [ADR-0012](ADR-0012-chiffrement-des-secrets.md) | Chiffrement des secrets | acceptée |
| [ADR-0013](ADR-0013-server-avant-desktop.md) | Server avant Desktop | acceptée |
| [ADR-0014](ADR-0014-model-router-bibliotheque-pas-service.md) | Model Router : bibliothèque, pas service | acceptée |
| [ADR-0015](ADR-0015-organisations-org-id-partout-une-seule-organisation-dans-l-i.md) | Organisations : org_id partout, une seule organisation dans l'interface du MVP | acceptée |
| [ADR-0016](ADR-0016-identites-externes-et-correspondance-des-comptes.md) | Identités externes et correspondance des comptes | acceptée |
| [ADR-0017](ADR-0017-ocr-tesseract-par-defaut.md) | OCR : Tesseract par défaut, RapidOCR en alternative (mesuré) | acceptée |
| [ADR-0018](ADR-0018-encodeur-onnx-int8.md) | Embeddings : BGE-M3 ONNX int8 local, 10 fois plus rapide (mesuré) | acceptée |
| [ADR-0019](ADR-0019-qdrant-index-hnsw-par-organisation.md) | Qdrant : un index HNSW par organisation, pas de graphe global (mesuré) | acceptée |
| [ADR-0020](ADR-0020-cles-de-refus.md) | Refus explicites des sources : clés de refus | acceptée |
| [ADR-0021](ADR-0021-reclassement-et-contexte-du-document.md) | Reclassement des candidats et contexte du document (mesuré) | acceptée |
| [ADR-0022](ADR-0022-m-files-interface-grpc.md) | M-Files : API gRPC (étude de la documentation officielle) | remplacée par ADR-0085 |
| [ADR-0023](ADR-0023-interface-web.md) | Interface web : React, sessions par cookies seulement, aucun HTML injecté | acceptée |
| [ADR-0024](ADR-0024-modele-local-par-defaut.md) | Modèle de génération local recommandé : Qwen2.5 14B (mesuré sur GPU) | acceptée |
| [ADR-0025](ADR-0025-deploiement-server.md) | Déploiement Server : images, réseaux, secrets, sauvegarde vérifiée, supervision | acceptée |
| [ADR-0026](ADR-0026-dossiers-autorises-et-limites-de-connexion.md) | Dossiers indexables fixés par l'installation ; limites de connexion | acceptée |
| [ADR-0027](ADR-0027-echanges-ordinaires.md) | Échanges ordinaires : réponse naturelle du modèle, sans document ni fait | acceptée |
| [ADR-0028](ADR-0028-recuperation-de-compte.md) | Récupération de compte par code émis par un administrateur | acceptée |
| [ADR-0029](ADR-0029-licences.md) | Licences : fichier signé Ed25519, vérification hors ligne, limites sur les ajouts | acceptée |
| [ADR-0030](ADR-0030-identite-urage.md) | Identité Ragoria, refonte de l'interface, analyses multi-documents (palette remplacée par ADR-0034) | acceptée |
| [ADR-0031](ADR-0031-connexion-google-github.md) | Connexion par Google et GitHub, pour des comptes existants seulement | acceptée |
| [ADR-0032](ADR-0032-connecteur-google-drive.md) | Connecteur Google Drive (Workspace et personnel), identifiants chiffrés des sources, synchronisation planifiée | acceptée |
| [ADR-0033](ADR-0033-application-desktop.md) | Application Desktop Windows : Tauri, lanceur Python des services embarqués, session locale | acceptée |
| [ADR-0034](ADR-0034-identite-ardoise.md) | Identité « ardoise et craie », logo animé, chargements | acceptée |
| [ADR-0035](ADR-0035-ia-en-ligne-par-defaut.md) | IA en ligne fournie par Archivexa, par défaut (passerelle, quotas, plafond, fournisseurs en relais) | acceptée (quotas : voir ADR-0059) |
| [ADR-0036](ADR-0036-conversation-vocale.md) | Conversation vocale (mains libres) | acceptée |
| [ADR-0037](ADR-0037-demo-publique.md) | Démonstration publique : comptes créés depuis le site vitrine | acceptée |
| [ADR-0038](ADR-0038-mes-documents.md) | « Mes documents » : dépôt par l'utilisateur, espace privé, plafond par personne | acceptée |
| [ADR-0039](ADR-0039-fournisseur-amazon-bedrock.md) | Fournisseur Amazon Bedrock (modèle Amazon Ergo), clé d'API Bedrock | acceptée |
| [ADR-0040](ADR-0040-renommage-assiste.md) | Renommage assisté selon les règles de nommage de l'organisation, avec autorisation de l'utilisateur | acceptée |
| [ADR-0041](ADR-0041-piece-jointe-a-la-question.md) | Joindre un document à une question : recherche limitée aux documents joints, droits inchangés | acceptée |
| [ADR-0042](ADR-0042-preferences-de-reponse.md) | Préférences de réponse de chaque utilisateur (longueur, présentation), en listes fermées | acceptée |
| [ADR-0043](ADR-0043-pour-aller-plus-loin.md) | « Pour aller plus loin » : analyses des documents cités proposées sans appel au modèle | acceptée |
| [ADR-0044](ADR-0044-couverture-periodes-et-documents.md) | Questions sur plusieurs périodes ou documents : une recherche par période ou document, chacun représenté | acceptée |
| [ADR-0045](ADR-0045-mode-heberge-tout-en-un.md) | Mode hébergé : Ragoria entier dans un seul conteneur (hébergeur à application unique) | acceptée |
| [ADR-0046](ADR-0046-ocr-imparfait-et-manuscrit.md) | Texte mal reconnu : reconstitution signalée ; manuscrit lu par IA de vision en ligne, sur accord | acceptée |
| [ADR-0047](ADR-0047-demo-fonctions-grisees.md) | Démonstration : fonctions de l'application de bureau grisées | acceptée |
| [ADR-0048](ADR-0048-application-mobile.md) | Application mobile : installable et pensée pour le téléphone | acceptée |
| [ADR-0049](ADR-0049-revue-de-design.md) | Revue de design : thème, typographie, écrans sur téléphone | acceptée |
| [ADR-0050](ADR-0050-application-android.md) | Application Android : client natif léger, signé, distribué par le site | acceptée |
| [ADR-0051](ADR-0051-android-voix-scanner.md) | Android : conversation vocale hors ligne et scanner intelligent | acceptée |
| [ADR-0052](ADR-0052-android-mises-a-jour.md) | Android : mise à jour dans l'application et notification des nouvelles versions | acceptée |
| [ADR-0053](ADR-0053-demo-relais-vercel.md) | Démonstration : relais par une adresse vercel.app | acceptée |
| [ADR-0054](ADR-0054-prise-en-main.md) | Prise en main sans formation : « Bien démarrer », administration en langage simple | acceptée (§2 remplacé en partie par ADR-0057) |
| [ADR-0055](ADR-0055-aide-integree.md) | Aide sur Ragoria intégrée à l'assistant (fiches rédigées, filtrées par rôle) | acceptée |
| [ADR-0056](ADR-0056-recherche-web.md) | Recherche web de l'assistant, en option (passerelle Archivexa, Tavily) | acceptée |
| [ADR-0057](ADR-0057-reglages-ranges-et-recherche.md) | Réglages rangés en familles et « Trouver un réglage » | acceptée |
| [ADR-0058](ADR-0058-mode-discussion.md) | Mode « Discussion » : une IA conversationnelle | acceptée |
| [ADR-0059](ADR-0059-quotas-par-personne.md) | IA en ligne : quotas par personne, plus larges pour l'administrateur | acceptée |
| [ADR-0060](ADR-0060-agents-et-espaces.md) | Agents IA personnalisés et partagés ; espaces par équipe, client et projet | acceptée |
| [ADR-0061](ADR-0061-analyses-avancees.md) | Analyses avancées : recherche approfondie, contradictions, comparaison de versions | acceptée |
| [ADR-0062](ADR-0062-workflows.md) | Workflows : tâches, affectation, validation humaine, circuits, actions suggérées | acceptée |
| [ADR-0063](ADR-0063-recherche-web-demandee.md) | Recherche web : demande explicite, requête nettoyée, pages trouvées montrées | acceptée |
| [ADR-0064](ADR-0064-entreprise-sso-scim.md) | Entreprise : connexion unique OpenID Connect et provisionnement SCIM 2.0 | acceptée |
| [ADR-0065](ADR-0065-ouverture-sobre.md) | Ouverture animée sobre : le mot s'écrit, le point d'or se pose | remplacée par ADR-0112 |
| [ADR-0066](ADR-0066-connecteur-microsoft-365.md) | Connecteur Microsoft 365 : SharePoint et OneDrive (Microsoft Graph), lecture seule | acceptée |
| [ADR-0067](ADR-0067-radiographie-des-droits.md) | Radiographie des droits d'une source : qui voit réellement quoi, pourquoi, et le geste qui corrige | acceptée |
| [ADR-0068](ADR-0068-connecteur-notion.md) | Connecteur Notion : pages nommées, lecture seule, droits de l'espace, bloc synchronisé indexé une fois | acceptée |
| [ADR-0069](ADR-0069-parametres-et-connecteurs.md) | Paramètres en sections, catalogue de connecteurs à logos, aperçu vivant de la personnalisation, anneau de fraîcheur | acceptée |
| [ADR-0070](ADR-0070-theme-encre-et-or.md) | Thème « Encre et or » : grain de papier, heure dorée, projecteur sur les cartes, ruban vivant des connecteurs | remplacée par ADR-0097, sauf le ruban |
| [ADR-0071](ADR-0071-champs-sur-mesure-et-connexion-par-lien.md) | Champs sur mesure, et connexion de Notion, Microsoft 365 et Google Drive par un lien | acceptée |
| [ADR-0072](ADR-0072-qualite-des-reponses.md) | Qualité des réponses : mise en page conservée, canal plein texte en « ou », raisonnement retiré, web de secours restreint, questions de suite, inventaire, « Qui suis-je ? » | acceptée |
| [ADR-0073](ADR-0073-refonte-du-site-vitrine.md) | Refonte du site vitrine : clair « Encre et or », maquette fidèle de l'application, aucun contenu inventé | acceptée ; aspect remplacé par ADR-0097 |
| [ADR-0074](ADR-0074-relecture-ocr-des-pages-mal-lues.md) | Relecture par RapidOCR des pages que Tesseract lit mal, une page à la fois | acceptée |
| [ADR-0075](ADR-0075-courriels-automatiques-et-creation-par-google.md) | Courriels automatiques (bienvenue, mot de passe oublié avec mot-sceau, identifiants de démonstration) et création du compte à la première connexion Google | acceptée |
| [ADR-0076](ADR-0076-connecteur-slack.md) | Connecteur Slack : canaux où l'application est invitée, un fil = un document, droits des membres du canal | acceptée |
| [ADR-0077](ADR-0077-compte-de-service-demo-au-demarrage.md) | Démonstration : compte de service remis en état à chaque démarrage, demande du visiteur jamais perdue | acceptée |
| [ADR-0078](ADR-0078-visite-guidee.md) | Visite guidée sur l'interface réelle, terminée par une vraie réponse sourcée sur un document de l'utilisateur | acceptée |
| [ADR-0079](ADR-0079-paiement-saspay.md) | Paiement en ligne par SasPay : boutique Archivexa, confirmation par vérification du statut, licence signée bornée, jours qui se suivent | acceptée |
| [ADR-0080](ADR-0080-progression-de-la-reponse.md) | Progression de la réponse : l'étape réellement en cours (reformulation, recherche, lecture) et les documents lus, montrées pendant l'attente | acceptée |
| [ADR-0081](ADR-0081-revue-securite-decembre-2026.md) | Revue de décembre 2026 : espaces personnels fermés, dossiers locaux réservés à une organisation, question jamais orpheline | acceptée |
| [ADR-0082](ADR-0082-entree-directe-demo.md) | Démonstration : entrer en un geste par un ticket à usage unique, accès copiables d'un geste, mot de passe facile à taper | acceptée |
| [ADR-0083](ADR-0083-passages-en-double.md) | Passages en double : une seule place parmi les extraits, les autres documents nommés (corroboration visible, droits relus dans l'historique) | acceptée |
| [ADR-0084](ADR-0084-api-publique.md) | API publique : clés par organisation qui restreignent les droits d'un compte sans jamais les élargir, quotas des offres, réponses citées, portée vue avant de confier une clé | proposée |
| [ADR-0085](ADR-0085-connecteur-m-files.md) | Connecteur M-Files : API gRPC officielle (paquet MIT), droits effectifs donnés par M-Files et revérifiés à chaque question, connexion en un clic par l'extension OAuth du coffre | acceptée (non validée sur un vrai coffre) |
| [ADR-0086](ADR-0086-productions.md) | Productions : texte rédigé, classeur Excel, présentation, page web (à publier et de relecture) et code, fabriqués au téléchargement avec les droits du moment ; chaque valeur garde son extrait source | proposée |
| [ADR-0087](ADR-0087-apercu-des-productions.md) | Aperçu des productions dans l'application : données envoyées par le serveur (jamais de HTML), page web dans un cadre isolé, extrait source au toucher | proposée |
| [ADR-0088](ADR-0088-code-execute-dans-l-apercu.md) | Code exécuté dans l'aperçu, comme un artefact : HTML, CSS, JavaScript et SVG dans une origine opaque, sans réseau ni formulaire, erreurs affichées | proposée |
| [ADR-0089](ADR-0089-deuxieme-lecture-et-reponse-generale.md) | Deuxième lecture quand les passages ne suffisent pas ; réponse générale étiquetée « Vos documents n'en parlent pas », réglable | proposée |
| [ADR-0090](ADR-0090-comprendre-un-papier.md) | Comprendre un papier : photo expliquée simplement, dates à ne pas rater, sommes et signes d'arnaque relevés sans IA | proposée |
| [ADR-0091](ADR-0091-interface-simple.md) | Interface simple et cohérente : quatre gestes, menu court, dépôt partout, en-tête et menus communs, administration en colonne | proposée |
| [ADR-0092](ADR-0092-boite-mail-nextcloud-comptes-personnels.md) | Boîte mail (IMAP), Nextcloud et « Mes comptes » : une conversation est un document, accord donné chez Nextcloud, rien de visible pour l'administrateur | proposée |
| [ADR-0093](ADR-0093-discussions-whatsapp.md) | Discussions WhatsApp exportées : document lisible, fichiers échangés rangés, second export qui remplace le premier | retirée (ADR-0096) |
| [ADR-0094](ADR-0094-ia-de-cet-ordinateur.md) | L'IA de cet ordinateur : moteur livré, deux modèles vérifiés, essai avant « prête », choix en ligne ou ici avec le trajet dessiné, relais automatique, son propre compte | proposée |
| [ADR-0095](ADR-0095-application-windows-autonome.md) | L'application Windows se débrouille seule : dossiers trouvés et relus toutes les trois minutes, disque absent qui n'efface rien, clic droit de l'Explorateur, raccourci, rappel du matin, état et réparation, sauvegarde chaque semaine et restauration au démarrage | proposée |
| [ADR-0096](ADR-0096-domaine-professionnel-et-connexion-en-un-clic.md) | Domaine strictement professionnel (WhatsApp retiré), et chaque service relié par un seul bouton : relais d'Archivexa qui ne garde rien | acceptée |
| [ADR-0097](ADR-0097-theme-blanc-et-surligneur-de-preuve.md) | Thème « Blanc » : blanc et encre partout, une seule couleur réservée à la preuve, et la phrase qui appuie la réponse surlignée dans l'extrait | acceptée ; site modifié par ADR-0099 |
| [ADR-0098](ADR-0098-publication-de-l-installateur.md) | L'installateur Windows publié par sa propre fabrication : identité signée par GitHub, aucun secret, adresse d'une heure, plafond du mois | remplacée par ADR-0102 |
| [ADR-0099](ADR-0099-dessins-couleur-et-ouverture.md) | Site : dessins remis et coloriés, blanc et or, ouverture où le trait d'or du logo va souligner le titre | acceptée, sauf l'ouverture (ADR-0112) |
| [ADR-0100](ADR-0100-atelier-de-code.md) | Atelier de code : une IA pour le code, exemples cherchés sur Internet, sites codés dont chaque information vient d'un document, champs à compléter soi-même, palette rgb modifiable | acceptée |
| [ADR-0101](ADR-0101-partage-d-un-site-par-un-lien.md) | Partage d'un site par un lien : page chiffrée avant l'envoi, clé dans le lien seulement, ce qu'il révèle montré avant l'envoi, arrêt automatique avec les droits | acceptée |
| [ADR-0102](ADR-0102-stockage-supabase-et-installateur-github.md) | Stockage en ligne chez Supabase sans clé à garder (identité signée par Vercel), installateur Windows dans un dépôt public GitHub | acceptée |
| [ADR-0103](ADR-0103-calcul-refait-et-prouve.md) | Le calcul refait par le serveur et prouvé chiffre par chiffre, une réponse sans source le dit, une question posée compte une fois | acceptée |
| [ADR-0104](ADR-0104-agent-prepare-en-une-phrase.md) | Un agent préparé à partir d'une phrase : chaque question proposée montre le document qui en parle, ce qui manque est annoncé, rien n'est enregistré avant relecture | acceptée |
| [ADR-0105](ADR-0105-ia-hors-ligne-qui-s-arrete.md) | IA hors ligne : un moteur qui s'arrête est relancé, puis passe en mode prudent, retenu pour la suite | acceptée |
| [ADR-0106](ADR-0106-bibliotheque-publique-et-vos-documents.md) | Aucun espace ouvert d'office aux visiteurs de la démonstration, bibliothèque publique de 21 documents vérifiés par empreinte, et « Vos documents » à l'accueil avec la page de chaque réponse | acceptée |
| [ADR-0107](ADR-0107-un-nombre-vaut-par-sa-valeur.md) | Un nombre vaut par sa valeur, pas par son écriture : « 22.000 » du document prouve « 22 000 » de la réponse, et « 5 000 » n'est plus prouvé par « 10 000 » | acceptée |
| [ADR-0108](ADR-0108-bibliotheque-deja-calculee.md) | La bibliothèque publique est livrée déjà calculée ; passages encodés un par un ; boîte noire après un arrêt brutal du mode hébergé | acceptée |
| [ADR-0109](ADR-0109-image-essayee-avant-publication.md) | L'image hébergée démarre pour de bon, puis repart après un arrêt brutal, avant d'être publiée | acceptée |
| [ADR-0110](ADR-0110-question-qui-attend-ia-occupee.md) | IA occupée : la question attend et repart seule, avec un compte à rebours ; nombres en lettres lus par leur valeur ; un délai reste attaché à sa situation | acceptée |
| [ADR-0111](ADR-0111-site-sur-mesure-decrit-par-la-personne.md) | Site sur mesure : la personne décrit, l'IA écrit les textes, Ragoria construit la page ; 135 photos livrées, photos de la personne d'abord, retouche au doigt, contrôle avant ouverture, dossier complet | acceptée |
| [ADR-0112](ADR-0112-ouverture-une-encre-un-geste.md) | Ouverture : le nom est là, l'encre le remplit une fois, la page s'ouvre ; la même partout, progression réelle sous Windows | acceptée |
| [ADR-0113](ADR-0113-une-adresse-suffit.md) | Une adresse suffit : le logiciel est reconnu (Alfresco, M-Files, Nextcloud, services en ligne), seul ce qui manque est demandé ; connecteur Alfresco ; collègues confirmés ensemble | acceptée |
| [ADR-0114](ADR-0114-certificats-d-entreprise.md) | Certificats d'entreprise : autorités de Windows reprises au démarrage ; sinon le certificat est montré, puis lui seul est accepté ; lecture interrompue dite et reprise tout de suite | acceptée |
| [ADR-0115](ADR-0115-visite-de-l-administration.md) | Visite de l'administration : les vrais écrans avec une entreprise fictive, aucun appel au serveur, aucune modification ; refus venus du réseau dits comme tels | acceptée |
| [ADR-0116](ADR-0116-tableaux-des-pdf.md) | Tableaux des PDF : chaque nombre reste dans sa colonne, avec le seul modèle de mise en page de Docling (ONNX), sans Docling ni PyTorch ; la case qui prouve est surlignée | acceptée |
| [ADR-0117](ADR-0117-donnees-personnelles-masquees.md) | Données personnelles remplacées par des repères avant l'IA en ligne, remises dans la réponse ; rien n'est conservé ; actif par défaut, réglable | acceptée |
| [ADR-0118](ADR-0118-edition-du-microsoft-store.md) | Édition du Microsoft Store : paquet MSIX signé gratuitement par Microsoft, à côté de l'installateur ; données dans le dossier du paquet ; démarrage et mises à jour confiés à Windows | proposée |
| [ADR-0119](ADR-0119-mention-de-propriete.md) | Mention de propriété en tête de chaque fichier source, contrôlée par un test ; licence complétée ; le dépôt privé reste la vraie barrière | proposée |
| [ADR-0120](ADR-0120-lecture-des-sources-sans-perte.md) | Sources : coupures reprises, tâches longues protégées, mémoire de parcours Notion et Slack, serveurs hostiles bornés, droits retirés appliqués aussitôt | proposée |
| [ADR-0121](ADR-0121-lecture-fidele-des-documents.md) | Lecture fidèle des documents bureautiques (CSV français, suivi des modifications, champs, zones de texte, notes) ; LibreOffice, TIFF et EML ; relus une seule fois | proposée |
| [ADR-0122](ADR-0122-robustesse-de-l-usage.md) | Session partagée entre onglets, annuaire obligatoire partout, gardien de l'application Windows, fournisseur d'IA muet abandonné | proposée |
| [ADR-0123](ADR-0123-le-site-se-comprend-en-essayant.md) | Le site se comprend en essayant : un essai par métier sans inscription, des mots simples, la technique sur sa page, des parties communes écrites par un script | acceptée |
| [ADR-0124](ADR-0124-cette-page-est-elle-claire.md) | « Cette page est-elle claire ? » : réponse anonyme et phrase qui dit quoi corriger ; une image par métier quand on partage un lien | acceptée |
| [ADR-0125](ADR-0125-un-film-dessine-par-le-code.md) | Un film de 32 secondes, sans son, dessiné par le code avec l'exemple de l'essai ; chargé seulement si on le demande | acceptée |
| [ADR-0126](ADR-0126-le-site-n-execute-que-ses-scripts.md) | Le site n'exécute que ses propres scripts (empreintes calculées par l'outil) ; styles et scripts gardés un an par le navigateur | acceptée |
| [ADR-0127](ADR-0127-une-fiche-d-une-page-a-transmettre.md) | Une fiche A4 par métier, à imprimer ou à envoyer, fabriquée à partir des pages ; un code à scanner mène à l'essai | acceptée |
| [ADR-0128](ADR-0128-le-site-repond-aux-questions-sur-lui-meme.md) | Le site répond aux questions sur Ragoria et ouvre la phrase qui le dit ; réponses écrites d'avance, contrôlées par un test ; ce qui manque peut être envoyé | acceptée |
| [ADR-0129](ADR-0129-premiere-visite-un-document-deja-ouvert.md) | Première visite de l'application : un document déjà ouvert sur ses questions, et une phrase d'accueil qui dit quoi faire | proposée |
| [ADR-0130](ADR-0130-page-installer-dessinee.md) | Une page « Installer » où chaque écran est dessiné, avec le bouton à toucher ; elle reconnaît l'appareil et annonce la durée du téléchargement | acceptée |
| [ADR-0131](ADR-0131-premiers-pas-sans-obstacle.md) | Premiers pas : « lu » et non « indexé », une bulle après la première réponse à la place de la visite imposée, un premier téléchargement qui reprend seul | acceptée |
| [ADR-0132](ADR-0132-essayer-avec-son-propre-document.md) | Sous l'essai du site, un document à soi : lu dans le navigateur, jamais envoyé ; questions, dates, montants et délais avec leur page | acceptée |
| [ADR-0133](ADR-0133-la-vraie-page-et-sa-phrase.md) | Toucher une source montre la vraie page, la phrase surlignée, même sur un scan ; une image par page, dessinée par un programme à part | acceptée |
| [ADR-0134](ADR-0134-la-vraie-page-sur-le-site.md) | Sur le site, le PDF choisi s'ouvre en vraie page, phrase surlignée, dessinée dans le navigateur sans rien envoyer | acceptée |
| [ADR-0135](ADR-0135-assistant-et-service-client.md) | Un assistant sur le site, qui ne dit que ce que disent les pages ; une personne sous 24 heures, avec numéro, lien de suivi et page d'équipe | acceptée |
| [ADR-0136](ADR-0136-etat-des-postes-avec-accord.md) | L'état technique des postes, visible de l'équipe seulement avec l'accord du client, qui voit ce qui part et peut tout effacer | acceptée |
| [ADR-0137](ADR-0137-textes-legaux-et-achat.md) | Cinq textes légaux résumés phrase par phrase ; un achat avec accord daté, droit de changer d'avis, reçu, rappel et licence qui se retrouve | acceptée |
| [ADR-0138](ADR-0138-page-tarifs.md) | Le prix exact calculé sous les yeux, en francs CFA d'abord, et un devis demandé en une touche | acceptée |
| [ADR-0139](ADR-0139-dossi-assistante-et-conseil.md) | Dossi, l'assistante du site : dessinée, signalée comme IA, elle conseille en quatre questions, calcule le prix exact et prépare le devis | acceptée |
| [ADR-0140](ADR-0140-la-licence-garde-l-ia-en-ligne.md) | L'application présente sa licence à l'IA en ligne après l'essai ; jamais moins que l'essai ; un poste est une installation | acceptée |
| [ADR-0141](ADR-0141-mises-a-jour-sans-rien-perdre.md) | Une nouvelle version s'annonce avec ce qu'elle apporte, s'installe par-dessus sans poser de question, et chaque passage est essayé comme un client le vivra | acceptée |
| [ADR-0142](ADR-0142-relire-sans-perdre.md) | Un fichier mieux lu par une nouvelle version est relu tout seul, et répond pendant ce temps ; une relecture manquée ne retire rien | acceptée |
| [ADR-0143](ADR-0143-dossi-dans-l-application.md) | « Aide » dans le menu de chaque écran : Dossi répond avec les fiches rédigées, sans IA, et montre le vrai bouton | acceptée |
| [ADR-0144](ADR-0144-lire-sans-ralentir-l-ordinateur.md) | Pendant une lecture, Ragoria passe derrière les autres logiciels, et ne garde que la moitié des cœurs si quelqu'un se sert de l'ordinateur ; une question lui rend toute la place | acceptée |
| [ADR-0145](ADR-0145-repondre-avant-d-avoir-fini-de-lire.md) | Un document répond dès que ses mots sont lus, son sens vient ensuite ; une lecture coupée reprend à sa page ; ce qu'on vient de déposer passe devant | acceptée |
| [ADR-0146](ADR-0146-le-site-montre-la-version-telechargee.md) | Les images de l'application sur le site se refont d'une commande à chaque version, avec les papiers de l'essai | acceptée |
| [ADR-0147](ADR-0147-la-preuve-entiere-et-tout-de-suite.md) | Toutes les phrases d'une réponse sont prouvées, les sources numérotées dans l'ordre de lecture, la place des mots d'un scan gardée à la lecture | acceptée |
| [ADR-0148](ADR-0148-un-papier-dit-ce-qu-on-peut-lui-demander.md) | Un papier lu propose, sans IA, jusqu'à trois questions auxquelles il répond, avec la page ; l'IA reçoit d'abord le passage qui répond | acceptée |
| [ADR-0149](ADR-0149-une-copie-de-securite-que-l-on-sait-remettre.md) | La base en ligne tient dans un fichier fermé par une phrase écrite sur papier ; on l'ouvre pour le vérifier, et il remet ce qui manque | acceptée |
| [ADR-0150](ADR-0150-les-questions-du-visiteur-et-la-bonne-somme.md) | Sur le site, le document du visiteur propose ses questions, sans rien envoyer ; mêmes règles que l'application, recopiées ; une valeur n'appartient qu'au mot le plus proche |
| [ADR-0151](ADR-0151-sur-batterie-les-longues-lectures-attendent-le-courant.md) | Sur batterie, les documents courts se lisent et répondent ; l'étude du sens et les longs scans attendent le courant, l'écran le dit, la personne peut passer outre jusqu'à 20 % |

Modèle pour une nouvelle fiche : `ADR-XXXX-titre.md` avec les sections Contexte, Décision, Alternatives écartées, Conséquences.
