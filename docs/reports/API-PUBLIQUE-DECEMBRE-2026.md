# Compte rendu — API publique de Ragoria (19 décembre 2026)

Demande du porteur du projet (19 décembre, 22 h 13 UTC) : « Commence à travailler sur l'API », puis
« Toute la nuit ». Branche `claude/api-publique`, partie de `claude/phase-9-assistant` (8335272).
Rien n'est fusionné ni déployé.

## Fonctions réalisées

- **Clés d'API par organisation** (ADR-0084) : création par un administrateur, clé montrée une fois,
  empreinte SHA-256 seule gardée, expiration possible, révocation immédiate.
- **Droits** : une clé agit avec les droits d'un compte, relus à chaque appel ; elle restreint (espaces,
  permissions `questions`, `search`, `documents:read`) sans jamais élargir ; « Mes documents » jamais lu.
- **Portée avant création** : nombre de documents et espaces lisibles, sans titre.
- **API `/api/public/v1`** : `/me`, `/usage`, `/spaces`, `/documents`, `/documents/{id}`,
  `/documents/{id}/content`, `/search`, `/questions` (JSON ou SSE, questions de suite),
  `/conversations/{id}` ; OpenAPI toujours publié, page de test `/docs`.
- **Offres et quotas** : Gratuit (100 requêtes par mois, 5 par minute, 2 clés), Particulier (2 000, 30, 5),
  Entreprise (50 000, 120, 50, réglables). Offre : réglage de l'exploitant (`urag-admin offre-api`)
  > licence (`api:<offre>`) > Gratuit. 429 avec `Retry-After`. Question non aboutie rendue au quota.
- **Administration** : onglet « API » (jauge du quota, adresse, clés, création avec portée, révocation).
- **Documentation** : `docs/API_PUBLIQUE.md`, `docs/API.md`, ADR-0084, page vitrine `/developpeurs/api/`
  (FR et EN), mentions « Bêta » dans le menu et les tarifs.

## Fichiers principaux

`database/migrations/sql/0032_api_publique.sql`, `database/schemas/schema.sql`,
`core/src/urag_core/api_plans.py`, `services/api/src/urag_api/{api_access.py, public_api.py, main.py, cli.py}`,
`services/api/src/urag_api/routes/{api_keys.py, documents.py, chat.py}`,
`apps/web/src/components/ApiKeys.tsx`, `apps/web/src/{i18n.ts, settingsIndex.ts, styles.css}`,
`site/developpeurs/api/index.html`, `site/en/developpeurs/api/index.html`.

## Tests exécutés

- `tests/integration/test_api_publique.py` : 3 scénarios (clés, réponses citées, périmètre, espaces
  personnels, permissions, flux SSE, ouverture de document, conversation, révocation, compte désactivé,
  audit ; offres, débit, quota, question rendue, commande de l'exploitant, licence ; isolation entre
  organisations) — verts.
- Suite d'intégration complète : 169 passés, 2 échecs connus (OCR : téléchargement d'un modèle bloqué
  par le réseau de l'environnement de test).
- Unitaires Python : 360 passés. Schéma (`test_schema.sh`) et migrations : verts. Interface : 87 tests
  vitest, `tsc` et construction verts. `ruff` : vert.

## Non vérifié

- Rendu visuel de l'onglet API et de la page vitrine (aucun navigateur disponible dans
  l'environnement) ; structure HTML contrôlée automatiquement.
- Appel avec un vrai modèle d'IA (modèle factice dans les tests).

## Décisions à confirmer par le porteur du projet

- Valeurs des quotas par offre.
- Étiquette « Bêta » sur la vitrine.

## Suite

- Mise en ligne sur son oui : avance de `claude/phase-9-assistant`, déploiement de la vitrine ; le
  serveur de démonstration ne prendra l'API qu'à la reconstruction de son image (minutes GitHub
  Actions disponibles le 1er janvier 2027).
