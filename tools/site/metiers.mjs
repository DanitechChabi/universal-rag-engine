// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les pages par métier (ADR-0123). Chacune : une situation connue, l'essai sur trois documents du métier, ce qui change,
// des questions à poser à ses propres documents, ce qui reste le travail de la personne, et les données sensibles.
// Règles : rien d'inventé sur le produit, exemples fictifs annoncés, une phrase longue n'apparaît que sur sa page.
import { fiche, ico } from "./gabarit.mjs";

const VERBES = {
  fr: { trouver: ["i-search", "Retrouver"], retracer: ["i-clock", "Retracer"], relever: ["i-table", "Relever"], comparer: ["i-columns", "Comparer"], verifier: ["i-split", "Vérifier"], resumer: ["i-list", "Résumer"], preparer: ["i-file", "Préparer"] },
  en: { trouver: ["i-search", "Find"], retracer: ["i-clock", "Retrace"], relever: ["i-table", "Extract"], comparer: ["i-columns", "Compare"], verifier: ["i-split", "Check"], resumer: ["i-list", "Summarise"], preparer: ["i-file", "Prepare"] },
};

export const PAGES_METIER = {
  administrations: {
    essai: "mairie",
    fr: {
      titre: "Ragoria pour les mairies et les administrations",
      description: "Un arrêté, une délibération, un guide : posez la question et lisez la réponse avec sa page. Trois documents de mairie à interroger tout de suite.",
      pour: "Pour les mairies et les administrations",
      h1: "Répondez à l’usager pendant qu’il est encore au guichet",
      lead: "La règle est écrite quelque part, dans un arrêté, une délibération ou un guide. Tapez la question comme on vous la pose, et Ragoria ouvre le texte à la bonne page.",
      avant: [
        ["Un usager demande quelles pièces apporter", "L’agent interroge un collègue ou rouvre le guide.", "Il lit la liste des pièces, avec la page du guide."],
        ["Un élu veut un chiffre du budget", "On cherche la bonne délibération, puis la bonne ligne.", "Le montant s’affiche à côté du passage voté."],
        ["Un règlement vient d’être modifié", "Quelqu’un compare les deux textes à la main.", "Ragoria liste ce qui a été ajouté, retiré ou changé."],
      ],
      questions: [
        ["trouver", "Quel arrêté fixe la taxe sur les panneaux publicitaires ?"],
        ["retracer", "Retrace le dossier de la gare routière, de la délibération à la réception des travaux."],
        ["relever", "Relève les montants votés pour chaque école."],
        ["comparer", "Compare les deux offres reçues pour la toiture du collège."],
        ["resumer", "Résume la dernière session du conseil en dix lignes."],
        ["preparer", "Prépare une réponse à cet usager, à partir du guide du guichet."],
      ],
      reste: [
        ["Décider et signer", "Ragoria retrouve un texte. L’acte, la réponse officielle et la signature viennent de vous."],
        ["Recevoir l’usager", "C’est un outil interne : vos agents l’utilisent, puis parlent à la personne."],
        ["Garder les originaux", "Les registres et les actes signés restent sous votre garde. Le logiciel lit leur copie numérique."],
      ],
      secret: ["Et les données des usagers ?", [
        "L’état civil contient des informations personnelles. Vous ouvrez ces dossiers au seul service qui les traite. Pour les autres agents, ils n’existent pas, même dans une réponse.",
        "L’IA peut aussi tourner sur l’ordinateur ou le serveur de la mairie. Dans ce cas, aucun extrait ne sort du bâtiment.",
      ]],
    },
    en: {
      titre: "Ragoria for town halls and public bodies",
      description: "A by-law, a council decision, a counter guide: ask the question and read the answer with its page. Three town hall documents to question right away.",
      pour: "For town halls and public bodies",
      h1: "Answer people while they are still at the counter",
      lead: "The rule is written somewhere, in a by-law, a council decision or a guide. Type the question the way people ask it, and Ragoria opens the text at the right page.",
      avant: [
        ["Someone asks which papers to bring", "The clerk asks a colleague or reopens the guide.", "The list of papers appears, with the page of the guide."],
        ["A councillor wants a budget figure", "You look for the right decision, then the right line.", "The amount appears next to the passage that was voted."],
        ["A regulation has just been amended", "Somebody compares the two texts by hand.", "Ragoria lists what was added, removed or changed."],
      ],
      questions: [
        ["trouver", "Which by-law sets the fee for advertising boards?"],
        ["retracer", "Retrace the bus station project, from the council vote to the handover of the works."],
        ["relever", "Extract the amounts voted for each school."],
        ["comparer", "Compare the two bids received for the school roof."],
        ["resumer", "Summarise the last council session in ten lines."],
        ["preparer", "Prepare a reply to this resident, based on the counter guide."],
      ],
      reste: [
        ["Deciding and signing", "Ragoria finds a text. The certificate, the official reply and the signature come from you."],
        ["Welcoming people", "This is an internal tool: your staff use it, then speak to the person."],
        ["Keeping the originals", "Registers and signed records stay in your care. The software reads a digital copy of them."],
      ],
      secret: ["And residents’ personal data?", [
        "Civil registers hold personal information. You open those files only to the service that handles them. For everyone else they do not exist, even inside an answer.",
        "The AI can also run on the town hall’s own computer or server. In that case, no extract leaves the building.",
      ]],
    },
  },

  "notaires-avocats": {
    essai: "notaire",
    fr: {
      titre: "Ragoria pour les notaires et les avocats",
      description: "Bail, avenant, compromis : retrouvez la clause et sa page à partir d’une question. Trois actes fictifs à interroger tout de suite, sans inscription.",
      pour: "Pour les notaires et les avocats",
      h1: "Retrouvez la clause sans relire tout le dossier",
      lead: "Un client appelle au sujet d’un acte signé il y a trois ans. Tapez sa question : Ragoria lit le bail, l’avenant et le compromis, répond et ouvre l’article concerné.",
      avant: [
        ["Un client demande son nouveau loyer", "Vous relisez le bail, puis l’avenant.", "Les deux montants s’affichent, chacun avec sa page."],
        ["Une vente attend une condition", "Vous parcourez le compromis pour trouver la date limite.", "La condition et la date arrivent ensemble, passage surligné."],
        ["Deux versions d’un acte circulent", "Vous les comparez ligne à ligne.", "Vous voyez ce qui a été ajouté et ce qui a disparu."],
      ],
      questions: [
        ["trouver", "Quelle clause prévoit la résiliation anticipée ?"],
        ["comparer", "Quelles différences entre ces deux projets de statuts ?"],
        ["relever", "Relève les parties, les dates et les montants de chaque bail."],
        ["verifier", "Ces deux actes donnent-ils la même surface pour la parcelle ?"],
        ["retracer", "Retrace la succession, du décès au partage."],
        ["preparer", "Prépare une lettre qui explique au client la hausse de son loyer."],
      ],
      reste: [
        ["Le conseil juridique", "Ragoria cite ce qui est écrit dans l’acte. L’interprétation, la stratégie et la responsabilité restent les vôtres."],
        ["La vérification aux registres", "Il ne consulte ni le registre foncier ni celui du commerce. Il lit les pièces que vous lui donnez."],
        ["La loi à jour", "Il connaît seulement les textes présents dans vos dossiers. Ajoutez les lois et les actes uniformes que vous employez, et tenez-les à jour."],
      ],
      secret: ["Et le secret professionnel ?", [
        "Un dossier réservé à deux collaborateurs reste invisible pour le reste de l’étude, y compris quand quelqu’un pose une question proche.",
        "Pour vos affaires les plus sensibles, installez l’IA sur l’ordinateur ou le serveur de l’étude : la question et les pièces n’en sortent pas.",
      ]],
    },
    en: {
      titre: "Ragoria for notaries and lawyers",
      description: "Lease, amendment, sale agreement: find the clause and its page from a question. Three fictional deeds to question right away, no sign-up.",
      pour: "For notaries and lawyers",
      h1: "Find the clause without rereading the whole file",
      lead: "A client calls about a deed signed three years ago. Type the question: Ragoria reads the lease, the amendment and the sale agreement, answers and opens the article.",
      avant: [
        ["A client asks about the new rent", "You reread the lease, then the amendment.", "Both amounts appear, each with its page."],
        ["A sale is waiting on a condition", "You go through the agreement to find the deadline.", "The condition and the date arrive together, passage highlighted."],
        ["Two versions of a deed are going around", "You compare them line by line.", "You see what was added and what disappeared."],
      ],
      questions: [
        ["trouver", "Which clause covers early termination?"],
        ["comparer", "What differs between these two draft articles of association?"],
        ["relever", "Extract the parties, dates and amounts from each lease."],
        ["verifier", "Do these two deeds give the same surface area for the plot?"],
        ["retracer", "Retrace the estate, from the death to the division of assets."],
        ["preparer", "Prepare a letter explaining the rent increase to the client."],
      ],
      reste: [
        ["Legal advice", "Ragoria quotes what the deed says. Interpretation, strategy and responsibility remain yours."],
        ["Checks in public registers", "It consults neither the land register nor the trade register. It reads the papers you give it."],
        ["Up-to-date law", "It knows only the texts found in your files. Add the statutes and uniform acts you work with, and keep them current."],
      ],
      secret: ["And professional secrecy?", [
        "A case reserved for two colleagues stays invisible to the rest of the office, including when someone asks a similar question.",
        "For your most sensitive matters, install the AI on the office’s own computer or server: neither the question nor the papers leave it.",
      ]],
    },
  },

  "banques-microfinance": {
    essai: "banque",
    fr: {
      titre: "Ragoria pour les banques et la microfinance",
      description: "Garantie, taux, décision du comité : une question suffit pour retrouver la ligne dans un dossier de crédit. Exemple fictif à essayer, sans inscription.",
      pour: "Pour les banques et la microfinance",
      h1: "Répondez sur un dossier de crédit sans le rouvrir en entier",
      lead: "Convention, procès-verbal du comité, politique de crédit : les réponses existent, réparties dans plusieurs fichiers. Tapez votre question et lisez la bonne ligne, avec le document d’où elle vient.",
      avant: [
        ["Le contrôle demande la garantie d’un prêt", "On ressort la convention et le procès-verbal.", "La garantie s’affiche, citée depuis les deux documents."],
        ["Il faut reconstituer l’histoire d’un dossier", "Quelqu’un classe les pièces par date.", "Les étapes se rangent dans l’ordre, avec une page pour chacune."],
        ["La politique de crédit passe en version 3", "Chaque agent relit le document complet.", "Les seuils et les délais modifiés sont listés."],
      ],
      questions: [
        ["trouver", "Quel plafond s’applique à un prêt sans garantie ?"],
        ["verifier", "Le montant est-il le même dans la demande et dans la convention ?"],
        ["relever", "Relève le montant, le taux et la durée de ces conventions."],
        ["retracer", "Retrace ce dossier, de la demande au décaissement."],
        ["comparer", "Compare la politique de crédit de 2025 et celle de 2026."],
        ["preparer", "Prépare la note de présentation de ce dossier pour le comité."],
      ],
      reste: [
        ["La décision de crédit", "Ragoria n’a aucune note de risque à vous donner. Le comité lit, discute et tranche."],
        ["Les comptes et les soldes", "Il lit des documents. Il n’est pas relié à votre logiciel bancaire et ne voit aucun compte."],
        ["Les contrôles obligatoires", "Identité du client, lutte contre le blanchiment, déclarations : vos procédures continuent telles quelles."],
      ],
      secret: ["Et le secret bancaire ?", [
        "Chaque agence ou chaque service peut avoir son espace. Une personne sans accès à un dossier n’en reçoit aucun extrait, et chaque question est inscrite au journal.",
        "Pour des dossiers de clients, nous conseillons l’IA installée sur votre propre serveur : elle travaille sans Internet.",
      ]],
    },
    en: {
      titre: "Ragoria for banks and microfinance",
      description: "Collateral, rate, committee decision: one question is enough to find the line in a loan file. A fictional example to try, no sign-up.",
      pour: "For banks and microfinance",
      h1: "Answer a question on a loan file without reopening all of it",
      lead: "Loan agreement, committee minutes, credit policy: the answers exist, spread over several files. Type your question and read the right line, with the document it comes from.",
      avant: [
        ["Internal control asks for the collateral on a loan", "Somebody digs out the agreement and the minutes.", "The collateral appears, quoted from both documents."],
        ["You need the history of a file", "Somebody sorts the papers by date.", "The steps fall into order, with a page for each one."],
        ["The credit policy moves to version 3", "Every officer rereads the full document.", "The thresholds and deadlines that changed are listed."],
      ],
      questions: [
        ["trouver", "What limit applies to a loan without collateral?"],
        ["verifier", "Is the amount the same in the application and in the agreement?"],
        ["relever", "Extract the amount, rate and term from these agreements."],
        ["retracer", "Retrace this file, from the application to the payout."],
        ["comparer", "Compare the 2025 credit policy with the 2026 one."],
        ["preparer", "Prepare the summary note on this file for the committee."],
      ],
      reste: [
        ["The credit decision", "Ragoria has no risk score to give you. The committee reads, discusses and decides."],
        ["Accounts and balances", "It reads documents. It is not connected to your banking software and sees no account."],
        ["Mandatory checks", "Client identity, anti-money laundering, reporting: your procedures carry on unchanged."],
      ],
      secret: ["And banking secrecy?", [
        "Each branch or department can have its own space. A person without access to a file receives no extract from it, and every question is written to the log.",
        "For client files, we recommend the AI installed on your own server: it works without the internet.",
      ]],
    },
  },

  "ressources-humaines": {
    essai: "rh",
    fr: {
      titre: "Ragoria pour les ressources humaines",
      description: "Congés, télétravail, maladie : retrouvez l’article du règlement qui répond à la question d’un salarié. Trois textes fictifs à interroger tout de suite.",
      pour: "Pour les ressources humaines",
      h1: "Répondez au salarié avec l’article du règlement",
      lead: "Les mêmes questions reviennent chaque semaine sur les congés, les absences ou le télétravail. Ragoria retrouve la règle dans vos textes et vous montre l’article.",
      avant: [
        ["Un salarié demande à combien de jours il a droit", "Vous cherchez l’article dans vingt-quatre pages.", "Le nombre de jours s’affiche, avec l’article surligné."],
        ["Une note de service complète le règlement", "Il faut se souvenir que la note existe.", "La réponse réunit les deux textes."],
        ["Une personne rejoint votre équipe", "Elle interroge ses collègues pendant des semaines.", "Elle pose ses questions et lit les textes d’origine."],
      ],
      questions: [
        ["trouver", "Quelle est la durée de la période d’essai d’un cadre ?"],
        ["verifier", "Le règlement et l’accord disent-ils la même chose sur le télétravail ?"],
        ["relever", "Relève le poste, la date d’entrée et la fin de chaque contrat."],
        ["comparer", "Compare les deux versions du règlement intérieur."],
        ["resumer", "Résume l’accord en une page pour l’afficher."],
        ["preparer", "Prépare une réponse au salarié, avec les articles cités."],
      ],
      reste: [
        ["Les décisions sur les personnes", "Embauche, sanction, promotion : ces choix vous reviennent. Ragoria sert à relire les textes."],
        ["La paie et les plannings", "Il ne remplace pas le logiciel de paie et ne tient pas le compte des jours restants. Il retrouve la règle à appliquer."],
        ["La relation", "Une réponse délicate se donne de vive voix. Le texte sert à la préparer."],
      ],
      secret: ["Et les dossiers du personnel ?", [
        "Faites deux espaces. Le règlement et les notes s’ouvrent à tous ; les dossiers individuels restent aux deux ou trois personnes qui les gèrent.",
        "Quelqu’un qui interroge Ragoria sur le salaire d’un collègue ne reçoit rien, puisque ces pages ne lui sont pas ouvertes.",
      ]],
    },
    en: {
      titre: "Ragoria for human resources",
      description: "Leave, remote work, sickness: find the article of the staff handbook that answers an employee’s question. Three fictional texts to question right away.",
      pour: "For human resources",
      h1: "Answer employees with the article from the handbook",
      lead: "The same questions come back every week about leave, absences or remote work. Ragoria finds the rule in your own texts and shows you the article.",
      avant: [
        ["An employee asks how many days they are entitled to", "You look for the article through twenty-four pages.", "The number of days appears, with the article highlighted."],
        ["A memo adds to the handbook", "Someone has to remember that the memo exists.", "The answer brings the two texts together."],
        ["A new person joins your team", "They question colleagues for weeks.", "They ask their questions and read the original texts."],
      ],
      questions: [
        ["trouver", "How long is the probation period for a manager?"],
        ["verifier", "Do the handbook and the agreement say the same thing about remote work?"],
        ["relever", "Extract the position, start date and end date of each contract."],
        ["comparer", "Compare the two versions of the staff handbook."],
        ["resumer", "Summarise the agreement on one page for the notice board."],
        ["preparer", "Prepare a reply to the employee, quoting the articles."],
      ],
      reste: [
        ["Decisions about people", "Hiring, discipline, promotion: these choices are yours. Ragoria is there to reread the texts."],
        ["Payroll and schedules", "It does not replace payroll software and keeps no tally of remaining days. It finds the rule to apply."],
        ["The relationship", "A delicate answer is given face to face. The text helps you prepare it."],
      ],
      secret: ["And personnel files?", [
        "Create two spaces. The handbook and memos are open to everyone; individual files stay with the two or three people who manage them.",
        "Anyone asking Ragoria about a colleague’s salary receives nothing, since those pages are not open to them.",
      ]],
    },
  },

  "ecoles-universites": {
    essai: "ecole",
    fr: {
      titre: "Ragoria pour les écoles et les universités",
      description: "Frais de scolarité, absences, décisions du conseil : la réponse à un parent se trouve dans vos textes. Trois documents fictifs à interroger tout de suite.",
      pour: "Pour les écoles et les universités",
      h1: "Répondez aux parents sans fouiller le secrétariat",
      lead: "Au téléphone, un parent demande un tarif, une date ou une règle. Posez la question à Ragoria : il lit le règlement, les procès-verbaux et les tableaux, puis vous montre la ligne.",
      avant: [
        ["Un parent demande combien il doit", "Vous ouvrez le tableau des frais et vous additionnez.", "Le total s’affiche, avec la ligne du tableau."],
        ["Un professeur conteste une décision", "On relit les procès-verbaux de toute l’année.", "Le passage du conseil apparaît, avec sa date."],
        ["La rentrée approche", "On réécrit les mêmes notes chaque année.", "Vous repartez du texte de l’an dernier, retrouvé en une question."],
      ],
      questions: [
        ["trouver", "Quels mémoires de la bibliothèque parlent de l’érosion côtière ?"],
        ["retracer", "Retrace les décisions du conseil depuis la rentrée."],
        ["relever", "Relève la date et l’objet de chaque circulaire du ministère."],
        ["comparer", "Compare les frais de cette année et ceux de l’an dernier."],
        ["verifier", "Le règlement et la note de rentrée donnent-ils les mêmes horaires ?"],
        ["preparer", "Prépare une lettre aux parents sur les absences."],
      ],
      reste: [
        ["Les notes et les bulletins", "Ragoria ne calcule pas les moyennes et ne remplace pas votre logiciel de scolarité."],
        ["Les décisions sur un élève", "Passage, sanction, bourse : le conseil décide. Ragoria rappelle la règle écrite."],
        ["Le lien avec les familles", "Une nouvelle difficile s’annonce en face. Le dossier aide à préparer le rendez-vous."],
      ],
      secret: ["Et les dossiers des élèves ?", [
        "Gardez-les dans un espace fermé, ouvert à la direction et au secrétariat. Un professeur qui pose une question n’en voit aucune page.",
        "Vos élèves sont souvent mineurs. Avec l’IA installée sur votre ordinateur, rien ne sort de l’établissement.",
      ]],
    },
    en: {
      titre: "Ragoria for schools and universities",
      description: "Fees, absences, council decisions: the answer a parent needs is in your own texts. Three fictional documents to question right away.",
      pour: "For schools and universities",
      h1: "Answer parents without searching the whole office",
      lead: "On the phone, a parent asks about a fee, a date or a rule. Ask Ragoria: it reads the rules, the minutes and the spreadsheets, then shows you the line.",
      avant: [
        ["A parent asks how much they owe", "You open the fee table and add things up.", "The total appears, with the row of the table."],
        ["A teacher disputes a decision", "Someone rereads a whole year of minutes.", "The council’s passage appears, with its date."],
        ["The new term is coming", "The same notices are rewritten every year.", "You start from last year’s text, found with one question."],
      ],
      questions: [
        ["trouver", "Which dissertations in the library deal with coastal erosion?"],
        ["retracer", "Retrace the council’s decisions since the start of the year."],
        ["relever", "Extract the date and subject of every ministry circular."],
        ["comparer", "Compare this year’s fees with last year’s."],
        ["verifier", "Do the rules and the opening notice give the same hours?"],
        ["preparer", "Prepare a letter to parents about absences."],
      ],
      reste: [
        ["Marks and school reports", "Ragoria does not calculate averages and does not replace your school management software."],
        ["Decisions about a pupil", "Moving up, discipline, grants: the council decides. Ragoria recalls the written rule."],
        ["The link with families", "Difficult news is given in person. The file helps you prepare the meeting."],
      ],
      secret: ["And pupil files?", [
        "Keep them in a closed space, open to the head and the school office. A teacher who asks a question does not see a single page of them.",
        "Your pupils are often minors. With the AI installed on your computer, nothing leaves the school.",
      ]],
    },
  },

  "cliniques-sante": {
    essai: "sante",
    fr: {
      titre: "Ragoria pour les cliniques et les centres de santé",
      description: "Coupure de courant, réfrigérateur à vaccins, contrat de maintenance : la consigne au moment où il la faut. Trois documents fictifs à interroger.",
      pour: "Pour les cliniques et dispensaires",
      h1: "La consigne sous les yeux, même à trois heures du matin",
      lead: "Le courant coupe, un frigo chauffe, une inspection s’annonce. La procédure existe, dans un classeur ou un dossier partagé. Posez la question : Ragoria l’ouvre à la bonne page.",
      avant: [
        ["Le courant coupe pendant la garde", "On cherche le classeur des procédures.", "La marche à suivre s’affiche, avec les salles à alimenter d’abord."],
        ["Un appareil tombe en panne", "On appelle le comptable pour retrouver le contrat.", "Le délai d’intervention apparaît, avec l’article du contrat."],
        ["Une inspection est annoncée", "On rassemble les protocoles pendant deux jours.", "Vous relevez la date de chaque texte et repérez les plus anciens."],
      ],
      questions: [
        ["trouver", "Quelle conduite tenir après une piqûre accidentelle ?"],
        ["verifier", "Nos deux procédures d’hygiène disent-elles la même chose ?"],
        ["relever", "Relève chaque appareil, son fournisseur et la fin de sa garantie."],
        ["retracer", "Retrace les pannes du groupe électrogène depuis un an."],
        ["resumer", "Résume la procédure d’évacuation en dix lignes à afficher."],
        ["preparer", "Prépare la liste des documents à montrer à l’inspection."],
      ],
      reste: [
        ["Le soin", "Ragoria retrouve les textes de votre établissement. Le diagnostic et le traitement appartiennent au soignant."],
        ["Le dossier du patient", "Il ne remplace pas votre logiciel de suivi des patients et n’y écrit rien."],
        ["La mise à jour des protocoles", "Il montre deux textes qui se contredisent. Le responsable choisit celui qui s’applique."],
      ],
      secret: ["Et les informations sur les patients ?", [
        "Commencez par les documents qui n’en contiennent pas : procédures, contrats, notes de service. C’est déjà là que l’on perd du temps.",
        "Pour le reste, l’IA installée dans vos murs travaille sans Internet, et un dossier fermé à une personne lui reste fermé dans les réponses. Vérifiez aussi les règles de votre pays sur les données de santé.",
      ]],
    },
    en: {
      titre: "Ragoria for clinics and health centres",
      description: "Power cut, vaccine fridge, maintenance contract: the instruction at the moment you need it. Three fictional documents to question right away.",
      pour: "For clinics and health centres",
      h1: "The right procedure in front of you, even at three in the morning",
      lead: "The power goes out, a fridge warms up, an inspection is announced. The procedure exists, in a binder or a shared folder. Ask the question: Ragoria opens it at the right page.",
      avant: [
        ["The power goes out during the night shift", "Someone looks for the binder of procedures.", "The steps appear, with the rooms to power first."],
        ["A device breaks down", "You call the accountant to find the contract.", "The response time appears, with the article of the contract."],
        ["An inspection is announced", "It takes two days to gather the protocols.", "You extract the date of each text and spot the oldest."],
      ],
      questions: [
        ["trouver", "What should be done after an accidental needle prick?"],
        ["verifier", "Do our two hygiene procedures say the same thing?"],
        ["relever", "Extract each device, its supplier and the end of its warranty."],
        ["retracer", "Retrace the generator failures over the past year."],
        ["resumer", "Summarise the evacuation procedure in ten lines to post."],
        ["preparer", "Prepare the list of documents to show the inspectors."],
      ],
      reste: [
        ["Care", "Ragoria finds your establishment’s own texts. Diagnosis and treatment belong to the carer."],
        ["The patient record", "It does not replace your patient management software and writes nothing in it."],
        ["Keeping protocols up to date", "It shows two texts that contradict each other. The person in charge chooses which one applies."],
      ],
      secret: ["And information about patients?", [
        "Start with the documents that contain none: procedures, contracts, memos. That is already where time is lost.",
        "For the rest, the AI installed on your premises works without the internet, and a file closed to someone stays closed to them in the answers. Also check your country’s rules on health data.",
      ]],
    },
  },

  "ong-projets": {
    essai: "ong",
    fr: {
      titre: "Ragoria pour les ONG et les projets",
      description: "Convention de financement, rapports, suivi du budget : retrouvez une règle ou un montant en posant la question. Exemple d’un projet d’eau à essayer.",
      pour: "Pour les ONG et les projets",
      h1: "Préparez le rapport du bailleur sans rouvrir tout le projet",
      lead: "Chaque bailleur a ses dates, ses seuils et ses modèles. Ragoria lit la convention, les rapports et les tableaux du projet, puis vous montre la page ou la ligne.",
      avant: [
        ["La date du prochain rapport approche", "Vous relisez la convention pour vérifier le délai.", "Le délai et la forme attendue s’affichent avec l’article."],
        ["On vous demande ce qui reste sur une ligne", "Vous ouvrez le tableau et vous faites le calcul.", "Le prévu et le dépensé apparaissent, avec la ligne du tableau."],
        ["Le rapport annuel reprend quatre trimestres", "Vous copiez des passages d’un fichier à l’autre.", "Un premier résumé est prêt, avec ses renvois aux pages."],
      ],
      questions: [
        ["trouver", "À partir de quel montant ce bailleur exige-t-il un appel d’offres ?"],
        ["relever", "Relève les résultats atteints dans chaque rapport trimestriel."],
        ["retracer", "Retrace le projet, de la signature à aujourd’hui."],
        ["comparer", "Compare les règles d’achat de nos deux bailleurs."],
        ["verifier", "Le nombre de personnes formées est-il le même partout ?"],
        ["preparer", "Prépare un tableau des dépenses par activité."],
      ],
      reste: [
        ["La comptabilité", "Ragoria lit vos tableaux. Il n’enregistre aucune dépense et ne remplace pas votre logiciel comptable."],
        ["La validation des chiffres", "Un montant cité vient du fichier que vous avez fourni. S’il est faux dans le tableau, il sera faux dans la réponse."],
        ["Le lien avec le terrain", "Les visites et les entretiens se font sur place. Ragoria aide à retrouver ce qui en a été écrit."],
      ],
      secret: ["Et les listes de bénéficiaires ?", [
        "Elles contiennent des noms, des téléphones, parfois des informations de santé. Gardez-les dans un espace réservé : les autres membres de l’équipe n’en verront aucune ligne.",
        "Dans une zone sans réseau, l’application Windows continue de répondre avec l’IA installée sur l’ordinateur.",
      ]],
    },
    en: {
      titre: "Ragoria for NGOs and projects",
      description: "Grant agreement, reports, budget tracking: find a rule or an amount by asking the question. An example from a water project to try.",
      pour: "For NGOs and projects",
      h1: "Prepare the donor report without reopening the whole project",
      lead: "Every donor has its own dates, thresholds and templates. Ragoria reads the agreement, the reports and the project spreadsheets, then shows you the page or the row.",
      avant: [
        ["The next report is due soon", "You reread the agreement to check the deadline.", "The deadline and the expected format appear with the article."],
        ["Someone asks what is left on a budget line", "You open the spreadsheet and do the sum.", "Planned and spent amounts appear, with the row of the table."],
        ["The annual report covers four quarters", "You copy passages from one file to another.", "A first summary is ready, with its page references."],
      ],
      questions: [
        ["trouver", "Above what amount does this donor require a call for tenders?"],
        ["relever", "Extract the results achieved in each quarterly report."],
        ["retracer", "Retrace the project, from signature to today."],
        ["comparer", "Compare the purchasing rules of our two donors."],
        ["verifier", "Is the number of people trained the same everywhere?"],
        ["preparer", "Prepare a table of spending by activity."],
      ],
      reste: [
        ["Accounting", "Ragoria reads your spreadsheets. It records no expense and does not replace your accounting software."],
        ["Checking the figures", "A quoted amount comes from the file you provided. If it is wrong in the spreadsheet, it will be wrong in the answer."],
        ["Being in the field", "Visits and interviews happen on site. Ragoria helps you find what was written about them."],
      ],
      secret: ["And lists of beneficiaries?", [
        "They hold names, phone numbers, sometimes health information. Keep them in a restricted space: the rest of the team will not see a single line.",
        "In an area with no network, the Windows app keeps answering with the AI installed on the computer.",
      ]],
    },
  },
};

