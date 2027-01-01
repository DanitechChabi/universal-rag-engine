// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page « Sécurité » (ADR-0123) : d'abord les réponses simples et dessinées, ensuite les détails pour l'informaticien.
// Chaque affirmation vient d'une décision du dépôt : ADR-0035, 0067, 0094, 0117, page Confidentialité.
import { ico } from "./gabarit.mjs";
import { appel } from "./metiers.mjs";

const MAISON = '<path class="s plein" pathLength="1" d="M18 124V52l62-34 62 34v72z"/><path class="s" pathLength="1" d="M8 58l72-40 72 40"/>';
const FEUILLES = '<g class="fe"><path class="s plein" pathLength="1" d="M34 66h26v38H34z"/><path class="s" pathLength="1" d="M40 76h14M40 84h14M40 92h9"/></g>';
const puce = (x, y) => `<g class="puce"><path class="s or" pathLength="1" d="M${x} ${y}h30v30h-30z"/><path class="s" pathLength="1" d="M${x + 8} ${y}v-6M${x + 22} ${y}v-6M${x + 8} ${y + 30}v6M${x + 22} ${y + 30}v6M${x} ${y + 8}h-6M${x} ${y + 22}h-6M${x + 30} ${y + 8}h6M${x + 30} ${y + 22}h6"/><text x="${x + 15}" y="${y + 20}">`;
const NUAGE = '<path class="s plein" pathLength="1" d="M186 78c-10-1-14-9-11-16 2-6 8-9 14-7 3-11 18-15 27-7 5-4 14-2 16 6 9 0 12 8 9 14-2 7-7 10-13 10z"/>';

const dessins = (IA) => ({
  chez: `<svg class="scene scene-g scene-chez" viewBox="0 0 250 140" aria-hidden="true" focusable="false">${MAISON}${FEUILLES}${puce(96, 70)}${IA}</text></g><path class="s dash" pathLength="1" d="M62 85h26"/><g class="cadenas"><path class="s" pathLength="1" d="M186 82V72a12 12 0 0 1 24 0v10"/><path class="s or" pathLength="1" d="M180 82h36v28h-36z"/><path class="s" pathLength="1" d="M198 92v8"/></g></svg>`,
  ligne: `<svg class="scene scene-g scene-ligne" viewBox="0 0 250 140" aria-hidden="true" focusable="false">${MAISON}${FEUILLES}<path class="s" pathLength="1" d="M74 66h26v38H74z"/><path class="s" pathLength="1" d="M80 76h14M80 84h14M80 92h9"/><path class="s dash" pathLength="1" d="M108 86q30 26 74 0"/><path class="s or colis" pathLength="1" d="M140 92h14v10h-14z"/>${NUAGE}<g class="puce"><text x="208" y="70">${IA}</text></g></svg>`,
  compte: `<svg class="scene scene-g scene-compte" viewBox="0 0 250 140" aria-hidden="true" focusable="false">${MAISON}${FEUILLES}<path class="s dash" pathLength="1" d="M66 86q56 34 116 0"/><g class="cle"><path class="s or" pathLength="1" d="M88 84a9 9 0 1 0 18 0a9 9 0 1 0-18 0"/><path class="s" pathLength="1" d="M106 84h22M120 84v7M127 84v5"/></g>${NUAGE}<g class="puce"><text x="208" y="70">${IA}</text></g></svg>`,
});

