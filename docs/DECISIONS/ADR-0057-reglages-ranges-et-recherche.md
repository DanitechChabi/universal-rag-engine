# ADR-0057 — Réglages rangés en familles et « Trouver un réglage »

- Statut : **acceptée** (9 décembre 2026, demande du porteur du projet : « les paramètres sont
  éparpillés, mets en ordre et fais une barre de recherche bien placée et originale »)
- Remplace en partie : ADR-0054 §2 (onglets « essentiels » et « Plus de réglages »)

## Contexte

L'administration comptait dix onglets, dont six cachés sous « Plus de réglages ». L'onglet
« Réglages » mêlait des sujets sans rapport : qualité des réponses de l'IA, mot de passe oublié,
durées de conservation, dépôt de documents personnels. Pour trouver un réglage, il fallait savoir
dans quel onglet il avait été rangé.

## Décision

1. **Une seule place par réglage, quatre familles** affichées au-dessus des onglets, avec une
   couleur chacune :
   - **Personnes** : Utilisateurs, Groupes, Comptes liés, Connexion (Google, GitHub et
     « Mot de passe oublié ») ;
   - **Documents** : Accès aux documents, Dépôt et conservation (« Mes documents », durées de
     conservation) ;
   - **Assistant** : Intelligence artificielle (politique, recherche sur internet, **qualité des
     réponses**, modèles, fournisseurs, plafonds, consommation) ;
   - **Système** : Activité, Sauvegardes, Licence.

   Tous les onglets sont visibles ; « Plus de réglages » disparaît (la recherche rend la mise à
   l'écart inutile). Les adresses existantes (`?onglet=…`) restent valables.
2. **« Trouver un réglage »** dans l'en-tête de l'administration, à droite du titre (sous le titre
   sur téléphone) :
   - un index (`apps/web/src/settingsIndex.ts`) décrit chaque réglage : titre, phrase, famille,
     onglet et mots de l'utilisateur (« budget », « qui voit », « rgpd »…) ; il couvre aussi
     **Mon compte** ;
   - recherche locale, sans appel réseau : sans accents ni majuscules, tous les mots exigés,
     une faute de frappe tolérée à partir de 4 lettres (deux à partir de 8) ; le titre l'emporte
     sur les synonymes ;
   - résultats en liste accessible (`combobox` / `listbox`, ↑ ↓, Entrée, Échap), mots trouvés
     surlignés, chemin « Famille › Onglet » ; saisie vide : les familles à parcourir ; aucun
     résultat : des pistes cliquables ; exemples qui défilent dans la saisie ; touche **/** ;
   - le choix ouvre l'onglet (`?onglet=…&reglage=…`), attend que l'écran soit complet, fait venir
     la carte en vue, lui donne le focus et l'entoure d'un **halo doré** qui s'efface ; la
     mise en lumière n'est pas rejouée au rechargement ;
   - mouvement réduit respecté (pas de défilement animé, halo fixe puis effacé) ; saisie en 16 px
     sur téléphone (pas de zoom automatique), raccourcis clavier masqués sur écran tactile.
3. Tout reste filtré par les rôles existants : la recherche n'apparaît que dans l'administration
   (administrateurs d'organisation) et ne donne accès à rien de plus.

## Alternatives écartées

- **Palette de commandes globale (Ctrl+K)** : utile, mais l'assistant utilise déjà « / » et les
  utilisateurs simples n'ont presque aucun réglage ; une recherche placée là où sont les réglages
  est plus lisible.
- **Recherche côté serveur** : inutile pour une trentaine d'entrées ; locale, elle est
  instantanée, hors ligne et ne journalise rien.
- **Garder « Plus de réglages »** : c'est ce qui rendait les réglages introuvables.

## Conséquences

- Un nouveau réglage doit être ajouté à l'index avec l'identifiant de sa carte
  (`id="reglage-<id>"`) ; un test vérifie que chaque entrée vise un onglet existant de sa famille
  et que chaque onglet a au moins une entrée.
- Tests : `settingsIndex.test.ts` (8 tests) et le parcours Playwright « trouver un réglage ».
- Guide administrateur mis à jour (§2, §6.5, §9, §11).
