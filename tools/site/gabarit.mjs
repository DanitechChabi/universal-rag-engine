// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ce que toutes les pages du site ont en commun : l'en-tête et ses menus, le pied de page, les pictogrammes, la tête du
// document. Une seule source pour le français et l'anglais (ADR-0123) ; tools/site/pages.mjs l'écrit dans chaque page.
import { readFileSync, statSync } from "node:fs";

const SITE = "https://ragoria.vercel.app";
/** Le prénom de l'assistante du site (ADR-0139). Un seul mot à changer : les pages, le chat, son badge et sa voix suivent. */
export const PRENOM = "Dossi";

const MOTS = {
  fr: {
    accueil: "Ragoria, page d’accueil", haut: "Ragoria, retour en haut de page", nav: "Navigation principale", ouvrir: "Ouvrir le menu", aller: "Aller au contenu",
    produit: "Produit", metier: "Votre métier", tarifs: "Tarifs", securite: "Sécurité", questionsFrequentes: "Questions fréquentes", dev: "Développeurs",
    telecharger: "Télécharger", essayer: "Essayer la démo", essayerLong: "Essayer la démo en ligne", bientot: "Bientôt", beta: "Bêta",
    decouvrir: "Découvrir", marche: "Comment ça marche", sansInscription: "Essayer sans inscription", avecLeSien: "Essayer avec votre document", demo: "Démo en ligne", tarifsEssai: "Tarifs et essai gratuit", enUnePage: "Ragoria en une page (PDF)",
    installer: "Installer", windows: "Sur un ordinateur Windows", android: "Sur un téléphone Android", navigateur: "Sur un iPhone ou un Mac", serveur: "Pour toute une équipe",
    demander: "Vous pouvez lui demander de…",
    installerRagoria: "Installer, étape par étape",
    modes: [[0, "comparer deux devis"], [1, "retracer un dossier"], [2, "relever les chiffres d’un contrat"], [5, "montrer ce qui a changé"], [4, "repérer une contradiction"], [3, "faire le tour d’un sujet"]],
    connecteurs: "Connecteurs", tousConnecteurs: "Tous les connecteurs", dossiers: "Dossiers partagés",
    confiance: "Confiance", ia: "Où passent vos documents", droits: "Qui voit quoi", journal: "Journal des accès", sauvegardes: "Sauvegardes vérifiées", confidentialite: "Confidentialité",
    papiers: "Papiers et dossiers", entreprises: "Entreprises et projets",
    metiers: { archivistes: "Archivistes", administrations: "Mairies et administrations", "notaires-avocats": "Notaires et avocats", "banques-microfinance": "Banques et microfinance", "ressources-humaines": "Ressources humaines", "ecoles-universites": "Écoles et universités", "cliniques-sante": "Cliniques et centres de santé", "ong-projets": "ONG et projets" },
    avec: "Développer avec", api: "API Ragoria", interfaceConnecteurs: "Interface des connecteurs", formats: "Formats pris en charge",
    pourDev: "Pour les développeurs", technologies: "Technologies utilisées", documentation: "Documentation technique", architecture: "Architecture du système", architectureCourt: "Architecture", ensemble: "Vue d’ensemble",
    autreLangue: "English version", signature: "Le logiciel qui répond à partir de vos documents. Édité par Archivexa.", demarrer: "Démarrer",
    marque: "© 2026-2027 Archivexa. Ragoria est une marque d’Archivexa.", hautDePage: "Haut de page", uneQuestion: "Une question ?", legal: "Textes légaux", legaux: [["mentions-legales", "Mentions légales"], ["conditions", "Conditions d’utilisation"], ["conditions-vente", "Conditions de vente"], ["confidentialite", "Confidentialité"], ["donnees-organisations", "Données des organisations"]], assistance: "Assistance",
  },
  en: {
    accueil: "Ragoria, home page", haut: "Ragoria, back to top", nav: "Main navigation", ouvrir: "Open menu", aller: "Skip to content",
    produit: "Product", metier: "Your profession", tarifs: "Pricing", securite: "Security", questionsFrequentes: "Common questions", dev: "Developers",
    telecharger: "Download", essayer: "Try the demo", essayerLong: "Try the online demo", bientot: "Soon", beta: "Beta",
    decouvrir: "Discover", marche: "How it works", sansInscription: "Try without signing up", avecLeSien: "Try with your document", demo: "Online demo", tarifsEssai: "Pricing and free trial", enUnePage: "Ragoria on one page (PDF)",
    installer: "Install", windows: "On a Windows computer", android: "On an Android phone", navigateur: "On an iPhone or a Mac", serveur: "For a whole team",
    demander: "You can ask it to…",
    installerRagoria: "Install, step by step",
    modes: [[0, "compare two quotes"], [1, "retrace a case"], [2, "pull the figures from a contract"], [5, "show what changed"], [4, "spot a contradiction"], [3, "cover a whole topic"]],
    connecteurs: "Connectors", tousConnecteurs: "All connectors", dossiers: "Shared folders",
    confiance: "Trust", ia: "Where your documents go", droits: "Who sees what", journal: "Access log", sauvegardes: "Tested backups", confidentialite: "Privacy",
    papiers: "Papers and files", entreprises: "Companies and projects",
    metiers: { archivistes: "Archivists", administrations: "Town halls and public bodies", "notaires-avocats": "Notaries and lawyers", "banques-microfinance": "Banks and microfinance", "ressources-humaines": "Human resources", "ecoles-universites": "Schools and universities", "cliniques-sante": "Clinics and health centres", "ong-projets": "NGOs and projects" },
    avec: "Build with", api: "Ragoria API", interfaceConnecteurs: "Connector interface", formats: "Supported formats",
    pourDev: "For developers", technologies: "Technologies used", documentation: "Technical documentation", architecture: "System architecture", architectureCourt: "Architecture", ensemble: "Overview",
    autreLangue: "Version française", signature: "The software that answers from your documents. Published by Archivexa.", demarrer: "Get started",
    marque: "© 2026-2027 Archivexa. Ragoria is a trademark of Archivexa.", hautDePage: "Back to top", uneQuestion: "Any question?", legal: "Legal", legaux: [["mentions-legales", "Legal notice"], ["conditions", "Terms of use"], ["conditions-vente", "Terms of sale"], ["confidentialite", "Privacy"], ["donnees-organisations", "Organisations’ data"]], assistance: "Support",
  },
};

