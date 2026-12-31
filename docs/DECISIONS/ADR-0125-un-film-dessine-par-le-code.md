# ADR-0125 — Un film de 32 secondes, dessiné par le code

- Statut : acceptée
- Date : 31 décembre 2026
- Demandée par le porteur du projet (« chercher de nouveaux moyens d'améliorer […] la compréhension du site »), qui retient mieux
  avec une vidéo qu'avec un texte
- Complète : ADR-0123 (le site se comprend en essayant)

## Contexte

L'essai montre Ragoria à qui touche la page. Certaines personnes regardent d'abord. Et un lien ne suffit pas dans un groupe WhatsApp :
une vidéo s'y voit sans quitter la conversation.

## Décision

1. **Une histoire en sept plans** : on vous demande une information, elle est dans vos dossiers, vous les ouvrez un par un ; avec
   Ragoria vous posez la question, il lit, il répond et ouvre la page ; quand il ne trouve pas, il le dit.
2. **Sans son, texte à l'écran.** Il se comprend dans un bureau ou un taxi. Le texte de remplacement décrit l'histoire.
3. **Dessiné par le code.** `tools/site/film/film.html` dessine l'instant demandé avec les couleurs, la police et les traits du
   site ; `filmer.py` l'enregistre. Changer une phrase et refaire le film prend une minute, en français et en anglais.
4. **Chargé seulement si on le demande.** Une affiche de 36 Ko dans la page, 600 Ko au clic. Sans script, le lien ouvre le fichier.

## Alternatives écartées

- **Une vidéo générée par une IA** : des images de bureaux et de visages qui ne montrent rien du produit.
- **Un enregistrement d'écran** : trop de détails à lire sur un téléphone, à refaire à chaque évolution de l'application.
- **Lecture automatique** : du forfait mobile dépensé sans accord.

## Conséquences

- L'exemple est le même que celui de l'essai : la personne reconnaît ce qu'elle a vu.
- Une version 1080 × 1350 est prête pour WhatsApp et LinkedIn ; elle n'est pas dans le dépôt, `filmer.py` la refait.
