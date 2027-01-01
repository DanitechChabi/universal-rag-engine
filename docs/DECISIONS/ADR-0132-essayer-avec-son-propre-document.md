# ADR-0132 — Essayer avec son propre document, sans rien envoyer

- Statut : acceptée
- Date : 1er janvier 2027
- Demandée par le porteur du projet : « chercher de nouveaux moyens d'améliorer l'efficacité, la compréhension du site »
- Complète : ADR-0123 (le site se comprend en essayant), 0128 (le site répond aux questions), 0130 (page « Installer »)

## Contexte

L'essai du haut de page montre Ragoria sur trois documents fictifs. La question suivante d'un visiteur est « et avec les miens ? ».
Pour y répondre, il fallait remplir un formulaire, puis envoyer un document sur un serveur. Beaucoup de gens s'arrêtent là, et ils
ont raison d'hésiter : ils n'envoient pas un bail ou un dossier du personnel à un site qu'ils viennent de découvrir.

## Décision

1. **Sous l'essai, « Et avec un document à vous ? ».** On choisit un PDF, un Word ou un texte. La même carte s'ouvre : votre document,
   votre question, ce qui y est écrit, la page avec le passage surligné. Sur l'accueil et sur les six pages de métier, dans les deux
   langues.
2. **Le document ne quitte pas l'appareil.** Le navigateur le lit lui-même. Aucune adresse n'est appelée après le chargement du
   lecteur, et la page propose de le vérifier : « coupez internet, vos questions marchent encore ».
3. **Un bouton avant une question.** « Les dates 11 », « Les montants 32 », « Les délais 1 » : toucher l'un d'eux donne la liste, avec
   la page de chaque valeur. Les titres du document (« Loyer », « Résiliation ») se touchent aussi. Personne ne reste devant une zone
   vide.
4. **Ce que la page ne sait pas faire est dit.** Elle cherche des mots ; elle ne rédige pas, ne résume pas et ne lit pas les scans.
   Dans ces cas, elle le dit en une phrase et montre la démo, qui le fait. Un mot absent est nommé : « dinosaure » n'est pas dans le
   document.
5. **Un lecteur chargé à la demande.** pdf.js, de Mozilla (Apache-2.0), 550 Ko compressés, servi par notre site et demandé quand on
   touche « Choisir un fichier » : il arrive pendant que la personne cherche son document. Qui ne touche rien ne télécharge rien.

La touche propre à Ragoria : un sigle se retrouve par ses initiales. « SMIG » mène à « salaire minimum interprofessionnel garanti »
dans un décret qui n'écrit jamais le sigle.

## Ce que valent les réponses

Mesuré sur de vrais documents et sur des documents écrits pour l'essai. « Dans les trois » : la bonne réponse est l'un des trois
passages montrés.

| Jeu | Questions | Premier passage | Dans les trois |
|---|---|---|---|
| Bail, contrat de travail, procès-verbal (mise au point) | 26 | 24 | 26 |
| Courrier, facture, règlement, lettre et note en anglais (jeu neuf, première mesure) | 35 | 26 | 29 |
| Le même, après trois corrections tirées de cette mesure | 35 | 30 | 32 |
| Documents de l'essai, en français | 77 | 57 | 66 |
| Documents de l'essai, en anglais | 77 | 56 | 65 |
| Lois et codes de 2 à 234 pages (Bénin, OHADA, BCEAO) | 44 | 28 | 39 |

La première mesure du jeu neuf est celle qui dit ce qu'un visiteur peut attendre : trois questions sur quatre du premier coup. Les
questions de l'essai comprennent les demandes de résumé, que la page renvoie vers la démo.

## Alternatives écartées

- **Envoyer le document à l'IA en ligne** : la réponse serait rédigée, mais le document partirait, et chaque visiteur coûterait.
- **Un modèle d'IA dans le navigateur** : de 20 à 100 Mo à télécharger sur un téléphone, pour des réponses peu sûres en français.
- **Lire les scans sur place** : un moteur de lecture d'images pèse plusieurs Mo et prend des minutes sur un téléphone.
- **Ne rien faire de plus que la démo** : c'est l'étape où les gens renoncent.

## Conséquences

- `site/votre.js` n'a le droit d'appeler aucune adresse : `site/tests/votre.test.mjs` refuse `fetch`, `sendBeacon` et les autres, et
  compare les deux fichiers de Mozilla à leur empreinte.
- Changer de version de pdf.js : deux fichiers dans `site/lib/`, leurs noms dans `tools/site/gabarit.mjs`, leurs empreintes dans l'essai.
- Un navigateur trop ancien reçoit une phrase qui le lui dit. Essais faits dans Chrome et dans WebKit, le moteur de Safari, sur
  ordinateur et au format d'un téléphone (`tools/site/safari.py`) : PDF, Word et texte lus, scan, photo, PDF protégé et fichier abîmé
  refusés avec la bonne phrase. Firefox n'était pas disponible dans l'environnement d'essai.
