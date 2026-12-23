# ADR-0103 — Le calcul refait et prouvé, et une question comptée une fois

- Statut : acceptée
- Date : 23 décembre 2026
- Complète : ADR-0035 (passerelle Archivexa), ADR-0059 (quotas par personne), ADR-0089 (deuxième lecture), ADR-0097
  (surligneur de preuve)

## Contexte

Cinq questions posées à l'application comme le ferait une personne pressée, sur un téléphone, ont montré trois défauts :

1. « Combien ça coûte pour former 12 personnes sur Excel ? » recevait le bon montant, 969 000 FCFA, **sans source ni
   calcul**. Un résultat calculé n'est écrit dans aucun document : le contrôle des citations retirait donc le renvoi, et la
   réponse s'affichait sans preuve ni avertissement. Un résultat faux se serait affiché de la même façon.
2. Une question dont les documents ne couvrent qu'une partie recevait un refus complet.
3. Cinq questions posées en ont retiré sept du quota du jour : la reformulation d'une suite et la deuxième lecture
   comptaient chacune pour une question.

## Décision

### Le calcul

1. **L'IA pose les opérations, le serveur les refait.** Quand la question peut demander une opération, la consigne demande
   un bloc `[CALCUL]` : une opération par ligne, avant la réponse. `core/src/urag_core/calculs.py` retire ce bloc du texte
   affiché, lit chaque ligne avec une petite grammaire (quatre opérations, parenthèses, pourcentages, date plus ou moins
   une durée, écart entre deux dates) et la recalcule en décimal exact. Rien n'est exécuté.
2. **Chaque chiffre a une origine** : lu dans un document (avec son numéro), écrit dans la question, résultat d'une ligne
   précédente, valeur d'usage (12 mois, 365 jours), ou introuvable. Un chiffre inférieur à dix ne sert jamais de preuve, et
   « 10 jours » n'est pas prouvé par « 10 inscrits ».
3. **Un résultat faux est corrigé avant d'être affiché**, dans la fiche, dans les lignes suivantes et dans la réponse. La
   fiche dit ce que l'IA avait écrit. Un chiffre présent dans un document n'est jamais réécrit.
4. **« Vérifié » a un sens strict** : toutes les opérations ont été refaites et tous les chiffres ont une origine. Sinon la
   fiche dit « À vérifier » et montre quoi. Les jours ouvrés ne sont jamais refaits : les jours fériés ne sont pas connus.
5. **Les sources suivent** : les documents d'où viennent les chiffres sont toujours dans les sources de la réponse, et les
   résultats refaits ne font plus tomber un renvoi.
6. **Sans bloc**, les opérations écrites dans une phrase sont lues aussi (« 5 mars 2027 (15 mars 2027 − 10 jours) »,
   « 95 000 × 12 = 1 140 000 »). La phrase attend sa fin avant d'être affichée. Un résultat faux n'y est corrigé qu'après
   un signe « = » et si chaque chiffre a une origine : une parenthèse peut dire autre chose qu'un calcul.
7. La fiche est gardée avec la réponse (`messages.analysis`, sans changement de schéma), masquée avec elle si un document
   n'est plus accessible, et jointe aux exports Word, PDF et Markdown ainsi qu'au partage.
8. **Chaque IA reçoit la consigne qui lui convient.** L'IA en ligne reçoit la consigne complète, quand la question demande
   une opération ou contient un nombre. L'IA d'un ordinateur reçoit une consigne d'une phrase, et seulement si la question
   contient un nombre. `ChatMessage.local` porte ce second texte ; le routeur choisit au moment de l'appel, y compris quand
   il passe d'une IA à l'autre.

### Les réponses

9. **Une réponse qu'aucun passage ne confirme le dit** : « Aucun passage de vos documents ne confirme cette réponse. »
10. **Une question couverte à moitié reçoit la moitié de réponse**, avec ce qui manque ou ce qu'il faut préciser. Le refus
    complet reste la règle quand aucune partie n'est couverte.
11. **Une question répétée n'est pas une réponse** : « Quand a lieu la réunion ? [2] », écrit par une petite IA, déclenche une
    relecture plus large, puis un refus si elle ne donne rien.

### Le compteur

12. **Une question posée compte une fois.** Le serveur annonce les autres étapes d'une même question par l'en-tête
    `x-ragoria-suite`. La passerelle ne les décompte pas, dans la limite de trois étapes par question du quota de
    l'installation. Une étape en panne n'a rien compté : la suivante compte à sa place.
13. **Une question complète n'est plus réécrite.** Le « il » de « combien faut-il payer » ou « y a-t-il un délai » faisait
    passer la question pour une suite : un appel de plus, et parfois un autre sens.

## Touche propre à Ragoria

Un assistant donne un total ; une calculatrice ne sait pas d'où viennent les chiffres. Ici, la fiche ressemble à une facture
dont chaque chiffre surligné ouvre le document, à la phrase qui le contient. **« Refaire avec »** laisse changer un nombre de
la question (12 personnes, puis 8). La question est reposée au lieu d'être recalculée à l'écran : une remise ou un délai peut
dépendre de ce nombre, et seul le document le dit.

## Alternatives écartées

- **Faire confiance au résultat de l'IA et l'afficher avec un avertissement** : l'avertissement serait partout, donc nulle
  part.
- **Donner une calculatrice à l'IA (appel d'outil)** : tous les modèles proposés ne savent pas s'en servir, en particulier
  ceux d'un ordinateur sans Internet, et chaque aller-retour ajoute une attente.
- **Exécuter du code écrit par l'IA** : dangereux pour quatre opérations.
- **Un second appel qui poserait les opérations après coup** : inutile, la consigne placée après la question est suivie par
  les trois modèles en ligne essayés. Placée dans la consigne générale, le modèle principal l'oubliait.
- **La même consigne pour toutes les IA** : c'était la première version, arrêtée par l'essai Windows. Mesuré avec les deux IA
  hors ligne proposées (Qwen3 1,7B et 4B) : la première répétait la question ou recopiait l'exemple de la consigne
  (« 513 000 FCFA » pour un loyer), la seconde écrivait 114 000 au lieu de 1 140 000.
- **Aucune consigne pour les IA hors ligne** : elles répondent bien, mais posent moins souvent l'opération quand la question
  donne un nombre (« 95 000 FCFA par personne » pour 12 personnes).
- **Recalculer à l'écran quand on change un nombre** : à 8 personnes au lieu de 12, la remise passe de 15 à 10 %. Un
  recalcul aveugle donnerait un faux montant.

## Conséquences

- Poser les opérations rend aussi l'IA plus juste : pour un acompte de six personnes, le modèle principal oubliait la remise
  de 10 % (108 000 FCFA) et la trouve quand il pose ses lignes (97 200 FCFA).
- La consigne ajoute environ 300 jetons aux questions chiffrées seulement.
- Une passerelle plus ancienne ignore l'en-tête « suite » et compte comme avant.
- Une petite IA pose des opérations justes mais peut oublier une condition (la remise à partir de 10 inscrits). La fiche
  montre ce qui a été compté, pas ce qui manque.
- Une IA peut ne pas poser ses opérations : la réponse garde alors ses sources si une phrase les justifie, sinon
  elle porte l'avertissement du point 9.
- Le PDF exporté remplaçait l'espace fine des milliers par « ? » (« 969?000 ») : corrigé au passage.