export const METIERS = { archivistes: "i-box", administrations: "i-bank", "notaires-avocats": "i-scale", "banques-microfinance": "i-coins", "ressources-humaines": "i-people", "ecoles-universites": "i-ecole", "cliniques-sante": "i-sante", "ong-projets": "i-drop" };
const CONNECTEURS = [["sharepoint", "SharePoint"], ["onedrive", "OneDrive"], ["google-drive", "Google Drive"], ["notion", "Notion"], ["alfresco", "Alfresco"], ["nextcloud", "Nextcloud"]];

const ico = (id, classe = "i") => `<svg class="${classe}" aria-hidden="true"><use href="#${id}"/></svg>`;
const trait = '<svg class="mega-sq" viewBox="0 0 64 8" aria-hidden="true" focusable="false"><path pathLength="1" d="M2 5q7-5 15 0t15 0 15 0 15 0"/></svg>';
const logo = (nom, taille = 20) => `<img src="/media/logos/${nom}.webp" alt="" width="${taille}" height="${taille}" loading="lazy" decoding="async">`;

/** Adresses d'une page : `chemin` sans la langue (« / », « /connecteurs/notion/ »). */
function liens(langue, chemin) {
  const prefixe = langue === "en" ? "/en" : "", accueil = chemin === "/";
  return {
    accueil,
    ancre: (id) => (accueil ? `#${id}` : `${prefixe}/#${id}`),
    page: (p) => `${prefixe}${p}`,
  };
}