const T = {
  fr: {
    essaiTitre: "Essayer sur un exemple", essaiIntro: 'Essayez sans inscription<span class="es-long"> : trois documents, une question</span>',
    note: "Exemple avec des documents fictifs et des réponses écrites pour cette page. Vos questions ne quittent pas votre appareil.",
    change: "Ce qui change dans votre journée", situation: "La situation", aujourdhui: "Aujourd’hui", avec: "Avec Ragoria",
    questions: "Des questions pour vos propres documents", questionsSous: "Écrivez-les comme elles vous viennent. Aucun mot-clé à deviner.",
    reste: "Ce qui reste votre travail", secu: "Qui voit quoi, et ce qui sort",
    cta: "Essayez avec vos documents", ctaTexte: "La démo en ligne contient une vingtaine de documents publics, et vous pouvez y déposer deux des vôtres.",
    tarifs: "Voir les tarifs", demo: "Essayer la démo", o: "« ", f: " »",
  },
  en: {
    essaiTitre: "Try an example", essaiIntro: 'Try without signing up<span class="es-long">: three documents, one question</span>',
    note: "An example with fictional documents and answers written for this page. Your questions never leave your device.",
    change: "What changes in your day", situation: "The situation", aujourdhui: "Today", avec: "With Ragoria",
    questions: "Questions for your own documents", questionsSous: "Write them the way they come to you. No keyword to guess.",
    reste: "What remains your job", secu: "Who sees what, and what leaves your premises",
    cta: "Try it with your documents", ctaTexte: "The online demo contains around twenty public documents, and you can add two of your own. Its interface is in French for now.",
    tarifs: "See pricing", demo: "Try the demo", o: "“", f: "”",
  },
};

