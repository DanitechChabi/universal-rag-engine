# ADR-0130 — Une page « Installer » où chaque écran est dessiné

- Statut : acceptée
- Date : 1er janvier 2027
- Complète : ADR-0033 (application Windows), 0050 (Android), 0102 (téléchargement public), 0123 (le site se comprend en essayant)

## Contexte

L'installation tenait en deux phrases repliées sous les boutons de téléchargement. Or elle arrête des gens : Windows annonce qu'il « a
protégé votre ordinateur », Android refuse d'abord l'application, et le premier lancement télécharge 1,3 Go. Après un téléchargement
Android, le formulaire donnait même les conseils prévus pour Windows.

## Décision

1. **Une page `/installer/`**, en français et en anglais : sept étapes sous Windows, quatre sous Android, rien à installer ailleurs.
   Chaque étape montre l'écran rencontré, avec un anneau d'or sur le bouton à toucher.
2. **Les mots exacts des boutons.** Windows et Android sont dessinés dans la langue de la page (textes d'Android vérifiés dans ses
   sources publiques, ceux de l'installateur dans NSIS). L'installateur et Ragoria restent en français, avec la traduction à côté.
3. **La page reconnaît l'appareil** et le met en avant. Depuis un téléphone, elle s'envoie vers l'ordinateur.
4. **Elle annonce la durée avec la connexion du moment**, d'après l'estimation du navigateur. Rien n'est envoyé. Chrome et Edge
   seulement ; sinon, la durée pour 10 mégabits par seconde reste écrite.
5. **Le nom, le poids et l'empreinte SHA-256 du fichier** viennent de la version en ligne : un informaticien peut vérifier avant d'ouvrir.
6. **Ce qui bloque vraiment est dit.** Le contrôle intelligent des applications de Windows 11 refuse Ragoria tant qu'il n'est pas
   signé : la page conseille de laisser cette protection active et d'utiliser la démo.
7. Le formulaire de téléchargement reste écrit sur l'accueil ; `tools/site/pages.mjs` le reprend sur cette page. À la fin, il mène à
   l'étape suivante du bon appareil.

Par la même occasion, les pages françaises reçoivent leurs espaces insécables à la fabrication : plus de « ? » seul en début de ligne.

## Alternatives écartées

- **Une vidéo de l'installation** : lourde à charger, à refaire à chaque changement, et on ne s'y arrête pas sur l'écran qu'on a devant soi.
- **De vraies captures d'écran** : elles vieillissent, et une capture de Windows en français ne sert pas la page anglaise.
- **Expliquer comment couper les protections de Windows** : on ne demande à personne d'affaiblir son ordinateur pour nous.

## Conséquences

- Un écran de l'application qui change (« Où sont vos papiers ? », écran de démarrage) doit être redessiné dans `tools/site/installer.mjs`.
- Google étend en 2027 la vérification des développeurs d'applications Android à tous les pays. Tant que le paquet de Ragoria n'est pas
  enregistré chez Google, l'installation hors Play Store demandera plus d'étapes : la partie Android devra suivre.
- Une fois l'application signée par le Microsoft Store, les étapes 1 à 4 se réduiront à une seule.
