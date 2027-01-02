# ADR-0144 — Lire sans ralentir l'ordinateur

Date : 2 janvier 2027. Statut : acceptée.

## Contexte

Le premier jour, Ragoria lit tous les papiers d'une personne : 30 pages tapées ou 10 pages scannées par minute sur un ordinateur à quatre
cœurs (`docs/reports/INDEXATION-RAPIDE.md`). Mille pages scannées occupent donc tous les cœurs pendant une heure et demie, à égalité avec
les autres logiciels. Une question posée à Ragoria était déjà protégée : elle n'attend que le passage en cours (ADR-0108). Le traitement
de texte et le navigateur de la personne, eux, ne l'étaient pas. Le souvenir qu'elle garderait du premier jour serait celui d'un
ordinateur lent.

## Décision

1. **Pendant une lecture, Ragoria passe derrière les autres logiciels** (`services/desktop/…/discretion.py`, priorité « inférieure à la
   normale » de Windows). Il prend tout ce qui est libre et rend la place à l'instant où un autre en a besoin : sur un ordinateur
   inoccupé, la lecture va aussi vite qu'avant.
2. **Une demande de la personne le remet à égalité**, jusqu'au dernier mot de la réponse. Les relèves que l'écran fait tout seul ne
   comptent pas : elles reviennent sans cesse, même quand la personne travaille ailleurs. Une page à dessiner compte.
3. **La place est toujours rendue**, que la lecture réussisse ou échoue.
4. **La construction Windows le vérifie** : un autre programme calcule pendant qu'un document se lit, et la priorité de Ragoria est relue
   à chaque tour. Une version qui ne se retirerait plus ne serait pas publiée.

## Alternatives écartées

- **Moins de cœurs pour la lecture** : elle irait deux fois moins vite, même la nuit, quand personne ne se sert de l'ordinateur.
- **Une pause tant que la personne tape ou bouge la souris** : sur un ordinateur occupé toute la journée, la lecture n'avancerait jamais.
- **Toujours en retrait, réponses comprises** : une question posée pendant une analyse de l'antivirus attendrait derrière elle.
- **Baisser aussi la priorité sous Linux** : sur un serveur, c'est le système ou le conteneur qui partage le processeur, et un programme
  ordinaire ne peut pas remonter sa priorité après l'avoir baissée.

## À étudier

- **Sur batterie** : les coupures de courant sont fréquentes chez nos clients, et une longue lecture vide un portable en une heure ou deux.
  Lire au ralenti, ou attendre le secteur en le disant, demande un mot à l'écran et un choix : à traiter à part.
