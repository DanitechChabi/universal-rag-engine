# ADR-0147 — La preuve, entière et tout de suite

- Statut : acceptée
- Date : 2 janvier 2027
- Complète : ADR-0097 (surligneur de preuve), 0133 (la vraie page, dont le point 4 et une alternative écartée sont révisés), 0145

## Contexte

Les images de la 0.5.0 destinées au site (ADR-0146) ont montré l'application avec un papier réaliste : un procès-verbal de 1998, tapé à la
machine et scanné. Question : « Qui a obtenu le marché du dispensaire ? » Réponse : « Sèdjro Bâtiment, pour 18 450 000 FCFA. La
commission a décidé le 12 mars 1998 [2]. » La réponse était juste. Ce qui la prouvait, non.

1. **La phrase surlignée n'était pas la bonne** : « Fait à Rivemar, le 12 mars 1998 », et pas celle qui nomme l'entreprise. Seule la
   phrase portant le numéro était cherchée. Or une IA met souvent un seul numéro au bout de deux ou trois phrases.
2. **Le numéro était « 2 »**, sans « 1 » nulle part : c'était le rang de l'extrait dans la recherche.
3. **L'extrait était haché** : « l'entreprise Sédjro / Bâtiment », « l'ordre de / service. », comme les lignes de la feuille.
4. **La page scannée attendait** : deux à six secondes pour la relire, chaque fois. Sans 900 Mo de mémoire libre, elle n'était pas relue
   du tout, et rien n'était surligné. C'est le cas des petits ordinateurs, là où l'on a le plus de scans et le moins de mémoire.

## Décision

1. **Toutes les phrases que le numéro couvre sont prouvées** : celle qui le porte, puis celles qui la précèdent dans le paragraphe sans en
   porter aucun. La règle de l'ADR-0097 ne change pas : deux éléments communs et le tiers de la phrase au moins, sinon rien.
2. **Les sources sont numérotées dans l'ordre où la réponse les appelle** : 1, 2, 3. Le numéro est posé pendant que la réponse s'écrit, pas
   changé à la fin. L'historique, les exports et l'API portent le même. Le code garde ses `liste[4]`.
3. **Un extrait de PDF ou de scan se lit d'un trait.** Les retours du bord de la feuille deviennent des espaces ; un titre, une liste, un
   tableau gardent leurs lignes, et dans le doute la ligne reste. Un Word ou un code ne sont pas touchés.
4. **La place des mots d'un scan est gardée à la lecture** (table `page_words`, migration 0045). Le moteur la connaît déjà à ce moment-là :
   elle était jetée. La page arrive avec ses mots, sans relecture, même sur une machine à court de mémoire.
5. **Un scan lu par une version d'avant n'est pas à relire** : sa page est relue quand quelqu'un la regarde, comme avant, puis la place de ses
   mots est gardée. C'est ce qui avait fait écarter cette solution dans l'ADR-0133.
6. **Un fichier modifié depuis sa lecture ne se surligne pas d'après l'ancien** : la place des mots est liée à l'empreinte du contenu.
7. **Un dossier numérisé en TIFF reprend à sa page** après une coupure, comme un PDF (ADR-0145).

## Mesures

| Mesure | Résultat |
|---|---|
| Retours à la ligne remis d'un trait, sur 425 extraits de 17 textes officiels | 204 ; aucun titre, aucune puce, aucune ligne de sommaire recollés parmi ceux relus |
| Place des mots d'une page, compressée | 3 Ko en moyenne, 6 Ko au plus, sur 12 pages de textes officiels : 30 Mo pour dix mille pages |
| Page scannée montrée avec sa phrase | le temps de dessiner la page : 0,1 à 0,35 s, au lieu de 2 à 6 s |

## Ce qui est gardé, et pour combien de temps

`page_words` contient les mots de la page et leur place : le même texte que celui des passages, déjà dans la base. Mêmes droits, isolé par
organisation, jamais envoyé ailleurs que dans la réponse à une personne qui a le droit d'ouvrir le document. Il part avec le document :
retiré de sa source, exclu, ou remplacé par un nouveau contenu. Le ménage de chaque jour s'en assure.

## Alternatives écartées

- **Demander à l'IA un numéro par phrase** : c'est déjà sa consigne. Elle l'oublie parfois, et une petite IA locale souvent.
- **Renuméroter seulement à l'écran** : l'écran dirait 1, le document exporté 2.
- **Garder l'image des pages** : des copies des documents hors de leur source (ADR-0133).

## Conséquences

- Une réponse d'avant garde ses numéros : ils restent justes, seulement pas dans l'ordre.
- La phrase d'accueil dit « les documents de votre organisation » : avec le nom, elle devenait « les documents de Commune de Rivemar ».
