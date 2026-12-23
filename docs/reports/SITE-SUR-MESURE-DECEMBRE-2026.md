# Site sur mesure avec images — compte rendu

Date : 23 décembre 2026. Branche `claude/phase-9-assistant`. Fiche : ADR-0111.

Demande du porteur du projet : « Créer un site sur mesure avec image avec ragoria. Un site parfait avec tout ce qui doit etre
prevu pour un site ».

## Ce qui change

| Avant | Maintenant |
|---|---|
| Un site ne pouvait venir que de documents | La personne décrit son activité : un nom et un métier suffisent |
| Aucune image | 135 photos libres de droits livrées avec Ragoria, et les photos de la personne, placées en premier |
| Page codée en trois appels à l'IA, résultat inégal | Un appel pour les textes ; la page est construite par Ragoria, en cinq styles et neuf couleurs |
| Une page | Accueil, mentions légales, confidentialité, page d'erreur, icônes, image de partage, plan du site, marche à suivre |
| Un changement de couleur se faisait dans la palette, le reste par une nouvelle demande | Toucher un texte ou une photo le change ; style, couleur et coordonnées se règlent sans l'IA |
| Doutes listés à côté de l'aperçu | Onglet « Contrôle » : ce qui manque se remplit sur place, le reste est un conseil |

## Fichiers

- Moteur : `site_brief`, `site_styles`, `site_socle`, `site_page`, `site_redaction`, `site_finitions`, `site_controle`,
  `site_images`, `site_un_fichier`, `phototheque/`, `site_polices/` et `rag/tailored.py` dans `core/src/urag_core`.
- Interface de programmation : `routes/sites.py`, `livrables.py`, `routes/chat.py`, `routes/sharing.py`.
- Base : table `site_images`, migration 0038.
- Écrans : `site.ts`, `SiteForm`, `SitePhotos`, `SiteStudio`, `SiteNote`, et l'aperçu `ProductionPreview`.
- Préparation des photos : `tools/preparer_phototheque.py`.

## Essais exécutés

| Suite | Résultat |
|---|---|
| Python | 1 192 réussis, dont 277 d'intégration ; 25 ignorés (modèles ou services absents ici) |
| Interface, unitaires | 195 réussis |
| Parcours dans le navigateur | 88 réussis, dont 1 nouveau ; un ancien parcours visait un bouton dont le libellé n'était plus unique, il a été précisé |
| Schéma de la base | passé, avec l'isolement et les refus de `site_images` |
| Site, stockage, page de lecture (Node) | 54 réussis |
| Licences des dépendances | 106 contrôlées |

Le nouveau parcours remplit le formulaire sur un écran de téléphone, envoie une photo, retouche un titre et une photo, complète
une mention, télécharge le dossier, crée un lien et l'ouvre sur la vraie page de lecture.

## Anomalies trouvées et corrigées

| Constat | Correction |
|---|---|
| Une photo envoyée par la personne pouvait ne pas être reprise par l'IA | Toutes ses photos sont placées par programme |
| Une adresse « 12 rue… » justifiait « 12 personnes » dans un texte | Un horaire, une adresse ou un téléphone ne prouvent plus qu'eux-mêmes |
| La progression annonçait une recherche d'exemples sur Internet, qui n'a pas lieu pour un site décrit | Étape retirée |
| Sans le modèle local, un cabinet comptable recevait une photo de pelotes de laine : « création d'entreprise » rejoignait « loisirs créatifs » | Le métier compte double, un mot rare pèse plus, les mots passe-partout sont ignorés ; vérifié sur dix métiers |
| « 1 photos », « 0 grands titres » | Accords corrigés |
| Un nom accentué donnait un fichier « download » | Nom de dossier sans accent : `site-les-epis-d-akpakpa.zip` |
| Cette dernière correction cassait le téléchargement ; le parcours du navigateur l'a montré avant l'envoi | Corrigé, avec un essai |

## Essai réel, sur la démonstration

Un site a été demandé à l'IA en ligne pour un cabinet comptable fictif, avec le compte d'un visiteur. Il était prêt en cinq
secondes. Une demande de retouche en une phrase a pris le même temps. Le lien créé a été ouvert sans compte, sur ordinateur et
sur téléphone. Cet essai a montré ce que les modèles d'essai ne montrent pas :