/** L'en-tête et ses menus. `autre` : la même page dans l'autre langue (ou son accueil). */
export function entete({ langue, chemin, autre }) {
  const M = MOTS[langue], { accueil, ancre, page } = liens(langue, chemin);
  const ici = (p) => (chemin === p ? ' aria-current="page"' : "");
  const dans = (...l) => l.some((p) => chemin.startsWith(p));
  const demo = `href="${ancre("essayer")}" data-demo`;
  const groupe = (id, titre, contenu, classe = "") => `        <p class="mega-h" id="${id}">${titre}${trait}</p>
        <ul${classe ? ` class="${classe}"` : ""} aria-labelledby="${id}">
${contenu.map((l) => `          <li>${l}</li>`).join("\n")}
        </ul>`;
  const colonne = (...g) => `      <div class="mega-col">\n${g.join("\n")}\n      </div>`;
  const lien = (href, texte, plus = "") => `<a href="${href}"${plus}>${texte}</a>`;
  const metiers = (noms) => noms.map((n) => `<a href="${page(`/${n}/`)}"${ici(`/${n}/`)}>${ico(METIERS[n])}${M.metiers[n]}</a>`);
  const actif = (oui) => (oui ? " active" : "");
  const bouton = (classe, id, texte, oui) => `<button type="button" class="${classe}${actif(oui)}" aria-expanded="false" aria-controls="${id}">${texte}${ico("i-chev", "i chev")}</button>`;
  const surMetier = dans(...Object.keys(METIERS).map((n) => `/${n}/`)), surDev = dans("/developpeurs/"), surProduit = dans("/connecteurs/", "/acheter/");
  const simples = `<a href="${page("/tarifs/")}"${ici("/tarifs/")}>${M.tarifs}</a>`;
  const secu = `<a href="${page("/securite/")}"${chemin === "/securite/" ? ' class="active" aria-current="page"' : ""}>${M.securite}</a>`;
  const drapeau = langue === "fr" ? '<span class="lang-on" aria-hidden="true">FR</span><span>EN</span>' : '<span>FR</span><span class="lang-on" aria-hidden="true">EN</span>';
  const l2 = langue === "fr" ? "en" : "fr";

  return `<header class="nav" id="nav">
  <div class="wrap nav-row">
    <a class="brand" href="${accueil ? "#top" : page("/")}" aria-label="${accueil ? M.haut : M.accueil}"><img src="/wordmark-encre.svg" alt="Ragoria" width="122" height="36"></a>
    <nav class="nav-links" aria-label="${M.nav}">
      ${bouton("nav-drop", "mega-produit", M.produit, surProduit)}
      ${bouton("nav-drop", "mega-metiers", M.metier, surMetier)}
      ${simples}
      ${secu}
      <a href="${page("/assistance/")}"${chemin === "/assistance/" ? ' class="active" aria-current="page"' : ""}>${M.assistance}</a>
      ${bouton("nav-drop", "mega-dev", M.dev, surDev)}
    </nav>
    <div class="nav-cta">
      <a class="btn btn-quiet" href="${page("/installer/")}"${ici("/installer/")}>${M.telecharger}</a>
      <a class="btn btn-ink" ${demo}>${M.essayer}</a>
    </div>
    <a class="lang-sw" href="${autre}" hreflang="${l2}" lang="${l2}">${drapeau}<span class="sr">, ${M.autreLangue}</span></a>
    <button class="burger" type="button" aria-label="${M.ouvrir}" aria-expanded="false" aria-controls="menu-mobile"><span></span><span></span></button>
  </div>
  <div class="mega" id="mega-produit">
    <div class="mega-cols">
${colonne(
    groupe("mh-start", M.decouvrir, [lien(ancre("fonctionnement"), M.marche), lien(ancre("essai"), M.sansInscription), lien(ancre("votre"), M.avecLeSien), `<a ${demo}>${M.demo}${ico("i-out")}</a>`, lien(page("/tarifs/"), M.tarifsEssai)]),
    groupe("mh-apps", `<a class="mega-h-link" href="${page("/installer/")}"${ici("/installer/")}>${M.installer}</a>`, [lien(page("/installer/#windows"), M.windows), lien(page("/installer/#android"), M.android), lien(page("/installer/#navigateur"), M.navigateur), lien(page("/installer/#equipe"), M.serveur)]),
  )}
${colonne(groupe("mh-fonc", M.demander, M.modes.map(([n, t]) => lien(ancre(`m-${n}`), t))))}
${colonne(
    groupe("mh-conn", `<a class="mega-h-link" href="${page("/connecteurs/")}">${M.connecteurs}</a>`, [
      `<a href="${page("/connecteurs/dossiers-partages/")}"${ici("/connecteurs/dossiers-partages/")}>${ico("i-folder")}${M.dossiers}</a>`,
      ...CONNECTEURS.map(([id, nom]) => `<a href="${page(`/connecteurs/${id}/`)}"${ici(`/connecteurs/${id}/`)}>${logo(id)}${nom}</a>`),
    ], "mega-conns"),
    `        <p class="mega-h" id="mh-soon">${M.bientot}${trait}</p>
        <ul class="mega-conns mega-soon" aria-labelledby="mh-soon">
          <li><span class="mega-wm"><img src="/media/logos/m-files.webp" alt="" width="66" height="15" loading="lazy" decoding="async"></span><span class="sr">M-Files</span></li>
          <li>${logo("slack")}Slack</li>
        </ul>`,
  )}
${colonne(groupe("mh-ctrl", M.confiance, [lien(page("/securite/#ia"), M.ia), lien(page("/securite/#droits"), M.droits), lien(page("/securite/#journal"), M.journal), lien(page("/securite/#sauvegardes"), M.sauvegardes), lien(page("/confidentialite/"), M.confidentialite, ici("/confidentialite/"))]))}
    </div>
    <div class="mega-foot">
      <span class="mega-foot-links"><a class="mega-foot-link" href="${page("/connecteurs/")}">${M.tousConnecteurs}</a></span>
      <div class="mega-foot-btns">
        <svg class="mega-arrow" viewBox="0 0 52 26" aria-hidden="true" focusable="false"><path pathLength="1" d="M3 20q18-18 40-9"/><path pathLength="1" d="M36 4l8 7-9 5"/></svg>
        <a class="btn btn-line btn-sm" href="${page("/installer/")}">${M.telecharger}${ico("i-down")}</a>
        <a class="btn btn-ink btn-sm" ${demo}>${M.essayer}${ico("i-arrow")}</a>
      </div>
    </div>
  </div>
  <div class="mega mega-2" id="mega-metiers">
    <div class="mega-cols">
${colonne(groupe("mh-doc", M.papiers, metiers(["archivistes", "administrations", "notaires-avocats", "ecoles-universites"]), "mega-conns"))}
${colonne(groupe("mh-org", M.entreprises, metiers(["banques-microfinance", "ressources-humaines", "cliniques-sante", "ong-projets"]), "mega-conns"))}
    </div>
  </div>
  <div class="mega mega-2" id="mega-dev">
    <div class="mega-cols">
${colonne(groupe("mh-with", M.avec, [`<a href="${page("/developpeurs/api/")}"${ici("/developpeurs/api/")}>${M.api}<span class="tag tag-gold mega-tag">${M.beta}</span></a>`, lien(page("/developpeurs/documentation/#connecteurs"), M.interfaceConnecteurs), lien(page("/developpeurs/documentation/#formats"), M.formats)]))}
${colonne(groupe("mh-for", M.pourDev, [lien(page("/developpeurs/technologies/"), M.technologies, ici("/developpeurs/technologies/")), lien(page("/developpeurs/documentation/"), M.documentation, ici("/developpeurs/documentation/")), lien(page("/developpeurs/architecture/"), M.architecture, ici("/developpeurs/architecture/"))]))}
    </div>
    <div class="mega-foot">
      <a class="mega-foot-link" href="${page("/developpeurs/")}"${ici("/developpeurs/")}>${M.ensemble}</a>
    </div>
  </div>
  <div class="menu-mobile" id="menu-mobile" hidden>
    ${bouton("mm-drop", "mega-metiers", M.metier, false)}
    <div class="mm-slot"></div>
    ${bouton("mm-drop", "mega-produit", M.produit, false)}
    <div class="mm-slot"></div>
    <a href="${page("/tarifs/")}"${ici("/tarifs/")}>${M.tarifs}</a><a href="${page("/installer/")}"${ici("/installer/")}>${M.telecharger}</a><a href="${page("/securite/")}"${ici("/securite/")}>${M.securite}</a><a href="${page("/assistance/")}"${ici("/assistance/")}>${M.assistance}</a>
    ${bouton("mm-drop", "mega-dev", M.dev, false)}
    <div class="mm-slot"></div>
    <a class="btn btn-ink" ${demo}>${M.essayerLong}</a>
  </div>
</header>`;
}

