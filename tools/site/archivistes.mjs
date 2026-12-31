// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page des archivistes (ADR-0123) : vocabulaire et partage du travail d'après le RéGGA, le référentiel général de
// gestion des archives du Bénin (Direction des Archives nationales, 2024), l'ISAD(G) et les principes d'accès de l'ICA.
import { fiche, ico } from "./gabarit.mjs";
import { appel, blocEssai, listeQuestions } from "./metiers.mjs";

const C = {
  fr: {
    titre: "Ragoria pour les archivistes",
    description: "Retrouver une pièce dans des archives numérisées à partir d’une simple question : exemple à essayer, activités du RéGGA, limites et vocabulaire.",
    pour: "Pour les archivistes",
    h1: "Retrouvez la pièce demandée sans rouvrir chaque dossier",
    lead: "Un service vous demande une information et vous savez qu’elle est quelque part dans vos fichiers numérisés. Écrivez la question comme on vous l’a posée. Ragoria lit, répond, puis ouvre la page.",
    intro: "Une demande arrive, sans cote : qui a obtenu le marché du dispensaire ?",
    activites: "Ce que fait Ragoria, ce qui reste entre vos mains",
    activitesSous: "Les activités suivent les fiches du RéGGA, le référentiel général de gestion des archives du Bénin.",
    tableau: "Partage du travail entre Ragoria et l’archiviste", tetes: ["Activité", "Ragoria vous aide à", "Vous gardez"],
    lignes: [
      ["Communication", "Trouver la pièce et le passage à partir d’une question, même sans la cote.", "La décision de communiquer, les délais légaux et la fiche de circulation."],
      ["Description", "Relever dans un dossier le producteur, les dates et l’objet, chacun avec sa page, pour préparer votre notice ISAD(G).", "La cote, le niveau de description, l’importance matérielle et la validation."],
      ["Nommage des fichiers", "Proposer un nom d’après votre règle, sur l’application Windows. Vous voyez l’ancien et le nouveau avant tout changement.", "La règle, puis l’accord fichier par fichier."],
      ["Tri et élimination", "Retrouver ce que votre tableau de gestion prévoit pour un type de document.", "Le tri, le bordereau et la demande de visa. Ragoria ne propose aucune élimination."],
      ["Classement et conservation", "Chercher dans les dossiers tels que vous les avez rangés.", "Le cadre de classement, le respect des fonds, les originaux et leur conservation."],
    ],
    questionsTitre: "Des questions à essayer sur vos fonds",
    questions: [
      ["trouver", "Quel arrêté a nommé le chef du service des affaires domaniales en 2004 ?"],
      ["retracer", "Fais la chronologie du dossier du dispensaire, de l’appel d’offres à la réception."],
      ["relever", "Donne le producteur, les dates extrêmes et l’objet de ce dossier."],
      ["comparer", "Compare la première et la deuxième version du tableau de gestion."],
      ["resumer", "Résume ce rapport d’inspection en cinq points."],
      ["preparer", "Prépare un tableau des boîtes du versement, avec leur cote."],
    ],
    limites: "Avant de commencer, trois limites à connaître",
    points: [
      ["i-scan", "Le papier doit être numérisé.", "Ragoria ne voit pas une boîte qui n’a jamais été scannée."],
      ["i-file", "Un texte tapé se lit mieux qu’une écriture à la main.", "Les registres manuscrits et les scans pâles donnent des résultats incomplets, à contrôler sur l’original."],
      ["i-shield", "Il ne remplace ni une GED ni un système d’archivage électronique.", "Vos fichiers restent dans leurs dossiers, et Ragoria cherche dedans."],
    ],
    acces: "Et les documents confidentiels ?",
    accesTexte: [
      "Une personne n’obtient de réponse que sur les documents qu’elle a déjà le droit d’ouvrir. Un dossier de personnel réservé à deux agents reste invisible pour les autres, y compris dans les réponses.",
      "Ragoria ne calcule pas les délais de communicabilité. C’est vous qui appliquez la loi, décidez d’un refus et l’expliquez au demandeur.",
      "Pour des fonds sensibles, tout peut fonctionner sans internet, avec une IA installée sur votre ordinateur ou votre serveur.",
    ],
    secu: "Qui voit quoi, et ce qui sort",
    mots: "Les mots de Ragoria, traduits dans les vôtres",
    lexique: [
      ["Source", "L’endroit où sont vos fichiers : un dossier de l’ordinateur, un partage du service, un compte Google Drive."],
      ["Indexer", "Lire chaque document une première fois pour pouvoir y chercher ensuite. Les fichiers ne sont ni déplacés ni modifiés."],
      ["Citation", "La référence de la pièce : nom du fichier et page."],
      ["Espace", "Un groupe de documents ouvert à certaines personnes, par exemple un fonds ou un service versant."],
      ["Reconnaissance de texte", "La lecture d’une page scannée, aussi appelée OCR."],
    ],
    refs: "Les textes utilisés pour cette page",
    references: [
      ["https://archivesnationales.gouv.bj/fichiers_opportunites/dan_67dd3bff1b941.pdf", "Référentiel général de gestion des archives (RéGGA)", ", Direction des Archives nationales du Bénin, 2024"],
      ["https://fonds.aml-cfwb.be/Data/isadg_fr.pdf", "ISAD(G), norme générale et internationale de description archivistique", ", Conseil international des archives, 2e édition"],
      ["https://www.ica.org/app/uploads/2024/01/ICA_Access-principles_FR.pdf", "Principes relatifs à l’accès aux archives", ", Conseil international des archives, 2012"],
    ],
    neutre: "Ces institutions n’ont ni évalué ni approuvé Ragoria. Nous reprenons leur vocabulaire pour parler le même langage que vous.",
  },
  en: {
    titre: "Ragoria for archivists",
    description: "Find a record in digitised archives from a simple question: an example to try, who does what, limits and vocabulary, based on Benin’s RéGGA framework.",
    pour: "For archivists",
    h1: "Find the record you were asked for without reopening every file",
    lead: "A department asks you for a piece of information and you know it is somewhere in your scans. Write the question as it was put to you. Ragoria reads, answers, then opens the page.",
    intro: "A request comes in, with no reference: who won the health centre contract?",
    activites: "What Ragoria does, what stays in your hands",
    activitesSous: "The activities follow the sheets of the RéGGA, Benin’s national records management framework.",
    tableau: "How the work is shared between Ragoria and the archivist", tetes: ["Activity", "Ragoria helps you", "You keep"],
    lignes: [
      ["Access", "Find the record and the passage from a question, even without the reference code.", "The decision to grant access, the legal closure periods and the loan slip."],
      ["Description", "Pull the creator, dates and subject out of a file, each with its page, to prepare your ISAD(G) record.", "The reference code, the level of description, the extent and the final check."],
      ["File naming", "Suggest a name based on your own rule, in the Windows app. You see the old and the new name before anything changes.", "The rule, then the approval of each file."],
      ["Appraisal and disposal", "Look up what your retention schedule says about a type of record.", "The appraisal, the disposal list and the request for approval. Ragoria never suggests a disposal."],
      ["Arrangement and preservation", "Search the folders exactly as you arranged them.", "The classification scheme, respect des fonds, the originals and their preservation."],
    ],
    questionsTitre: "Questions to try on your own holdings",
    questions: [
      ["trouver", "Which order appointed the head of the land affairs department in 2004?"],
      ["retracer", "Build the timeline of the health centre file, from the call for tenders to the handover."],
      ["relever", "Give the creator, the covering dates and the subject of this file."],
      ["comparer", "Compare the first and second versions of the retention schedule."],
      ["resumer", "Summarise this inspection report in five points."],
      ["preparer", "Prepare a table of the boxes in this transfer, with their reference codes."],
    ],
    limites: "Three limits to know before you start",
    points: [
      ["i-scan", "Paper has to be digitised first.", "Ragoria cannot see a box that was never scanned."],
      ["i-file", "Typed text reads better than handwriting.", "Handwritten registers and faint scans give incomplete results, to be checked against the original."],
      ["i-shield", "It replaces neither a document management system nor a digital preservation system.", "Your files stay in their folders, and Ragoria searches inside them."],
    ],
    acces: "And confidential records?",
    accesTexte: [
      "People only get answers from the documents they are already allowed to open. A personnel file reserved for two members of staff stays invisible to the others, including inside answers.",
      "Ragoria does not work out closure periods. You apply the law, decide on a refusal and explain it to the applicant.",
      "For sensitive holdings, everything can run without the internet, with an AI installed on your computer or your server.",
    ],
    secu: "Who sees what, and what leaves your premises",
    mots: "Ragoria’s words, translated into yours",
    lexique: [
      ["Source", "The place where your files are: a folder on the computer, a department share, a Google Drive account."],
      ["Index", "Read each document once so that it can be searched later. Files are neither moved nor changed."],
      ["Citation", "The reference of the record: file name and page."],
      ["Space", "A group of documents open to certain people, for example a fonds or a transferring department."],
      ["Text recognition", "Reading a scanned page, also known as OCR."],
    ],
    refs: "The texts used for this page",
    references: [
      ["https://archivesnationales.gouv.bj/fichiers_opportunites/dan_67dd3bff1b941.pdf", "Référentiel général de gestion des archives (RéGGA, in French)", ", National Archives of Benin, 2024"],
      ["https://fonds.aml-cfwb.be/Data/isadg_fr.pdf", "ISAD(G), General International Standard Archival Description (in French)", ", International Council on Archives, 2nd edition"],
      ["https://www.ica.org/app/uploads/2024/01/ICA_Access-principles_FR.pdf", "Principles of Access to Archives (in French)", ", International Council on Archives, 2012"],
    ],
    neutre: "These institutions have neither assessed nor approved Ragoria. We borrow their vocabulary to speak your language.",
  },
};

