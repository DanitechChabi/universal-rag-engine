// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page « Tarifs » (ADR-0138) : le prix exact d'abord, calculé sous les yeux ; puis ce qu'il comprend, ce qui se passe du premier
// au dernier jour, et les pièces pour un comptable. Les trois forfaits viennent de l'accueil : un seul texte à tenir à jour.
import { EDITEUR } from "../../site/api/_editeur.js";
import { ico } from "./gabarit.mjs";

/** Le prix écrit dans la page ; tarifs.js le remplace par celui de la boutique si elle en annonce un autre. */
export const PRIX = 12000;
const MOIS = [1, 3, 6, 12];

const C = {
  fr: {
    titre: "Tarifs de Ragoria : votre prix exact, pour une personne ou une équipe",
    description: "Gratuit pour découvrir, puis 12 000 FCFA par personne et par mois. Calculez votre prix, voyez ce qui est compris et demandez un devis à votre nom.",
    pour: "Tarifs", h1: "Ce que coûte Ragoria", lead: "Rien pour découvrir. Ensuite, 12 000 FCFA par personne et par mois, mises à jour et assistance comprises.",
    calcul: "Votre prix, tout de suite", nous: "Nous sommes", personnes: ["personne", "personnes"], pendant: "pour", mois: "mois", moins: "Moins", plus: "Plus", nombre: "Nombre de personnes", duree: "Durée",
    conseil: "Une seule licence pour toute l’équipe, et le même prix par mois quelle que soit la durée.",
    devis: "Votre licence", lignes: [["Mises à jour", "comprises"], ["Assistance, réponse sous 24 heures", "comprise"], ["TVA", "non facturée"]], total: "À payer, une fois", soit: "soit {m} par mois", couvre: "Du {a} au {b} inclus, si vous commencez aujourd’hui",
    demander: "Recevoir ce devis", acheter: "Acheter maintenant", bientot: "Le paiement en ligne n’est pas encore ouvert. Demandez le devis : nous réglons la suite avec vous.",
    message: "Bonjour, nous sommes {n} et nous voulons Ragoria pour {d} mois, soit {t}. Merci de nous envoyer un devis.", une: "une personne", plusieurs: "{n} personnes",
    plans: "Trois façons de commencer", detail: "Comparer les forfaits ligne par ligne",
    compris: "Ce qui est compris, et ce qui ne l’est pas",
    colonnes: [
      ["i-check", "Dans le prix", ["Les nouvelles versions, dès leur sortie", "Une personne qui répond à vos questions", "La lecture des scans et des photos de documents", "Google Drive, SharePoint, OneDrive et Notion"]],
      ["i-list", "De votre côté", ["Un ordinateur sous Windows 10 ou 11", "Une connexion, surtout le jour de l’installation", "Les frais de votre opérateur de paiement, s’il en prend"]],
      ["i-gear", "En plus, sur devis", ["L’installation sur votre serveur", "La formation de vos administrateurs"]],
    ],
    vie: "Du premier au dernier jour", vieSous: "L’exemple d’une licence de douze mois, prise aujourd’hui.",
    etapes: [["Aujourd’hui", "Vous payez", "La licence et le reçu s’affichent aussitôt. Vous les téléchargez."], ["Les premières semaines", "Vous pouvez changer d’avis", "Un particulier a quinze jours ouvrables. Seuls les jours écoulés restent dus."], ["Une semaine avant la fin", "Votre agenda vous prévient", "Une touche ajoute la date au vôtre, le jour de l’achat."], ["Le dernier jour", "Rien n’est prélevé", "La recherche continue. Seule l’IA en ligne s’arrête, jusqu’à ce que vous renouveliez."]],
    compta: "Pour votre comptable ou votre direction", comptaSous: "Devis et reçus portent notre registre du commerce et notre identifiant fiscal.",
    pieces: [["i-list", "Un devis à votre nom", "Demandé ici, reçu sous 24 heures."], ["i-check", "Un reçu pour chaque paiement", "Montant, période, nombre de personnes, référence du paiement."], ["i-lock", "L’accord sur vos données", 'À joindre à votre dossier : <a class="link" href="/donnees-organisations/">le lire</a>.'], ["i-file", "Ragoria en une page", 'Un <a class="link" href="/media/fiches/ragoria-fr.pdf">PDF</a> pour votre direction, à imprimer ou à envoyer.']],
    exemple: "Exemple", recu: "Reçu de paiement", recuLignes: [["Client", "Votre organisation"], ["Produit", "Licence Ragoria, 4 personnes, 12 mois"], ["TVA", "non facturée"]], recuTotal: "Total payé",
    questions: "Les questions qu’on nous pose sur le prix",
    faq: [
      ["Est-ce cher ?", "12 000 FCFA par mois, cela fait 400 FCFA par jour pour une personne. Essayez d’abord pendant 7 jours : vous saurez si vous passez moins de temps à chercher."],
      ["Peut-on ne prendre qu’un mois ?", "Oui. Un mois, trois, six ou douze, au même prix par mois. Vous renouvelez quand vous voulez."],
      ["Que devient Ragoria si nous arrêtons de payer ?", "Il continue de chercher dans vos documents et de répondre avec l’IA de votre ordinateur. Vos fichiers n’ont jamais quitté leurs dossiers."],
      ["Et si l’équipe s’agrandit en cours d’année ?", "Écrivez-nous le nouveau nombre de personnes. Nous vous disons ce qui change avant que vous payiez quoi que ce soit."],
      ["Pourquoi parle-t-on parfois de 20 dollars ?", "C’est un repère pour les pays qui n’utilisent pas le franc CFA. Vous payez toujours en francs CFA."],
      ["Comment se paie une licence ?", 'Par Mobile Money ou par carte, sur la page <a class="link" href="/acheter/">Acheter</a>. Les <a class="link" href="/conditions-vente/">conditions de vente</a> disent tout le reste, y compris le remboursement.'],
    ],
  },
  en: {
    titre: "Ragoria pricing: your exact price, for one person or a team",
    description: "Free to discover, then FCFA 12,000 per person per month. Work out your price, see what is included and ask for a quote in your name.",
    pour: "Pricing", h1: "What Ragoria costs", lead: "Nothing to discover it. After that, FCFA 12,000 per person per month, updates and support included.",
    calcul: "Your price, right away", nous: "There are", personnes: ["person", "people"], pendant: "of us, for", mois: "months", moins: "Less", plus: "More", nombre: "Number of people", duree: "Period",
    conseil: "One licence for the whole team, and the same monthly price whatever the period.",
    devis: "Your licence", lignes: [["Updates", "included"], ["Support, reply within 24 hours", "included"], ["VAT", "not charged"]], total: "To pay, once", soit: "that is {m} per month", couvre: "From {a} to {b} included, if you start today",
    demander: "Get this quote", acheter: "Buy now", bientot: "Online payment is not open yet. Ask for the quote: we settle the rest with you.",
    message: "Hello, there are {n} and we would like Ragoria for {d} months, that is {t}. Please send us a quote.", une: "one of us", plusieurs: "{n} of us",
    plans: "Three ways to start", detail: "Compare the plans line by line",
    compris: "What is included, and what is not",
    colonnes: [
      ["i-check", "In the price", ["New versions, as soon as they are out", "A person who answers your questions", "Reading scans and photos of documents", "Google Drive, SharePoint, OneDrive and Notion"]],
      ["i-list", "On your side", ["A computer running Windows 10 or 11", "A connection, mostly on installation day", "Your payment operator’s fees, if it charges any"]],
      ["i-gear", "On top, by quote", ["Installation on your server", "Training for your administrators"]],
    ],
    vie: "From the first day to the last", vieSous: "The example of a twelve-month licence, bought today.",
    etapes: [["Today", "You pay", "The licence and the receipt appear at once. You download them."], ["The first weeks", "You can change your mind", "A consumer has fifteen working days. Only the days gone by remain due."], ["One week before the end", "Your calendar reminds you", "One tap adds the date to yours, on the day you buy."], ["The last day", "Nothing is charged", "Search goes on. Only the online AI stops, until you renew."]],
    compta: "For your accountant or your management", comptaSous: "Quotes and receipts carry our trade register and tax numbers.",
    pieces: [["i-list", "A quote in your name", "Asked for here, received within 24 hours."], ["i-check", "A receipt for every payment", "Amount, period, number of people, payment reference."], ["i-lock", "The agreement on your data", 'To attach to your file: <a class="link" href="/en/donnees-organisations/">read it</a>.'], ["i-file", "Ragoria on one page", 'A <a class="link" href="/media/fiches/ragoria-en.pdf">PDF</a> for your management, to print or to send.']],
    exemple: "Example", recu: "Payment receipt", recuLignes: [["Client", "Your organisation"], ["Product", "Ragoria licence, 4 people, 12 months"], ["VAT", "not charged"]], recuTotal: "Total paid",
    questions: "What people ask us about the price",
    faq: [
      ["Is it expensive?", "FCFA 12,000 per month comes to FCFA 400 per day for one person. Try it for 7 days first: you will know whether you spend less time searching."],
      ["Can we take just one month?", "Yes. One month, three, six or twelve, at the same monthly price. You renew when you wish."],
      ["What happens to Ragoria if we stop paying?", "It keeps searching your documents and answering with the AI on your computer. Your files never left their folders."],
      ["What if the team grows during the year?", "Write to us with the new number of people. We tell you what changes before you pay anything."],
      ["Why is 20 dollars sometimes mentioned?", "It is a guide for countries that do not use the CFA franc. You always pay in CFA francs."],
      ["How do we pay for a licence?", 'By Mobile Money or by card, on the <a class="link" href="/acheter/">Buy</a> page, in French. The <a class="link" href="/en/conditions-vente/">terms of sale</a> cover the rest, refunds included.'],
    ],
  },
};

