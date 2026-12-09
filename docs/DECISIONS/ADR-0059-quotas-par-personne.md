# ADR-0059 — IA en ligne : quotas par personne, plus larges pour l'administrateur

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « l'admin ne doit pas
  avoir le même quota de 10 questions que les autres »)
- Références : ADR-0035 (IA en ligne Archivexa), ADR-0058 (mode Discussion)
- Remplace en partie : ADR-0035, tableau des quotas (« 10 questions par jour par installation »)

## Contexte

La passerelle comptait les questions **par installation** : l'administrateur et tous les
utilisateurs d'un même serveur Ragoria se partageaient 10 questions par jour. Avec le mode
Discussion, ce quota s'épuisait en quelques minutes ; l'administrateur, qui configure et essaie
l'outil, était bloqué comme tout le monde.

## Décision

1. **Ragoria transmet l'auteur de la demande, à la seule passerelle Archivexa.**
   - En-tête `x-ragoria-personne` : empreinte SHA-256 (32 caractères) de l'organisation et de
     l'utilisateur. Ni identifiant, ni nom, ni adresse ne sont envoyés.
   - En-tête `x-ragoria-role` : `admin` (rôles `super_admin` ou `org_admin`) ou `membre`.
   - Ces en-têtes ne sont ajoutés que si l'adresse du fournisseur est celle de la passerelle
     (`URAG_ONLINE_AI_URL`) ; aucun autre fournisseur compatible OpenAI ne les reçoit.
2. **La passerelle compte par personne**, avec un plafond commun à l'installation :

   | Réglage (Vercel) | Défaut | Rôle |
   |---|---|---|
   | `ESSAI_QUESTIONS_PAR_JOUR` / `LICENCE_QUESTIONS_PAR_JOUR` | 10 / 10 | par membre |
   | `ESSAI_QUESTIONS_ADMIN_PAR_JOUR` / `LICENCE_QUESTIONS_ADMIN_PAR_JOUR` | 50 / 200 | par administrateur |
   | `ESSAI_QUESTIONS_INSTALLATION_PAR_JOUR` / `LICENCE_QUESTIONS_INSTALLATION_PAR_JOUR` | 100 / 1000 | toutes personnes confondues |

3. Le rôle est **déclaré par le serveur Ragoria** : le plafond de l'installation borne donc ce
   qu'une installation peut consommer, même si elle se déclare toujours « admin » ou invente des
   personnes.
4. **Compatibilité** : sans en-tête, ou avec une empreinte mal formée (serveurs plus anciens,
   tâches de fond sans auteur), un seul compteur pour l'installation, au quota d'un membre ; jamais
   le quota administrateur.
5. Messages distincts : « Quota du jour atteint (50 questions pour un administrateur) » ou
   « Quota du jour de l'installation atteint (100 questions pour toutes les personnes) ».
   L'en-tête `x-ragoria-restant` donne le plus petit des deux restes.

## Alternatives écartées

- **Exempter l'administrateur de tout quota** : une installation pourrait se déclarer admin et
  vider les offres gratuites des fournisseurs.
- **Jeton distinct pour l'administrateur** : une inscription de plus, et rien pour les membres.
- **Identifiant de l'utilisateur en clair** : inutile pour compter ; l'empreinte suffit.

## Conséquences

- Chaque membre a ses 10 questions ; l'administrateur en a 50 pendant l'essai.
- La dictée, les pages manuscrites et la recherche web gardent leur compteur par installation.
- Il faut redéployer la passerelle et le serveur Ragoria ; tant que le serveur n'est pas à jour,
  l'ancien comportement s'applique.
- Tests : `services/gateway/tests/passerelle.test.js` (quotas par personne, admin, plafond,
  empreinte invalide), `core/tests/test_fournisseurs_externes.py` (en-têtes envoyés à la seule
  passerelle), `tests/integration/test_discussion.py` (rôle admin reconnu, empreinte distincte).
