# ADR-0136 — L'état des postes, avec l'accord du client

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0135 (service client), 0035 (IA en ligne), 0029 (fin de licence)

## Contexte

« Que l'admin suive aussi chaque poste (ordi ou portable sur lesquels ragoria est installé) pour faciliter une assistance, qu'il soit
capable d'avoir une vue d'ensemble et détaillée de chaque client, de sa session, de son ragoria. En détail précis. »

Aider quelqu'un à distance commence toujours par les mêmes questions : quelle version, combien de mémoire, reste-t-il de la place,
depuis quand. Le client ne sait pas y répondre, et la réponse est déjà dans l'application.

Mais Ragoria se vend sur une promesse : « vos documents restent chez vous ». Un logiciel qui renseignerait son éditeur en silence la
trahirait, et le Code du numérique du Bénin exige une information claire et un accord.

## Décision

1. **Rien ne part sans l'accord de l'administrateur du poste**, donné dans Ragoria, sur un écran qui montre exactement ce qui part.
   Éteint par défaut. Retirer l'accord efface aussitôt tout ce qui avait été gardé.
2. **L'état technique, et rien d'autre** : version, système, mémoire, place libre, ce qui marche ou non, nombre de documents lus et non
   lus par raison, licence, sauvegarde, sessions (rôle et type d'appareil, jamais un nom), codes des dernières erreurs.
3. **La liste est tenue des deux côtés.** L'application ne prépare que ces champs ; la passerelle jette tout le reste. Une erreur est un
   code du programme (« lecture.mot_de_passe »), jamais une phrase, qui pourrait citer un fichier.
4. **L'équipe voit qui va mal d'abord**, avec ce qu'il faut faire : chaque signe est traduit en une cause et un geste. Trente jours en
   un trait montrent quand les choses ont changé.
5. **L'équipe peut laisser un message** dans le Ragoria du client, qui s'affiche à l'administrateur. Elle ne peut rien faire d'autre :
   ni ouvrir, ni régler, ni lancer quoi que ce soit à distance.
6. **Un essai ou une licence terminés gardent droit à l'aide**, pas à l'IA en ligne.

## Sécurité et vie privée

- Le poste se présente avec le jeton signé qu'il a déjà pour l'IA en ligne. Son identifiant n'est gardé que sous forme d'empreinte.
- Les fiches sont chiffrées, et effacées 90 jours après la dernière nouvelle.
- Le nom du client et celui du poste sont écrits par l'administrateur, qui peut les laisser vides.

## Alternatives écartées

- **Une prise en main à distance** : trop de pouvoir pour une question d'assistance, et une porte de plus à garder.
- **Un envoi activé par défaut, avec une ligne dans les conditions** : ce n'est pas un accord, et le client le découvrirait un jour.
- **Envoyer les journaux** : utiles, mais longs ; ils restent à joindre à la main, quand le client le décide.

## Conséquences

- La page Confidentialité décrit ce partage, sa durée et la manière de l'arrêter, avant que la version qui le propose ne sorte.
- Un poste sans accord n'apparaît nulle part : la vue de l'équipe ne compte pas toutes les installations, et le dit.
