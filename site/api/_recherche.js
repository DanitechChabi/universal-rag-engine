// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les passages du site qui répondent à une question (ADR-0135). Les mêmes outils de mots que la page (essai.js) : ce que le
// visiteur trouve chez lui et ce que lit l'IA ne se contredisent pas.
import "../essai.js";
import { SAVOIR } from "./_savoir.js";

const O = globalThis.RagoriaEssai.outils;
const K1 = 1.4, B = 0.6, POIDS = { h: 2.2, k: 1.6, t: 0.5, x: 1 };
// Ce que les gens écrivent, et le mot du site.
const PROCHES = {
  fr: { prix: ["tarif", "coute", "fcfa"], cher: ["tarif", "prix"], ordi: ["ordinateur"], pc: ["ordinateur", "windows"], portable: ["ordinateur", "telephone"], tel: ["telephone"], mobile: ["telephone", "android"], tablette: ["navigateur"], mac: ["navigateur"], iphone: ["navigateur"], wifi: ["internet", "connexion"], hors: ["internet"], ligne: ["internet"], serveur: ["organisation"], equipe: ["entreprise", "serveur"], collegue: ["personne", "droits"], chatgpt: ["assistants"], word: ["word", "fichiers"], photo: ["photographier", "scannees"], scan: ["scannees", "numeriser"], arabe: ["langue"], anglais: ["langue"], fon: ["langue"], vol: ["sauvegardes", "droits"], pirate: ["droits", "secrets"], supprimer: ["desinstaller", "suppression"], desinstaller: ["desinstaller", "suppression"], rapide: ["minutes"], ram: ["memoire"], disque: ["place", "libres"] },
  en: { price: ["pricing", "month"], cost: ["pricing", "month"], laptop: ["computer", "windows"], pc: ["computer", "windows"], mobile: ["phone", "android"], iphone: ["browser"], mac: ["browser"], tablet: ["browser"], offline: ["internet"], team: ["organisation", "server"], colleague: ["person", "access"], chatgpt: ["assistants"], uninstall: ["uninstall", "deletes"], ram: ["memory"], disk: ["space", "free"] },
};

const index = {};
function preparer(langue) {
  if (index[langue]) return index[langue];
  const df = new Map(), l = SAVOIR[langue].map((p) => {
    const tf = new Map();
    let n = 0;
    for (const champ of ["h", "k", "t", "x"]) for (const m of O.decouper(p[champ] || "", langue)) { const r = O.racine(m, langue); tf.set(r, (tf.get(r) || 0) + POIDS[champ]); n += 1; }
    for (const r of tf.keys()) df.set(r, (df.get(r) || 0) + 1);
    return { p, tf, n };
  });
  const moyenne = l.reduce((a, d) => a + d.n, 0) / l.length;
  return (index[langue] = { l, df, moyenne, mots: [...df.keys()].filter((m) => m.length >= 4) });
}

/** Les mots de la question, avec leur poids : { racine : poids }. */
function demande(question, langue, I) {
  const q = new Map();
  for (const m of O.decouper(question, langue)) {
    if (m.length < 2 && !/\d/.test(m)) continue;
    let r = O.racine(m, langue);
    if (!I.df.has(r) && m.length >= 5) r = I.mots.find((x) => x[0] === r[0] && O.presque(r, x)) || r; // une faute de frappe
    const neutre = O.NEUTRES[langue].some((x) => x === m || O.racine(x, langue) === r);
    q.set(r, Math.max(q.get(r) || 0, neutre ? 0.35 : 1));
    for (const v of PROCHES[langue][m] || []) { const rv = O.racine(v, langue); q.set(rv, Math.max(q.get(rv) || 0, 0.45)); }
  }
  return q;
}

/** La part des mots d'une phrase que le texte cité, ou la question, contient déjà : 0, rien ; 1, tout. Sans aucun mot du texte
 *  cité, c'est 0. Les mots de liaison ne comptent pas. */
export function appui(phrase, texte, question, langue) {
  const racines = (t) => new Set(O.decouper(t.replace(/(\d)[\s\u00a0\u202f](?=\d{3}(?!\d))/g, "$1"), langue).filter((m) => /\d/.test(m) || (m.length > 2 && !O.NEUTRES[langue].includes(m))).map((m) => O.racine(m, langue)));
  const dits = racines(texte), demandes = racines(question), mots = [...racines(phrase)];
  if (!mots.length) return 1;
  return mots.some((m) => dits.has(m)) ? mots.filter((m) => dits.has(m) || demandes.has(m)).length / mots.length : 0;
}

/** Les meilleurs passages : [{ p, note }]. `avant` : la question d'avant, pour « et sur Android ? ». */
export function chercher(question, langue, { avant = "", combien = 7 } = {}) {
  const I = preparer(langue), q = demande(question, langue, I), N = I.l.length;
  if (avant) for (const [r, p] of demande(avant, langue, I)) if (!q.has(r)) q.set(r, p * 0.4);
  if (!q.size) return [];
  const notes = I.l.map(({ p, tf, n }) => {
    let note = 0;
    for (const [r, poids] of q) {
      const f = tf.get(r);
      if (f) note += poids * Math.log(1 + (N - I.df.get(r) + 0.5) / (I.df.get(r) + 0.5)) * ((f * (K1 + 1)) / (f + K1 * (1 - B + (B * n) / I.moyenne)));
    }
    return { p, note };
  }).filter((x) => x.note > 0.8).sort((a, b) => b.note - a.note);
  // Un même texte se trouve parfois sur plusieurs pages : une fois suffit.
  const vus = new Set();
  return notes.filter(({ p }) => { const c = p.x.slice(0, 90); return vus.has(c) ? false : vus.add(c); }).slice(0, combien);
}

// Une ligne de tableau (« …\u2009: … ») a été récrite pour l'IA ; une espace \u2009 n'est pas sur la page : rien à surligner.
const phrases = (x) => x.split("\n").filter((b) => !b.includes("\u2009:")).flatMap((b) => b.match(/[^.?!]+(?:[.?!]+(?=\s|$)|$)/g) || [b]).map((s) => s.trim()).filter((s) => s.length >= 12 && s.length <= 220 && !s.includes("\u2009"));
/** La phrase du passage qui dit la même chose que la réponse : c'est elle que la page ouvrira, surlignée. */
export function phraseDe(p, reponse, langue) {
  if (p.p) return p.p;
  const r = new Set(O.decouper(reponse, langue).map((m) => O.racine(m, langue)));
  let meilleure = "", note = 1.2;
  for (const s of phrases(p.x)) {
    const mots = [...new Set(O.decouper(s, langue).map((m) => O.racine(m, langue)))];
    const n = mots.reduce((a, m) => a + (r.has(m) ? (/\d/.test(m) ? 2 : 1) : 0), 0) / Math.sqrt(mots.length + 2);
    if (n > note) { note = n; meilleure = s; }
  }
  return meilleure;
}
