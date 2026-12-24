# Connecteur Alfresco : ce qui a été vérifié sur de vrais serveurs

Date : 23 décembre 2026. Décision : ADR-0113. Code : `connectors/alfresco`.

## Serveurs utilisés

Images officielles d'Alfresco Community, lancées pour l'essai puis retirées, sans moteur de recherche :

| Version | Année | Résultat |
|---|---|---|
| 26.3.0 | 2026 | aucun écart |
| 7.4.2 | 2023 | aucun écart |

L'édition Enterprise partage la même API publique, mais **n'a pas été essayée** (elle demande une licence).

## Méthode

36 documents aux droits variés : héritage coupé, refus sur un document, groupe placé dans un autre groupe, dossier réservé à une
seule personne, site privé, rôles des sites. Pour chacune des cinq personnes et chaque document :

1. on demande à Alfresco, avec le compte de cette personne, s'il ouvre le document ;
2. on demande à Ragoria, avec le compte Ragoria de cette personne, s'il le montre ;
3. les deux réponses doivent être identiques.

180 vérifications par version, dont 161 accès ouverts : **0 document ouvert à tort, 0 document caché à tort**, quand
Ragoria est relié par un compte administrateur.

## Ce que ces serveurs ont appris

| Constat | Conséquence dans Ragoria |
|---|---|
| Un refus l'emporte toujours ; le propriétaire lit quand même ; les administrateurs lisent tout | mêmes règles |
| `GET /groups/{id}/members` répond « vide » sans index | membres lus par `/service/api/groups/{nom}/children` |
| Un simple lecteur ne reçoit pas le bloc `permissions` | documents visibles de la seule personne qui relie ; compte administrateur recommandé |
| Le même ticket sert à toutes les fenêtres d'une personne | jamais supprimé |
| Mauvais mot de passe : 403, et non 401 | message clair, aucun nouvel essai automatique |
| Connexion par SAML seule : 501 | dit à l'écran : il faut un compte interne d'Alfresco |

## Derrière un certificat d'entreprise (ADR-0114)

Les serveurs 26.3 et 7.4 ont été placés derrière une adresse `https://` avec un certificat signé localement : certificat montré,
accepté, puis 36 documents lus sur chacun, aucune erreur. Onze des images du site d'exemple d'Alfresco n'ont pas de texte ; elles sont classées « Exclu ».

## Rejouer l'essai

```
RAGORIA_ALFRESCO_URL=https://… RAGORIA_ALFRESCO_COMPTE=… RAGORIA_ALFRESCO_MOT_DE_PASSE=… \
RAGORIA_ALFRESCO_TEMOINS=alice:…,bruno:… pytest tests/integration/test_vrais_serveurs.py -k alfresco
```

L'essai ne fait que lire. À lancer avec des comptes de test, sur un Alfresco de test.

## Limites

- Relecture complète des dossiers toutes les 30 minutes : pas de suivi des changements par événements.
- Un rôle ajouté par une extension du client n'ouvre rien tant qu'il n'est pas déclaré (`read_roles`).
- Les versions 5.2 à 7.3 et l'édition Enterprise n'ont pas été essayées.
