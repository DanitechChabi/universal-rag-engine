# ADR-0142 — Relire sans perdre : un document déjà lu ne quitte jamais les réponses

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0116 (tableaux des PDF), 0120 (sources sans perte), 0121 (lecture fidèle), 0141 (mises à jour)

## Contexte

Quand Ragoria apprend à mieux lire un format, il relit tout seul les fichiers déjà connus. Le passage de la 0.4.0 à la version suivante a
été vécu ici comme chez un client, avec son dossier, ses tableaux et ses courriers. Quatre défauts sont apparus.

1. **Le fichier que la nouvelle lecture améliorait disparaissait.** La base n'admettait qu'une lecture par contenu, sauf pour les tableaux
   des PDF. Un tableau CSV dont les montants n'étaient plus coupés était donc refusé, essai après essai, puis déclaré « en échec », et
   Ragoria ne répondait plus dessus. Les fichiers inchangés par la nouvelle lecture passaient : c'est pourquoi les essais ne le voyaient pas.
2. **Un document manquait aux réponses pendant sa relecture**, alors que la lecture d'avant était encore juste.
3. **Un document retiré puis remis à sa place** (clé USB, dossier déplacé) était dit « lu », mais la recherche par le sens ne le trouvait
   plus avant la prochaine remise en état de l'index.
4. **Une page partagée** se disait « modifiée » quand son document avait seulement été mieux lu.

## Décision

1. **Deux lectures du même fichier peuvent vivre côte à côte**, le temps de la bascule : la règle d'unicité retient le lecteur entier
   (migration 0043).
2. **Un document inchangé à la source garde son état pendant qu'on le relit.** La lecture d'avant répond jusqu'à ce que la suivante soit
   prête. Seul un contenu nouveau est « en cours ».
3. **Une relecture manquée ne retire rien** : réseau coupé, lecteur en panne, fichier que le nouveau lecteur refuse. La lecture d'avant
   reste ; si le lecteur ne sait pas faire mieux, c'est noté, et le document n'est pas repris à chaque passage.
4. **Les nouveaux documents passent avant les relectures** dans la file. Après une mise à jour, des milliers de fichiers peuvent être à
   relire ; celui qu'une personne vient d'ajouter n'attend pas derrière eux.
5. **Un document revenu à sa place retrouve ses passages** dans l'index, recalculés depuis la base.
6. **« Modifiée » veut dire que le contenu a changé** : la comparaison porte sur l'empreinte du fichier.

## Alternatives écartées

- **Effacer l'ancienne lecture avant d'écrire la nouvelle** : le document manquerait pendant ce temps, et pour de bon si la suite échoue.
- **Ne rien relire après une mise à jour** : les montants coupés en deux le resteraient, sans que personne le sache.
- **Demander à l'administrateur de relancer la lecture** : il ne peut pas deviner quels fichiers sont mieux lus.

## Conséquences

- Après une mise à jour, l'écran « Documents » ne se vide plus : les compteurs restent les mêmes pendant la relecture.
- Chaque nouvelle façon de lire doit changer le nom du lecteur (`+tableaux`, `+fidele`) : c'est ce qui déclenche la relecture, une fois.
- L'essai de la construction Windows passe d'une version à l'autre avec de vrais documents, et vérifie qu'ils répondent toujours.

## Trouvé au passage

Un réglage de l'IA changé au moment même où une autre page lisait les réglages pouvait rester sans effet trente secondes : l'ancien était
gardé en mémoire juste après avoir été effacé. Une IA en ligne coupée par l'administrateur pouvait donc encore servir. Les réglages lus
avant un changement ne sont plus gardés.
