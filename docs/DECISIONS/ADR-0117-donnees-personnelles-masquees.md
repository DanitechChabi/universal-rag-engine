# ADR-0117 — Données personnelles masquées avant l'IA en ligne, remises dans la réponse

- Statut : acceptée
- Date : 25 décembre 2026
- Demandée par le porteur du projet (« Vas y »)
- Complète : ADR-0035 (IA en ligne active par défaut), 0056 (recherche web), 0094 (IA de cet ordinateur)

## Contexte

L'IA en ligne est active par défaut. Chaque question lui envoie des extraits de documents : contrats, listes du personnel, courriers.
L'avis affiché le dit, mais une organisation peut refuser que les noms, téléphones ou comptes de ses agents sortent. Elle devait alors
renoncer à l'IA en ligne.

## Décision

1. **Avant chaque envoi à une IA en ligne, Ragoria remplace les données personnelles par des repères** : `PERSONNE_1`, `TELEPHONE_1`,
   `COMPTE_1`. Sont concernés les noms de personnes, adresses électroniques, téléphones, comptes et cartes bancaires, numéros
   d'identité, dates de naissance, adresses postales et les mots choisis par l'organisation.
2. **La vraie valeur est remise dans la réponse au fil de l'écriture**, sur le serveur de l'organisation. La personne lit une réponse
   normale. Les sources, les calculs et les fichiers produits portent les vraies valeurs.
3. **Actif par défaut, réglable** (Administration → Intelligence artificielle → Données personnelles). Une IA locale reçoit le texte
   tel quel : rien ne sort.
4. **Le reste est laissé en clair** : montants, dates, année de naissance, lieux, lois, institutions. L'IA en a besoin pour répondre.
5. **La reconnaissance se fait sur place, par règles**, sans modèle ni service : formes vérifiées (clé d'un IBAN, d'une carte),
   civilités, titres de colonnes, prénoms de l'Insee, annuaire de l'organisation. Moins d'un dixième de seconde par question.
6. **Rien n'est conservé** : ni les valeurs, ni la correspondance. La conversation et le journal gardent des nombres (« 2 personnes »).
7. **Une question de culture générale garde son sujet.** « Qui est Victor Hugo ? » part telle quelle si la question ne contient aucune
   autre donnée personnelle et si le nom n'est pas dans l'annuaire. Une recherche web garde aussi le nom tapé par la personne ; les
   coordonnées, numéros et mots confidentiels en sont retirés.

Les touches propres à Ragoria :

- **les numéros suivent l'ordre alphabétique des noms.** L'IA peut classer une liste de personnes sans en connaître aucune ;
- **la ligne sous la réponse** dit ce qui a été caché, et montre quel repère remplaçait quoi ;
- **« Voir ce que l'IA recevrait »** : l'administrateur colle un passage et voit le texte masqué, sans rien envoyer.

## Mesure

| Essai | Résultat |
|---|---|
| 12 678 phrases françaises (WikiNEuRal), 5 490 noms complets | 97,3 % masqués |
| Noms d'un seul mot, sans aucun indice autour | 7 % masqués |
| 21 documents de la bibliothèque, 2,9 millions de caractères | 2,3 s ; presque uniquement de vraies personnes, une douzaine d'erreurs ; texte remis à l'identique |
| Six questions posées à l'IA en ligne sur des documents fictifs, avec et sans masquage | mêmes faits, mêmes montants ; le classement alphabétique est juste une fois les numéros de même longueur |

Les règles ont été réglées en regardant les erreurs de ce même jeu : le résultat sur des textes nouveaux peut être un peu plus bas.

## Alternatives écartées

- **Presidio, GLiNER** : bonnes bibliothèques, mais un modèle de plus à charger, PyTorch ou plusieurs secondes par question sur un
  ordinateur ordinaire.
- **Demander à l'IA en ligne de masquer** : elle aurait déjà tout lu.
- **Remplacer par de faux noms** : une réponse qui oublierait d'en remettre un serait fausse sans que personne le voie. Un repère
  oublié se voit.

## Limites, dites à l'écran

- Un nom écrit seul, sans civilité, prénom connu, colonne « Nom » ni annuaire, peut passer (« Contrat Dossou.pdf »). L'administrateur
  l'ajoute aux mots à cacher.
- Une image ou un enregistrement envoyé à une IA en ligne pour être lu ne peut pas être masqué.
- L'IA ne connaît plus les prénoms : elle ne peut pas répondre sur les initiales, ni accorder au bon genre sans civilité.
- Ce masquage réduit ce qui sort ; il ne rend pas un document anonyme. Un poste et un lieu peuvent suffire à reconnaître quelqu'un.
