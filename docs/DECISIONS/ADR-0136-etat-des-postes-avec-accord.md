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
5. **L'équipe est prévenue quand un poste tombe en panne**, sur les téléphones inscrits : une alerte par poste et par jour, dix en tout,
   pour qu'une panne générale ne fasse pas sonner cent fois. L'alerte dit « un poste », jamais lequel.
6. **L'équipe peut laisser un message** dans le Ragoria du client, qui s'affiche à l'administrateur. Elle ne peut rien faire d'autre :
   ni ouvrir, ni régler, ni lancer quoi que ce soit à distance.
7. **Un essai ou une licence terminés gardent droit à l'aide**, pas à l'IA en ligne.

## Mise en œuvre dans l'application

- **Deux gestes séparés** dans Administration, Assistance : écrire à l'équipe, et partager l'état. Écrire n'engage pas à partager.
- **La fiche se lit avant l'accord**, en mots simples, telle qu'elle partira ; le texte exact se déplie dessous. Un essai échoue si un
  champ part sans être montré, ou si la passerelle jette un champ montré.
- **On peut aider sans partager** : « Copier la fiche » met le même texte dans le presse-papiers, pour un courriel ou WhatsApp.
- **Quand la fiche part** : à l'accord, puis toutes les six heures tant que Ragoria est ouvert, et au contrôle suivant (trente minutes)
  si quelque chose s'arrête, repart, ou si la version change. Une fiche identique ne part pas.
- **Le message de l'équipe et ses réponses** s'affichent en haut de chaque écran de l'administrateur. Tant que son écran est ouvert,
  Ragoria demande toutes les dix minutes s'il y a du nouveau, et seulement si l'état est partagé ou si une demande est ouverte.
- **Un arrêt efface vraiment** : si l'équipe est injoignable au moment où l'administrateur arrête, l'effacement est repris jusqu'à ce
  qu'il aboutisse, et l'écran le dit.
- **Une raison d'échec est une phrase, c'est son code qui part** (`urag_core.motifs`). Une phrase inconnue devient « autre ». La page de
  l'équipe traduit chaque code et donne le geste qui convient à sa cause ; un essai lit les codes dans l'application et vérifie qu'aucun
  n'est oublié.
- **Le même ordinateur garde sa fiche** avant et après l'achat (ADR-0140). Les postes qui portent le même nom de client se retrouvent
  d'une fiche à l'autre.
- `URAG_ASSISTANCE=0` retire l'onglet et tout envoi d'une installation. La démonstration publique ne l'a pas.

## Sécurité et vie privée

- Le poste se présente avec le jeton signé qu'il a déjà pour l'IA en ligne. Son identifiant n'est gardé que sous forme d'empreinte.
- Les fiches sont chiffrées, et effacées 90 jours après la dernière nouvelle.
- Le nom du client et celui du poste sont écrits par l'administrateur, qui peut les laisser vides.

## Alternatives écartées

- **Une prise en main à distance** : trop de pouvoir pour une question d'assistance, et une porte de plus à garder.
- **Un envoi activé par défaut, avec une ligne dans les conditions** : ce n'est pas un accord, et le client le découvrirait un jour.
- **Envoyer les journaux** : utiles, mais longs ; ils restent à joindre à la main, quand le client le décide.

- **Envoyer la phrase d'erreur complète** : elle dit mieux ce qui ne va pas, mais elle cite souvent un fichier, un dossier ou une adresse.
- **Ne transmettre que les pannes** : l'équipe ne saurait pas distinguer un poste en bonne santé d'un poste éteint.

## Conséquences

- La page Confidentialité décrit ce partage, sa durée et la manière de l'arrêter, avant que la version qui le propose ne sorte.
- Un poste sans accord n'apparaît nulle part : la vue de l'équipe ne compte pas toutes les installations, et le dit.
