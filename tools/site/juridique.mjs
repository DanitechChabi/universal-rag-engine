// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les textes légaux du site (ADR-0137) : chaque article a sa phrase simple et son texte complet, côte à côte. Lire la colonne
// de gauche suffit à comprendre ; le texte de droite engage. Les données de l'éditeur viennent de site/api/_editeur.js.
import { EDITEUR, VERSION_VENTE } from "../../site/api/_editeur.js";
import { ico } from "./gabarit.mjs";
import { EN } from "./juridique-en.mjs";
import { FR } from "./juridique-fr.mjs";

export const PAGES_JURIDIQUES = ["mentions-legales", "conditions", "conditions-vente", "confidentialite", "donnees-organisations"];
const TEXTES = { fr: FR, en: EN };
const PICTOS = { "mentions-legales": "i-bank", conditions: "i-list", "conditions-vente": "i-coins", confidentialite: "i-lock", "donnees-organisations": "i-people" };

/** La fiche de l'entreprise. Ce qui manque encore (adresse, téléphone) n'est pas affiché à moitié. */
function fiche(langue) {
  const en = langue === "en", e = EDITEUR;
  const l = [
    [en ? "Company" : "Entreprise", en ? `${e.nom}, sole proprietorship` : `${e.nom}, entreprise individuelle`],
    [en ? "Owner" : "Exploitant", e.exploitant],
    [en ? "Address" : "Adresse", e.adresse || e.ville[langue]],
    [en ? "Telephone" : "Téléphone", e.telephone],
    [en ? "Email" : "Courriel", `<a class="link" href="mailto:${e.courriel}">${e.courriel}</a>`],
    [en ? "Trade register" : "Registre du commerce", en ? `RCCM ${e.rccm}, commercial court of Cotonou, 16 September 2026` : `RCCM ${e.rccm}, tribunal de commerce de Cotonou, 16 septembre 2026`],
    [en ? "Tax number" : "Identifiant fiscal", `IFU ${e.ifu}`],
    [en ? "Tax scheme" : "Régime fiscal", en ? "Micro and small businesses, VAT not charged" : "Micro et petites entreprises, TVA non facturée"],
    [en ? "Business" : "Activité", en ? "Physical and digital archiving, software development, training" : "Archivage physique et numérique, développement de logiciels, formation"],
  ].filter(([, v]) => v);
  return `<dl class="ju-fiche">${l.map(([t, v]) => `<div><dt>${t}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
}

// Une durée se compare mieux qu'elle ne se lit : un trait à sa longueur, de deux jours à dix ans.
const LONGUEURS = [[/^(?:Deux jours|Two days)/, 5], [/^(?:Sept jours|Seven days)/, 9], [/^(?:Jusqu’à l’arrêt du partage|Until you stop sharing)/, 18], [/^(?:Un an|One year)/, 30], [/^(?:Trois ans|Three years|Jusqu’à votre refus|Until you refuse)/, 55], [/^(?:Dix ans|Ten years)/, 100]];
const trait = (v) => { const l = LONGUEURS.find(([m]) => m.test(v)); return l ? `<i class="ju-duree" style="--d:${l[1]}%" aria-hidden="true"></i>` : ""; };

