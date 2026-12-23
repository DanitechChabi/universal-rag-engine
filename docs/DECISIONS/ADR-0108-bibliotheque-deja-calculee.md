# ADR-0108 — La bibliothèque publique est livrée déjà calculée

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0106 (bibliothèque publique), ADR-0045 (mode hébergé)

## Contexte

La bibliothèque publique doit donner quelque chose à questionner dès l'ouverture du compte. Or la lecture de ses 21 documents
occupait tout le processeur : 12 minutes sur quatre cœurs, plus d'une heure sur la démonstration (1,25 cœur), où une recherche
attendait son tour pendant ce temps. L'extraction du texte ne prend que quelques secondes ; le reste est le calcul des
vecteurs, identique sur chaque installation puisque les documents et le modèle sont les mêmes.

Le même jour, le serveur de démonstration s'est arrêté pendant cette lecture. Rien ne disait pourquoi.

## Décision

1. **Les vecteurs des passages sont livrés avec Ragoria** (`bibliotheque.npz`, un octet par composante).
2. **Un passage est reconnu par l'empreinte du texte encodé**, jamais par le nom du fichier. Texte différent, autre modèle ou
   fichier abîmé : le calcul se fait sur place, comme avant.
3. **Les documents scannés sont calculés pour les deux moteurs de lecture**, celui du serveur et celui du poste.
4. **Un essai refuse un fichier périmé** : le catalogue et la version du traitement y sont inscrits. L'outil
   `tools/calculer_vecteurs_bibliotheque.py` ne recalcule que ce qui a changé.
5. **Les passages sont encodés un par un**, plus par lots de huit. Le modèle quantifié règle ses calculs sur tout le lot : un
   même passage n'avait pas le même vecteur selon ses voisins (similarité 0,98 en moyenne). Un par un, le vecteur ne dépend que du
   texte, condition pour le livrer. C'est aussi plus rapide sur processeur, et une question posée pendant une lecture attend moins.
   Le reclassement des passages suit la même règle, pour la même raison (24 passages : 3,0 s au lieu de 4,4 s).
6. **Boîte noire du mode hébergé** : l'heure, la mémoire et le disque sont notés toutes les vingt secondes. Un arrêt normal
   efface la note ; après un arrêt brutal, la console la montre au démarrage suivant. Aucun nom de document n'y figure.

Mesures sur le vrai modèle, 32 passages, deux fils de calcul :

| Lot | Durée | Attente d'une question pendant ce temps |
|---|---|---|
| 8 (avant) | 10,6 s | 1,8 s en moyenne, 2,3 s au pire |
| 1 (maintenant) | 6,7 s | 0,2 s en moyenne, 0,3 s au pire |

Recherche par le sens seule, sur les 42 questions prêtes et toute la bibliothèque : la page annoncée est dans les dix premiers
passages pour 42 questions (39 avant), et en tête pour 25 (28 avant). L'échantillon est trop petit pour conclure à un gain ou à une
perte ; l'assistant lit les premiers passages, pas le premier seulement.

## Alternatives écartées

- **Livrer l'index Qdrant prêt à l'emploi** : lié à une version du moteur, et il court-circuiterait les droits.
- **Télécharger les vecteurs avec les documents** : un fichier de plus à vérifier, pour quelques mégaoctets.
- **Réduire la bibliothèque** : le nombre de documents a été demandé par le porteur du projet.

## Conséquences

- Le paquet grossit de quelques mégaoctets.
- Les documents déjà indexés gardent leurs vecteurs : l'écart est trop faible pour imposer une nouvelle lecture.
- Un document scanné lu par une autre version du moteur de reconnaissance peut donner un texte un peu différent : ces passages-là
  sont calculés sur place.