export const FLECHE = '<svg class="doodle" viewBox="0 0 64 44" aria-hidden="true"><path pathLength="1" d="M4 8 C 24 2, 46 8, 50 32"/><path pathLength="1" d="M41 24 L50 34 L58 22"/></svg>';

/** La carte d'essai d'une page de métier : sans le choix du métier, qui est celui de la page. */
export function blocEssai(langue, metier, intro) {
  const M = T[langue];
  return `<div class="wrap essai" id="essai" data-metier="${metier}">
    <h2 class="sr">${M.essaiTitre}</h2>
    <p class="es-intro"><span>${intro ?? M.essaiIntro}</span>${FLECHE}</p>
    <div class="es-carte"><!-- essai:carte --><!-- /essai:carte --></div>
    <p class="es-lien"></p>
    <p class="es-note">${M.note}</p>
  </div>
  <!-- votre --><!-- /votre -->`;
}

export function appel(langue, metier) {
  const M = T[langue], b = langue === "en" ? "/en/" : "/";
  return `<section class="pg-cta"><div class="wrap pg-cta-in">
  <div><h2>${M.cta}</h2><p>${M.ctaTexte}</p></div>
  <div class="pg-cta-btns"><a class="btn btn-line" href="${b}tarifs/">${M.tarifs}</a><a class="btn btn-gold" href="${b}${metier ? `?metier=${metier}` : ""}#essayer">${M.demo}${ico("i-arrow")}</a></div>
</div></section>`;
}

