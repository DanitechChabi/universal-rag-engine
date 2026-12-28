# ADR-0122 — Session, application Windows et API : tenir pendant l'usage

- Statut : proposée
- Date : 28 décembre 2026
- Demandée par le porteur du projet : « évite aussi de créer des problèmes dans l'app ainsi que des failles de sécurité »
- Complète : ADR-0011 (authentification), 0031 et 0064 (connexion externe), 0033 et 0095 (application Windows), 0035, 0040, 0052

## Décision

1. **Un seul renouvellement de session pour tous les onglets** (verrou du navigateur). Deux onglets renouvelaient ensemble ; le
   serveur y voyait un vol de jeton et fermait la session partout. Cette protection du serveur reste entière.
2. **Coupure de réseau et session expirée ne se confondent plus** ; la session est retrouvée en rouvrant la page.
3. **Annuaire obligatoire** : il s'impose aussi à Google et à GitHub, pas seulement au mot de passe.
4. **Gardien de l'application Windows** : index ou base arrêtés pendant l'usage sont relancés à la même adresse, cinq fois par
   heure au plus.
5. **Passerelle** : un fournisseur qui ne commence pas à répondre est abandonné, le suivant prend le relais.
6. **SCIM** hors de la boucle d'événements, corps borné, JSON abîmé refusé proprement.
7. **Renommage** : si une synchronisation a vu le nouveau nom avant l'enregistrement, le fichier reprend son nom.
8. **API publique** : une recherche en échec n'est plus décomptée ; une clé d'idempotence restée sans réponse est rendue après
   un quart d'heure.
9. **Android** : une mise à jour entièrement reçue avant un arrêt n'est plus redemandée sans fin.

## Conséquences et limites

- Sans verrou de navigateur (http hors de l'ordinateur), deux onglets peuvent encore se gêner.
- Au-delà de cinq relances par heure, le gardien s'arrête : quelque chose ferme ces programmes exprès.