const C = {
  fr: {
    titre: "Sécurité : où vont vos documents, et qui les lit",
    description: "Ce qui reste chez vous, ce qui sort avec l’IA en ligne, qui voit quoi, journal des accès et sauvegardes : les réponses simples, puis les détails.",
    pour: "Sécurité", h1: "Où vont vos documents, et qui peut les lire",
    lead: "Les réponses en mots simples d’abord. Les détails pour votre informaticien sont en bas de page.",
    ia: "Trois façons de répondre à vos questions", iaSous: "Dans les trois cas, vos fichiers restent dans vos dossiers. Ce qui change, c’est l’endroit où travaille l’IA.",
    modes: [
      ["chez", "L’IA chez vous", "", "Tout se passe sur votre ordinateur ou votre serveur, même sans Internet. Rien ne sort."],
      ["ligne", "L’IA en ligne d’Archivexa", "Au départ", "La question et quelques extraits passent par notre serveur, qui n’en garde rien, puis par un fournisseur d’IA."],
      ["compte", "L’IA de votre fournisseur", "", "Vous avez déjà un compte chez OpenAI, Mistral ou un autre ? Vous le branchez, et vous fixez un plafond de dépenses."],
    ],
    sort: "Ce qui sort de chez vous", colonnes: ["", "IA chez vous", "IA en ligne"],
    lignes: [["Vos fichiers entiers", "Non", "Non"], ["Votre question", "Non", "Oui"], ["Quelques extraits utiles à la réponse", "Non", "Oui"], ["Les noms, téléphones et comptes reconnus", "Non", "Remplacés par des repères"]],
    prudence: "La reconnaissance des noms fonctionne par règles et en laisse passer. Pendant l’essai gratuit, certains fournisseurs d’IA peuvent aussi conserver les demandes. Pour un document sensible, prenez l’IA chez vous.",
    confidentialite: "La page Confidentialité, en détail",
    droits: "Qui voit quoi", droitsSous: "Deux collègues posent la même question. Chacun reçoit une réponse tirée des seuls documents qu’il a le droit d’ouvrir.",
    question: "Quel est le montant du contrat Golfe ?",
    awa: ["Awa", "service juridique", "Peut ouvrir le contrat", "Le contrat prévoit <strong>4 200 000 FCFA</strong> par an"],
    koffi: ["Koffi", "accueil", "N’a pas accès au contrat", "Les documents disponibles ne permettent pas de répondre avec suffisamment de certitude."],
    fictif: "Exemple fictif.",
    droitsPoints: [
      ["i-key", "Les partages d’origine", "Un fichier SharePoint, OneDrive ou Google Drive garde ses partages. Pour un dossier de l’ordinateur, l’administrateur nomme les personnes."],
      ["i-lock", "Dans le doute, fermé", "Un partage que Ragoria ne comprend pas, par exemple un groupe inconnu, laisse le document fermé."],
      ["i-search", "Un écran pour vérifier", "L’administrateur voit combien de personnes ont accès à chaque document, et la raison quand personne ne le voit."],
    ],
    journal: "Journal des accès", journalTexte: "Ragoria note les questions posées, les documents ouverts et les exports. Vous choisissez combien de temps garder ce journal.",
    sauvegardes: "Sauvegardes vérifiées", sauvegardesTexte: "Sur un serveur, Ragoria fait une sauvegarde chaque nuit et la restaure aussitôt à titre d’essai. Si la restauration échoue, la sauvegarde n’est pas validée. Sous Windows, elle a lieu chaque semaine.",
    details: "Pour votre informaticien",
    liste: [
      ["Séparation des organisations", "Chaque ligne de la base porte l’identifiant de son organisation, et PostgreSQL refuse de la montrer aux autres (sécurité au niveau des lignes)."],
      ["Filtrage des droits", "Le filtre fait partie de la requête de recherche, avant tout classement. Les droits d’une personne sont recalculés à chaque question."],
      ["Connexion", "Mots de passe protégés par Argon2id, compte bloqué après plusieurs échecs, connexion unique et SCIM avec l’annuaire de l’entreprise."],
      ["Secrets", "Les clés des connecteurs et des fournisseurs d’IA sont chiffrées (AES-256-GCM). La clé maîtresse reste hors de la base et de ses sauvegardes."],
      ["Textes pièges", "Un document peut contenir une consigne écrite pour tromper une IA. Ces passages sont écartés avant l’appel au modèle."],
      ["Pages partagées par lien", "Une page partagée est chiffrée avant l’envoi. La clé reste dans le lien, que nous ne pouvons pas lire."],
    ],
    plus: "Architecture et choix techniques", contact: "Une question sur votre cas ?", contactLien: "Écrire à l’équipe", sujet: "Question%20de%20s%C3%A9curit%C3%A9",
    IA: "IA",
  },
  en: {
    titre: "Security: where your documents go, and who reads them",
    description: "What stays with you, what leaves with the online AI, who sees what, access log and backups: plain answers first, then the details.",
    pour: "Security", h1: "Where your documents go, and who can read them",
    lead: "Plain answers come first. The details for your IT person are at the bottom of the page.",
    ia: "Three ways to answer your questions", iaSous: "In all three cases your files stay in your folders. What changes is where the AI works.",
    modes: [
      ["chez", "AI on your premises", "", "Everything happens on your computer or your server, even without the internet. Nothing leaves."],
      ["ligne", "Archivexa’s online AI", "Default", "The question and a few extracts go through our server, which keeps none of it, then to an AI provider."],
      ["compte", "Your own AI provider", "", "Already have an account with OpenAI, Mistral or another provider? Connect it and set a spending cap."],
    ],
    sort: "What leaves your premises", colonnes: ["", "AI on your premises", "Online AI"],
    lignes: [["Your whole files", "No", "No"], ["Your question", "No", "Yes"], ["A few extracts needed for the answer", "No", "Yes"], ["Names, phone and account numbers it recognises", "No", "Replaced by placeholders"]],
    prudence: "Names are recognised by rules, and some slip through. During the free trial, certain AI providers may also keep the requests. For a sensitive document, use the AI on your premises.",
    confidentialite: "The Privacy page, in full",
    droits: "Who sees what", droitsSous: "Two colleagues ask the same question. Each one gets an answer drawn only from the documents they are allowed to open.",
    question: "What is the value of the Golfe contract?",
    awa: ["Awa", "legal department", "Can open the contract", "The contract is worth <strong>FCFA 4,200,000</strong> a year"],
    koffi: ["Koffi", "front desk", "Has no access to the contract", "The available documents do not give a sufficiently certain answer."],
    fictif: "Fictional example.",
    droitsPoints: [
      ["i-key", "The original sharing settings", "A SharePoint, OneDrive or Google Drive file keeps its sharing. For a folder on the computer, the administrator names the people."],
      ["i-lock", "When in doubt, closed", "A sharing rule Ragoria does not understand, such as an unknown group, leaves the document closed."],
      ["i-search", "A screen to check", "The administrator sees how many people can open each document, and the reason when nobody can."],
    ],
    journal: "Access log", journalTexte: "Ragoria records the questions asked, the documents opened and the exports. You choose how long to keep that log.",
    sauvegardes: "Tested backups", sauvegardesTexte: "On a server, Ragoria makes a backup every night and restores it straight away as a test. If the restore fails, the backup is not marked as valid. On Windows, it runs every week.",
    details: "For your IT person",
    liste: [
      ["Separate organisations", "Every database row carries its organisation’s identifier, and PostgreSQL refuses to show it to the others (row-level security)."],
      ["Rights filtering", "The filter is part of the search query, before any ranking. A person’s rights are worked out again for every question."],
      ["Sign-in", "Passwords protected with Argon2id, accounts locked after repeated failures, single sign-on and SCIM with your company directory."],
      ["Secrets", "The keys for connectors and AI providers are encrypted (AES-256-GCM). The master key stays outside the database and its backups."],
      ["Planted instructions", "A document can contain an instruction written to mislead an AI. Those passages are removed before the model is called."],
      ["Pages shared by link", "A shared page is encrypted before it is sent. The key stays in the link, which we cannot read."],
    ],
    plus: "Architecture and technical choices", contact: "A question about your situation?", contactLien: "Write to the team", sujet: "Security%20question",
    IA: "AI",
  },
};

