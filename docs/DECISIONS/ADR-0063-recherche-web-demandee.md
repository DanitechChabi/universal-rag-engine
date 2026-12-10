# ADR-0063 — Recherche web : demande explicite, requête nettoyée, pages trouvées montrées

- Statut : **acceptée** (10 décembre 2026, retour du porteur du projet : « sa dernière réponse est
  très vague » — à « recherche AFRICA INOVATE sur le net et fais-moi sortir les occurrences »,
  l'assistant répondait seulement « les documents disponibles et la recherche en ligne ne permettent
  pas de répondre »)
- Complète : ADR-0056 (recherche web en option). Les deux interrupteurs, la passerelle, le filtrage
  des résultats et le traçage sans contenu sont inchangés.

## Constat

1. Le moteur recevait la phrase entière, consigne comprise (« recherche … sur le net et fais-moi
   sortir les occurrences ») : résultats bruités.
2. La consigne du modèle imposait la phrase « insuffisant » dès que les résultats ne répondaient pas
   pleinement ; une demande « trouve les mentions de X » n'y répond jamais « pleinement ».
3. Dans ce cas, les pages trouvées étaient cachées : la personne repartait sans rien.
4. « Sur le net » était ignoré si un document de l'organisation parlait du sujet (ADR-0056 §3 :
   le web seulement si les documents ne suffisent pas).

## Décision

1. **Demande explicite** (« sur le net », « sur internet », « sur le web », « cherche en ligne »,
   « search … online ») : si la recherche web est autorisée et activée, le web est consulté
   directement. Sinon, un avis le dit (« activez le bouton Web » ou « pas disponible pour votre
   organisation ») et la réponse vient des documents seulement. « Formation en ligne » n'est pas
   une demande de recherche.
2. **Requête nettoyée** : les mots de commande (« recherche », « fais-moi sortir », « les
   occurrences », « sur le net »…) sont retirés ; seule la requête nettoyée part, toujours issue
   de la question seule. Si presque rien ne reste, la question entière part. La requête est
   montrée pendant la recherche (« Recherche sur le web : « AFRICA INOVATE » »).
3. **Consigne** : pour chercher un nom, une organisation ou ses mentions, présenter chaque résultat
   qui en parle, cité ; signaler une orthographe différente ; répondre en partie quand c'est
   possible en disant ce qui manque. « Insuffisant » seulement si aucun résultat ne concerne la
   question.
4. **Pages trouvées toujours montrées** : si le modèle ne trouve pas de réponse sûre, la réponse
   liste les pages trouvées (titre, site, début d'extrait, renvoi [n] ouvrable) en disant de les
   vérifier. Titre et extrait sont affichés sans lien, HTML ni balisage. Le message reste marqué
   « insuffisant » pour les statistiques.

## Conséquences

- Tests : `core/tests/test_recherche_web_requete.py`, `tests/integration/test_recherche_web.py`
  (étapes 6, 6 bis, 6 ter).
- La personne qui demande explicitement le web peut obtenir une réponse web alors qu'un document en
  parlait. C'est ce qu'elle a demandé, et la mention « Source web » reste affichée.