function tableau({ titre, colonnes, lignes }) {
  const dernier = colonnes.length - 1;
  return `<table class="ju-table"><caption class="sr">${titre}</caption><thead><tr>${colonnes.map((c) => `<th scope="col">${c}</th>`).join("")}</tr></thead><tbody>${lignes.map((l) => `<tr><th scope="row">${l[0]}</th>${l.slice(1).map((v, i) => `<td data-t="${colonnes[i + 1]}">${v}${i + 1 === dernier ? trait(v) : ""}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

/** Trente jours, six consommés : ce qui reste dû, ce qui est rendu. */
function calcul(langue) {
  const en = langue === "en";
  return `<figure class="ju-calcul"><div class="ju-mois" aria-hidden="true">${Array.from({ length: 30 }, (_, i) => `<i${i < 6 ? ' class="pris"' : ""}></i>`).join("")}</div>
      <figcaption>${en ? "Example: a one-month licence at FCFA 12,000, stopped after 6 days out of 30. <b>FCFA 2,400</b> remains due, <b>FCFA 9,600</b> is returned to you." : "Exemple : une licence d’un mois à 12 000 FCFA, arrêtée après 6 jours sur 30. <b>2 400 FCFA</b> restent dus, <b>9 600 FCFA</b> vous sont rendus."}</figcaption></figure>`;
}

export function juridique(langue, nom) {
  const M = TEXTES[langue].commun, p = TEXTES[langue][nom], b = langue === "en" ? "/en" : "";
  const poser = (t) => t.replace(/\{(\w+)\}/g, (_, cle) => {
    if (cle === "fiche") return fiche(langue);
    if (cle === "calcul") return calcul(langue);
    if (cle === "tableau" || cle === "prestataires") return tableau(p[cle]);
    if (EDITEUR[cle]) return EDITEUR[cle];
    throw new Error(`${nom} : {${cle}}`);
  });
  const bloc = (t) => { const h = poser(t); return /^<(?:dl|figure|table)/.test(h) ? h : `<p>${h}</p>`; };
  const article = (a, i) => `    <article class="ju-art" id="${a.id}">
      <div class="ju-gauche"><h2><span class="ju-n" aria-hidden="true">${i + 1}</span>${a.t}</h2><p class="ju-clair">${a.c}</p></div>
      <div class="ju-texte">${a.x.map(bloc).join("")}${a.l ? `<ul>${a.l.map((x) => `<li>${poser(x)}</li>`).join("")}</ul>` : ""}${a.o ? `<ol>${a.o.map((x) => `<li>${poser(x)}</li>`).join("")}</ol>` : ""}${(a.f || []).map(bloc).join("")}</div>
    </article>`;
  return {
    titre: p.titre, description: p.description, styles: ["/juridique.css"], scripts: ["/juridique.js"],
    corps: `<section class="pg-hero mt-hero ju-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${M.pour}</p>
    <h1>${p.h1}</h1>
    <p class="lead">${p.lead}</p>
    <div class="ju-barre sans-savoir"><div class="ju-vues" role="group" aria-label="${langue === "en" ? "Reading mode" : "Mode de lecture"}"><button type="button" data-vue="complet" aria-pressed="true">${langue === "en" ? "Full text" : "Texte complet"}</button><button type="button" data-vue="essentiel" aria-pressed="false">${langue === "en" ? "The essentials" : "L’essentiel"}</button></div><button type="button" class="ju-imprimer" data-imprimer>${M.imprimer}</button></div>
    <p class="ju-date">${M.maj} ${M.date}.${M.foi ? ` ${M.foi}` : ""}</p>
  </div>
</section>

<section class="pg-sec ju"><div class="wrap">
${p.articles.map(article).join("\n")}
    <p class="ju-aide sans-savoir">${M.demander} <a class="link" href="${b}/assistance/" data-assistant>${M.demanderLien}</a>.</p>
</div></section>

<section class="pg-sec tint sans-savoir" id="autres"><div class="wrap">
  <h2>${M.autres}</h2>
  <ul class="ju-autres">
${PAGES_JURIDIQUES.filter((n) => n !== nom).map((n) => `    <li><a href="${b}/${n}/">${ico(PICTOS[n])}<b>${M.noms[n]}</b><span>${M.dits[n]}</span></a></li>`).join("\n")}
  </ul>
</div></section>
<!-- avis --><!-- /avis -->`,
  };
}

/** Les conditions de vente en texte simple : l'exemplaire gardé avec chaque commande, à son adresse pour dix ans. */
export function texteVente() {
  const p = FR["conditions-vente"], nu = (t) => t.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").trim();
  const poser = (t) => nu(t.replace(/\{(\w+)\}/g, (_, cle) => (cle === "calcul" ? calcul("fr").replace(/^[\s\S]*<figcaption>/, "") : EDITEUR[cle])));
  const e = EDITEUR, l = [`CONDITIONS DE VENTE DES LICENCES RAGORIA`, `Version du ${VERSION_VENTE}. ${e.nom}, entreprise individuelle de ${e.exploitant}, RCCM ${e.rccm}, IFU ${e.ifu}, ${e.courriel}.`, p.lead];
  p.articles.forEach((a, i) => l.push(`${i + 1}. ${a.t.toUpperCase()}\n${a.c}`, ...a.x.map(poser), ...(a.l || []).map((x) => `  - ${poser(x)}`), ...(a.o || []).map((x, k) => `  ${k + 1}) ${poser(x)}`), ...(a.f || []).map(poser)));
  return `${l.join("\n\n")}\n`;
}
