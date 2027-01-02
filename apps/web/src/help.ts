// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Aide sur Ragoria lui-même (ADR-0055) : rédigée ici, jamais générée. Montrée sous une réponse
// quand la question porte sur l'utilisation de Ragoria, avec un bouton vers le bon écran.
// Chaque fiche est filtrée par rôle : on ne montre pas un écran que la personne ne peut pas ouvrir.

import { typeset } from "./typography";

export type HelpEntry = {
  id: string;
  title: string;
  steps: string[];
  keywords: string[];
  roles?: string[]; // au moins un de ces rôles ; absent = tout le monde
  link?: { to: string; label: string };
  desktop?: boolean; // seulement dans l'application Windows
  server?: boolean; // jamais dans l'application Windows : la session de l'ordinateur y tient lieu de mot de passe
};

const ORG_ADMIN = ["org_admin"];
const DOC_ADMIN = ["doc_admin", "org_admin"];

export const HELP: HelpEntry[] = typeset<HelpEntry[]>([
  {
    id: "premiers-pas",
    title: "Utiliser Ragoria en 4 gestes",
    steps: [
      "Écrivez votre question comme à un collègue, puis touchez la flèche (ou Entrée).",
      "Ragoria répond à partir de vos documents (et du web si vous allumez « Web ») : touchez un numéro [1], [2]… pour lire l'extrait exact.",
      "Pour une synthèse, une comparaison, une chronologie ou un tableau, choisissez le mode sous la zone de saisie.",
      "Retrouvez vos échanges dans « Conversations », dans le menu.",
    ],
    keywords: ["utiliser", "fonctionne", "marche", "commencer", "debuter", "aide", "tutoriel", "guide", "prise en main", "c'est quoi", "a quoi sert", "comment ca"],
  },
  {
    id: "que-demander",
    title: "Ce qu'un papier peut vous dire",
    steps: [
      "Ajoutez un papier avec le trombone : dès qu'il est lu, Ragoria propose des questions auxquelles ce papier répond. Touchez-en une.",
      "Sur l'accueil, touchez l'un de vos documents : ses questions s'ouvrent, avec la page où se trouve la réponse.",
      "Écrivez ensuite les vôtres, avec vos mots : « combien », « quand », « qui », « que se passe-t-il si ».",
    ],
    keywords: ["que demander", "quoi demander", "quoi ecrire", "quelle question", "quelles questions", "exemple", "exemples", "idee", "idees", "inspiration", "je ne sais pas quoi"],
  },
  {
    id: "a-propos",
    title: "Qui fait Ragoria ?",
    steps: [
      "Ragoria est conçu et édité par Archivexa.",
      "C'est l'assistant documentaire de votre organisation : il répond à partir de vos documents, avec leurs sources, et ne vous montre que ce que vous avez le droit de lire.",
      "Pour une question, une démonstration ou une licence, contactez Archivexa.",
    ],
    keywords: ["cree", "createur", "qui a fait", "qui a cree", "concu", "concepteur", "editeur", "edite", "auteur", "developpe", "fabrique", "archivexa", "qui est derriere", "proprietaire", "societe", "entreprise"],
  },
  {
    id: "citations",
    title: "Lire une réponse et vérifier ses sources",
    steps: [
      "Chaque affirmation porte un numéro [1], [2]… Touchez-le : la vraie page du document s'affiche, la phrase surlignée. Touchez la page pour la voir en grand.",
      "« Ouvrir le document » affiche le document d'origine, si vous avez le droit de le lire.",
      "Si les documents ne suffisent pas, Ragoria le dit au lieu d'inventer.",
    ],
    keywords: ["source", "citation", "extrait", "verifier", "numero", "preuve", "invente", "fiable"],
  },
  {
    id: "document-introuvable",
    title: "Ragoria ne trouve pas un document",
    steps: [
      "Cherchez avec les mots du document : un nom, une année, un numéro.",
      "La question est peut-être limitée à un espace : touchez « Dans », sous la zone de saisie, et choisissez tous vos documents.",
      "Vous venez de l'ajouter ? « Mes documents » montre son état. Un gros scan demande plusieurs minutes.",
      "Toujours rien : vous n'avez peut-être pas le droit de le voir. La personne qui gère Ragoria peut vous le donner.",
    ],
    keywords: ["introuvable", "ne trouve pas", "trouve pas", "pas trouve", "pas trouver", "retrouve pas", "manque", "manquant", "n'apparait pas", "disparu", "perdu", "absent"],
  },
  {
    id: "reponse-a-revoir",
    title: "La réponse est fausse ou incomplète",
    steps: [
      "Touchez le numéro de la source : la phrase surlignée montre sur quoi Ragoria s'appuie.",
      "Précisez la question : l'année, le lieu, le nom du document.",
      "Joignez le document avec le trombone : la réponse ne portera que sur lui.",
      "Le pouce « Réponse à revoir » signale la réponse à la personne qui gère Ragoria.",
    ],
    keywords: ["fausse", "faux", "errone", "incomplet", "incomplete", "se trompe", "mauvaise reponse", "pas bonne", "a revoir"],
  },
  {
    id: "questions-du-jour",
    title: "Il ne me reste plus de questions aujourd'hui",
    steps: [
      "L'IA en ligne compte les questions de chacun, par jour. Ce qui reste s'affiche sous la zone de saisie, puis l'heure où les questions reviennent.",
      "Relire une réponse, ouvrir une source ou chercher dans vos conversations ne compte pas.",
      "L'IA de cet ordinateur, dans l'application Windows, n'a pas de limite : l'administrateur l'installe dans Administration → Intelligence artificielle.",
    ],
    keywords: ["limite", "quota", "plus de questions", "epuise", "epuisees", "nombre de questions", "questions par jour", "questions restantes"],
  },
  {
    id: "modes",
    title: "Synthèse, comparaison, chronologie, extraction",
    steps: [
      "Touchez le bouton du mode (« Question ») sous la zone de saisie.",
      "Choisissez Synthèse, Comparer, Chronologie ou Extraire, puis posez votre demande.",
      "Le trombone joint un document précis : la réponse ne portera que sur lui.",
    ],
    keywords: ["synthese", "resume", "resumer", "comparer", "comparaison", "chronologie", "extraire", "tableau", "mode", "joindre", "piece jointe", "trombone"],
  },
  {
    id: "analyses-avancees",
    title: "Recherche approfondie, contradictions, ce qui a changé",
    steps: [
      "Recherche approfondie : choisissez ce mode sous la zone de saisie pour un sujet large ; Ragoria cherche sous plusieurs angles, coche chaque recherche, puis rédige un rapport cité.",
      "Contradictions : ce mode confronte vos documents et liste, sources à l'appui, les chiffres, dates ou règles qui ne concordent pas.",
      "Ce qui a changé : dans les sources d'une réponse, « Comparer avec la version précédente » montre l'ancien texte barré et le nouveau souligné, puis l'explique.",
    ],
    keywords: ["approfondie", "deep research", "rapport", "explorer", "contradiction", "contradictions", "incoherence", "ne concorde", "version", "versions", "ce qui a change", "modifie", "difference entre versions", "avant apres"],
  },
  {
    id: "productions",
    title: "Faire produire un fichier : Word, Excel, présentation, site web, code",
    steps: [
      "Choisissez un mode du groupe « Produire un fichier » sous la zone de saisie, ou demandez simplement : « Fais-moi un classeur Excel des fournisseurs », « Prépare une présentation de la procédure d'achat ».",
      "Ragoria rédige à partir de vos documents, en citant chaque information, puis propose le fichier sous la réponse.",
      "« Aperçu » montre le classeur, les diapositives, le code ou le texte sans rien télécharger : touchez une valeur marquée d'un coin doré ou un renvoi pour voir l'extrait du document d'où elle vient.",
      "Dans le classeur, chaque valeur garde en commentaire l'extrait du document d'où elle vient ; dans la présentation, les extraits sont dans les notes de chaque diapositive.",
      "« Fais-en une présentation » transforme la réponse précédente.",
      "Code HTML, CSS, JavaScript ou SVG : l'onglet « Résultat » de l'aperçu (ou « Voir le résultat » sous une réponse) l'exécute dans un espace fermé, sans réseau ni accès à vos données. Les autres langages ne sont jamais exécutés : relisez-les et testez-les.",
    ],
    keywords: ["excel", "classeur", "tableur", "powerpoint", "presentation", "diaporama", "diapositive", "site", "page web", "code", "script", "programme", "rediger", "lettre", "note", "compte rendu", "word", "fichier", "produire", "generer", "telecharger", "apercu", "voir", "visualiser", "ouvrir", "resultat", "executer", "artefact", "html", "javascript"],
  },
  {
    id: "creer-un-site",
    title: "Créer le site de votre activité, avec des images",
    steps: [
      "À l'accueil, touchez « Créer un site web ». Le nom et l'activité suffisent ; ajoutez vos prestations et leurs prix si vous voulez les afficher.",
      "Ajoutez vos photos : elles passent en premier. Ragoria complète avec sa photothèque, libre de droits. Choisissez un style et une couleur, ou laissez Ragoria choisir.",
      "Le site s'affiche dès qu'il est prêt. Rien n'est en ligne tant que vous ne l'avez pas partagé ou publié.",
      "« Retoucher » : touchez un texte ou une photo de la page pour le changer, puis « Enregistrer ». L'IA n'est pas rappelée.",
      "Onglet « Contrôle » : ce qui manque avant d'ouvrir le site se remplit sur place. Ragoria n'invente aucun prix ni aucune promesse.",
      "« Partager » donne un lien pour le montrer tout de suite. « Télécharger le site » donne le dossier à poser chez un hébergeur ; LISEZMOI.md explique comment.",
    ],
    keywords: ["site", "site web", "site internet", "vitrine", "creer un site", "image", "images", "photo", "photos", "logo", "boutique", "commerce", "activite", "entreprise", "association", "ecole", "mentions legales", "hebergeur", "publier", "mettre en ligne", "retoucher", "style", "couleur", "horaires", "contact"],
  },
  {
    id: "site-et-code",
    title: "Créer un site web ou un programme à partir de vos documents",
    steps: [
      "Sous la zone de saisie, choisissez « Site web » ou « Code », puis décrivez ce que vous voulez : « Crée un site qui présente nos formations, avec un filtre par durée ».",
      "« Voir le résultat » ouvre la page. « Origine des informations » entoure chaque élément : trait plein, il vient de vos documents ; pointillé, il reste à vérifier. Touchez-le pour lire l'extrait.",
      "« À compléter » : écrivez le téléphone ou l'adresse que vos documents ne donnent pas. La page les reprend mot pour mot, sans passer par l'IA.",
      "« Palette du code » : chaque couleur est montrée avec sa valeur rgb. Changez-la, le résultat suit aussitôt et le fichier téléchargé la garde.",
      "Onglet « Contrôle » : ce qui manque ou reste à vérifier avant d'ouvrir le site. Pour modifier, dites-le dans la même conversation : « Change la palette », « Ajoute un tableau des tarifs ». Une erreur pendant l'exécution se corrige avec le bouton « Corriger ».",
      "« Page à publier » ne contient aucune référence à vos documents internes ; « Version de relecture » les montre toutes.",
      "Bouton « Exemples » : avant d'écrire, l'IA cherche sur Internet comment d'autres ont codé la même chose. Seule la demande technique part, jamais vos documents.",
    ],
    keywords: ["site", "site web", "page web", "site internet", "vitrine", "code", "coder", "programmer", "programme", "script", "python", "javascript", "html", "css", "couleur", "couleurs", "palette", "rgb", "calculateur", "formulaire", "publier", "origine", "completer", "bug", "erreur", "ia pour le code"],
  },
  {
    id: "partager-un-site",
    title: "Partager un site par un lien",
    steps: [
      "Sous le site, ou dans « Voir le résultat », touchez « Partager ».",
      "Relisez « Ce que ce lien donne à lire » : chaque document, le nombre d'informations qui en viennent, et ce qui reste à compléter ou à vérifier.",
      "Choisissez la durée, puis « Créer le lien ». Il est copié : collez-le dans un message, ou envoyez-le par courriel.",
      "La personne qui le reçoit ouvre la page dans son navigateur, sans compte. Envoyez le lien entier : sans la fin, après « # », la page ne s'ouvre pas.",
      "Vous corrigez le site ? « Mettre à jour la page » remplace la page à la même adresse.",
      "Paramètres → Liens partagés : copier, changer la durée ou arrêter un lien.",
      "Au départ, seuls les administrateurs peuvent partager. L'administrateur l'ouvre à tous dans Administration → Dépôt et conservation.",
    ],
    keywords: ["partager", "partage", "lien", "url", "envoyer", "site", "page", "client", "externe", "publier", "heberger", "hebergement", "en ligne", "arreter", "prolonger", "expire"],
  },
  {
    id: "taches",
    title: "Tâches, validations et circuits",
    steps: [
      "Sous une réponse, « Actions » propose quoi faire : vérifiez la suggestion, choisissez la personne et l'échéance, puis créez. Rien n'est créé sans vous.",
      "« Tâches » dans le menu : ce qui vous attend (la pastille en donne le nombre), ce que vous avez confié, les circuits en cours.",
      "Un circuit enchaîne des étapes (relecture, puis approbation). La personne qui valide approuve, demande des corrections ou refuse, avec un mot d'explication.",
    ],
    keywords: ["tache", "taches", "a faire", "affecter", "confier", "assigner", "echeance", "validation", "valider", "approuver", "circuit", "workflow", "relecture", "action", "actions"],
    link: { to: "/taches", label: "Ouvrir les tâches" },
  },
  {
    id: "mes-documents",
    title: "Ajouter vos propres documents",
    steps: [
      "Ouvrez « Mes documents » dans le menu.",
      "Ajoutez un PDF, un fichier Word ou une photo ; sur téléphone, « Scanner » photographie un courrier et en fait un PDF.",
      "Ces documents ne sont visibles que de vous. Dès que l'un d'eux est lu, il propose des questions auxquelles il répond.",
    ],
    keywords: ["importer", "televerser", "deposer", "mes documents", "ajouter un papier", "papier", "courrier", "ajouter un document", "ajouter des documents", "ajouter un fichier", "scanner", "photo", "pdf"],
    link: { to: "/mes-documents", label: "Ouvrir Mes documents" },
  },
  {
    id: "lecture",
    title: "Poser une question pendant que Ragoria lit",
    steps: [
      "Oui, tout de suite : un document répond dès que ses mots sont lus. Une carte, en bas du menu, dit où Ragoria en est.",
      "Il étudie ensuite chaque document, pour le trouver même si votre question emploie d'autres mots que les siens. En attendant, reprenez les mots du document.",
      "Les pages scannées sont les plus longues à lire : elles passent après les documents tapés. Celui que vous venez d'ajouter passe devant.",
      "Vous pouvez fermer Ragoria ou éteindre l'ordinateur : il reprendra à la page où il en était.",
      "Sur batterie, les longues lectures attendent le courant, pour garder votre batterie. « Étudier quand même », en bas du menu, les relance. Ce que vous ajoutez est lu tout de suite.",
    ],
    keywords: ["batterie", "debranche", "brancher", "secteur", "chargeur", "portable", "lecture", "lit", "lire", "en cours", "attendre", "attente", "longtemps", "combien de temps", "duree", "lent", "vite", "pendant", "etudier", "etudie", "scanne", "coupure", "courant", "eteindre", "fermer", "reprendre", "reprise"],
  },
  {
    id: "ordinateur",
    title: "Ragoria sur votre ordinateur Windows",
    steps: [
      "Clic droit sur un papier ou un dossier → « Demander à Ragoria » (sous Windows 11, dans « Afficher plus d'options »). Vous pouvez aussi le glisser dans la fenêtre.",
      "Les dossiers que Ragoria lit sont relus tout seuls : un nouveau papier est retrouvable en quelques minutes.",
      "Paramètres → Cet ordinateur : raccourci clavier, rappel du matin, ouverture avec Windows, sauvegarde, et « Réparer » si quelque chose cloche.",
    ],
    keywords: ["windows", "ordinateur", "bureau", "explorateur", "clic droit", "raccourci", "clavier", "fenetre", "reparer", "panne", "sauvegarde", "sauvegarder", "rappel", "notification", "demarrage", "cle usb", "disque", "onedrive"],
    desktop: true,
    link: { to: "/parametres?section=ordinateur", label: "Ouvrir Cet ordinateur" },
  },
  {
    id: "mise-a-jour",
    title: "Mettre Ragoria à jour",
    steps: [
      "Une version plus récente s'annonce en haut de l'écran, avec ce qu'elle apporte. Touchez « Télécharger ».",
      "Ouvrez le fichier reçu : il remplace Ragoria sur place. Ne désinstallez rien, vos documents et vos conversations restent là.",
      "Pour regarder vous-même : Paramètres → Cet ordinateur → « Chercher une nouvelle version ».",
      "Ragoria vient du Microsoft Store ? Le Store s'en charge.",
    ],
    keywords: ["mise a jour", "mises a jour", "mettre a jour", "nouvelle version", "derniere version", "version", "actualiser", "moderniser"],
    desktop: true,
    link: { to: "/parametres?section=ordinateur", label: "Ouvrir Cet ordinateur" },
  },
  {
    id: "voix",
    title: "Parler à Ragoria",
    steps: [
      "Touchez le micro à droite de la zone de saisie, puis parlez.",
      "Ragoria transcrit, répond, et peut lire la réponse à voix haute.",
      "Si le micro est refusé, autorisez-le dans les réglages du navigateur ou du téléphone.",
    ],
    keywords: ["micro", "voix", "vocal", "parler", "dicter", "dictee", "oral", "audio", "lire a voix haute"],
  },
  {
    id: "discussion",
    title: "Discuter librement avec Ragoria",
    steps: [
      "Choisissez le mode « Discussion » sous la zone de saisie (à côté de « Question »).",
      "Échangez comme avec un collègue : idées, rédaction d'un courriel, explication, code… Ragoria suit toute la conversation.",
      "Si vos documents parlent du sujet, il les cite avec un renvoi [n] ; le reste vient de ses connaissances générales : vérifiez les faits importants.",
      "Pour une réponse prouvée par vos documents uniquement, revenez au mode « Question ». La conversation vocale (micro) se fait en mode Discussion.",
    ],
    keywords: ["discuter", "discussion", "parler", "conversation", "conversationnelle", "bavarder", "echanger", "rediger", "code", "css", "idee", "chat"],
  },
  {
    id: "donnees-masquees",
    title: "Savoir ce que l'IA en ligne ne voit pas",
    steps: [
      "Quand une IA en ligne répond, Ragoria remplace d'abord les noms, téléphones, adresses, numéros d'identité et comptes bancaires par des repères.",
      "Sous la réponse, « Caché à l'IA en ligne » dit combien de données ont été remplacées. Touchez la ligne pour voir lesquelles.",
      "L'administrateur peut ajouter des mots à cacher et essayer sur un texte (Administration → Intelligence artificielle → Données personnelles).",
      "Avec l'IA locale, rien n'est remplacé : rien ne sort de l'ordinateur ou du serveur.",
    ],
    keywords: ["masquer", "anonymiser", "donnees personnelles", "confidentiel", "confidentialite", "rgpd", "vie privee", "cache a l'ia", "repere", "secret"],
  },
  {
    id: "recherche-web",
    title: "Chercher aussi sur internet",
    steps: [
      "Touchez « Web » à côté du choix du mode : il s'allume quand la recherche web est activée.",
      "Ragoria cherche d'abord dans vos documents ; il ne va sur le web que s'ils ne contiennent pas la réponse.",
      "Une réponse tirée du web est marquée comme telle, avec les pages citées : ouvrez-les pour vérifier.",
      "Si le bouton « Web » n'apparaît pas, l'administrateur ne l'a pas autorisé (Administration → Intelligence artificielle).",
    ],
    keywords: ["internet", "web", "en ligne", "google", "recherche web", "chercher sur internet", "site", "actualite"],
  },
  {
    id: "agents",
    title: "Créer et utiliser un agent",
    steps: [
      "Ouvrez « Agents IA » dans le menu : vos agents, ceux partagés avec vous, et des modèles prêts à l'emploi.",
      "« Créer un agent » : dites en une phrase ce que vous attendez de lui. Ragoria prépare son nom, ses consignes et des questions dont il a trouvé le document. Relisez, puis « Créer et essayer ».",
      "« Voir tous les réglages » ou « Utiliser ce modèle » : icône, mode par défaut, questions de départ et espaces auxquels il se limite.",
      "« Discuter » ouvre l'accueil de l'agent ; la conversation garde son agent. Sur l'accueil, la pastille au-dessus du titre change d'agent.",
      "Un agent ne voit jamais plus que vous : vos droits d'accès s'appliquent toujours. Seul un administrateur peut le partager.",
    ],
    keywords: ["agent", "agents", "assistant specialise", "consignes", "instructions", "modele d'agent", "gpt", "personnaliser", "partager un agent"],
    link: { to: "/agents", label: "Ouvrir les agents" },
  },
  {
    id: "espaces",
    title: "Limiter une question à un espace",
    steps: [
      "Touchez la puce « Dans » (icône de dossier) à côté du mode.",
      "Choisissez l'espace : une équipe, un client, un projet, ou « Mes documents ». Seuls les espaces dont vous êtes membre sont proposés.",
      "La question ne cherche que dans cet espace ; s'il ne contient aucune source, Ragoria vous le dit.",
    ],
    keywords: ["espace", "espaces", "dossier client", "projet", "equipe", "limiter", "restreindre", "seulement dans"],
  },
  {
    id: "conversations",
    title: "Retrouver, renommer ou supprimer une conversation",
    steps: [
      "Ouvrez le menu : la liste « Conversations » garde vos échanges.",
      "La loupe cherche dans l'historique ; le crayon renomme ; la corbeille supprime.",
      "« Nouvelle conversation » repart d'une page blanche.",
    ],
    keywords: ["conversation", "historique", "retrouver", "renommer", "supprimer", "effacer", "nouvelle conversation"],
  },
  {
    id: "exporter",
    title: "Copier, exporter ou partager une réponse",
    steps: [
      "Sous chaque réponse : copier, régénérer, télécharger (PDF, Word ou Markdown).",
      "Sur téléphone, le bouton de partage envoie la réponse et ses sources vers une autre application.",
      "Les pouces 👍/👎 aident l'administrateur à améliorer les réponses.",
    ],
    keywords: ["exporter", "telecharger", "copier", "partager", "imprimer", "word", "pdf", "envoyer la reponse"],
  },
  {
    id: "mot-de-passe",
    title: "Changer ou retrouver son mot de passe",
    steps: [
      "Pour le changer : « Paramètres » (votre nom, en bas du menu) → Sécurité.",
      "Oublié : sur l'écran de connexion, « Mot de passe oublié ? », avec le code de récupération donné par votre administrateur.",
    ],
    keywords: ["mot de passe", "password", "oublie", "changer", "connexion", "se connecter", "compte", "mon compte"],
    server: true,
    link: { to: "/parametres", label: "Ouvrir Paramètres" },
  },
  {
    id: "telephone",
    title: "Ragoria sur le téléphone",
    steps: [
      "L'application Android se télécharge sur le site de Ragoria.",
      "Elle se met à jour toute seule : « Paramètres » → Profil → « À propos et mises à jour » pour vérifier.",
      "Dans le navigateur, « Ajouter à l'écran d'accueil » installe aussi Ragoria comme une application.",
    ],
    keywords: ["telephone", "mobile", "android", "application", "appli", "installer", "mise a jour", "iphone"],
  },
  {
    id: "utilisateur",
    title: "Créer le compte d'un collègue",
    steps: [
      "Administration → Utilisateurs → « Nouvel utilisateur ».",
      "Indiquez un identifiant, un nom et un mot de passe initial (12 caractères au moins), puis son rôle.",
      "Il ne verra que les documents auxquels il a droit : réglez-le dans « Accès aux documents ».",
    ],
    keywords: ["utilisateur", "collegue", "inviter", "creer un compte", "nouveau compte", "ajouter quelqu'un", "ajouter un utilisateur", "role", "employe"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=utilisateurs", label: "Ouvrir Utilisateurs" },
  },
  {
    id: "acces",
    title: "Choisir qui voit quels documents",
    steps: [
      "Administration → Groupes : rassemblez les collègues d'une même équipe.",
      "Administration → Accès aux documents : ouvrez chaque ensemble de sources aux bons groupes ou personnes.",
      "Fermé par défaut : sans autorisation, personne ne voit rien. L'effet est immédiat.",
    ],
    keywords: ["qui voit quoi", "donner acces", "droit", "droits", "acces", "autorisation", "permission", "groupe", "voir les documents", "confidentiel", "espace"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=espaces", label: "Ouvrir Accès aux documents" },
  },
  {
    id: "code-recuperation",
    title: "Un collègue a oublié son mot de passe",
    steps: [
      "Administration → Utilisateurs → « Code de récupération » sur sa ligne.",
      "Transmettez-lui le code : il le saisit dans « Mot de passe oublié ? » et choisit un nouveau mot de passe.",
    ],
    keywords: ["oublie", "recuperation", "debloquer", "bloque", "reinitialiser", "mot de passe d'un"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=utilisateurs", label: "Ouvrir Utilisateurs" },
  },
  {
    id: "sources",
    title: "Brancher les documents de l'organisation",
    steps: [
      "Ouvrez « Connecteurs » et collez l'adresse que vous ouvrez tous les jours : celle de votre Alfresco, M-Files, Nextcloud, SharePoint ou Google Drive, une adresse mail, ou le chemin d'un dossier. Ragoria reconnaît le logiciel et ne demande que ce qui manque.",
      "Vous préférez choisir ? Les tuiles plus bas ouvrent le même parcours : dossier, Google Drive, SharePoint / OneDrive, Nextcloud, boîte mail partagée, Notion, Slack, Alfresco, M-Files.",
      "Alfresco et M-Files : un compte administrateur en lecture fait connaître à Ragoria les droits de chacun. Vos collègues reconnus s'affichent, à confirmer en une fois ; chacun ne voit que ses documents.",
      "Ragoria lit alors les documents ; suivez l'avancement dans « Documents ».",
      "Un document en erreur n'est pas consultable : ouvrez-le dans « Documents » pour savoir pourquoi.",
      "Des documents introuvables pour vos collègues ? « Radiographie » montre qui voit quoi, pourquoi, et comment corriger.",
    ],
    keywords: ["source", "dossier", "drive", "google drive", "sharepoint", "onedrive", "microsoft 365", "office 365", "notion", "wiki", "slack", "canal", "fil", "radiographie", "droits", "invisible", "ged", "alfresco", "m-files", "coffre", "adresse", "lien", "reconnaitre", "synchroniser", "indexer", "brancher", "connecter", "importer"],
    roles: DOC_ADMIN,
    link: { to: "/connecteurs", label: "Ouvrir Connecteurs" },
  },
  {
    id: "document-en-echec",
    title: "Un document est en attente ou en échec",
    steps: [
      "Menu → Gestion → Documents : l'état est écrit à côté de chaque titre. « En attente » et « En cours » : il n'y a rien à faire.",
      "« En échec » : ouvrez-le, la raison est écrite. Protégé par un mot de passe, abîmé, ou scan illisible.",
      "Corrigez le fichier là où il est rangé, puis touchez « Relire ». Le document d'origine n'est jamais modifié par Ragoria.",
    ],
    keywords: ["echec", "en attente", "en erreur", "pas lu", "non lu", "relire", "illisible", "protege", "abime"],
    roles: DOC_ADMIN,
    link: { to: "/documents", label: "Ouvrir Documents" },
  },
  {
    id: "renommage",
    title: "Donner un nom clair à chaque fichier",
    steps: [
      "Menu → Gestion → Renommage : choisissez une règle, par exemple date, type et nom.",
      "Ragoria lit chaque document et propose un nom, avec le passage qui le justifie.",
      "Rien n'est renommé sans votre accord, et un lot peut être annulé.",
    ],
    keywords: ["renommer", "renommage", "nommer", "nommage", "nom des fichiers", "nom de fichier", "ranger", "classer", "classement", "regle"],
    roles: DOC_ADMIN,
    link: { to: "/renommage", label: "Ouvrir Renommage" },
  },
  {
    id: "journal",
    title: "Savoir qui a fait quoi",
    steps: [
      "Menu → Gestion → Journal d'audit : connexions, modifications, consultations et questions, par personne et par date.",
      "Aucun extrait de document n'y figure, et chaque export est lui-même noté.",
    ],
    keywords: ["journal", "audit", "trace", "tracabilite", "qui a", "historique des actions", "controle", "surveiller", "consultation"],
    roles: ["auditor", "org_admin"],
    link: { to: "/journal", label: "Ouvrir le journal" },
  },
  {
    id: "licence",
    title: "Activer ou renouveler une licence",
    steps: [
      "Administration → Licence : la carte du haut dit ce que vous avez et jusqu'à quand.",
      "« Activer une licence » : choisissez le fichier reçu. Il est vérifié sur place, même sans connexion.",
    ],
    keywords: ["licence", "abonnement", "acheter", "payer", "renouveler", "activer", "expire", "expiration", "essai", "prix", "facture"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=licence", label: "Ouvrir Licence" },
  },
  {
    id: "mes-comptes",
    title: "Relier ma boîte mail ou mon Nextcloud",
    steps: [
      "Paramètres → Connecteurs → « Mes comptes ».",
      "Boîte mail : tapez votre adresse. Ragoria reconnaît Gmail, Yahoo, iCloud ou La Poste et vous dit où créer le code à coller, étape par étape.",
      "Nextcloud : tapez son adresse, puis donnez votre accord dans la page qui s'ouvre. Votre mot de passe n'est jamais demandé.",
      "Tout reste visible de vous seul, et Ragoria ne fait que lire : il n'envoie, ne supprime et ne modifie jamais rien. « Retirer » efface ce qui a été lu.",
    ],
    keywords: ["mail", "e-mail", "email", "courriel", "boite mail", "gmail", "yahoo", "icloud", "la poste", "outlook", "hotmail", "messagerie", "imap", "nextcloud", "owncloud", "webdav", "compte", "relier"],
    link: { to: "/parametres?section=connecteurs", label: "Ouvrir Mes comptes" },
  },
  {
    id: "annuaire",
    title: "Connexion par l'annuaire de l'entreprise (SSO, SCIM)",
    steps: [
      "Administration → Connexion → carte « Annuaire de l'entreprise » : copiez l'adresse de retour dans votre annuaire (Entra ID, Okta, Keycloak…), puis saisissez l'émetteur et « Vérifier ».",
      "Ajoutez l'identifiant et le secret de l'application, cochez « Afficher le bouton » et enregistrez : vos collègues cliquent « Continuer avec … ».",
      "Pour que l'annuaire crée et désactive les comptes tout seul : carte « Provisionnement automatique (SCIM) », générez un jeton (montré une seule fois) et donnez-le à l'annuaire avec l'adresse SCIM.",
    ],
    keywords: ["sso", "scim", "annuaire", "entra", "azure", "okta", "keycloak", "openid", "authentification unique", "provisionnement"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=connexion&reglage=sso", label: "Ouvrir Connexion" },
  },
  {
    id: "ia",
    title: "Choisir l'intelligence artificielle",
    steps: [
      "Administration → Intelligence artificielle.",
      "L'IA en ligne est la plus juste : la question et les extraits utiles lui sont transmis chiffrés. Vous pouvez la couper à tout moment.",
      "Dans l'application Windows, « L'IA de cet ordinateur » s'installe en un geste : rien ne sort et tout marche sans Internet, avec des réponses moins fines et plus lentes.",
      "Vous payez déjà un service d'IA ? « Utiliser mon propre compte d'IA ».",
    ],
    keywords: ["ia", "intelligence artificielle", "modele", "llm", "en ligne", "local", "hors ligne", "sans internet", "mon compte", "archivexa", "ollama"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=ia", label: "Ouvrir Intelligence artificielle" },
  },
  {
    id: "equipe",
    title: "Écrire à l'équipe Ragoria et suivre sa réponse",
    steps: [
      "Administration → Assistance : choisissez le sujet et décrivez ce qui s'est affiché. Une personne répond sous 24 heures.",
      "Sa réponse s'annonce en haut de votre écran et se lit dans « Vos demandes ». Dites si elle a suffi, ou ajoutez un message.",
      "Pour être aidé plus vite, vous pouvez partager l'état de l'installation : version, mémoire, documents non lus par raison. Tout s'affiche avant que vous acceptiez, et vous arrêtez quand vous voulez.",
      "Ne partent jamais : vos documents et leurs noms, vos questions, vos mots de passe.",
    ],
    keywords: ["assistance", "l'assistance", "contacter l'assistance", "joindre l'assistance", "contacter l'equipe", "joindre l'equipe", "ecrire a l'equipe", "equipe ragoria", "qui contacter", "le support", "en panne", "depannage", "bug", "service client", "service apres vente", "sav", "signaler", "reclamation", "remboursement", "devis"],
    roles: ORG_ADMIN,
    link: { to: "/administration?onglet=assistance", label: "Ouvrir Assistance" },
  },
]);

/** Minuscules sans accents ni ponctuation superflue, pour comparer. */
export function plain(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[’`]/g, "'")
    .replace(/[^a-z0-9' ]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

// La question parle-t-elle de Ragoria lui-même ? Le nom suffit ; sinon une tournure d'aide
// (« comment… ») portant sur un objet de l'application.
const HOW = /\b(comment|ou (est|se trouve|trouver)|ou puis je|je n'arrive pas|je ne trouve pas|aide|a quoi sert|c'est quoi)\b/;
const OBJECTS =
  /\b((contacter|joindre|ecrire a|appeler) (l'assistance|l'equipe|le support|le service client)|compte|mot de passe|utilisateur|collegue|groupe|droit|acces|source|mes documents|micro|conversation|historique|application|telephone|scanner|mise a jour|exporter|telecharger|ia|mode|synthese|taches?|circuit)\b/;

export function isAboutRagoria(question: string): boolean {
  const q = plain(question);
  if (/\bragoria\b/.test(q)) return true;
  return HOW.test(q) && OBJECTS.test(q);
}

/** Cette personne, sur cet appareil, peut faire ce que dit la fiche. */
export function readable(e: HelpEntry, roles: string[], onPc: boolean): boolean {
  return (onPc ? !e.server : !e.desktop) && (!e.roles || e.roles.some((r) => roles.includes(r)));
}

/** Fiches les plus proches de la question (3 au plus), parmi celles que les rôles permettent. */
export function helpFor(question: string, roles: string[], onPc = false): HelpEntry[] {
  if (!isAboutRagoria(question)) return [];
  const q = ` ${plain(question)} `;
  const allowed = HELP.filter((e) => readable(e, roles, onPc));
  const scored = allowed
    .map((e) => {
      const raw = e.keywords.reduce((s, k) => (q.includes(` ${plain(k)}`) ? s + (k.includes(" ") ? 2 : 1) : s), 0);
      // « utiliser », « aide »… : vrais pour presque tout ; un sujet précis l'emporte.
      return { e, score: e.id === "premiers-pas" ? raw / 2 : raw };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score);
  if (scored.length === 0) return allowed.filter((e) => e.id === "premiers-pas");
  // Seulement les fiches presque aussi pertinentes que la meilleure : pas de bruit.
  const best = scored[0]!.score;
  return scored.filter((x) => x.score >= best / 2).slice(0, 3).map((x) => x.e);
}