export function pied({ langue, chemin, idees = [], prix }) {
  const M = MOTS[langue], { accueil, ancre, page } = liens(langue, chemin);
  // Là où l'on découvre Ragoria, l'assistante propose d'abord de trouver la bonne formule ; ailleurs, elle aide.
  const vend = accueil || chemin === "/tarifs/" || Object.keys(METIERS).some((m) => chemin === `/${m}/`);
  const l = (href, t, plus = "") => `<a href="${href}"${plus}>${t}</a>`;
  return `<footer class="foot">
  <div class="wrap foot-grid">
    <div class="foot-brand">
      <img src="/wordmark-encre.svg" alt="Ragoria" width="122" height="36">
      <p>${M.signature}</p>
      <a class="foot-mail" href="mailto:read.archicorp@gmail.com">read.archicorp@gmail.com</a>
    </div>
    <nav aria-label="${M.metier}"><h2>${M.metier}</h2>${Object.keys(METIERS).map((n) => l(page(`/${n}/`), M.metiers[n])).join("")}</nav>
    <nav aria-label="${M.produit}"><h2>${M.produit}</h2>${l(ancre("fonctionnement"), M.marche)}${l(page("/connecteurs/"), M.connecteurs)}${l(page("/securite/"), M.securite)}${l(ancre("faq"), M.questionsFrequentes)}${l(page("/developpeurs/"), M.dev)}</nav>
    <nav aria-label="${M.demarrer}"><h2>${M.demarrer}</h2>${l(ancre("essai"), M.sansInscription)}${l(ancre("votre"), M.avecLeSien)}${l(ancre("essayer"), M.demo, " data-demo")}${l(page("/installer/"), M.installerRagoria)}${l(page("/assistance/"), M.assistance)}${l(page("/tarifs/"), M.tarifs)}${l(`/media/fiches/ragoria-${langue}.pdf`, M.enUnePage)}</nav>
  </div>
  <div class="wrap foot-base"><span>${M.marque}</span><nav class="foot-legal" aria-label="${M.legal}">${M.legaux.map(([p, t]) => l(page(`/${p}/`), t, chemin === `/${p}/` ? ' aria-current="page"' : "")).join("")}</nav><a href="#top">${M.hautDePage}</a></div>
  <a class="aide-btn" id="aide" href="${page("/assistance/")}" data-idees="${idees.join("|").replace(/"/g, "&quot;")}" data-style="/assistant.css" data-essai="/essai.js" data-moteur="/questions.js" data-fiches="/questions-${langue}.js" data-suivi="/assistance.js" data-suivi-style="/assistance.css" data-dossi="/dossi.js" data-conseil="/conseil.js" data-prenom="${PRENOM}" data-prix="${prix}"${vend ? " data-vente" : ""}><img src="/dossi.svg" alt="" width="40" height="40" decoding="async"><span>${M.uneQuestion}</span></a>
</footer>`;
}

