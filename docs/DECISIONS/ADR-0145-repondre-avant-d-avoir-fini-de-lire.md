# ADR-0145 — Répondre avant d'avoir fini de lire, et ne rien refaire après un arrêt

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0003 (file de tâches), 0108 (bibliothèque déjà calculée), 0120 (sources sans perte), 0142 (relire sans perdre), 0144

## Contexte

Le premier jour d'un client a été mesuré sur un vrai Windows : cent pages tapées demandaient de deux à trois minutes avant de répondre,
et mille pages scannées une heure et demie. En suivant une personne pendant ce temps, quatre défauts sont apparus.

1. **Un document ne répondait qu'une fois étudié.** Lire le texte de vingt pages prend moins d'une seconde ; calculer le sens de ses
   passages, plus de vingt. Tout le dossier attendait ce calcul, document après document.
2. **Une coupure de courant faisait tout recommencer.** Un registre scanné de trois cents pages demande une demi-heure. Interrompu à la
   290e, il repartait de la première. Après cinq interruptions, Ragoria le déclarait « peut-être abîmé » et ne le lisait plus. Là où le
   courant coupe chaque jour, un long document pouvait donc ne jamais être lu.
3. **Un document joint à une question attendait derrière tout le dossier**, et l'écran annonçait un échec au bout de trois minutes.
4. **Rien ne bougeait à l'écran** pendant la lecture d'un long document : ni page, ni pourcentage.

## Décision

1. **La lecture se fait en deux temps.** Les mots d'abord : le document répond aussitôt, par la recherche plein texte et les références
   exactes. Le sens de chaque passage ensuite, quand plus aucun document n'attend ses mots. Chaque document en porte la suite dans la
   même écriture que sa lecture : elle ne peut pas être oubliée.
2. **Un document tout juste lu n'est pas désavantagé.** Il n'est trouvé que par ses mots : leur rang compte pour les deux recherches.
   Joint à une question dont aucun mot n'est dans le document (« de quoi parle-t-il ? »), il donne son début, puis des passages pris
   régulièrement jusqu'à la fin.
3. **Ce qui est lu est gardé.** Chaque page scannée reconnue est écrite aussitôt (table `page_readings`), puis effacée quand le document
   est lu. Après une coupure, une fermeture ou une panne, la lecture reprend à la page suivante. Le sens se calcule par tranches de seize
   passages, gardées une à une.
4. **Cinq arrêts ne veulent plus dire « abîmé », sauf au même endroit.** Un essai qui a fait avancer la lecture ne compte pas comme un échec.
5. **Ce qu'une personne vient de déposer passe devant**, même au milieu d'un long scan : celui-ci s'écarte entre deux pages et reprend
   ensuite. Il avance toujours d'une page au moins, pour finir quoi qu'il arrive.
6. **Les longs scans passent après les documents tapés.** À l'ouverture, un fichier qui demande au moins trois pages de reconnaissance laisse
   passer les autres. Un fichier d'un service en ligne n'est pas concerné : il faudrait le télécharger deux fois.
7. **L'écran le dit.** La part lue d'un long document s'affiche ; puis « Vous pouvez demander », avec le nombre de documents encore à
   étudier. Une question restée sans réponse pendant ce temps le signale, et propose de reprendre les mots du document.
8. **Rien n'attend à la réouverture.** L'application Windows est seule sur sa base : une tâche « en cours » à l'ouverture ne l'est plus, et
   repart tout de suite, sans attendre dix minutes.

## Sécurité

- Les pages gardées suivent le document : isolées par organisation (RLS), effacées avec lui, et au plus tard après trente jours.
- Les droits sont relus avant chaque tranche, puis une dernière fois en attendant la fin d'un changement en cours. Un droit retiré pendant
  le calcul vaut pour tous les passages. La recherche les revérifie de toute façon dans la base.
- Une page envoyée à l'IA de vision en ligne est tracée même si la lecture s'arrête ensuite. Ce n'était pas le cas.
- Un document exclu ou retiré pendant sa lecture n'est pas lu jusqu'au bout.

## Alternatives écartées

- **Un modèle plus petit pour aller plus vite** : la qualité des réponses n'a été mesurée qu'avec BGE-M3 (ADR-0018), et tout ce qui est
  déjà lu serait à étudier de nouveau.
- **Attendre la fin en montrant une barre** : honnête, mais la personne referme l'application avant d'avoir posé une question.
- **Un deuxième travailleur pour les documents pressés** : deux lectures à la fois sur un petit ordinateur, et pdfium n'accepte qu'un fil.
- **Garder les pages dans un fichier à côté** : une écriture coupée l'abîme ; la base, elle, est faite pour cela, et la sauvegarde la suit.
- **Interrompre aussi pour les passages réguliers dans les sources** : ils peuvent attendre la fin d'un document.

## Conséquences

- Une nouvelle sorte de tâche, `understand_document`. Les priorités de la file sont nommées dans `urag_core/jobs`.
- `GET /indexing` donne `refining`, `GET /me/documents` donne `progress` et `refining`, l'API publique donne `refining` par document.
- Le temps total ne change pas ; ce qui change est le moment où la personne obtient sa première réponse.
- La construction Windows coupe l'application au milieu d'un registre scanné, la rouvre et vérifie que la lecture reprend à sa page. Elle
  mesure le temps avant la première réponse et le temps de l'étude complète (`tools/desktop_smoke.py`, `tools/mesurer_lecture.py`).