export const archivistes = (langue) => {
  const c = C[langue], b = langue === "en" ? "/en" : "";
  return {
    titre: c.titre, description: c.description, essai: true,
    corps: `<section class="pg-hero mt-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${c.pour}</p>
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
  </div>
  ${blocEssai(langue, "archives", c.intro)}
</section>

<section class="pg-sec tint" id="activites"><div class="wrap">
  <h2>${c.activites}</h2>
  <p class="sub">${c.activitesSous}</p>
  <div class="diff reveal" role="table" aria-label="${c.tableau}">
    <div class="diff-tete" role="row">${c.tetes.map((t) => `<span role="columnheader">${t}</span>`).join("")}</div>
${c.lignes.map(([a, x, y]) => `    <div class="diff-l" role="row"><b role="rowheader">${a}</b><span role="cell" data-t="${c.tetes[1]}">${x}</span><span role="cell" data-t="${c.tetes[2]}">${y}</span></div>`).join("\n")}
  </div>
</div></section>

<section class="pg-sec" id="questions"><div class="wrap">
  <h2>${c.questionsTitre}</h2>
  ${listeQuestions(langue, c.questions)}
</div></section>

<section class="pg-sec tint" id="limites"><div class="wrap">
  <h2>${c.limites}</h2>
  <ul class="pg-ticks">
${c.points.map(([i, t, x]) => `    <li>${ico(i)}<span><b>${t}</b> ${x}</span></li>`).join("\n")}
  </ul>
</div></section>

<section class="pg-sec" id="acces"><div class="wrap mt-secret">
  <h2>${c.acces}</h2>
  <div>
${c.accesTexte.map((x) => `    <p>${x}</p>`).join("\n")}
    <p class="garde-lien"><a href="${b}/securite/">${c.secu}${ico("i-arrow")}</a></p>
  </div>
</div></section>

<section class="pg-sec tint" id="mots"><div class="wrap">
  <h2>${c.mots}</h2>
  <dl class="sc-liste">
${c.lexique.map(([t, x]) => `    <div><dt>${t}</dt><dd>${x}</dd></div>`).join("\n")}
  </dl>
</div></section>

<section class="pg-sec" id="references"><div class="wrap">
  <h2>${c.refs}</h2>
  <ul class="ar-refs">
${c.references.map(([u, t, x]) => `    <li><a href="${u}" rel="noopener">${t}</a>${x}</li>`).join("\n")}
  </ul>
  <p class="pg-p">${c.neutre}</p>
</div></section>

${fiche(langue, "archivistes")}

<!-- avis --><!-- /avis -->

${appel(langue, "archives")}`,
  };
};
