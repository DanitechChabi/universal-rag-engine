# Peaufinage de décembre 2026 — compte rendu

Branche `claude/peaufinage`, partie de `claude/phase-9-assistant` (dc80b13), animation de réflexion
(`claude/animation-reflexion`) fusionnée. Rien n'est fusionné dans `main` ni mis en ligne.

## Fait

| Domaine | Défaut | Correction |
| --- | --- | --- |
| Droits | un administrateur pouvait s'ajouter à « Mes documents » d'une personne, y ajouter une source, voir ses dépôts dans Documents ; Drive personnel partageable | espaces personnels fermés (ADR-0081, migration 0029) |
| Droits | deux organisations pouvaient indexer le même dossier local | refus, fonction `urag_local_roots_elsewhere` |
| Robustesse | panne du modèle : question orpheline, conversation vide, message technique (adresse interne) | nettoyage, message fixe |
| Politique d'IA | discussions : historique tiré des documents envoyé comme simple question ; réponses masquées renvoyées au modèle | historique filtré et déclaré |
| API | erreur 500 en texte brut (nom d'espace en double, erreurs imprévues), 422 en anglais, flux /chat coupé net | 409, problem+json lisible, évènement `error` |
| Connexion | déconnexion impossible après 15 min : session ouverte 12 h | fermeture par le cookie de rafraîchissement |
| Interface | revenir sur une conversation affichait l'ancien fil et y envoyait la question ; retour à l'accueil gardait l'ancien fil | fil rechargé selon l'adresse |
| Interface | session expirée présentée comme une panne du modèle ; toutes les erreurs = « modèle indisponible » | retour à la connexion, messages selon la cause |
| Interface | réponse coupée par la longueur maximale affichée comme complète | note et Réessayer |
| Interface | lecteurs d'écran relisant le texte mot à mot ; Échap arrêtant la réponse en fermant un menu | état annoncé, Échap limité |
| Téléphone | menus coupés à 360 px ; contraste du texte secondaire 3,4:1 ; copie silencieuse en échec | menus dans l'écran, 5:1, repli de copie |
| Consignes | « selon les extraits », exemple de bail, consigne web numérotée 1, 2, 3, 4, 4, 6 | consigne `2026-12-p10` |
| Vitrine | image cassée dans la réponse d'exemple ; renvois inactifs dans la version anglaise | corrigé |

## Tests exécutés (19 décembre)

- `ruff` : aucun avertissement.
- Python hors intégration : 364 réussis.
- Intégration (PostgreSQL 16 et Qdrant 1.15 locaux) : 151 réussis ; 2 échecs OCR déjà connus
  (modèles RapidOCR non téléchargeables depuis la machine de test).
- Schéma (`database/tests/test_schema.sh`) : vert ; migrations identiques au schéma de référence.
- Interface : `tsc`, 86 tests vitest, construction Vite réussis.
- Non exécutés : parcours Playwright (aucun navigateur installable sur la machine de test), qualité
  des réponses avec un vrai modèle (aucun modèle joignable depuis la machine de test).

## Restent ouverts

- `forwarded_allow_ips="*"` en mode hébergé : l'adresse IP du visiteur peut être falsifiée, ce qui
  affaiblit la limite d'essais par IP. La bonne valeur dépend du relais de l'hébergeur (un ou deux relais) :
  à régler avec `URAG_FORWARDED_ALLOW_IPS` une fois le relais connu.
- `/metrics` sans authentification en mode hébergé ou bureau.
- Documents exclus : leurs extraits restent visibles dans les anciennes réponses (intention à confirmer).
- Mode (Discussion, Synthèse…) non conservé à la réouverture d'une conversation (le serveur ne l'enregistre pas).

## Deuxième passe (nuit du 20 au 21 décembre) : écrans sur téléphone

Méthode : chaque écran a été ouvert à taille téléphone (500 × 900) dans un aperçu jetable, alimenté
par des réponses enregistrées sur une vraie instance de test (organisation, trois sources, six
documents, trois conversations). L'API publique, traitée à part, n'a pas été touchée.

Corrigé, du plus grave au plus léger :

1. **Administration, utilisateurs** : donner ou retirer le rôle Administrateur et désactiver un compte
   se faisaient d'un seul toucher, sans confirmation ; un doigt qui fait défiler la liste pouvait le faire.
   Ces trois gestes demandent maintenant confirmation. Le nom passe avant l'identifiant.
2. **Écrans qui ne chargent pas** : tableau de bord, IA (administration), Mes documents, journal d'audit
   et préférences de réponse restaient sur « Chargement… » ou vides si le serveur ne répondait pas.
   Ils affichent un message et « Réessayer » (composant commun `LoadError`).
3. **Connecteurs** : sur téléphone, ses propres sources n'apparaissaient qu'après le bandeau de logos
   et tout le catalogue. Elles passent en premier ; le bandeau est masqué sur téléphone.
4. **Journal d'audit** : codes techniques (`ai.query`) et blocs JSON remplacés par des libellés
   (« Question posée ») et des détails lisibles ; nombre d'entrées accordé ; adresse IP masquée sur
   téléphone (toujours dans l'export CSV).
5. **Tableau de bord** : « Tâches en cours » (confondu avec le menu Tâches) devient « Traitements en
   cours » ; « Fragments » devient « Passages indexés » ; « postgres » et « qdrant » deviennent
   « Base de données » et « Index de recherche » ; pluriels justes ; « Aucun avis sur 30 jours ».
6. **Documents** : « Passages » au lieu de « Fragments » ; format et nombre de passages masqués sur
   téléphone (classe `m-hide`), fiches plus compactes.
7. **Réponses** : un renvoi cité deux fois ouvrait deux aperçus superposés, et l'aperçu restait par-dessus
   le panneau des sources après un toucher ; Échap ne fermait pas le menu d'export.
8. **Textes** : Mes documents ne parle plus d'IA en ligne quand l'organisation est en IA locale ; icônes
   des agents nommées en français pour les lecteurs d'écran ; exemple « Assistant RH » au lieu d'un bail ;
   accueil de l'assistant sans tiret.

Écarté après examen : renuméroter à l'écran les renvois quand le serveur en retire un (l'export PDF et
Word garderait l'ancienne numérotation) ; « Modèle local · Modèle local » (artefact du modèle de test).

Tests : `ruff` propre ; Python hors intégration 372 réussis (1 échec OCR réseau connu) ; intégration
169 réussis (2 échecs OCR réseau connus) ; `tsc`, 94 tests vitest et construction Vite réussis.
