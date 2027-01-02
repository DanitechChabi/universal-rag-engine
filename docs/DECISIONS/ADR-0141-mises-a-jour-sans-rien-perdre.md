# ADR-0141 — Une nouvelle version s'annonce, s'installe par-dessus et ne perd rien

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0033 (application Windows), 0102 (dépôt public de téléchargement), 0118 (Microsoft Store)

## Contexte

En préparant la 0.5.0, trois défauts sont apparus dans la façon dont un client passe d'une version à la suivante.

1. **Personne n'était prévenu.** Les mises à jour automatiques attendent des clés de signature que l'éditeur n'a pas encore créées. Le
   menu « Rechercher des mises à jour » répondait « pas activées pour cette édition ». Un client gardait donc sa version, et ses défauts.
2. **L'installateur conseillait de désinstaller d'abord**, puis montrait une case « Supprimer les données de l'application ». Un clic de
   trop, et tout ce que Ragoria avait lu était perdu.
3. **Il copiait ses fichiers sans attendre.** Ragoria reste ouvert près de l'horloge ; sa fenêtre se ferme d'un coup, mais sa base et sa
   recherche mettent quelques secondes à s'arrêter. Le résultat pouvait être un mélange de deux versions.

Un quatrième défaut, plus ancien, est lié : l'interface changeait d'adresse locale à chaque ouverture, et la fenêtre range les choix de la
personne sous cette adresse. Le thème, le menu replié, la visite déjà vue étaient oubliés chaque jour.

## Décision

1. **Une fois par jour, l'application Windows demande au site le numéro de la dernière version.** La demande ne dit rien de
   l'installation : ni numéro, ni identifiant, ni jeton. La réponse est un numéro, une taille et quelques phrases, montrées comme du texte.
   L'adresse du fichier n'est jamais reprise de la réponse : elle est reconstruite dans l'application, vers le dépôt public.
2. **L'annonce dit ce que la version apporte** avant de proposer de télécharger, puis les trois gestes à faire. « Plus tard » laisse une
   semaine de calme. Le réglage se coupe dans Paramètres, Cet ordinateur ; `URAG_UPDATE_SITE` vide l'éteint pour tout le poste.
3. **Après la mise à jour, chacun lit une fois ce qui a changé** ; ce qui ne concerne que l'administrateur n'est dit qu'à lui. Une
   installation neuve n'affiche rien. Les phrases vivent dans `core/src/urag_core/nouveautes.json` : sans elles, une version n'est pas publiée.
4. **L'installateur remplace sur place, sans poser de question** : une page d'accueil qui dit d'où l'on part et où l'on va, l'avancement,
   et Ragoria se rouvre. Aucune page ne propose plus d'effacer quoi que ce soit. Un installateur plus ancien que la version en place refuse,
   et dit pourquoi.
5. **Il attend que tout soit arrêté** avant de copier : tant qu'un programme de Ragoria tourne, son fichier refuse l'écriture. Au bout
   d'une minute, Windows ferme ceux qui le retiennent, et eux seuls.
6. **La même adresse locale d'une ouverture à l'autre**, gardée dans le dossier des données. Prise par un autre logiciel, une nouvelle est
   tirée, et gardée à son tour.
7. **Chaque nouvelle version est essayée comme un client la vivra** : la construction Windows installe la version en ligne, lui fait lire
   un dossier, l'ouvre, puis passe à la nouvelle avec les vrais boutons de l'installateur. Elle vérifie que la base a suivi, qu'une copie a
   été faite avant, que chaque fichier est celui de la nouvelle version, et que chaque papier répond toujours (ADR-0142).
8. **La fenêtre tient dans l'écran, et reste cachée quand elle doit l'être.** Prévue en 1280 × 820, elle passait sous la barre des tâches
   d'un portable courant (1366 × 768, ou un écran plus grand agrandi à 150 %) : elle le remplit alors. Lancé avec Windows, Ragoria
   s'affichait si la fenêtre était ouverte au dernier arrêt ; il reste près de l'horloge. L'essai Windows vérifie les deux.

## Alternatives écartées

- **Télécharger et lancer l'installateur depuis Ragoria** : plus court d'un geste, mais un programme qui en exécute un autre, sans signature
  vérifiable, est exactement ce qu'un antivirus surveille. Ce sera possible avec les clés de signature (docs/DESKTOP.md).
- **Demander à la passerelle plutôt qu'au site** : elle reconnaît chaque installation à son jeton. Le site, lui, ne sait pas qui demande.
- **Garder la page « désinstaller d'abord »** en la traduisant mieux : la bonne réponse était toujours la même, donc la question était de trop.
- **Un port fixe, le même pour tous** : il serait pris sur certains ordinateurs, et connu d'avance de toutes les pages web.

## Conséquences

- Les clients en 0.4.0 ne seront pas prévenus de la 0.5.0 par l'application : ils la trouvent sur le site. À partir d'elle, tous le seront.
- Le choix fait dans une version antérieure (thème, menu replié) est redemandé une dernière fois, à la première ouverture de la 0.5.0.
- Le Microsoft Store met à jour son édition lui-même : elle ne demande rien au site, et le dit.
- Un serveur d'équipe n'est pas concerné : son administrateur choisit le moment.