export const securite = (langue) => {
  const c = C[langue], b = langue === "en" ? "/en" : "", D = dessins(c.IA);
  const vue = ([nom, service, acces, reponse], oui) => `<figure class="sc-vue">
      <figcaption><b>${nom}</b>, ${service}<span class="tag${oui ? " tag-oui" : ""}">${acces}</span></figcaption>
      <p class="mp-q">${c.question}</p>
      <div class="mp-card"><p>${reponse}${oui ? '<span class="cite static">1</span>' : ""}</p></div>
    </figure>`;
  return {
    titre: c.titre, description: c.description,
    corps: `<section class="pg-hero mt-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${c.pour}</p>
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
  </div>
</section>

<section class="pg-sec tint" id="ia"><div class="wrap">
  <h2>${c.ia}</h2>
  <p class="sub">${c.iaSous}</p>
  <ul class="sc-modes">
${c.modes.map(([d, t, badge, x]) => `    <li class="reveal">${D[d]}<h3>${t}${badge ? `<span class="tag tag-gold">${badge}</span>` : ""}</h3><p>${x}</p></li>`).join("\n")}
  </ul>
  <h3 class="sc-h3">${c.sort}</h3>
  <div class="pg-scroll"><table class="pg-table sc-table"><thead><tr><td></td><th scope="col">${c.colonnes[1]}</th><th scope="col">${c.colonnes[2]}</th></tr></thead><tbody>
${c.lignes.map(([a, x, y]) => `    <tr><th scope="row">${a}</th><td>${x}</td><td>${y}</td></tr>`).join("\n")}
  </tbody></table></div>
  <p class="sc-prudence">${ico("i-warn")}<span>${c.prudence} <a class="link" href="${b}/confidentialite/">${c.confidentialite}</a></span></p>
</div></section>

<section class="pg-sec" id="droits"><div class="wrap">
  <h2>${c.droits}</h2>
  <p class="sub">${c.droitsSous}</p>
  <div class="sc-deux reveal">
    ${vue(c.awa, true)}
    ${vue(c.koffi, false)}
  </div>
  <p class="sc-fictif">${c.fictif}</p>
  <div class="pg-cards">
${c.droitsPoints.map(([i, t, x]) => `    <article class="pg-card">${ico(i)}<h3>${t}</h3><p>${x}</p></article>`).join("\n")}
  </div>
</div></section>

<section class="pg-sec tint"><div class="wrap sc-paire">
  <div id="journal">${ico("i-list")}<h2>${c.journal}</h2><p>${c.journalTexte}</p></div>
  <div id="sauvegardes">${ico("i-copy")}<h2>${c.sauvegardes}</h2><p>${c.sauvegardesTexte}</p></div>
</div></section>

<section class="pg-sec" id="details"><div class="wrap">
  <h2>${c.details}</h2>
  <dl class="sc-liste">
${c.liste.map(([t, x]) => `    <div><dt>${t}</dt><dd>${x}</dd></div>`).join("\n")}
  </dl>
  <p class="garde-lien"><a href="${b}/developpeurs/architecture/">${c.plus}${ico("i-arrow")}</a></p>
  <p class="pg-p">${c.contact} <a class="link" href="mailto:read.archicorp@gmail.com?subject=${c.sujet}">${c.contactLien}</a></p>
</div></section>

<!-- avis --><!-- /avis -->

${appel(langue)}`,
  };
};