/** La fiche d'une page à transmettre (ADR-0127), fabriquée par fiches.py. Le bouton « Envoyer » n'apparaît que si l'appareil
    sait partager un fichier : pages.js s'en charge. */
export function fiche(langue, page) {
  const T = langue === "en"
    ? { t: "Share it with your colleagues", p: "One page to print or to send.", envoyer: "Send the sheet", pret: "Ready. Tap to send", ouvrir: "Open the PDF", poids: "One A4 page", unite: "KB" }
    : { t: "Pour en parler autour de vous", p: "Une page à imprimer ou à envoyer.", envoyer: "Envoyer la fiche", pret: "Prête. Touchez pour envoyer", ouvrir: "Ouvrir le PDF", poids: "Une page A4", unite: "Ko" };
  const base = `/media/fiches/ragoria-${page}-${langue}`, pdf = `${base}.pdf`;
  const poids = Math.round(statSync(new URL(`../../site${pdf}`, import.meta.url)).size / 1024);
  return `<section class="pg-sec tint" id="fiche"><div class="wrap fiche">
  <a class="fiche-img" href="${pdf}" tabindex="-1" aria-hidden="true"><img src="${base}.webp" alt="" width="300" height="424" loading="lazy" decoding="async"></a>
  <div>
    <h2>${T.t}</h2>
    <p class="sub">${T.p}</p>
    <div class="fiche-btns"><button type="button" class="btn btn-gold" data-fiche="${pdf}" data-pret="${T.pret}" hidden>${T.envoyer}</button><a class="btn btn-line" href="${pdf}">${T.ouvrir}</a></div>
    <small>${T.poids}, ${poids} ${T.unite}</small>
  </div>
</div></section>`;
}

