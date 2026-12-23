# ADR-0114 — Certificats d'entreprise : ce que l'ordinateur accepte déjà, ou ce que la personne a vu et accepté

- Statut : acceptée
- Date : 23 décembre 2026
- Demandée par le porteur du projet : « Il faut que tout marche, que chaque connexion M-Files, Alfresco, etc. marche en un clic »
- Complète : ADR-0113 (une adresse suffit), 0085 (M-Files)

## Contexte

Une GED installée dans l'entreprise s'ouvre souvent en `https://` avec un certificat signé par l'entreprise elle-même. Le
navigateur l'accepte, parce que l'informaticien a posé l'autorité de l'entreprise dans Windows. Ragoria, lui, ne connaissait que la
liste publique livrée avec Python et avec gRPC. Résultat : « Aucun logiciel connu ne répond », alors que la GED s'ouvre très bien
à côté. Le même refus touchait l'IA en ligne sur un réseau dont le filtre de sécurité signe lui-même le trafic.

## Décision

1. **L'application Windows fait confiance à ce que Windows accepte déjà.** À chaque démarrage, elle réunit dans un fichier la liste
   publique et les autorités racines de Windows, moins celles que Windows a bannies ou réservées à un autre usage. Tous ses services
   le lisent. Rien à faire pour la personne.
2. **Sinon, Ragoria montre le certificat au lieu de dire « introuvable ».** Quatre faits : pour quel nom, signé par qui, valable
   jusqu'à quand, empreinte SHA-256 entière. Une phrase dit pourquoi Ragoria ne peut pas conclure seul : autorité inconnue, autre
   nom, date passée. Un bouton : « C'est notre serveur, continuer ».
3. **Accepter vaut pour ce certificat, et lui seul, à cette adresse.** Ce n'est jamais « ne plus vérifier ». Un autre certificat,
   même signé par une autorité connue, est refusé.
4. **S'il change, la lecture s'arrête et l'écran le dit**, avec quoi faire : coller de nouveau l'adresse. La source, ses documents et
   ses droits restent ; aucun doublon.

La touche propre à Ragoria : ailleurs, on trouve d'ordinaire une case « ignorer les erreurs de certificat », ou une erreur sans
issue. Ici, la personne voit ce qu'elle accepte, et l'accord est aussi étroit que possible.

## Sécurité

- Avant l'accord, aucun mot de passe ne part. La connexion refusée ne transporte rien ; seul le certificat est lu.
- L'empreinte acceptée revient avec chaque demande ; le certificat est relu sur le serveur et comparé. S'il a changé entre l'écran et
  l'envoi du compte, tout s'arrête.
- Adresse sur Internet : l'écran demande de vérifier l'empreinte avec l'informaticien avant de continuer.
- Qui a accepté quelle empreinte est écrit au journal. L'accord s'efface si l'adresse de la source change.
- Les comptes personnels visent des adresses publiques : l'accord ne leur est pas proposé.
- L'adresse de métadonnées d'un hébergeur reste refusée avant toute connexion.
- Un réglage posé par l'informaticien (`SSL_CERT_FILE`) est respecté.

## M-Files

gRPC compare toujours le nom du certificat à l'adresse. Un serveur ouvert par son nom court ou son numéro présente souvent un autre
nom : pour un certificat accepté, Ragoria attend alors le nom écrit dedans. Le paquet officiel n'a pas de réglage pour cela ; son
canal est refait à l'identique avec ce nom, et un essai le vérifie à chaque version. Limite : un certificat **expiré** reste refusé
par gRPC. Le champ « autorité interne » du formulaire M-Files existe toujours.

## Corrigé en chemin

Ces défauts ont été trouvés en rejouant le premier essai d'un prospect :

- une source en panne ne disait rien : elle affichait « Active ». La cause de la dernière lecture interrompue est maintenant sous son
  nom, et dans « Entretien » ;
- après une panne, « Synchroniser » ou une nouvelle connexion attendait la reprise automatique, parfois une heure. La lecture part
  tout de suite ;
- modifier une source faisait oublier l'accord donné par Nextcloud, donc son mot de passe d'application n'était plus rendu au retrait ;
- à la toute première source, le message « est relié » s'affichait hors de l'écran ;
- les logos et photos sans texte d'une GED comptaient comme des erreurs. Ils sont maintenant classés « Exclu », avec la raison. Une
  photo déposée par une personne reste signalée.

## Alternatives écartées

- **Une case « ignorer les erreurs de certificat »** : elle accepterait aussi un serveur qui se fait passer pour la GED, et lui
  enverrait un mot de passe d'administrateur.
- **Demander à l'administrateur de coller un fichier PEM** : exact, mais presque personne ne sait où le trouver.
- **Accepter toute autorité vue une fois** : trop large ; une autorité peut signer n'importe quel nom.
- **La bibliothèque `truststore`** (vérification par Windows lui-même) : elle ne couvre pas gRPC, donc pas M-Files.

## Conséquences

- Aucun changement de base : l'accord est un réglage de la source (`certificate`).
- Un serveur qui renouvelle son certificat chaque année demande un nouvel accord chaque année, sauf si Windows connaît l'autorité.
- Essais : `tests/integration/test_certificat_d_entreprise.py` (vraies connexions chiffrées), `services/desktop/tests/test_certificats.py`,
  un parcours dans le navigateur, et le vrai Alfresco 26.3 placé derrière un certificat d'entreprise.
