# ADR-0047 — Démonstration publique : fonctions de l'application de bureau montrées grisées

- Statut : **acceptée** (9 décembre 2026, choix du porteur du projet : sources et synchronisation,
  renommage, sauvegardes et licence)
- Références : ADR-0037 (démonstration publique), ADR-0040 (renommage), ADR-0045 (mode hébergé)

## Contexte

La démonstration en ligne tourne sur un petit serveur (Altare). Les visiteurs doivent découvrir tout
ce que fait Ragoria sans pouvoir lancer les traitements lourds ou propres à une vraie installation :
indexation de dossiers, renommage de fichiers, sauvegardes, licence.

## Décision

- Réglage `URAG_DEMO=true` (désactivé par défaut).
- **API** : la dépendance `desktop_only` refuse, en démonstration, les actions suivantes à tout compte
  qui n'est pas administrateur de l'organisation : `403 demo.desktop_only` « Disponible dans
  l'application de bureau ».
  - Sources : création, modification, suppression, activation, test, synchronisation, identifiants,
    lecture du manuscrit, import des correspondances de comptes.
  - Renommage : règles, réglage par source, propositions, décisions, retour arrière.
  - Sauvegarde et import de licence (déjà réservés à l'administrateur).

  La consultation reste possible. L'administrateur garde la main pour entretenir la démonstration.
- **Interface** : `GET /auth/me` renvoie `demo`. Pour les autres comptes, le panneau latéral montre
  un groupe « Application de bureau » avec ces trois fonctions grisées et un cadenas doré. Un appui
  explique la fonction et propose « Découvrir l'application » (page de téléchargement du site
  vitrine). Dans « Mes documents », le renommage est remplacé par un encadré grisé.

## Conséquences

- Hors démonstration, rien ne change.
- Le refus est appliqué par l'API : masquer l'interface ne suffirait pas (fermé par défaut).
- Le compte de service `site-demo` (administrateur) n'est pas concerné ; il ne sert qu'à créer les
  comptes des visiteurs.
