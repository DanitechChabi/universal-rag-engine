# ADR-0090 — Comprendre un papier

- Statut : proposée
- Date : 22 décembre 2026
- Complète : ADR-0038 (Mes documents), ADR-0062 (tâches), ADR-0089

## Contexte

Demande du porteur du projet : « réponds à un problème particulier des gens lambda ». Beaucoup de personnes
reçoivent des courriers qu'elles n'osent pas ouvrir ou ne comprennent pas : facture, convocation, mise en
demeure, contrat. Elles perdent de l'argent faute d'avoir vu une date, ou à cause d'une fausse lettre.

## Décision

1. **Un geste** : « Comprendre un papier », première carte de l'accueil. Une photo ou un fichier suffit ;
   rien à taper. L'explication part dès que le papier est lu.
2. **Une réponse toujours dans le même ordre** : ce que c'est, ce que vous devez faire, avant quand, ce qui
   arrive si vous ne faites rien, à qui parler.
3. **Un relevé fait sans IA** (`urag_core.papiers`) : dates limites et délais, sommes, signes d'arnaque.
   Chaque élément cite la phrase exacte du papier. Il s'affiche sans attendre le modèle et reste juste même
   si le modèle se trompe.
4. **Arnaques** : code secret demandé, frais à payer pour toucher un gain, consigne de n'en parler à
   personne, urgence… L'alerte passe avant l'explication. Un papier douteux ne propose ni rappel ni agenda :
   presser les gens est justement la méthode des fraudeurs. Sans signe repéré, l'écran rappelle que cela
   ne prouve pas que le papier est vrai.
5. **Ne plus rater une date** : « À ne pas rater » sur l'accueil et dans « Mes documents », avec « Me le
   rappeler » (une tâche), « C'est réglé » et « Mettre dans mon agenda » (fichier `.ics`).
6. Le papier reste un document privé de son propriétaire : mêmes droits que « Mes documents ».

## Alternatives écartées

- Faire chercher les dates par le modèle : une date inventée ici coûte cher à la personne.
- Un score de fraude en pourcentage : il donnerait une fausse certitude.

## Conséquences

- Aucune migration : le relevé est calculé à la lecture du document. Photos JPEG et PNG acceptées au dépôt.
- Le français est seul couvert par le relevé pour l'instant.
- Ce n'est pas un conseil juridique ; la réponse renvoie vers l'organisme ou une personne compétente.
