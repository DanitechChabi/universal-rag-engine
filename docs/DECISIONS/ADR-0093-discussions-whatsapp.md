# ADR-0093 — Discussions WhatsApp exportées

- Statut : retirée le 22 décembre 2026 (ADR-0096) : Ragoria reste sur le domaine professionnel
- Date : 22 décembre 2026

## Contexte

Au Bénin comme ailleurs, un prix, une adresse, une date de livraison se conviennent sur WhatsApp, puis se
perdent. WhatsApp n'offre aucune lecture des discussions personnelles à une application ; la seule voie
prévue est « Exporter la discussion ».

## Décision

1. **La personne choisit une discussion et l'exporte** ; elle la partage à Ragoria ou la dépose. Aucune
   automatisation de WhatsApp, contraire à ses conditions et risquée pour le compte.
2. **L'export devient un document lisible** (`urag_core.whatsapp`) : titre « WhatsApp — Marie », jours,
   heures, qui parle. Formats Android et iPhone, dates dans l'ordre local, langues usuelles.
3. **Les fichiers échangés deviennent des documents** nommés « Devis final — Marie, 4 mars 2026.pdf » ;
   photos, vidéos et messages vocaux sont laissés de côté, et c'est dit.
4. **Un second export remplace le premier**, sans doublon.
5. Archives bornées (nombre de fichiers, taille de chacun, taille totale décompressée) ; une autre archive
   `.zip` est refusée.

## Alternatives écartées

- **WhatsApp Business (API)** : réservée aux échanges d'une entreprise avec ses clients, pas aux
  discussions d'une personne.
- **Passer par WhatsApp Web** : interdit par les conditions d'utilisation.

## Conséquences

- L'application Android et l'application web installée acceptent `.zip` dans la feuille de partage.
- Testé avec des exports reconstitués d'après les formats publiés, pas avec un export d'un vrai téléphone.
