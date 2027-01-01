// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Essai sans inscription : huit métiers, trois documents fictifs chacun, et les réponses qu'on y trouve (ADR-0123).
   Tout est inventé pour la page. « c » : idées que la question doit contenir (un mot de chaque groupe suffit) ;
   « b » : mots qui départagent deux réponses proches ; « src » : document, page, passages à surligner. */
window.RAGORIA_ESSAI = {
  langue: "fr",
  metiers: [
    {
      id: "archives", nom: "Archives", ico: "i-box", lieu: "Archives de la commune de Rivemar", profil: "Archiviste ou documentaliste",
      page: "/archivistes/", lien: "Ragoria pour les archivistes",
      docs: {
        pv: {
          t: "Procès-verbal d’attribution", s: "Scan de 1998", f: "8A_PV_attribution_19980312.pdf", n: 4, g: "scan",
          p: { 2: [
            ["h", "Objet du marché"],
            ["p", "a", "Construction d’un dispensaire de huit salles au quartier Zongo, avec clôture et logement du gardien."],
            ["h", "Offres reçues"],
            ["p", "b", "Cinq entreprises ont remis une offre avant la date limite du 27 février 1998. Une sixième offre, arrivée en retard, n’a pas été ouverte."],
            ["h", "Décision"],
            ["p", "c", "La commission attribue le marché à l’entreprise Sèdjro Bâtiment, pour un montant de 18 450 000 FCFA."],
            ["p", "d", "Les travaux dureront sept mois à compter de l’ordre de service."],
            ["p", "e", "Fait à Rivemar, le 12 mars 1998."]
          ] }
        },
        bord: {
          t: "Bordereau de versement", s: "Direction technique, 2019", f: "Bordereau_versement_20190614.pdf", n: 3, g: "tableau",
          p: { 1: [
            ["h", "Versement n° 2019-04"],
            ["p", "a", "Service versant : Direction technique. Date du versement : 14 juin 2019."],
            ["p", "b", "Douze boîtes, soit 1,2 mètre linéaire. Dates extrêmes : 1994-2006."],
            ["t", ["Boîte", "Cote", "Contenu", "Emplacement"], [
              ["r4", "4", "8A2.2.4", "Marché de la gare routière, 1996", "Magasin 2, travée 5"],
              ["r5", "5", "8A2.2.5", "Marché du dispensaire, 1998", "Magasin 2, travée 5"],
              ["r6", "6", "8A2.2.6", "Réfection de trois écoles, 1999", "Magasin 2, travée 6"]
            ]]
          ] }
        },
        tg: {
          t: "Tableau de gestion", s: "Excel, version 2", f: "Tableau_de_gestion_V02.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Type de document", "Durée (DUA)", "Sort final"], [
              ["m", "Dossiers de marchés publics", "10 ans après la réception définitive", "Conservation"],
              ["o", "Bons de commande", "10 ans", "Élimination"],
              ["k", "Courrier ordinaire", "2 ans", "Élimination"]
            ]],
            ["p", "v", "Aucune élimination sans bordereau visé."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Qui a obtenu le marché du dispensaire ?",
          c: [["obtenu", "attribue", "attributaire", "gagne", "remporte", "entreprise", "titulaire", "prix", "montant", "combien", "cout", "coute", "somme", "construit", "construction", "batiment", "qui"], ["dispensaire", "marche", "travaux", "chantier", "sedjro"]],
          b: ["dispensaire", "prix", "obtenu", "entreprise", "montant", "attribue"],
          r: "**Sèdjro Bâtiment**, pour **18 450 000 FCFA**. La commission a décidé le 12 mars 1998[1].", src: [["pv", 2, ["c", "e"]]] },
        { s: 2, q: "Où est rangé le dossier du dispensaire ?",
          c: [["boite", "carton", "ou", "range", "cote", "magasin", "travee", "emplacement", "trouve", "localisation", "etagere", "cherche", "recherche", "retrouver"], ["dispensaire", "dossier", "marche"]],
          b: ["boite", "range", "cote", "magasin", "ou", "dispensaire"],
          r: "Dans la **boîte 5**, cote **8A2.2.5**, magasin 2, travée 5[1].", src: [["bord", 1, ["r5"]]] },
        { s: 3, q: "Combien de temps garder un marché public ?",
          c: [["temps", "duree", "dua", "garder", "conserver", "conservation", "longtemps", "annee", "an", "eliminer", "detruire", "jeter", "sort", "final"], ["marche", "public", "dossier"]],
          b: ["garder", "conserver", "temps", "duree", "public", "dua", "marches", "longtemps", "annee", "eliminer", "detruire"],
          r: "**10 ans après la réception définitive**. Ensuite, le tableau de gestion demande de le conserver, sans élimination[1].", src: [["tg", 1, ["m"]]] },
        { s: 4, q: "Retrace le marché du dispensaire.",
          c: [["retrace", "histoire", "historique", "chronologie", "frise", "etape", "deroule", "parcours"]],
          b: ["dispensaire", "marche"],
          r: "Voici les trois dates que donnent vos documents.",
          l: [["27 févr. 1998", "Date limite pour remettre une offre[1]"], ["12 mars 1998", "Marché attribué à Sèdjro Bâtiment[1]"], ["14 juin 2019", "Dossier versé aux archives[2]"]],
          src: [["pv", 2, ["b", "c", "e"]], ["bord", 1, ["a", "r5"]]] },
        { q: "Combien d’entreprises ont remis une offre ?",
          c: [["offre", "candidat", "soumission", "soumissionnaire", "concurrent", "participe", "repondu"]],
          r: "**Cinq** entreprises ont remis leur offre à temps. Une sixième est arrivée en retard et n’a pas été ouverte[1].", src: [["pv", 2, ["b"]]] },
        { q: "Combien de temps ont duré les travaux ?",
          c: [["duree", "temps", "duré", "durent", "mois", "delai"], ["travaux", "chantier", "construction"]],
          b: ["travaux", "chantier"],
          r: "**Sept mois** étaient prévus, à compter de l’ordre de service[1].", src: [["pv", 2, ["d"]]] },
        { q: "Que devait-on construire ?",
          c: [["salle", "gardien", "cloture", "quartier", "zongo", "objet", "construire", "batir", "batiment"]],
          r: "Un **dispensaire de huit salles** au quartier Zongo, avec une clôture et un logement pour le gardien[1].", src: [["pv", 2, ["a"]]] },
        { q: "À quelle date le marché a-t-il été attribué ?",
          c: [["quand", "date", "jour"], ["attribue", "attribution", "decision", "signe", "commission", "marche"]],
          b: ["quand", "date", "attribue"],
          r: "Le **12 mars 1998**[1].", src: [["pv", 2, ["c", "e"]]] },
        { q: "Quel service a versé ces dossiers, et quand ?",
          c: [["versement", "verse", "versant", "transfere", "transfert", "depose", "remis", "arrive", "entre"]], b: ["archives", "quand", "service"],
          r: "La **Direction technique**, le **14 juin 2019**[1].", src: [["bord", 1, ["a"]]] },
        { q: "Combien de boîtes compte le versement ?",
          c: [["combien", "nombre", "volume", "metre", "lineaire", "metrage"], ["boite", "carton", "versement", "metre", "lineaire", "metrage"]],
          b: ["boite", "versement", "lineaire", "nombre"],
          r: "**Douze boîtes**, soit 1,2 mètre linéaire, pour des documents de 1994 à 2006[1].", src: [["bord", 1, ["b"]]] },
        { q: "Où est le dossier des écoles ?",
          c: [["ecole", "scolaire"]], w: 3, b: ["dossier", "boite", "ou"],
          r: "Dans la **boîte 6**, cote **8A2.2.6**, magasin 2, travée 6. Il date de 1999[1].", src: [["bord", 1, ["r6"]]] },
        { q: "Où est le dossier de la gare routière ?",
          c: [["gare", "routiere"]], w: 3, b: ["dossier", "boite", "ou"],
          r: "Dans la **boîte 4**, cote **8A2.2.4**, magasin 2, travée 5. Il date de 1996[1].", src: [["bord", 1, ["r4"]]] },
        { q: "Que prévoit le tableau de gestion ?",
          c: [["tableau", "prevoit", "regle"]], b: ["gestion"],
          r: "Une durée et un sort final pour chaque type de document.",
          m: [["", "Durée (DUA)", "Sort final"], ["Marchés publics", "10 ans après la réception définitive[1]", "Conservation[1]"], ["Bons de commande", "10 ans[1]", "Élimination[1]"], ["Courrier ordinaire", "2 ans[1]", "Élimination[1]"]],
          src: [["tg", 1, ["m", "o", "k"]]] },
        { q: "Peut-on éliminer les bons de commande ?",
          c: [["bon", "bons", "commande"]],
          r: "Oui, **après 10 ans**, et avec un bordereau visé[1].", src: [["tg", 1, ["o", "v"]]] },
        { q: "Que faire du courrier ordinaire ?",
          c: [["courrier", "lettre", "correspondance"]],
          r: "Le garder **2 ans**, puis l’éliminer avec un bordereau visé[1].", src: [["tg", 1, ["k", "v"]]] },
        { q: "Que faut-il pour éliminer un document ?",
          c: [["eliminer", "elimination", "detruire", "jeter", "destruction"]],
          r: "Un **bordereau visé**, dans tous les cas[1]. Le tableau de gestion donne la durée à respecter avant.", src: [["tg", 1, ["v"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "En 1998, la commune attribue la construction d’un dispensaire à **Sèdjro Bâtiment**[1]. Le dossier arrive aux archives en 2019, dans la boîte 5[2]. Le tableau de gestion demande de garder ces dossiers dix ans, puis de les conserver[3].", src: [["pv", 2, ["a", "c", "e"]], ["bord", 1, ["a", "r5"]], ["tg", 1, ["m"]]] }
      ],
      hors: "Qui était maire en 1998 ?"
    },
    {
      id: "mairie", nom: "Mairie", ico: "i-bank", lieu: "Mairie de Rivemar", profil: "Administration publique",
      page: "/administrations/", lien: "Ragoria pour les mairies",
      docs: {
        arr: {
          t: "Arrêté sur le marché central", s: "PDF, 2024", f: "Arrete_2024_018.pdf", n: 3, g: "acte",
          p: { 2: [
            ["h", "Article 2. Horaires"],
            ["p", "a", "Le marché central est ouvert tous les jours, de 6 heures à 19 heures."],
            ["h", "Article 3. Redevance"],
            ["p", "b", "Chaque étal paie une redevance de 200 FCFA par jour, contre un reçu numéroté."],
            ["h", "Article 5. Étals inoccupés"],
            ["p", "c", "Un étal laissé vide pendant trente jours sans motif est attribué à un autre commerçant."],
            ["h", "Article 7. Entrée en vigueur"],
            ["p", "d", "Le présent arrêté s’applique à partir du 1er avril 2024."]
          ] }
        },
        del: {
          t: "Délibération sur le budget", s: "Scan de 2026", f: "Deliberation_2026_03_budget.pdf", n: 5, g: "scan",
          p: { 3: [
            ["h", "Décision"],
            ["p", "a", "Le conseil communal adopte le budget 2026, arrêté à 412 000 000 FCFA en recettes et en dépenses."],
            ["p", "b", "65 000 000 FCFA sont réservés à la réfection de trois écoles primaires."],
            ["p", "c", "40 000 000 FCFA vont à l’entretien des pistes rurales."],
            ["p", "d", "Adopté le 27 mars 2026 par 17 voix pour et 4 voix contre."]
          ] }
        },
        gui: {
          t: "Guide du guichet d’état civil", s: "Word, 12 pages", f: "Guide_guichet_etat_civil.docx", n: 12, g: "texte",
          p: { 4: [
            ["h", "Copie d’un acte de naissance"],
            ["p", "a", "Le demandeur présente une pièce d’identité et donne le numéro de l’acte. Sans numéro, il indique la date et le lieu de naissance."],
            ["p", "b", "La copie est remise sous trois jours ouvrables. Elle coûte 500 FCFA."],
            ["h", "Demande faite par un proche"],
            ["p", "c", "Le proche apporte en plus une procuration signée et la copie de la pièce d’identité de la personne."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Quelles pièces pour un acte de naissance ?",
          c: [["naissance", "acte", "copie", "extrait"], ["piece", "papier", "document", "faut", "apporter", "fournir", "besoin", "presenter", "obtenir", "demander", "comment", "avoir", "veux", "voudrais", "cherche"]],
          b: ["piece", "naissance", "papier", "apporter"],
          r: "Une **pièce d’identité** et le **numéro de l’acte**. Sans numéro, la date et le lieu de naissance suffisent[1]. Un proche apporte en plus une procuration signée et la copie de la pièce d’identité de la personne[1].", src: [["gui", 4, ["a", "c"]]] },
        { s: 2, q: "Combien paie un étal au marché central ?",
          c: [["combien", "prix", "redevance", "taxe", "paie", "payer", "cout", "coute", "tarif", "montant"], ["etal", "marche", "place", "commercant", "vendeur", "vendeuse", "redevance"]],
          b: ["etal", "redevance", "marche", "paie"],
          r: "**200 FCFA par jour**, contre un reçu numéroté[1].", src: [["arr", 2, ["b"]]] },
        { s: 3, q: "Quelle somme pour les écoles en 2026 ?",
          c: [["ecole", "scolaire", "education"]], b: ["reparer", "refaire", "renover", "refection", "travaux", "budget"],
          r: "**65 000 000 FCFA**, pour refaire trois écoles primaires. Le budget total est de 412 000 000 FCFA[1].", src: [["del", 3, ["a", "b"]]] },
        { s: 4, q: "Que devient un étal laissé vide ?",
          c: [["vide", "inoccupe", "abandonne", "libre", "absent"], ["etal", "place", "marche", "commercant"]],
          b: ["vide", "etal", "inoccupe", "retire", "place"],
          r: "Après **trente jours sans motif**, il est attribué à un autre commerçant[1].", src: [["arr", 2, ["c"]]] },
        { q: "À quelle heure ouvre le marché ?",
          c: [["heure", "horaire", "ouvre", "ouvert", "ouverture", "ferme", "fermeture", "dimanche", "samedi", "lundi", "ferie"]],
          b: ["marche"],
          r: "Tous les jours, **de 6 heures à 19 heures**[1].", src: [["arr", 2, ["a"]]] },
        { q: "Depuis quand l’arrêté s’applique-t-il ?",
          c: [["arrete", "applique", "vigueur", "reglement"], ["quand", "date", "depuis", "vigueur", "applique"]],
          r: "Depuis le **1er avril 2024**[1].", src: [["arr", 2, ["d"]]] },
        { q: "Quel est le budget de la commune ?",
          c: [["budget", "recette", "depense"]],
          b: ["total", "commune"],
          r: "**412 000 000 FCFA** pour 2026, en recettes et en dépenses[1].", src: [["del", 3, ["a"]]] },
        { q: "Combien pour les pistes rurales ?",
          c: [["piste", "route", "rurale", "voirie"]],
          r: "**40 000 000 FCFA**, pour l’entretien[1].", src: [["del", 3, ["c"]]] },
        { q: "Comment le conseil a-t-il voté ?",
          c: [["vote", "voix", "contre", "adopte", "conseil", "conseiller"]], w: 1,
          r: "Le budget est passé le 27 mars 2026 avec **17 voix pour et 4 contre**[1].", src: [["del", 3, ["d"]]] },
        { q: "Combien coûte la copie, et en combien de temps ?",
          c: [["copie", "acte", "naissance"], ["prix", "cout", "coute", "combien", "delai", "temps", "jour", "attendre", "tarif", "payer", "quand"]],
          b: ["prix", "delai", "coute", "temps", "tarif", "combien"],
          r: "**500 FCFA**, et la copie est remise **sous trois jours ouvrables**[1].", src: [["gui", 4, ["b"]]] },
        { q: "Un proche peut-il demander l’acte à ma place ?",
          c: [["proche", "procuration", "parent", "famille", "place", "frere", "soeur", "mari", "femme", "autre"], ["acte", "copie", "demander", "retirer", "naissance", "procuration", "proche"]],
          b: ["proche", "procuration", "parent", "famille", "frere", "soeur"],
          r: "Oui, avec une **procuration signée** et la copie de la pièce d’identité de la personne, en plus de la sienne[1].", src: [["gui", 4, ["a", "c"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "L’arrêté fixe les horaires du marché et la redevance de **200 FCFA par jour**[1]. Le conseil a voté un budget de **412 000 000 FCFA** pour 2026[2]. Le guide explique comment délivrer une copie d’acte de naissance[3].", src: [["arr", 2, ["a", "b"]], ["del", 3, ["a"]], ["gui", 4, ["a", "b"]]] }
      ],
      hors: "Combien d’habitants compte la commune ?"
    },
    {
      id: "notaire", nom: "Notaire, avocat", ico: "i-scale", lieu: "Une étude notariale", profil: "Notaire ou huissier",
      page: "/notaires-avocats/", lien: "Ragoria pour les notaires et avocats",
      docs: {
        bail: {
          t: "Bail commercial", s: "PDF, 9 pages", f: "Bail_rue_des_Palmiers.pdf", n: 9, g: "acte",
          p: { 4: [
            ["h", "Article 4. Durée"],
            ["p", "a", "Le bail est conclu pour trois ans, du 1er janvier 2025 au 31 décembre 2027."],
            ["h", "Article 5. Loyer"],
            ["p", "b", "Le loyer mensuel est fixé à 450 000 FCFA, payable au plus tard le 5 de chaque mois."],
            ["h", "Article 6. Dépôt de garantie"],
            ["p", "c", "Le preneur verse 900 000 FCFA à la signature."],
            ["h", "Article 9. Résiliation"],
            ["p", "d", "Chaque partie peut mettre fin au bail avec un préavis de six mois, donné par acte d’huissier."],
            ["h", "Article 10. Sous-location"],
            ["p", "e", "La sous-location est interdite sans l’accord écrit du bailleur."]
          ] }
        },
        ave: {
          t: "Avenant n° 1", s: "Scan de 2026", f: "Avenant_1_rue_des_Palmiers.pdf", n: 2, g: "scan",
          p: { 1: [
            ["h", "Article 1. Nouveau loyer"],
            ["p", "a", "À compter du 1er janvier 2027, le loyer mensuel est porté à 495 000 FCFA. Cette clause remplace l’article 5 du bail."],
            ["h", "Article 2. Autres clauses"],
            ["p", "b", "Les autres clauses du bail restent inchangées."],
            ["p", "c", "Signé par les deux parties le 4 décembre 2026."]
          ] }
        },
        com: {
          t: "Compromis de vente", s: "Word, parcelle 214", f: "Compromis_parcelle_214.docx", n: 6, g: "texte",
          p: { 3: [
            ["h", "Bien vendu"],
            ["p", "a", "La parcelle n° 214, d’une superficie de 500 m²."],
            ["h", "Prix"],
            ["p", "b", "32 000 000 FCFA. L’acquéreur verse à la signature un acompte de 10 %, soit 3 200 000 FCFA."],
            ["h", "Condition"],
            ["p", "c", "La vente est conclue sous réserve de la délivrance du titre foncier au vendeur."],
            ["p", "d", "Sans titre foncier avant le 30 juin 2027, l’acompte est rendu à l’acquéreur."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Quel est le loyer en 2027 ?",
          c: [["loyer", "mensualite", "locataire", "louer", "location"]],
          b: ["aujourd", "actuel", "2027", "nouveau", "maintenant", "augmente", "hausse", "baisse", "mensuel", "cher"],
          r: "**495 000 FCFA par mois** depuis le 1er janvier 2027, d’après l’avenant[1]. Le bail d’origine prévoyait 450 000 FCFA[2].", src: [["ave", 1, ["a"]], ["bail", 4, ["b"]]] },
        { s: 2, q: "Quel préavis pour quitter le local ?",
          c: [["preavis", "quitter", "resilier", "resiliation", "rompre", "partir", "fin", "terminer", "conge"]],
          b: ["preavis", "bail", "local"],
          r: "**Six mois**, par acte d’huissier. La règle vaut pour les deux parties[1].", src: [["bail", 4, ["d"]]] },
        { s: 3, q: "Qu’est-ce qui bloque la vente du terrain ?",
          c: [["bloque", "condition", "attend", "attente", "reserve", "titre", "foncier", "suspensive", "manque", "retarde", "empeche", "faite", "conclue", "definitive", "terminee"]],
          b: ["vente", "parcelle", "214"],
          r: "Elle attend la **délivrance du titre foncier au vendeur**[1]. Sans titre avant le 30 juin 2027, l’acompte est rendu à l’acquéreur[1].", src: [["com", 3, ["c", "d"]]] },
        { s: 4, q: "Compare le bail et l’avenant.",
          c: [["compare", "comparer", "comparaison", "difference", "change", "changement", "modifie", "modification"]],
          b: ["bail", "avenant"],
          r: "Seul le loyer change.",
          m: [["", "Bail", "Avenant n° 1"], ["Loyer mensuel", "450 000 FCFA[1]", "495 000 FCFA[2]"], ["À partir du", "1er janvier 2025[1]", "1er janvier 2027[2]"], ["Autres clauses", "Articles 4 à 10[1]", "Inchangées[2]"]],
          src: [["bail", 4, ["a", "b"]], ["ave", 1, ["a", "b"]]] },
        { q: "Combien de temps dure le bail ?",
          c: [["duree", "dure", "temps", "expire", "echeance", "annee", "termine"], ["bail", "contrat", "location"]],
          b: ["duree", "dure", "expire", "temps"],
          r: "**Trois ans**, du 1er janvier 2025 au 31 décembre 2027[1].", src: [["bail", 4, ["a"]]] },
        { q: "Quel est le dépôt de garantie ?",
          c: [["depot", "garantie", "caution"]],
          r: "**900 000 FCFA**, versés à la signature[1].", src: [["bail", 4, ["c"]]] },
        { q: "Quel jour payer le loyer ?",
          c: [["payer", "paiement", "payable", "regler", "quand", "jour"], ["loyer"]],
          b: ["quand", "jour", "payable", "payer"],
          r: "Au plus tard **le 5 de chaque mois**[1].", src: [["bail", 4, ["b"]]] },
        { q: "Le locataire peut-il sous-louer ?",
          c: [["sous", "souslouer", "souslocation"]], w: 3, b: ["autorisee", "droit", "permis", "interdit", "possible", "locataire"],
          r: "Non, sauf avec **l’accord écrit du bailleur**[1].", src: [["bail", 4, ["e"]]] },
        { q: "Quel est le prix de la parcelle 214 ?",
          c: [["prix", "combien", "coute", "cout", "vaut", "montant", "valeur"], ["parcelle", "terrain", "vente", "214", "vendu"]],
          b: ["prix", "parcelle", "coute"],
          r: "**32 000 000 FCFA**, dont un acompte de 3 200 000 FCFA à la signature[1].", src: [["com", 3, ["b"]]] },
        { q: "Quel est l’acompte ?",
          c: [["acompte", "avance", "arrhes"]], b: ["titre", "foncier", "rendu", "rembourse"],
          r: "**10 % du prix, soit 3 200 000 FCFA**, versés à la signature[1]. Il est rendu à l’acquéreur si le titre foncier n’arrive pas avant le 30 juin 2027[1].", src: [["com", 3, ["b", "d"]]] },
        { q: "Quelle est la surface de la parcelle ?",
          c: [["surface", "superficie", "taille", "grande", "metre", "m2", "mesure"]], w: 3, b: ["parcelle", "terrain"],
          r: "**500 m²**[1].", src: [["com", 3, ["a"]]] },
        { q: "Quelle est la date limite pour le titre foncier ?",
          c: [["limite", "avant", "delai", "date", "quand"], ["titre", "foncier", "vente", "parcelle"]],
          b: ["limite", "date", "quand"],
          r: "Le **30 juin 2027**. Après cette date, l’acompte est rendu à l’acquéreur[1].", src: [["com", 3, ["d"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "Un local est loué trois ans, avec un préavis de six mois[1]. Le loyer passe à **495 000 FCFA** en 2027[2]. La vente de la parcelle 214, à **32 000 000 FCFA**, attend le titre foncier[3].", src: [["bail", 4, ["a", "d"]], ["ave", 1, ["a"]], ["com", 3, ["a", "b", "c"]]] }
      ],
      hors: "Qui est le voisin de la parcelle 214 ?"
    },
    {
      id: "banque", nom: "Banque, microfinance", ico: "i-coins", lieu: "Une caisse de microfinance", profil: "Banque ou microfinance",
      page: "/banques-microfinance/", lien: "Ragoria pour les banques",
      docs: {
        conv: {
          t: "Convention de crédit", s: "PDF, prêt 2041", f: "Convention_2041.pdf", n: 6, g: "acte",
          p: { 2: [
            ["p", "a", "La Caisse Horizon prête 25 000 000 FCFA aux Établissements Koffi & Fils."],
            ["p", "b", "Le taux est de 9,5 % l’an. Le prêt se rembourse en 36 mensualités, à partir du 1er avril 2026."],
            ["p", "c", "En garantie, l’emprunteur donne en gage la machine d’impression financée."],
            ["p", "d", "Une mensualité en retard de plus de dix jours entraîne une pénalité de 2 % du montant dû."],
            ["p", "e", "Fait en deux exemplaires, le 10 février 2026. Les fonds sont versés le 1er mars 2026."]
          ] }
        },
        pv: {
          t: "Procès-verbal du comité", s: "Word, février 2026", f: "PV_comite_credit_20260203.docx", n: 5, g: "texte",
          p: { 3: [
            ["h", "Point 4. Dossier 2041"],
            ["p", "a", "Demande reçue le 12 janvier 2026, pour l’achat d’une machine d’impression."],
            ["p", "b", "Avis favorable le 3 février 2026, à condition que la machine soit donnée en gage."],
            ["h", "Point 5. Dossier 2044"],
            ["p", "c", "Décision reportée : il manque les états financiers de 2025."]
          ] }
        },
        pol: {
          t: "Politique de crédit", s: "PDF, version 3", f: "Politique_credit_V3.pdf", n: 18, g: "acte",
          p: { 7: [
            ["h", "Garanties"],
            ["p", "a", "Sans garantie, un prêt ne dépasse pas 3 000 000 FCFA."],
            ["h", "Contrôle"],
            ["p", "b", "Au-delà de 10 000 000 FCFA, le visa du service conformité est obligatoire."],
            ["h", "Délai"],
            ["p", "c", "Un dossier complet est instruit en dix jours ouvrés."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Quelle garantie couvre le prêt 2041 ?",
          c: [["garantie", "gage", "caution", "couvre", "surete", "nantissement", "hypotheque"]],
          b: ["2041", "pret"],
          r: "La **machine d’impression** achetée avec le prêt, donnée en gage[1]. Le comité en avait fait une condition[2].", src: [["conv", 2, ["c"]], ["pv", 3, ["b"]]] },
        { s: 2, q: "Retrace le dossier 2041.",
          c: [["retrace", "histoire", "historique", "chronologie", "frise", "etape", "deroule", "parcours"]],
          b: ["2041", "dossier"],
          r: "Quatre dates, tirées de deux documents.",
          l: [["12 janv. 2026", "Demande reçue[1]"], ["3 févr. 2026", "Avis favorable du comité[1]"], ["10 févr. 2026", "Signature de la convention[2]"], ["1er mars 2026", "Versement des fonds[2]"]],
          src: [["pv", 3, ["a", "b"]], ["conv", 2, ["e"]]] },
        { s: 3, q: "Le prêt 2041 a-t-il besoin d’un visa ?",
          c: [["visa", "conformite", "controle"]],
          b: ["2041", "pret"],
          r: "**Oui**. Le visa est obligatoire au-delà de 10 000 000 FCFA[1], et ce prêt est de 25 000 000 FCFA[2].", src: [["pol", 7, ["b"]], ["conv", 2, ["a"]]] },
        { s: 4, q: "Que se passe-t-il en cas de retard ?",
          c: [["retard", "penalite", "impaye", "sanction", "amende"]],
          b: ["paiement", "mensualite", "client", "emprunteur", "paie", "rembourse"],
          r: "Après **dix jours de retard**, une pénalité de **2 % du montant dû** s’applique[1].", src: [["conv", 2, ["d"]]] },
        { q: "Quel est le montant du prêt ?",
          c: [["montant", "combien", "somme", "emprunte", "capital"], ["pret", "credit", "2041", "koffi", "emprunte", "accorde"]],
          b: ["montant", "combien", "somme"],
          r: "**25 000 000 FCFA**, prêtés aux Établissements Koffi & Fils[1].", src: [["conv", 2, ["a"]]] },
        { q: "Quel est le taux du prêt ?",
          c: [["taux", "interet", "pourcentage"]],
          r: "**9,5 % l’an**[1].", src: [["conv", 2, ["b"]]] },
        { q: "Sur quelle durée le prêt se rembourse-t-il ?",
          c: [["duree", "rembourse", "remboursement", "mensualite", "mois", "echeance", "longtemps"]],
          b: ["duree", "rembourse", "mensualite", "premiere", "commence"],
          r: "**36 mensualités**, à partir du 1er avril 2026[1].", src: [["conv", 2, ["b"]]] },
        { q: "Quel est le plafond d’un prêt sans garantie ?",
          c: [["plafond", "maximum", "limite", "depasser", "sans", "jusqu"], ["garantie", "pret", "credit"]],
          b: ["sans", "plafond", "maximum", "limite"],
          r: "**3 000 000 FCFA**[1].", src: [["pol", 7, ["a"]]] },
        { q: "En combien de temps un dossier est-il instruit ?",
          c: [["temps", "delai", "instruit", "instruction", "traite", "traitement", "attendre", "reponse"], ["dossier", "demande", "instruit", "instruction", "traitement", "delai"]],
          b: ["instruit", "delai", "traitement"],
          r: "En **dix jours ouvrés**, si le dossier est complet[1].", src: [["pol", 7, ["c"]]] },
        { q: "Pourquoi le dossier 2044 est-il bloqué ?",
          c: [["2044"]],
          r: "La décision est reportée : il manque les **états financiers de 2025**[1].", src: [["pv", 3, ["c"]]] },
        { q: "Quand les fonds ont-ils été versés ?",
          c: [["fonds", "verse", "versement", "decaissement", "debloque", "argent"]],
          b: ["quand", "date"],
          r: "Le **1er mars 2026**[1].", src: [["conv", 2, ["e"]]] },
        { q: "Qu’a décidé le comité ?",
          c: [["comite", "avis", "decide", "decision", "accepte", "refuse", "approuve", "valide"]],
          r: "**Avis favorable** au dossier 2041, si la machine est donnée en gage. Le dossier 2044 est reporté[1].", src: [["pv", 3, ["b", "c"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "La caisse prête **25 000 000 FCFA** à Koffi & Fils, sur 36 mois[1]. Le comité a donné son accord le 3 février 2026[2]. La politique de crédit demande un visa au-delà de 10 000 000 FCFA[3].", src: [["conv", 2, ["a", "b"]], ["pv", 3, ["b"]], ["pol", 7, ["b"]]] }
      ],
      hors: "Quel est le chiffre d’affaires de Koffi & Fils ?"
    },
    {
      id: "rh", nom: "Ressources humaines", ico: "i-people", lieu: "Le service du personnel d’une PME", profil: "Entreprise",
      page: "/ressources-humaines/", lien: "Ragoria pour les ressources humaines",
      docs: {
        reg: {
          t: "Règlement intérieur", s: "PDF, 24 pages", f: "Reglement_interieur.pdf", n: 24, g: "acte",
          p: { 9: [
            ["h", "Article 31. Congés payés"],
            ["p", "a", "Le salarié a droit à 24 jours ouvrables de congé par an, plus un jour après deux ans d’ancienneté."],
            ["h", "Article 32. Maladie"],
            ["p", "b", "Le salarié prévient son responsable le jour même et remet un certificat médical sous 48 heures."],
            ["h", "Article 35. Retards"],
            ["p", "c", "Au troisième retard non justifié dans le même mois, le salarié reçoit un avertissement écrit."]
          ] }
        },
        note: {
          t: "Note de service, congés", s: "Scan signé", f: "Note_conges_2027.pdf", n: 1, g: "scan",
          p: { 1: [
            ["p", "a", "Les demandes de congé se déposent au moins quinze jours avant le départ."],
            ["p", "b", "Du 15 juillet au 31 août, deux personnes au plus sont absentes en même temps dans chaque service."],
            ["p", "c", "Les jours restants de 2026 peuvent être pris jusqu’au 31 mars 2027."]
          ] }
        },
        tel: {
          t: "Accord sur le télétravail", s: "Word, 4 pages", f: "Accord_teletravail.docx", n: 4, g: "texte",
          p: { 2: [
            ["p", "a", "Après six mois dans l’entreprise, un salarié peut télétravailler deux jours par semaine."],
            ["p", "b", "Le mardi, tout le monde est présent."],
            ["p", "c", "L’entreprise fournit l’ordinateur et verse 10 000 FCFA par mois pour la connexion Internet."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Combien de jours de congé après deux ans ?",
          c: [["combien", "nombre", "droit", "jour", "annuel", "ancienne"], ["conge", "vacance", "anciennete", "ancienne", "repos"]],
          b: ["combien", "jour", "ans", "droit", "deux", "anciennete"],
          calc: 1, r: "**25 jours ouvrables** : 24 jours par an, plus un jour après deux ans d’ancienneté[1].", src: [["reg", 9, ["a"]]] },
        { s: 2, q: "Quand déposer ma demande de congé ?",
          c: [["quand", "avant", "avance", "deposer", "demander", "demande", "poser", "delai", "prevenir"], ["conge", "vacance", "depart"]],
          b: ["quand", "deposer", "demande", "poser", "avance"],
          r: "Au moins **quinze jours avant le départ**[1]. Du 15 juillet au 31 août, deux personnes au plus sont absentes en même temps dans chaque service[1].", src: [["note", 1, ["a", "b"]]] },
        { s: 3, q: "Qui a droit au télétravail ?",
          c: [["teletravail", "teletravailler", "travailler", "distance", "maison", "domicile"]],
          b: ["droit", "qui", "combien", "travailler"],
          r: "Tout salarié **après six mois** dans l’entreprise, deux jours par semaine. Le mardi, tout le monde est présent[1].", src: [["tel", 2, ["a", "b"]]] },
        { s: 4, q: "Que faire en cas de maladie ?",
          c: [["maladie", "malade", "certificat", "medical", "arret", "medecin"]], b: ["prevenir", "delai", "justificatif", "heure"],
          r: "Prévenir son responsable **le jour même**, puis remettre un certificat médical **sous 48 heures**[1].", src: [["reg", 9, ["b"]]] },
        { q: "Que risque-t-on en cas de retards ?",
          c: [["retard", "avertissement", "sanction"]], b: ["trois"],
          r: "Un **avertissement écrit** au troisième retard non justifié dans le même mois[1].", src: [["reg", 9, ["c"]]] },
        { q: "Qui paie Internet en télétravail ?",
          c: [["internet", "connexion", "ordinateur", "materiel", "indemnite", "equipement", "portable"]], w: 1,
          r: "**L’entreprise** : elle fournit l’ordinateur et verse 10 000 FCFA par mois pour la connexion[1].", src: [["tel", 2, ["c"]]] },
        { q: "Jusqu’à quand prendre les jours de 2026 ?",
          c: [["reste", "restant", "reliquat", "2026", "report", "reporter", "perdu"]],
          b: ["conge", "jour"],
          r: "Jusqu’au **31 mars 2027**[1].", src: [["note", 1, ["c"]]] },
        { q: "Combien de personnes peuvent partir en août ?",
          c: [["aout", "juillet", "ete", "temps", "absente", "absent"], ["personne", "conge", "partir", "service", "absent", "vacance", "ete"]],
          b: ["aout", "juillet", "ete", "personne"],
          r: "**Deux au plus** par service, du 15 juillet au 31 août[1].", src: [["note", 1, ["b"]]] },
        { q: "Quel jour faut-il être présent ?",
          c: [["mardi", "presence", "present", "obligatoire"]],
          r: "**Le mardi**, pour tout le monde[1].", src: [["tel", 2, ["b"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "Le règlement donne **24 jours de congé** par an, plus un jour après deux ans[1]. La note demande de prévenir quinze jours avant[2]. L’accord permet deux jours de télétravail par semaine après six mois[3].", src: [["reg", 9, ["a"]], ["note", 1, ["a"]], ["tel", 2, ["a"]]] }
      ],
      hors: "Quel est le salaire du directeur ?"
    },
    {
      id: "ong", nom: "ONG, projet", ico: "i-drop", lieu: "Un projet d’eau potable", profil: "ONG ou institution",
      page: "/ong-projets/", lien: "Ragoria pour les ONG et projets",
      docs: {
        conv: {
          t: "Convention de financement", s: "PDF, 14 pages", f: "Convention_Fondation_Rivages.pdf", n: 14, g: "acte",
          p: { 5: [
            ["p", "a", "La Fondation Rivages finance 70 % du projet, soit 58 800 000 FCFA sur un budget de 84 000 000 FCFA."],
            ["p", "b", "L’association envoie un rapport technique et financier dans les trente jours qui suivent la fin de chaque trimestre."],
            ["p", "c", "Toute dépense de plus de 1 000 000 FCFA demande trois devis."],
            ["p", "d", "Le projet se termine le 31 décembre 2027."]
          ] }
        },
        rap: {
          t: "Rapport du 3e trimestre", s: "Word, 16 pages", f: "Rapport_T3_2026.docx", n: 16, g: "texte",
          p: { 6: [
            ["h", "Avancement"],
            ["p", "a", "Au 30 septembre 2026, huit forages sur douze sont en service."],
            ["p", "b", "Deux forages ont pris du retard à cause de la saison des pluies."],
            ["h", "Formation"],
            ["p", "c", "Dans les villages, 540 personnes ont appris à entretenir les pompes."]
          ] }
        },
        bud: {
          t: "Suivi du budget", s: "Excel", f: "Suivi_budget_2026.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Ligne", "Prévu (FCFA)", "Dépensé (FCFA)"], [
              ["f", "Forages", "60 000 000", "41 500 000"],
              ["o", "Formation", "9 000 000", "6 500 000"],
              ["t", "Transport", "6 000 000", "5 200 000"],
              ["g", "Gestion", "9 000 000", "6 300 000"]
            ]]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Combien de forages restent à terminer ?",
          c: [["forage", "puits", "pompe", "point"]],
          b: ["combien", "reste", "terminer", "finir", "service"],
          r: "**Quatre**. Au 30 septembre 2026, huit forages sur douze étaient en service[1]. Deux ont pris du retard à cause de la saison des pluies[1].", src: [["rap", 6, ["a", "b"]]] },
        { s: 2, q: "Combien reste-t-il pour la formation ?",
          c: [["formation", "former"], ["reste", "budget", "argent", "combien", "solde", "depense", "disponible", "ligne", "somme"]],
          b: ["reste", "solde", "argent", "budget"],
          calc: 1, r: "**2 500 000 FCFA** : 9 000 000 prévus, 6 500 000 déjà dépensés[1].", src: [["bud", 1, ["o"]]] },
        { s: 3, q: "Quand faut-il envoyer le rapport ?",
          c: [["rapport", "compte", "rendu"]],
          b: ["quand", "envoyer", "delai", "prochain"],
          r: "Dans les **trente jours** qui suivent la fin du trimestre. Il doit être technique et financier[1].", src: [["conv", 5, ["b"]]] },
        { s: 4, q: "À partir de quel montant faut-il trois devis ?",
          c: [["devis", "achat", "acheter", "concurrence"]],
          b: ["trois", "montant", "partir", "regle", "depense"],
          r: "Au-delà de **1 000 000 FCFA**[1].", src: [["conv", 5, ["c"]]] },
        { q: "Quelle part finance la fondation ?",
          c: [["finance", "part", "pourcentage", "subvention", "donne", "verse", "apporte", "combien"], ["fondation", "bailleur", "rivages", "donateur", "projet"]],
          b: ["part", "finance", "combien"],
          r: "**70 %**, soit 58 800 000 FCFA[1].", src: [["conv", 5, ["a"]]] },
        { q: "Quel est le budget du projet ?",
          c: [["budget", "cout", "coute", "total"]],
          b: ["projet", "total"],
          r: "**84 000 000 FCFA** en tout[1].", src: [["conv", 5, ["a"]]] },
        { q: "Quand se termine le projet ?",
          c: [["termine", "fin", "finit", "acheve", "duree", "date", "cloture"], ["projet", "convention", "fin"]],
          b: ["quand", "termine", "fin"],
          r: "Le **31 décembre 2027**[1].", src: [["conv", 5, ["d"]]] },
        { q: "Combien de personnes ont été formées ?",
          c: [["personne", "villageois", "beneficiaire", "habitant", "participant"]], w: 2,
          b: ["combien", "forme"],
          r: "**540 personnes**, dans les villages, pour l’entretien des pompes[1].", src: [["rap", 6, ["c"]]] },
        { q: "Combien reste-t-il pour le transport ?",
          c: [["transport", "carburant", "vehicule", "deplacement"]],
          calc: 1, r: "**800 000 FCFA** : 6 000 000 prévus, 5 200 000 déjà dépensés[1].", src: [["bud", 1, ["t"]]] },
        { q: "Pourquoi certains forages sont-ils en retard ?",
          c: [["pourquoi", "cause", "raison", "retard"], ["forage", "retard", "chantier"]],
          b: ["pourquoi", "retard", "cause"],
          r: "À cause de la **saison des pluies**. Deux forages sont concernés[1].", src: [["rap", 6, ["b"]]] },
        { q: "Combien reste-t-il pour la gestion ?",
          c: [["gestion", "administratif", "bureau", "fonctionnement"]],
          calc: 1, r: "**2 700 000 FCFA** : 9 000 000 prévus, 6 300 000 déjà dépensés[1].", src: [["bud", 1, ["g"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "La Fondation Rivages finance **70 %** d’un projet de 84 000 000 FCFA[1]. Fin septembre 2026, **huit forages sur douze** sont en service[2]. Le poste des forages a dépensé 41 500 000 FCFA sur 60 000 000[3].", src: [["conv", 5, ["a"]], ["rap", 6, ["a"]], ["bud", 1, ["f"]]] }
      ],
      hors: "Qui préside la Fondation Rivages ?"
    },
    {
      id: "ecole", nom: "École, université", ico: "i-ecole", lieu: "Le complexe scolaire de Rivemar", profil: "École ou université",
      page: "/ecoles-universites/", lien: "Ragoria pour les écoles et les universités",
      docs: {
        reg: {
          t: "Règlement intérieur", s: "PDF, 12 pages", f: "Reglement_interieur.pdf", n: 12, g: "acte",
          p: { 4: [
            ["h", "Article 8. Absences"],
            ["p", "a", "Toute absence est justifiée par écrit dans les deux jours. Après trois absences sans motif, les parents sont convoqués."],
            ["h", "Article 9. Retards"],
            ["p", "b", "Le portail ferme à 7 h 30. Un élève en retard passe par le bureau du surveillant."],
            ["h", "Article 12. Téléphones"],
            ["p", "c", "Le téléphone reste éteint dans le sac. S’il est confisqué, un parent vient le reprendre."]
          ] }
        },
        pv: {
          t: "Procès-verbal du conseil", s: "Scan de décembre 2026", f: "PV_conseil_2026-12-11.pdf", n: 3, g: "scan",
          p: { 2: [
            ["p", "a", "La moyenne de passage reste fixée à 10 sur 20."],
            ["p", "b", "Un cours de soutien en mathématiques ouvre le 16 janvier 2027, chaque samedi de 9 heures à 11 heures."],
            ["p", "c", "Les bulletins seront remis aux parents le vendredi 5 février 2027."]
          ] }
        },
        fra: {
          t: "Frais de scolarité", s: "Excel, 2026-2027", f: "Frais_2026-2027.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Classe", "Inscription (FCFA)", "Scolarité (FCFA)"], [
              ["a", "6e et 5e", "10 000", "90 000"],
              ["b", "4e et 3e", "10 000", "105 000"],
              ["c", "Seconde à terminale", "15 000", "130 000"]
            ]],
            ["p", "d", "La scolarité se paie en trois fois : octobre, janvier et avril. Chaque versement donne lieu à un reçu."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Combien coûte une année en 4e ?",
          c: [["4e", "4eme", "quatrieme", "3e", "3eme", "troisieme"]], w: 1,
          b: ["combien", "cout", "coute", "annee", "payer", "prix", "scolarite", "frais"],
          calc: 1, r: "**115 000 FCFA** : 105 000 de scolarité et 10 000 d’inscription[1]. La scolarité se paie en trois fois[1].", src: [["fra", 1, ["b", "d"]]] },
        { s: 2, q: "Que se passe-t-il après trois absences ?",
          c: [["absence", "absent", "absenteisme", "manque", "manquer", "secher"], ["trois", "passe", "risque", "sanction", "convoque", "convocation", "motif", "consequence", "parent"]],
          b: ["trois", "absence", "parent", "enfant", "fils", "fille"],
          r: "**Les parents sont convoqués** si les trois absences sont sans motif[1].", src: [["reg", 4, ["a"]]] },
        { s: 3, q: "Quand les bulletins sont-ils remis ?",
          c: [["bulletin", "releve", "carnet", "remise"]], b: ["quand", "date", "remis", "jour"],
          r: "**Le vendredi 5 février 2027**, aux parents[1].", src: [["pv", 2, ["c"]]] },
        { s: 4, q: "Un élève peut-il utiliser son téléphone ?",
          c: [["telephone", "portable", "smartphone", "confisque", "confisquer"]], b: ["eleve", "utiliser", "sac", "droit"],
          r: "**Non.** Il reste éteint dans le sac. S’il est confisqué, un parent vient le reprendre[1].", src: [["reg", 4, ["c"]]] },
        { q: "Comment justifier une absence ?",
          c: [["absence", "absent", "manque", "manquer"], ["justifier", "justification", "justificatif", "ecrit", "mot", "excuse", "delai", "prevenir", "maladie", "malade"]], w: 0.5,
          b: ["comment", "justifier", "ecrit", "absence", "enfant", "fils", "fille"],
          r: "**Par écrit**, dans les deux jours[1].", src: [["reg", 4, ["a"]]] },
        { q: "À quelle heure ferme le portail ?",
          c: [["portail", "retard", "heure", "ferme", "matin", "entree", "surveillant"]], b: ["portail", "heure", "ferme", "retard", "enfant", "fils", "fille", "arrive"],
          r: "**À 7 h 30**. Un élève en retard passe par le bureau du surveillant[1].", src: [["reg", 4, ["b"]]] },
        { q: "Y a-t-il un cours de soutien ?",
          c: [["soutien", "mathematique", "math", "maths", "samedi", "rattrapage", "renforcement"]], w: 1, b: ["cours", "heure", "ecole"],
          r: "Oui, en mathématiques : **chaque samedi de 9 heures à 11 heures**, à partir du 16 janvier 2027[1].", src: [["pv", 2, ["b"]]] },
        { q: "Quelle moyenne faut-il pour passer ?",
          c: [["moyenne", "passage", "redoubler", "redoublement", "admis", "note"], ["passer", "passage", "redoubler", "redoublement", "admis", "superieure", "faut", "minimum"]],
          b: ["passer", "passage", "moyenne", "classe"],
          r: "**10 sur 20**[1].", src: [["pv", 2, ["a"]]] },
        { q: "Combien coûte une année en 6e ?",
          c: [["6e", "6eme", "sixieme", "5e", "5eme", "cinquieme"]], w: 1,
          b: ["combien", "cout", "coute", "annee", "payer", "prix", "scolarite", "frais"],
          calc: 1, r: "**100 000 FCFA** : 90 000 de scolarité et 10 000 d’inscription[1].", src: [["fra", 1, ["a"]]] },
        { q: "Combien coûte une année en terminale ?",
          c: [["terminale", "seconde", "premiere", "lycee"]], w: 1,
          b: ["combien", "cout", "coute", "annee", "payer", "prix", "scolarite", "frais"],
          calc: 1, r: "**145 000 FCFA** : 130 000 de scolarité et 15 000 d’inscription[1].", src: [["fra", 1, ["c"]]] },
        { q: "En combien de fois payer la scolarité ?",
          c: [["fois", "tranche", "echelonner", "versement", "echeance", "octobre", "janvier", "avril", "recu"], ["payer", "scolarite", "frais", "verser", "paiement", "versement", "fois", "tranche", "ecolage"]],
          b: ["fois", "payer", "scolarite"],
          r: "**En trois fois** : octobre, janvier et avril. Chaque versement donne lieu à un reçu[1].", src: [["fra", 1, ["d"]]] },
        { q: "Quels sont les frais de scolarité ?",
          c: [["frais", "scolarite", "ecolage", "tarif", "prix", "inscription", "cout", "couter"]], b: ["scolarite", "frais", "classe"],
          r: "La scolarité va de **90 000 à 130 000 FCFA** selon la classe, plus l’inscription[1].", m: [["", "Inscription", "Scolarité"], ["6e et 5e", "10 000", "90 000"], ["4e et 3e", "10 000", "105 000"], ["Seconde à terminale", "15 000", "130 000"]],
          src: [["fra", 1, ["a", "b", "c"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "Le règlement fixe les absences, les retards et les téléphones[1]. Le conseil garde la moyenne de passage à 10 sur 20 et ouvre un cours de soutien le samedi[2]. La scolarité coûte de 90 000 à 130 000 FCFA selon la classe, payables en trois fois[3].", src: [["reg", 4, ["a", "b", "c"]], ["pv", 2, ["a", "b"]], ["fra", 1, ["a", "b", "c", "d"]]] }
      ],
      hors: "Quelle est la moyenne de Fatou ?"
    },
    {
      id: "sante", nom: "Clinique", ico: "i-sante", lieu: "Une clinique de quartier", profil: "Clinique ou centre de santé",
      page: "/cliniques-sante/", lien: "Ragoria pour les cliniques et les centres de santé",
      docs: {
        cou: {
          t: "Coupure de courant", s: "PDF, 6 pages", f: "Procedure_coupure_courant.pdf", n: 6, g: "acte",
          p: { 2: [
            ["h", "1. Dans la première minute"],
            ["p", "a", "Le groupe électrogène démarre seul en moins de trente secondes. S’il ne démarre pas, le gardien le lance à la main."],
            ["h", "2. Les priorités"],
            ["p", "b", "Le bloc opératoire, la salle d’accouchement et le réfrigérateur à vaccins sont alimentés en premier."],
            ["h", "3. Si la coupure dure"],
            ["p", "c", "Après deux heures, le surveillant appelle le technicien d’astreinte. Un réservoir plein tient huit heures."]
          ] }
        },
        vac: {
          t: "Réfrigérateur à vaccins", s: "Consigne affichée, scan", f: "Consigne_refrigerateur_vaccins.pdf", n: 1, g: "scan",
          p: { 1: [
            ["p", "a", "La température reste entre 2 °C et 8 °C."],
            ["p", "b", "Elle est relevée deux fois par jour, à 8 heures et à 17 heures, puis notée sur la fiche."],
            ["p", "c", "Au-dessus de 8 °C, les flacons sont mis de côté et le pharmacien décide de leur sort."]
          ] }
        },
        con: {
          t: "Contrat de maintenance", s: "Word, 5 pages", f: "Contrat_maintenance_groupe.docx", n: 5, g: "texte",
          p: { 3: [
            ["h", "Article 4. Intervention"],
            ["p", "a", "Le prestataire intervient sous quatre heures, de jour comme de nuit."],
            ["h", "Article 5. Entretien"],
            ["p", "b", "Le groupe électrogène est révisé tous les trois mois. La prochaine visite est fixée au 15 mars 2027."],
            ["h", "Article 6. Prix"],
            ["p", "c", "Le forfait annuel est de 1 200 000 FCFA, pièces non comprises."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Que faire si le courant coupe ?",
          c: [["courant", "coupure", "coupe", "couper", "electricite", "delestage", "groupe", "electrogene", "generateur", "lumiere", "noir"]],
          b: ["faire", "courant", "coupe", "demarre", "panne"],
          r: "Le groupe électrogène démarre seul **en moins de trente secondes**. S’il ne démarre pas, **le gardien le lance à la main**[1].", src: [["cou", 2, ["a"]]] },
        { s: 2, q: "Qui appeler si la coupure dure ?",
          c: [["appeler", "appelle", "prevenir", "technicien", "astreinte", "contacter", "joindre", "prestataire", "depanneur", "intervention"]], w: 1,
          b: ["qui", "dure", "panne", "coupure", "intervient", "nuit", "vient", "delai"],
          r: "**Le technicien d’astreinte**, après deux heures[1]. Le contrat prévoit une intervention **sous quatre heures**, de jour comme de nuit[2].", src: [["cou", 2, ["c"]], ["con", 3, ["a"]]] },
        { s: 3, q: "À quelle température garder les vaccins ?",
          c: [["temperature", "degre", "froid", "chaine"], ["vaccin", "refrigerateur", "frigo", "flacon", "temperature", "froid", "garder"]],
          b: ["temperature", "vaccin", "garder", "conserver"],
          r: "**Entre 2 °C et 8 °C**[1]. La température est relevée deux fois par jour, à 8 heures et à 17 heures[1].", src: [["vac", 1, ["a", "b"]]] },
        { s: 4, q: "Quand le groupe sera-t-il révisé ?",
          c: [["revise", "revision", "entretien", "visite", "maintenance", "reviser"]], b: ["quand", "groupe", "prochain", "prochaine", "date"],
          r: "**Le 15 mars 2027**. La révision a lieu tous les trois mois[1].", src: [["con", 3, ["b"]]] },
        { q: "Quels services passent en premier ?",
          c: [["priorite", "prioritaire", "premier", "premiers", "urgence", "alimente", "alimenter", "bloc", "operatoire", "accouchement", "maternite"]],
          b: ["service", "salle", "premier", "courant"],
          r: "**Le bloc opératoire, la salle d’accouchement et le réfrigérateur à vaccins**[1].", src: [["cou", 2, ["b"]]] },
        { q: "Que faire si le réfrigérateur chauffe ?",
          c: [["chauffe", "chaud", "dessus", "depasse", "depasser", "monte", "pharmacien", "jeter", "flacon", "perdu"]], w: 1,
          b: ["refrigerateur", "frigo", "vaccin", "temperature", "8", "trop"],
          r: "Au-dessus de 8 °C, les flacons sont mis de côté. **Le pharmacien décide** de leur sort[1].", src: [["vac", 1, ["c"]]] },
        { q: "Combien de temps tient le groupe ?",
          c: [["autonomie", "tient", "tenir", "reservoir", "carburant", "gasoil", "essence", "duree"]], w: 1, b: ["combien", "temps", "groupe", "heure"],
          r: "**Huit heures** avec un réservoir plein[1].", src: [["cou", 2, ["c"]]] },
        { q: "Combien coûte la maintenance ?",
          c: [["cout", "coute", "couter", "prix", "forfait", "tarif", "montant", "payer"]], w: 1, b: ["combien", "maintenance", "contrat", "annuel", "an"],
          r: "**1 200 000 FCFA par an**, pièces non comprises[1].", src: [["con", 3, ["c"]]] },
        { q: "Combien de fois relever la température ?",
          c: [["releve", "relever", "noter", "mesurer", "controler", "fois"], ["temperature", "refrigerateur", "frigo", "fiche", "vaccin", "jour"]], w: 1, b: ["fois", "jour", "heure", "temperature"],
          r: "**Deux fois par jour**, à 8 heures et à 17 heures[1].", src: [["vac", 1, ["b"]]] },
        { q: "Résume ces trois documents.",
          c: [["resume", "resumer", "synthese", "essentiel", "contenu", "parlent"]],
          r: "En cas de coupure, le groupe électrogène démarre seul et alimente d’abord le bloc[1]. Les vaccins restent entre 2 °C et 8 °C[2]. Le prestataire intervient sous quatre heures et révise le groupe tous les trois mois[3].", src: [["cou", 2, ["a", "b"]], ["vac", 1, ["a"]], ["con", 3, ["a", "b"]]] }
      ],
      hors: "Quelle dose de paracétamol pour un enfant ?"
    }
  ]
};