/** « Cette page est-elle claire ? » (ADR-0124), au bas des pages qui expliquent le produit. */
export function avis(langue) {
  const T = langue === "en"
    ? { q: "Is this page clear?", oui: "Yes", non: "Not quite", texte: "Which word or passage stopped you?", envoyer: "Send", note: "Anonymous: only your answer and the page are kept.", merci: "Thank you.", suite: "Thank you. We will rework that passage.", panne: "It could not be sent. You can write to read.archicorp@gmail.com." }
    : { q: "Cette page est-elle claire ?", oui: "Oui", non: "Pas tout à fait", texte: "Quel mot ou quel passage vous a arrêté ?", envoyer: "Envoyer", note: "Anonyme : seules votre réponse et la page sont gardées.", merci: "Merci.", suite: "Merci. Nous allons revoir ce passage.", panne: "L’envoi n’a pas marché. Vous pouvez écrire à read.archicorp@gmail.com." };
  return `<section class="avis" aria-labelledby="avis-t" data-merci="${T.merci}" data-suite="${T.suite}" data-panne="${T.panne}"><div class="wrap avis-in">
  <p class="avis-q" id="avis-t">${T.q}</p>
  <div class="avis-choix"><button type="button" class="btn btn-line" data-clair="oui">${T.oui}</button><button type="button" class="btn btn-line" data-clair="non">${T.non}</button></div>
  <form hidden><label for="avis-texte">${T.texte}</label><textarea id="avis-texte" rows="2" maxlength="500"></textarea><input class="dlm-trap" type="text" name="site" tabindex="-1" autocomplete="off" aria-hidden="true"><div><button class="btn btn-ink">${T.envoyer}</button><small>${T.note}</small></div></form>
  <p class="avis-fin" role="status" hidden></p>
</div></section>`;
}

/** « Et avec un document à vous ? » (ADR-0132), sous l'essai : votre.js n'est demandé qu'au premier fichier choisi. */
export function votre(langue) {
  const T = langue === "en"
    ? { titre: "And with a document of yours?", choisir: "Choose a PDF or a Word file", dit: "Read here, in your browser. Nothing is sent.", bouton: "Choose a file", lacher: "or drop it here" }
    : { titre: "Et avec un document à vous ?", choisir: "Choisissez un PDF ou un Word", dit: "Il vous dira ce qu’on peut lui demander. Lu ici, dans votre navigateur. Rien n’est envoyé.", bouton: "Choisir un fichier", lacher: "ou déposez-le ici" };
  return `<div class="wrap votre" id="votre" data-script="/votre.js" data-pdf="/lib/pdfjs-6.5.438.min.js" data-ouvrier="/lib/pdfjs-6.5.438-ouvrier.min.js" data-images="/lib/pdfjs-6.5.438/">
    <h2 class="suite-titre">${T.titre}</h2>
    <input class="sr" type="file" id="votre-fichier" accept=".pdf,.docx,.txt" aria-describedby="votre-dit">
    <label class="vo-depot" for="votre-fichier">
      <svg class="vo-dessin" viewBox="0 0 120 92" aria-hidden="true" focusable="false"><path d="M12 38h96v40a8 8 0 0 1-8 8H20a8 8 0 0 1-8-8z"/><path d="M12 38v-4a8 8 0 0 1 8-8h80a8 8 0 0 1 8 8v4"/><path d="M21 32h.01M28 32h.01M35 32h.01"/><g class="vo-feuille"><path class="plein" d="M42 6h26l11 11v43H42z"/><path d="M68 6v11h11"/><path d="M50 27h21"/><path class="or" d="M50 36h21"/><path d="M50 45h14"/></g></svg>
      <span class="vo-dit"><b>${T.choisir}</b><br><small id="votre-dit">${T.dit}</small></span>
      <span class="vo-choix"><span class="btn btn-ink">${T.bouton}</span><small>${T.lacher}</small></span>
    </label>
    <div class="vo-etat" role="status" hidden></div>
    <div class="es-carte vo-carte" tabindex="-1" hidden></div>
    <div class="vo-fin" hidden></div>
  </div>`;
}

