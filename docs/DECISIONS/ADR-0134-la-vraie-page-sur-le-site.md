# ADR-0134 — Sur le site aussi, la vraie page du document choisi

- Statut : acceptée
- Date : 1er janvier 2027
- Complète : ADR-0132 (essayer avec son propre document), 0133 (la vraie page dans l'application)

## Contexte

« Et avec un document à vous ? » répondait avec le **texte** de la page : juste, mais une personne n'y reconnaissait pas son
document. Un décret scanné, avec sa signature et ses tampons, devenait une suite de paragraphes. Or c'est le moment où l'on comprend
Ragoria, ou pas : « c'est mon document, et c'est bien écrit là ».

## Décision

1. **Un PDF s'ouvre en vraie page**, dessinée dans le navigateur par pdf.js, déjà chargé pour lire le fichier. La phrase trouvée est
   surlignée à sa place. Dès que le document est choisi, sa première page s'affiche : on le reconnaît avant même de poser une question.
2. **Rien ne part, toujours** : le document reste ouvert dans l'appareil, aucune adresse n'est appelée. Les questions marchent encore
   sans internet.
3. **Une preuve douteuse n'est pas montrée.** La page n'apparaît que si la phrase y est retrouvée, et s'il y a bien de l'encre sous le
   surligneur : une image ou une police que le navigateur n'a pas su dessiner laisse un blanc. Sinon, le texte de la page la remplace.
4. **Deux décodeurs d'images** rejoignent pdf.js (`site/lib/pdfjs-6.5.438/`, tels que publiés, empreintes vérifiées par un essai) :
   JBIG2 et fax d'un côté, JPEG 2000 de l'autre. Le Code du travail du Bénin et l'Acte uniforme sur le recouvrement sont faits de ces
   images : sans eux, leurs pages seraient blanches. Ils ne se chargent que pour un document qui en contient (132 et 338 Ko).
   Leur version JavaScript a été choisie : la version WebAssembly obligerait à assouplir la politique de sécurité du site.
5. **Sur un téléphone**, la fenêtre va au texte sans les marges, et la phrase y est entière. « Agrandir la page » grossit les lettres ;
   « Voir le texte seul » rend le texte, lisible par un lecteur d'écran.
6. **Sur un ordinateur**, la question reste sous les yeux pendant qu'on descend dans la page.
7. **La recherche connaît le plan du texte** : sous « LIVRE 3, LA SOCIETE A RESPONSABILITE LIMITEE », chaque article parle de cette
   société sans la nommer. « Au moins » vaut « minimum ».

## Mesures

| Mesure | Résultat |
|---|---|
| 1299 phrases tirées de 20 textes officiels | 1297 retrouvées sur leur page |
| Ce que pdfium, un autre moteur, lit sous le surligneur | 1262 fois la phrase au signe près ; écart moyen de 0,2 signe |
| Page dessinée, document de texte | 0,1 à 0,25 s |
| Page dessinée, scan officiel, décodeur compris | 0,9 s |
| 44 questions posées à 11 textes officiels | bonne réponse en premier : 30 (28 avant) ; parmi les trois : 40 (39 avant) |

Les 21 phrases mal couvertes viennent de scans penchés, où la ligne reconnue et la ligne imprimée ne se superposent pas.

## Alternatives écartées

- **Envoyer la page au serveur pour la dessiner** : le document quitterait l'appareil. C'est la promesse de cette partie du site.
- **Toujours montrer la page, même sans la phrase** : une page ouverte au mauvais endroit ferait douter de tout le reste.
- **WebAssembly** : plus rapide, mais il faudrait `wasm-unsafe-eval` dans la politique de sécurité de tout le site.
- **Lire aussi les scans sans texte** : il faudrait charger un moteur de lecture de plusieurs mégaoctets. Ragoria le fait ; le site le dit.

## Conséquences

- Un document choisi reste en mémoire tant qu'il est affiché ; en choisir un autre rend cette mémoire.
- Le changement de version de pdf.js touche quatre fichiers, et un dossier au nom de la version.
- `tools/site/safari.py` choisit un PDF, pose une question, et vérifie qu'il y a de l'encre sous le surligneur dans WebKit.