/** Le tableau à trois colonnes « situation, aujourd'hui, avec Ragoria ». */
export function tableauAvant(langue, lignes) {
  const M = T[langue];
  return `<div class="diff reveal" role="table" aria-label="${M.change}">
    <div class="diff-tete" role="row"><span role="columnheader">${M.situation}</span><span role="columnheader">${M.aujourdhui}</span><span role="columnheader">${M.avec}</span></div>
${lignes.map(([a, b, c]) => `    <div class="diff-l" role="row"><b role="rowheader">${a}</b><span role="cell" data-t="${M.aujourdhui}">${b}</span><span role="cell" data-t="${M.avec}">${c}</span></div>`).join("\n")}
  </div>`;
}

export function listeQuestions(langue, questions) {
  const M = T[langue];
  return `<ul class="mt-questions">
${questions.map(([v, q]) => `    <li>${ico(VERBES[langue][v][0])}<span><small>${VERBES[langue][v][1]}</small>${M.o}${q}${M.f}</span></li>`).join("\n")}
  </ul>`;
}

export function corpsMetier(langue, nom) {
  const p = PAGES_METIER[nom], c = p[langue], M = T[langue], b = langue === "en" ? "/en" : "";
  return `<section class="pg-hero mt-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${c.pour}</p>
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
  </div>
  ${blocEssai(langue, p.essai)}
</section>

<section class="pg-sec tint" id="change"><div class="wrap">
  <h2>${M.change}</h2>
  ${tableauAvant(langue, c.avant)}
</div></section>

<section class="pg-sec" id="questions"><div class="wrap">
  <h2>${M.questions}</h2>
  <p class="sub">${M.questionsSous}</p>
  ${listeQuestions(langue, c.questions)}
</div></section>

<section class="pg-sec tint" id="reste"><div class="wrap">
  <h2>${M.reste}</h2>
  <div class="mt-reste">
${c.reste.map(([t, x]) => `    <article class="reveal"><h3>${t}</h3><p>${x}</p></article>`).join("\n")}
  </div>
</div></section>

<section class="pg-sec" id="acces"><div class="wrap mt-secret">
  <h2>${c.secret[0]}</h2>
  <div>
${c.secret[1].map((x) => `    <p>${x}</p>`).join("\n")}
    <p class="garde-lien"><a href="${b}/securite/">${M.secu}${ico("i-arrow")}</a></p>
  </div>
</div></section>

${fiche(langue, nom)}

<!-- avis --><!-- /avis -->

${appel(langue, p.essai)}`;
}