const PICTOS = Object.fromEntries(
  [...readFileSync(new URL("./pictogrammes.html", import.meta.url), "utf8").matchAll(/<symbol id="([^"]+)"[^\n]*<\/symbol>/g)].map((m) => [m[1], m[0]]),
);
/** Les pictogrammes employés par la page, et eux seuls. */
export function pictogrammes(ids) {
  const l = [...new Set(ids)].sort();
  const absents = l.filter((id) => !PICTOS[id]);
  if (absents.length) throw new Error(`pictogramme inconnu : ${absents.join(", ")}`);
  return `<!-- Pictogrammes (trait 1,6, grille 24) -->
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <defs>
${l.map((id) => `    ${PICTOS[id]}`).join("\n")}
  </defs>
</svg>`;
}

const TREMBLE = '<svg class="fx-defs" width="0" height="0" aria-hidden="true" focusable="false"><defs><filter id="boil" x="-15%" y="-25%" width="130%" height="150%"><feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="1" result="n"><animate attributeName="seed" values="1;4;7;2;9;5" dur="1.1s" calcMode="discrete" repeatCount="indefinite"/></feTurbulence><feDisplacementMap in="SourceGraphic" in2="n" scale="2.6" xChannelSelector="R" yChannelSelector="G"/></filter></defs></svg>';
const attribut = (s) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

/** Une page intérieure entière. En-tête, pied, pictogrammes et versions des fichiers sont posés ensuite par pages.mjs. */
export function pageEntiere({ langue, chemin, titre, description, corps, apercu, essai, styles = [], scripts = [], formulaire, avantTout }) {
  const M = MOTS[langue], url = `${SITE}${langue === "en" ? "/en" : ""}${chemin}`;
  return `<!doctype html>
<html lang="${langue}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${attribut(titre)}</title>
<meta name="description" content="${attribut(description)}">
<link rel="canonical" href="${url}">
<link rel="alternate" hreflang="fr" href="${SITE}${chemin}">
<link rel="alternate" hreflang="en" href="${SITE}/en${chemin}">
<link rel="alternate" hreflang="x-default" href="${SITE}${chemin}">
<meta name="theme-color" content="#ffffff">
<meta name="color-scheme" content="light">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Ragoria">
<meta property="og:locale" content="${langue === "en" ? "en_GB" : "fr_FR"}">
<meta property="og:url" content="${url}">
<meta property="og:title" content="${attribut(titre)}">
<meta property="og:description" content="${attribut(description)}">
<meta property="og:image" content="${SITE}${apercu}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/svg+xml" href="/logo.svg">
<link rel="preload" href="/fonts/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/style.css">
<link rel="stylesheet" href="/pages.css">${(essai ? ["/essai.css", ...styles] : styles).map((s) => `\n<link rel="stylesheet" href="${s}">`).join("")}
<script>document.documentElement.classList.add("js");</script>${avantTout ? `\n<script>${avantTout}</script>` : ""}
</head>
<body class="pg">
${TREMBLE}
<a class="skip" href="#contenu">${M.aller}</a>
<!-- Pictogrammes -->
<header class="nav" id="nav"></header>
<main id="contenu">
<span id="top"></span>
${corps.trim()}
</main>
<footer class="foot"></footer>${formulaire ? "\n<!-- formulaire --><!-- /formulaire -->" : ""}
<script src="/menu.js" defer></script>
<script src="/pages.js" defer></script>\n<script src="/avis.js" defer></script>${essai ? `\n<script src="/essai-${langue}.js" defer></script>\n<script src="/essai.js" defer></script>` : ""}${scripts.map((s) => `\n<script src="${s}" defer></script>`).join("")}
</body>
</html>
`;
}

export { ico, MOTS, SITE };