const argent = (n, langue) => (langue === "en" ? `FCFA ${n.toLocaleString("en-GB")}` : `${n.toLocaleString("fr-FR").replace(/\s/g, "\u202f")}\u00a0FCFA`);

/** `forfaits` : les trois cartes et le tableau de l'accueil, repris tels quels. */
export function tarifs(langue, forfaits) {
  const c = C[langue], b = langue === "en" ? "/en" : "", n = 4, d = 12, total = PRIX * n * d;
  const point = (signe, dit) => `<button type="button" data-pas="${signe}" aria-label="${dit}">${signe > 0 ? "+" : "−"}</button>`;
  return {
    titre: c.titre, description: c.description, styles: ["/tarifs.css"], scripts: ["/download.js", "/tarifs.js"], formulaire: true,
    corps: `<section class="pg-hero mt-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${c.pour}</p>
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
  </div>
</section>

<section class="pg-sec tint sans-savoir" id="calcul" data-prix="${PRIX}" data-un="${c.personnes[0]}" data-des="${c.personnes[1]}" data-soit="${c.soit}" data-couvre="${c.couvre}" data-message="${c.message}" data-une="${c.une}" data-plusieurs="${c.plusieurs}"><div class="wrap ta-calcul">
  <div class="ta-phrase">
    <h2>${c.calcul}</h2>
    <p class="ta-dit">${c.nous} <span class="pas" role="group" aria-label="${c.nombre}">${point(-1, c.moins)}<b data-n aria-live="polite">${n}</b>${point(1, c.plus)}</span> <span data-mot>${c.personnes[1]}</span> ${c.pendant}</p>
    <div class="ta-mois" role="group" aria-label="${c.duree}">${MOIS.map((m) => `<button type="button" data-mois="${m}" aria-pressed="${m === d}">${m} ${langue === "en" && m === 1 ? "month" : c.mois}</button>`).join("")}</div>
    <p class="ta-conseil">${c.conseil}</p>
  </div>
  <div class="ta-feuille">
    <h3>${c.devis}</h3>
    <p class="ta-date" data-dates></p>
    <dl>
      <div><dt data-calcul>${n} ${c.personnes[1]} × ${d} ${c.mois} × ${argent(PRIX, langue)}</dt><dd data-montant>${argent(total, langue)}</dd></div>
${c.lignes.map(([t, v]) => `      <div><dt>${t}</dt><dd>${v}</dd></div>`).join("\n")}
    </dl>
    <p class="ta-total"><span>${c.total}</span><strong data-total aria-live="polite">${argent(total, langue)}</strong></p>
    <p class="ta-soit" data-soit-dit>${c.soit.replace("{m}", argent(PRIX * n, langue))}</p>
    <div class="ta-btns"><a class="btn btn-gold" href="${b}/assistance/" data-assistant="personne" data-sujet="devis" data-devis>${c.demander}</a><a class="btn btn-line" href="/acheter/" data-acheter hidden>${c.acheter}</a></div>
    <p class="ta-note" data-bientot>${c.bientot}</p>
  </div>
</div></section>

<section class="pg-sec" id="forfaits"><div class="wrap">
  <h2>${c.plans}</h2>
${forfaits.replace(/<summary>[^<]*<\/summary>/, `<summary>${c.detail}</summary>`)}
</div></section>

<section class="pg-sec tint" id="compris"><div class="wrap">
  <h2>${c.compris}</h2>
  <div class="ta-trois">
${c.colonnes.map(([i, t, l]) => `    <div class="reveal"><h3>${ico(i)}${t}</h3><ul>${l.map((x) => `<li>${x}</li>`).join("")}</ul></div>`).join("\n")}
  </div>
</div></section>

<section class="pg-sec" id="vie"><div class="wrap">
  <h2>${c.vie}</h2>
  <p class="sub">${c.vieSous}</p>
  <ol class="ta-vie">
${c.etapes.map(([q, t, x], i) => `    <li class="reveal"><time data-jour="${i}">${q}</time><h3>${t}</h3><p>${x}</p></li>`).join("\n")}
  </ol>
</div></section>

<section class="pg-sec tint" id="comptable"><div class="wrap ta-compta">
  <div>
    <h2>${c.compta}</h2>
    <p class="sub">${c.comptaSous}</p>
    <ul class="ta-pieces">
${c.pieces.map(([i, t, x]) => `      <li>${ico(i)}<div><b>${t}</b><span>${x}</span></div></li>`).join("\n")}
    </ul>
    <a class="btn btn-ink" href="${b}/assistance/" data-assistant="personne" data-sujet="devis">${c.demander.replace(/^Recevoir ce/, "Demander un").replace(/^Get this/, "Ask for a")}</a>
  </div>
  <figure class="ta-recu sans-savoir" aria-label="${c.exemple} : ${c.recu}"><figcaption>${c.exemple}</figcaption><img src="/wordmark-encre.svg" alt="" width="94" height="28" loading="lazy"><b>${c.recu}</b><small>${EDITEUR.nom}, RCCM ${EDITEUR.rccm}<br>IFU ${EDITEUR.ifu}</small><dl>${c.recuLignes.map(([t, v]) => `<div><dt>${t}</dt><dd>${v}</dd></div>`).join("")}</dl><p><span>${c.recuTotal}</span><strong>${argent(total, langue)}</strong></p></figure>
</div></section>

<section class="pg-sec" id="questions-prix"><div class="wrap">
  <h2>${c.questions}</h2>
  <div class="faq">
${c.faq.map(([q, r]) => `    <details><summary>${q}</summary><p>${r}</p></details>`).join("\n")}
  </div>
</div></section>
<!-- avis --><!-- /avis -->`,
  };
}
