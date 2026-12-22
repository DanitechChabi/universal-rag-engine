# ADR-0096 — Domaine professionnel, et chaque service relié par un seul bouton

- Statut : acceptée
- Date : 22 décembre 2026
- Remplace : ADR-0093 (discussions WhatsApp). Complète : ADR-0071, ADR-0092.

## Contexte

Le porteur du projet a tranché : « on reste sur du domaine strictement professionnel » et « je préfère que
chaque connexion soit en un clic ».

- L'import d'une discussion WhatsApp demandait un export à la main ; le seul raccourci, un client non
  officiel relié par QR code, est interdit par WhatsApp et peut faire bannir le numéro
  (<https://faq.whatsapp.com/1217634902127718>).
- La connexion « par lien » (ADR-0071) n'est en un clic que si l'organisation a d'abord déclaré sa propre
  application chez chaque fournisseur. En pratique, personne n'a de bouton en ouvrant Ragoria.

## Décision

1. **WhatsApp est retiré** : tuile, import, reconnaissance des exports, aide. Les documents déjà importés
   restent des documents ordinaires, que leur propriétaire peut supprimer.
2. **Un service relié = un bouton, un accord chez le fournisseur, c'est fini.**
