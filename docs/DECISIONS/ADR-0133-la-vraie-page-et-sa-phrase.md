# ADR-0133 — La vraie page du document, la phrase surlignée

- Statut : acceptée ; point 4 révisé par l'ADR-0147 (la place des mots d'un scan est gardée à la lecture)
- Date : 1er janvier 2027
- Complète : ADR-0097 (surligneur de preuve), 0116 (place des mots d'un PDF), 0017 et 0074 (lecture des scans), 0131 (premiers pas)

## Contexte

Le site promet : « Ragoria répond et ouvre la page où c'est écrit ». Dans l'application, toucher une source montrait un extrait de
texte, puis « Ouvrir le document ». Ce lien ne tenait la promesse que dans certains cas :

- **Safari** ouvre un PDF à sa première page, pas à celle demandée ;
- **l'application Android** n'affiche pas les PDF : il fallait télécharger le fichier entier, puis l'ouvrir ailleurs ;
- **un scan mal lu** donnait un extrait plein de fautes (« travail exécuts », « catégoris »), alors que la page est nette.

Une personne qui découvre Ragoria ne croit pas un extrait de texte. Elle croit sa page, celle qu'elle a déjà eue en main.

## Décision

1. **Toucher une source montre la vraie page**, ouverte à l'endroit de la phrase, surlignée : « C'est écrit ici, page 2 ». Toucher la
   page l'agrandit ; on passe aux pages voisines avec les flèches. L'extrait reste dessous, et « Ouvrir le document » aussi.
2. **Le serveur envoie l'image de la page demandée, et la place de chaque mot** : 20 à 120 Ko, au lieu du fichier entier.
   `GET /documents/{id}/pages/{n}` ; mêmes droits que l'ouverture, revérifiés ; rien n'est gardé ; le journal note « Page affichée ».
3. **L'interface retrouve la phrase** parmi les mots de la page, lettres et chiffres seulement : ni accents, ni espaces, ni césures. Un
   en-tête ou une colonne peut la couper. Si elle n'y est pas, la page se montre sans surlignage : une fausse preuve serait pire.
4. **Une page scannée s'affiche d'abord, puis Ragoria la relit** pour y trouver la phrase (`/pages/{n}/words`). La relecture se fait
   sur la machine, au moment où quelqu'un regarde, avec le moteur de la première lecture. Aucun document déjà lu n'est à relire.
5. **Dessiner et relire se font dans un programme à part** : pdfium n'accepte qu'un fil à la fois et les traitements l'occupent déjà ;
   un fichier piégé arrête ce programme-là, pas Ragoria. Il ne reçoit aucun secret, s'arrête au bout de 20 ou 45 secondes, et sa
   mémoire est bornée sous Linux. Deux dessins et une relecture à la fois, dix demandes en tout : les questions passent avant.
6. **« Lire »**, dans « Vos documents », ouvre les PDF et les images dans le même lecteur, page à page, sans téléchargement.
7. **Sur un téléphone**, la phrase tient en entier dans la largeur de l'écran. Si « Économiser les données » est activé, la page attend
   d'être demandée.

## Mesures

| Mesure | Résultat |
|---|---|
| 888 phrases tirées de 20 textes officiels (OHADA, codes du Bénin, UMOA, ANSSI…) | 887 retrouvées, 875 au signe près |
| 365 phrases d'un autre document, cherchées à tort | aucune surlignée |
| Les mêmes phrases, sans regarder aussi la page d'avant | 788 retrouvées : un extrait reprend la fin de la page précédente |
| Page dessinée, programme à part compris | 0,1 à 0,35 s, 57 Mo de mémoire |
| Page scannée relue par Tesseract (serveur) | 2 à 3,4 s, 150 Mo ; 7 phrases sur 7 |
| Page scannée relue par RapidOCR (Windows) | 3,6 à 5,6 s, 600 Mo ; 7 phrases sur 7 |

RapidOCR n'est chargé que si 900 Mo sont libres. Sinon la page se montre sans surlignage, et l'écran le dit.

## Alternatives écartées

- **Un lecteur de PDF dans l'interface (pdf.js)** : 1,8 Mo à charger et le fichier entier à télécharger pour voir une page.
- **Garder les images des pages** : des copies des documents hors de leur source, contraires à la règle de Ragoria.
- **Garder la place des mots des scans à la lecture** : tous les scans déjà lus seraient à relire, pour quelques pages regardées.
- **Envoyer la phrase au serveur pour qu'il la surligne** : elle figurerait dans une adresse, donc dans des journaux.

## Conséquences

- Chaque citation porte `page_image` : vrai pour une page de PDF ou d'image. Un Word, un Excel ou une diapositive gardent l'extrait seul.
- Le document a pu changer depuis la réponse : la page montrée est celle d'aujourd'hui. Sans la phrase, rien n'est surligné.
- Une comparaison de versions ne montre pas la page : l'ancien fichier n'est plus à sa source.
- Le programme à part n'est pas une prison : il tourne avec le même compte que Ragoria. Il limite les pannes et l'exposition des
  secrets, il ne remplace pas les mises à jour de pdfium.
- L'essai sous Windows (`tools/desktop_smoke.py`) dessine une page avec l'interpréteur livré dans l'installateur.
