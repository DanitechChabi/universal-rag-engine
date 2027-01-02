# Le premier jour : répondre avant d'avoir fini de lire — compte rendu, 2 janvier 2027

Décisions : [ADR-0144](../DECISIONS/ADR-0144-lire-sans-ralentir-l-ordinateur.md) et
[ADR-0145](../DECISIONS/ADR-0145-repondre-avant-d-avoir-fini-de-lire.md). Version : 0.5.0.

Parti de mesures faites sur un vrai Windows : combien de temps une personne attend-elle sa première réponse, que devient son ordinateur
pendant ce temps, et que se passe-t-il quand le courant coupe ?

## 1. Fonctions réalisées

| Fonction | Où |
|---|---|
| Un document répond dès que ses mots sont lus ; son sens se calcule ensuite | `core/…/ingestion`, tâche `understand_document` |
| Une lecture coupée reprend à sa page : chaque page scannée reconnue est gardée aussitôt | table `page_readings` (migration 0044), `ingestion/rythme.py` |
| Cinq coupures de courant ne font plus déclarer un fichier « abîmé », tant que la lecture avance | `core/…/jobs` |
| Ce qu'une personne vient de déposer passe devant, même au milieu d'un long scan | priorités nommées, `urag_worker.Pace` |
| Les longs scans passent après les documents tapés | `Later`, à l'ouverture du fichier |
| La part lue d'un long document s'affiche, puis « Vous pouvez demander » | `components/Indexing.tsx`, « Mes documents », document joint |
| Une question sans réponse pendant ce temps le dit, et propose de reprendre les mots du document | `rag`, `pages/Assistant.tsx` |
| Moitié des cœurs tant que quelqu'un se sert de l'ordinateur | `services/desktop/…/discretion.py` |
| Fiche d'aide « Poser une question pendant que Ragoria lit » ; sur le site, « Et si le courant coupe ? » | `help.ts`, `site/questions-{fr,en}.js`, page Installer |

Touche propre à Ragoria : la personne n'attend pas une barre de progression, elle est invitée à demander, et Ragoria dit quand une
réponse pourrait encore s'enrichir.

## 2. Essais

| Essai | Résultat |
|---|---|
| `tests/integration/test_premier_jour.py` : mots avant le sens, dépôt qui passe devant, scan interrompu puis repris, coupures répétées, même page qui fait échouer, fermeture, fichier modifié ou retiré pendant la lecture, droits retirés ou document remplacé pendant le calcul, page envoyée en ligne tracée | 20 réussis |
| `services/desktop/tests/test_discretion.py` : la personne part, revient, pose une question | 20 réussis |
| `Indexing.test.tsx`, `premier-jour.spec.ts` (Chromium) | réussis |
| Application de bureau imitée ici : arrêt brutal au milieu d'un registre de seize pages | cinq pages n'ont pas été relues ; la dernière répond |
| Même application : fermeture au milieu d'un scan de douze pages | fermée en 10 secondes, sept pages gardées, reprise aussitôt |
| Cent pages tapées, ici | première réponse après 3 secondes |
| Toute la suite, sur la construction publiée | 1 519 essais Python, 339 de l'interface, 114 parcours dans Chromium |
| Vrai Windows | voir la section 4 |

## 3. Anomalies trouvées et corrigées pendant le travail

- **Un long document pouvait ne jamais être lu** là où le courant coupe souvent : recommencé à chaque fois, puis déclaré abîmé.
- **Un document joint échouait après trois minutes**, alors que sa lecture continuait.
- **À la réouverture**, un document interrompu attendait jusqu'à dix minutes avant d'être repris.
- **Le bilan « Lecture terminée » pouvait rester affiché** si une nouvelle arrivait pendant ses quatre secondes.
- **Une page partie chez l'IA de vision n'était pas tracée** si la lecture échouait ensuite.
- **Un droit changé pendant le calcul** pouvait ne pas atteindre tous les passages de l'index. La base les refusait déjà à la recherche.
- **F1 ne faisait rien** si l'on appuyait dans l'instant où l'écran s'affichait.
- **Une deuxième barre de défilement sur l'accueil**, sous Windows : des mots réservés aux lecteurs d'écran, au bas d'une longue liste.

## 4. Vrai Windows

Construction `53287120394` (commit `b110b2f`), entièrement verte. Ordinateur d'essai à quatre cœurs.

| Ce qui a été vécu | Résultat |
|---|---|
| La journée : dossiers, clé USB, sauvegarde, IA sans Internet, arrêt brutal au milieu d'un registre scanné | 30 vérifications sur 30 ; sept pages sur seize n'ont pas été relues |
| Cent pages tapées | elles répondent après 4 secondes, et sont étudiées en une minute |
| Vingt pages scannées | 19 pages par minute ; les premières répondent sans attendre les autres |
| Un autre logiciel, pendant une lecture, quand quelqu'un se sert de l'ordinateur | il garde 98 % de sa vitesse (23 % avant) ; Ragoria ne prend que deux cœurs |
| Le même, sans personne devant | Ragoria prend les quatre cœurs et lit deux fois plus vite |

La construction précédente avait échoué, et c'est l'essai qui était en cause : son registre de huit pages était lu avant la coupure. Il en
compte seize, plus denses.

## 5. Limites connues

- Pendant l'étude, une question posée avec d'autres mots que ceux du document peut ne pas le trouver. Ragoria le signale.
- Les pages tapées ne sont pas gardées une à une : un très long PDF plein de tableaux, interrompu, est relu. Cela prend quelques minutes.
- Sur batterie, rien ne change encore : à étudier.

## 6. Suite

- Publication de la 0.5.0, accordée par le porteur du projet le 2 janvier 2027.