| Constat | Correction |
|---|---|
| Le relais de l'hébergeur (Cloudflare) remplaçait le courriel par « [email protected] » dans la page téléchargée et dans l'aperçu | En-tête `no-transform`, prévu par sa documentation. Le dossier et le lien partagé n'étaient pas touchés |
| « Nous travaillons dans un bureau calme », « en temps réel » : l'IA décrivait un lieu et un service que personne n'avait donnés | Lieu, équipe, livraison, paiement et rendez-vous en ligne sont retirés s'ils ne viennent pas de la personne |
| Galerie « Notre environnement » faite de photos de la photothèque | Une galerie n'existe qu'avec des photos de la personne |
| L'IA explique des prestations dont la personne n'a donné que le nom | Le contrôle demande de les relire |
| Six prestations données, quatre montrées | Consigne ajoutée, puis vérification : une prestation oubliée par l'IA est nommée dans la section |
| Quatre cartes : trois, puis une seule | Deux rangées de deux |
| « Mets … au-dessus du titre » changeait aussi le titre de l'onglet | Consigne précisée |
| Deux ouvertures du lien sur une quarantaine sont restées sur l'écran d'attente ; le serveur, lui, a toujours répondu | Voir plus bas : la protection automatique de Vercel |

Le même site a été redemandé après ces corrections. Le courriel était intact, les six prestations présentes et la galerie
absente. Ce second essai a montré trois autres défauts, corrigés à leur tour :

| Constat | Correction |
|---|---|
| Une carte sans texte : sa seule phrase finissait par « et obtention des licences », donc elle était retirée en entier | Seule la fin inventée est retirée, si ce qui reste forme une phrase |
| « à jour chaque jour », « dans les délais » : une fréquence et un délai que personne n'avait donnés | Ces mots sont retirés, la phrase reste |
| Menu « offres, process, qui, venir » | Le titre de la section le remplace quand il est court |

Un troisième site a été créé, puis ses textes et deux photos ont été repris avec « Retoucher », sans IA. C'est lui que montre le
lien. Il a fait apparaître deux derniers défauts : la photo de volumes reliés proposée à un comptable montrait des romans
(« Dostoïevski » se lit au dos), et « dans les délais légaux » perdait seulement ses trois premiers mots. Les mots du catalogue
et la règle ont été corrigés.

L'écran d'attente sans fin a une cause : `lecteur.js` a reçu un refus (403) de la protection automatique de Vercel, sans
doute à cause des dizaines d'ouvertures faites par un robot depuis la même adresse. Depuis une autre adresse, le fichier répondait normalement. La page se
recharge maintenant seule, deux fois au plus, puis propose « Réessayer ».

Quatrième essai le 23 décembre au soir, sur la démonstration à jour (a808b4b), avec la même demande : site rendu en 4,2 s, les six
prestations nommées et décrites, aucun lieu, matériel ni délai inventé, menu « Prestations, Comment ça se passe, Contact »,
courriel intact, 27 fichiers. Aucune retouche n'a été nécessaire.

L'écran Paramètres a été corrigé au passage. Trois réglages changés d'affilée partaient en même temps, et un ancien réglage
pouvait arriver en dernier. Ils partent maintenant un par un, et le dernier part même si la personne quitte la page.

Un lien partagé depuis un compte de visiteur de la démonstration se ferme avec ce compte, au bout de 7 jours, alors que la
fenêtre de partage propose une durée plus longue. Ce point reste à traiter.

## Ce qui n'est pas prouvé

- Les obligations légales de chaque pays : la page « Mentions légales » est un cadre à relire.
- Le formulaire de contact dépend de la messagerie du visiteur ; un ordinateur sans messagerie réglée ne prépare rien. Le
  téléphone et l'adresse restent affichés.
- Un site de plusieurs pages de contenu n'est pas prévu dans cette version.

## Décisions

ADR-0111. Aucune image fabriquée par une IA, aucune banque d'images en ligne, aucun service extérieur dans le site produit.
