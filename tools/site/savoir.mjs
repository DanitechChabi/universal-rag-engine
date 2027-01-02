// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ce que l'assistant du site a le droit de savoir (ADR-0135) : le texte des pages publiées, coupé en passages, et rien
// d'autre. Les exemples fictifs, les formulaires et les menus n'en font pas partie : une réponse ne doit pas citer « Kora
// Informatique » comme un vrai prix. tools/site/pages.mjs écrit le résultat dans site/api/_savoir.js.
import vm from "node:vm";

const SANS_FIN = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"]);
const SAUTER = new Set(["script", "style", "svg", "form", "pre", "template", "noscript", "video", "button", "select", "textarea"]);
const IDS = /^(?:essai|votre|es-preuve|fiche|questions|contact|top)$/; // exemples, questions d'exemple, fiche à imprimer
const CLASSES = /(?:^|\s)(?:mpanel|mp-card|avis|pg-cta|cta|fq|fq-rep|kicker|skip|sr|sr-only|btn|temps|sans-savoir)(?:\s|$)/;
const BLOCS = new Set(["p", "li", "h1", "h2", "h3", "h4", "div", "section", "article", "dt", "dd", "tr", "summary", "details", "figcaption", "blockquote", "ul", "ol", "table", "pre", "aside"]);
const ENTITES = { amp: "&", lt: "<", gt: ">", quot: '"', nbsp: " ", "#39": "'", eacute: "é" };
const clair = (s) => s.replace(/&(#?\w+);/g, (e, n) => ENTITES[n] ?? (n[0] === "#" ? String.fromCodePoint(Number(n[1] === "x" ? `0${n.slice(1)}` : n.slice(1))) : e)).replace(/[\u00a0\u202f]/g, " ").replace(/[^\S\u2009]+/g, " ").trim();
const LONGUEUR = 700;
/** Espace ajoutée ici : elle n'est pas sur la page. Un bloc qui en contient se lit, mais ne se cite pas mot pour mot. */
const AJOUT = "\u2009";

/** Un tableau devient une liste : « Ragoria pour Windows : Gratuit, oui ; Entreprise, oui ». Une coche dessinée se lit « oui ». */
function enListe(html) {
  return html.replace(/<table\b[\s\S]*?<\/table>/g, (t) => {
    const rangs = [...t.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/g)].map(([, r]) => [...r.matchAll(/<(t[hd])\b([^>]*)>([\s\S]*?)<\/\1>/g)].map(([, , a, c]) => ({ large: /colspan/.test(a), court: clair(c.replace(/<span[\s\S]*$/, "").replace(/<[^>]+>/g, " ")), c: clair(c.replace(/<svg[^>]*aria-label="([^"]+)"[\s\S]*?<\/svg>/g, " $1 ").replace(/<svg[\s\S]*?<\/svg>/g, "").replace(/<[^>]+>/g, " ")).replace(/^(?:Inclus|Included)$/, (x) => (x === "Inclus" ? "oui" : "yes")) })));
    const entete = /<thead/.test(t) ? rangs.shift().map((x) => ({ ...x, c: x.court })) : null, sortie = [];
    for (const r of rangs) {
      if (r.length < 2 || r[0].large) continue;
      sortie.push(`<li>${r[0].c}${AJOUT}: ${r.slice(1).map((x, i) => (entete?.[i + 1]?.c ? `${entete[i + 1].c}, ${x.c}` : x.c)).join(" ; ")}</li>`);
    }
    return `<ul>${sortie.join("")}</ul>`;
  });
}

/** Les passages d'une page : { u : adresse et ancre, t : titre de la page, h : titre de la partie, x : blocs séparés par \n }. */
export function passages(html, chemin) {
  const titre = clair(html.match(/<title>([\s\S]*?)<\/title>/)[1]).replace(/\s*\|\s*Ragoria$|^Ragoria\s*\|\s*/, "");
  const corps = enListe(html.slice(html.indexOf("<main"), html.indexOf("</main>") + 7));
  const sortie = [], pile = [];
  let ancre = "", h2 = "", h3 = "", bloc = "", dansTitre = "", blocs = [], colle = false;
  const finBloc = () => {
    const t = clair(bloc);
    bloc = "";
    if (!t) return;
    if (dansTitre === "h1" || dansTitre === "h2") { vider(); h2 = t; h3 = ""; } else if (dansTitre === "h3" || dansTitre === "summary") { vider(); h3 = t; } else if (/\p{L}/u.test(t)) blocs.push(t);
  };
  const vider = () => {
    let x = [];
    const ecrire = () => { if (x.join(" ").length > 20) sortie.push({ u: chemin + (ancre ? `#${ancre}` : ""), t: titre, h: [h2, h3].filter(Boolean).join(" : "), x: x.join("\n") }); x = []; };
    for (const b of blocs) { if (x.length && x.join("\n").length + b.length > LONGUEUR) ecrire(); x.push(b); }
    ecrire();
    blocs = [];
  };
  for (const m of corps.matchAll(/<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>|([^<]+)/g)) {
    const [tout, ferme, nom, attributs, texte] = m, n = nom?.toLowerCase();
    if (texte !== undefined) {
      if (pile.some((p) => p.saute)) continue;
      // « 0 FCFA<small>gratuit » : deux mots qui se touchent dans le code ne se touchent pas à l'écran.
      bloc += (colle && /[\p{L}\d.;:?»)$]$/u.test(bloc) && /^[\p{L}\d]/u.test(texte) ? AJOUT : "") + texte;
      colle = false;
      continue;
    }
    if (!n) continue;
    if (/^(?:span|small|b|strong|a|em|i|time|img|svg)$/.test(n)) colle = true;
    if (ferme) {
      const i = pile.findLastIndex((p) => p.n === n);
      if (i < 0) continue;
      const dedans = pile.some((p) => p.saute);
      if (!dedans && BLOCS.has(n)) { finBloc(); if (n === dansTitre) dansTitre = ""; }
      const ancien = pile[i].ancre;
      if (n === "details" && !dedans) { vider(); h3 = pile[i].h3; } // ce qui suit n'est plus sous ce pli
      pile.length = i;
      if (ancien !== undefined && !pile.some((p) => p.saute)) { vider(); ancre = ancien; }
      continue;
    }
    const id = attributs.match(/\sid="([^"]+)"/)?.[1], classe = attributs.match(/\sclass="([^"]+)"/)?.[1] || "";
    // Une puce « 1 » dessinée devant un titre n'est pas un mot du titre.
    const saute = SAUTER.has(n) || (id && IDS.test(id)) || CLASSES.test(classe) || /\saria-hidden="true"/.test(attributs);
    const dedans = pile.some((p) => p.saute);
    if (!dedans && BLOCS.has(n)) { finBloc(); if (/^(?:h[123]|summary)$/.test(n)) dansTitre = n; }
    if (n === "br" && !dedans) bloc += AJOUT;
    if (SANS_FIN.has(n) || tout.endsWith("/>")) continue;
    const p = { n, saute: Boolean(saute), h3 };
    if (n === "details" && !dedans) vider();
    // L'ancre la plus proche dans la page : c'est là que le lien ouvre.
    if (!dedans && !saute && id && /^(?:section|article|div|details|h2|h3|tr|li)$/.test(n) && !/-title$|-t$/.test(id)) { finBloc(); vider(); p.ancre = ancre; ancre = id; }
    pile.push(p);
  }
  finBloc(); vider();
  return sortie;
}

/** Les réponses toutes prêtes sont aussi un savoir : leurs mots de recherche aident à trouver la bonne page. */
export function desFiches(source) {
  const window = {};
  vm.runInNewContext(source, { window });
  return window.RAGORIA_QUESTIONS.fiches.map((f) => ({ u: f.s[0] + (f.s[3] ? `#${f.s[3]}` : ""), t: f.s[1], h: f.q, x: f.r.replace(/\*\*/g, ""), k: f.k, p: f.s[2] }));
}

/** Le fichier que lit la fonction du site. */
export function ecrireSavoir(parLangue) {
  return `// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Écrit par tools/site/pages.mjs à partir des pages publiées : ne pas modifier à la main.
// u : adresse ; t : page ; h : partie ; x : texte, un bloc par ligne ; k : mots de recherche ; p : phrase du site.
export const SAVOIR = {
${Object.entries(parLangue).map(([l, liste]) => `  ${l}: [\n${liste.map((p) => `    ${JSON.stringify(p)},`).join("\n")}\n  ],`).join("\n")}
};
`;
}
