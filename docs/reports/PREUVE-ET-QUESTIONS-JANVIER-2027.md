# La preuve entière, et un papier qui dit ce qu'on peut lui demander — compte rendu, 2 janvier 2027

Décisions : [ADR-0147](../DECISIONS/ADR-0147-la-preuve-entiere-et-tout-de-suite.md) et
[ADR-0148](../DECISIONS/ADR-0148-un-papier-dit-ce-qu-on-peut-lui-demander.md). Version : la suivante après la 0.5.0.

Deux points de départ. En faisant les images du site avec un procès-verbal de 1998, la phrase surlignée n'était pas celle qui prouvait la
réponse. Et une archiviste avait parcouru Ragoria sans comprendre quoi en faire.

## 1. Fonctions réalisées

| Fonction | Où |
|---|---|
| Toutes les phrases couvertes par un numéro sont prouvées et surlignées, pas seulement la dernière | `apps/web/src/proof.ts` |
| Sources numérotées 1, 2, 3 dans l'ordre de la réponse, pendant qu'elle s'écrit | `core/…/citations`, `core/…/rag` |
| Un extrait de PDF ou de scan se lit d'un trait, sans les retours du bord de la feuille | `proof.ts`, `reflow` |
| La place des mots d'un scan est gardée à la lecture : sa page s'affiche avec la phrase, sans relecture | table `page_words` (migration 0045), `core/…/page_words.py` |
| Un dossier numérisé en TIFF reprend à sa page après une coupure | `core/…/extraction` |
| Un papier lu propose jusqu'à trois questions auxquelles il répond, avec la page, sans IA | `core/…/premieres_questions.py`, migration 0046 |
| Elles sont sous le papier qu'on vient de joindre, dans « Vos documents », et dans « Pour aller plus loin » | `pages/Assistant.tsx`, `components/ReadableDocuments.tsx` |
| Posée, une telle question donne d'abord à l'IA le passage qui répond, et n'est pas reformulée | `core/…/rag`, `core/…/retrieval` |
| Fiche d'aide « Ce qu'un papier peut vous dire » | `help.ts`, `guide.ts` |

Touche propre à Ragoria : une question n'est proposée que si sa réponse est déjà trouvée, et Ragoria dit à quelle page.

## 2. Essais

| Essai | Résultat |
|---|---|
| `core/tests/test_premieres_questions.py` : vingt-trois phrases et leur question, huit phrases sans la donnée attendue, longs textes, tableaux, passages piégés, fichier fait pour bloquer la lecture | 41 réussis |
| `tests/integration/test_premieres_questions.py` : du dépôt à la page, droits, documents lus avant, statut de quarante pages où la recherche seule se trompe | 5 réussis ; le dernier échoue si l'on retire la correction |
| `tests/integration/test_page_montree.py`, `test_premier_jour.py` : place des mots gardée, fichier modifié, TIFF repris | 31 réussis |
| `proof.test.ts`, `suggestions.test.ts`, `ReadableDocuments.test.tsx`, `guide.test.ts` | réussis |
| Parcours « papier tout juste lu » dans Chromium | réussi |
| Toute la suite | 1 568 essais Python, 348 de l'interface, 115 parcours dans Chromium, 135 du site, 72 de la passerelle, base conforme |
| Vrai Windows (construction 53299890495) | 30 vérifications sur 30, dont « page montrée, avec la place de ses mots » ; installation comme un client et paquet Microsoft ouverts ; 96 pages tapées et 12 pages scannées par minute |

## 3. Anomalies trouvées et corrigées pendant le travail

- **Une question proposée sur quatre n'aurait pas trouvé sa page** dans les longs textes : la recherche préférait des passages qui lui
  ressemblent. Mesuré sur 44 documents avant de livrer, puis corrigé : 44 sur 44.
- **« Vos documents » restait en retard d'un papier** : la liste gardée par l'accueil n'était pas rafraîchie après une lecture.
- **Un intertitre était surligné** à la place de la phrase (« Article 2 - Loyer. »).
- **« Les documents de Commune de Rivemar »** : la phrase d'accueil dit maintenant « les documents de votre organisation ».
- **Un trait parasite** dans la zone de question et dans la recherche de l'historique ; l'étiquette « DOCX » touchait le titre sur téléphone.

## 4. Limites connues

- Les règles des questions sont en français. Un document dans une autre langue garde deux questions générales.
- Un Word ou un Excel n'a pas de page : la question est proposée sans elle.
- Une réponse écrite avant cette version garde ses numéros.

## 5. Suite

- Publication : avec la prochaine version, après l'accord du porteur du projet.
