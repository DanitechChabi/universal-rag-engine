// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les demandes des clients (ADR-0135) : un numéro, un lien de suivi, une réponse sous 24 heures, un avis à la fin.
// La personne n'a pas de compte : le jeton de son lien ouvre sa demande et elle seule ; on n'en garde que l'empreinte.
import { createHash, randomBytes, randomInt, timingSafeEqual } from "node:crypto";

export const SUJETS = ["installation", "documents", "reponses", "connexion", "licence", "devis", "remboursement", "donnees", "idee", "autre"];
export const DELAI_S = 24 * 3600;
const GARDE_S = 365 * 86400; // un an après le dernier échange
const ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // sans 0/O, 1/I/L : le numéro se dicte au téléphone
const NUMERO = /^R-\d{6}-[A-HJKMNP-Z2-9]{5}$/;
const COURRIEL = /^[^\s@<>()[\]\\,;:"]{1,64}@[^\s@<>()[\]\\,;:"]{1,180}\.[A-Za-z]{2,24}$/;
const PAR_CONNEXION = 6, PAR_JOUR = 200, ECHANGES_MAX = 60;

const cleDe = (numero) => `demandes/${numero}`;
const empreinte = (v) => createHash("sha256").update(String(v)).digest("hex");
const iso = (s) => new Date(s * 1000).toISOString();
const deuxJours = (t) => ({ fin: (Math.floor(t / 86400) + 2) * 86400 });
const garder = (t) => ({ fin: t + GARDE_S });
/** Jusqu'à quand se garde une demande remise depuis une copie de sécurité. */
export const finDemande = (f) => garder(Math.floor(Date.parse(f.echanges.at(-1).le) / 1000)).fin;

export class Refus extends Error {
  constructor(statut, message, champ) { super(message); this.statut = statut; this.champ = champ; }
}

const M = {
  fr: {
    message: "Décrivez ce qui vous arrive, en une phrase au moins.", contact: "Laissez une adresse électronique ou un numéro WhatsApp, pour recevoir la réponse.",
    courriel: "Cette adresse électronique semble incomplète.", telephone: "Écrivez le numéro avec son indicatif, par exemple +229 01 23 45 67 89.",
    trop: "Vous avez déjà envoyé plusieurs demandes aujourd’hui. Complétez la dernière depuis son lien de suivi.", introuvable: "Cette demande est introuvable. Vérifiez le lien reçu à l’envoi.",
    plein: "Cette demande compte déjà beaucoup de messages. Ouvrez-en une nouvelle, nous ferons le lien.",
  },
  en: {
    message: "Tell us what happens, in one sentence at least.", contact: "Leave an email address or a WhatsApp number, so we can reply.",
    courriel: "This email address looks incomplete.", telephone: "Write the number with its country code, for example +229 01 23 45 67 89.",
    trop: "You have already sent several requests today. Add to the last one from its follow-up link.", introuvable: "This request cannot be found. Check the link you were given.",
    plein: "This request already holds many messages. Open a new one and we will link them.",
  },
};
const dit = (langue) => M[langue === "en" ? "en" : "fr"];

/** Un texte écrit par une personne : sans caractère de contrôle, lignes gardées, longueur bornée. */
export function texte(v, max) {
  return String(typeof v === "string" ? v : "").replace(/\r\n?/g, "\n").replace(/[\u0000-\u0009\u000b-\u001f\u007f\u2028\u2029]/g, " ").replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n").trim().slice(0, max);
}

/** « 01 53 73 62 65 » est un numéro du Bénin ; sinon l'indicatif est exigé. Rend des chiffres seuls, ou null. */
export function numeroWhatsapp(v) {
  const brut = String(v || "").trim(), chiffres = brut.replace(/\D/g, "");
  if (/^(?:\+|00)/.test(brut)) { const n = chiffres.replace(/^00/, ""); return n.length >= 9 && n.length <= 15 ? n : null; }
  if (/^01\d{8}$/.test(chiffres)) return `229${chiffres}`;
  return /^229\d{8,10}$/.test(chiffres) ? chiffres : null;
}

function nouveauNumero(t) {
  const d = iso(t);
  return `R-${d.slice(2, 4)}${d.slice(5, 7)}${d.slice(8, 10)}-${Array.from({ length: 5 }, () => ALPHABET[randomInt(ALPHABET.length)]).join("")}`;
}

/** Une demande vérifiée. Lève Refus, avec le champ à corriger. */
export function verifier(b) {
  const m = dit(b?.langue);
  const message = texte(b?.message, 3000);
  if (message.length < 10) throw new Refus(422, m.message, "message");
  const courriel = texte(b.courriel, 200).toLowerCase(), telephone = texte(b.telephone, 40);
  if (!courriel && !telephone) throw new Refus(422, m.contact, "courriel");
  if (courriel && !COURRIEL.test(courriel)) throw new Refus(422, m.courriel, "courriel");
  const whatsapp = telephone ? numeroWhatsapp(telephone) : "";
  if (whatsapp === null) throw new Refus(422, m.telephone, "telephone");
  return {
    sujet: SUJETS.includes(b.sujet) ? b.sujet : "autre", message, nom: texte(b.nom, 120), courriel, whatsapp,
    langue: b.langue === "en" ? "en" : "fr", page: /^\/[\w/-]{0,80}$/.test(b.page) ? b.page : "", commande: texte(b.commande, 40),
    // Ce que l'assistant avait répondu, si la personne a choisi de le joindre : elle n'a pas à tout redire.
    avant: Array.isArray(b.avant) ? b.avant.slice(-6).map((x) => ({ q: texte(x?.q, 400), r: texte(x?.r, 900) })).filter((x) => x.q) : [],
    origine: b.origine === "application" ? "application" : "site", poste: /^[0-9a-f]{32}$/.test(b.poste) ? b.poste : "",
  };
}

/** Enregistre la demande. `visiteur` : empreinte de la connexion, faite par le site. */
export async function creer(b, { store, maintenant, visiteur }) {
  const v = verifier(b), j = iso(maintenant).slice(0, 10);
  const [siennes, toutes] = await Promise.all([
    store.ajouter(`demandes-connexion/${j}/${empreinte(visiteur || "?").slice(0, 32)}`, deuxJours(maintenant)),
    store.ajouter(`demandes-jour/${j}`, deuxJours(maintenant)),
  ]);
  if (siennes > PAR_CONNEXION || toutes > PAR_JOUR) throw new Refus(429, dit(v.langue).trop);
  const jeton = randomBytes(18).toString("base64url"), numero = nouveauNumero(maintenant);
  const { message, ...reste } = v;
  const fiche = {
    numero, sceau: empreinte(jeton), ...reste, cree: iso(maintenant), limite: iso(maintenant + DELAI_S), etat: "recue", premiere: null, avis: null, notes: [],
    echanges: [{ de: "client", le: iso(maintenant), texte: message }],
  };
  if (!(await store.ecrire(cleDe(numero), fiche, garder(maintenant)))) throw new Refus(503, "stockage");
  return { numero, jeton, limite: fiche.limite };
}

async function ouvrir(store, numero) {
  return NUMERO.test(String(numero || "")) ? store.lire(cleDe(numero), { sur: true }) : null;
}
/** La demande de ce lien. Même refus pour un mauvais numéro et un mauvais jeton. */
async function duClient(store, { numero, jeton, langue }) {
  const f = await ouvrir(store, numero);
  const a = Buffer.from(empreinte(jeton || "")), b = Buffer.from(f?.sceau || empreinte("absente"));
  if (!f || a.length !== b.length || !timingSafeEqual(a, b)) throw new Refus(404, dit(langue).introuvable);
  return f;
}

/** Ce que voit le client : sa demande et nos réponses, jamais nos notes. */
export const vueClient = (f) => ({
  numero: f.numero, sujet: f.sujet, etat: f.etat, cree: f.cree, limite: f.etat === "recue" ? f.limite : null, avis: f.avis, langue: f.langue,
  echanges: f.echanges.map(({ de, le, texte: t }) => ({ de, le, texte: t })),
});

/** Le client suit sa demande : il lit, ajoute, ferme, dit s'il est satisfait, ou efface tout. */
export async function suivre(b, { store, maintenant }) {
  const f = await duClient(store, b), avant = JSON.stringify(f), t = texte(b.texte, 3000);
  if (b.geste === "effacer") { await store.effacer(cleDe(f.numero)); return { vue: { efface: true }, prevenir: false }; }
  let prevenir = false;
  // Un nouveau message après notre réponse attend à son tour une réponse sous 24 heures.
  const relancer = () => {
    if (f.echanges.length >= ECHANGES_MAX) throw new Refus(409, dit(f.langue).plein);
    if (t) f.echanges.push({ de: "client", le: iso(maintenant), texte: t });
    if (f.etat !== "recue") { f.etat = "recue"; f.limite = iso(maintenant + DELAI_S); }
    prevenir = true;
  };
  if (b.geste === "ajouter") {
    if (t.length < 2) throw new Refus(422, dit(f.langue).message, "texte");
    relancer();
  } else if (b.geste === "fermer") f.etat = "close";
  else if (b.geste === "avis" && typeof b.satisfait === "boolean") {
    f.avis = { satisfait: b.satisfait, le: iso(maintenant), texte: b.satisfait ? t.slice(0, 600) : "" };
    if (b.satisfait) f.etat = "close"; else relancer();
  }
  if (JSON.stringify(f) !== avant && !(await store.ecrire(cleDe(f.numero), f, garder(maintenant)))) throw new Refus(503, "stockage");
  return { vue: vueClient(f), prevenir };
}

/* ——— Côté équipe ——— */

/** Une ligne de la liste : de quoi savoir à qui répondre d'abord. */
function ligne(f) {
  const d = f.echanges[f.echanges.length - 1];
  return { numero: f.numero, sujet: f.sujet, etat: f.etat, cree: f.cree, limite: f.limite, nom: f.nom, courriel: f.courriel, whatsapp: f.whatsapp, origine: f.origine,
           poste: f.poste, dernier: { de: d.de, le: d.le, texte: d.texte.slice(0, 160) }, avis: f.avis && { satisfait: f.avis.satisfait } };
}
const mediane = (l) => { const t = [...l].sort((a, b) => a - b); return t.length ? (t[(t.length - 1) >> 1] + t[t.length >> 1]) / 2 : null; };

/** Le service rendu sur les 90 derniers jours, mesuré et non déclaré. */
export function mesures(fiches, maintenant) {
  const recentes = fiches.filter((f) => maintenant - Date.parse(f.cree) / 1000 < 90 * 86400), repondues = recentes.filter((f) => f.premiere);
  const delais = repondues.map((f) => (Date.parse(f.premiere) - Date.parse(f.cree)) / 1000), avis = recentes.filter((f) => f.avis);
  return {
    recues: recentes.length, repondues: repondues.length, en_attente: fiches.filter((f) => f.etat === "recue").length,
    en_retard: fiches.filter((f) => f.etat === "recue" && Date.parse(f.limite) / 1000 < maintenant).length,
    delai_median_s: mediane(delais), a_temps: delais.length ? delais.filter((d) => d <= DELAI_S).length / delais.length : null,
    avis: avis.length, satisfaits: avis.length ? avis.filter((f) => f.avis.satisfait).length / avis.length : null,
  };
}

export async function toutes(store) { return (await store.lister("demandes/")).map((x) => x.valeur); }

/** Ce qui doit partir avant le prochain passage (8 heures), ou qui est déjà en retard. */
export const pressees = async (store, maintenant) => (await toutes(store)).filter((f) => f.etat === "recue" && Date.parse(f.limite) / 1000 - maintenant < 9 * 3600).length;

/** La liste : d'abord ce qui attend, le plus pressé en haut. */
export async function lister(store, maintenant) {
  const fiches = await toutes(store), rang = { recue: 0, en_cours: 1, repondue: 2, close: 3 };
  fiches.sort((a, b) => rang[a.etat] - rang[b.etat] || (a.etat === "recue" ? a.limite.localeCompare(b.limite) : b.cree.localeCompare(a.cree)));
  return { demandes: fiches.slice(0, 300).map(ligne), mesures: mesures(fiches, maintenant) };
}

/** Une demande entière, ou un geste de l'équipe : répondre, noter, prendre en charge, fermer, effacer. */
export async function traiterDemande(store, b, maintenant) {
  const f = await ouvrir(store, b.numero);
  if (!f) throw new Refus(404, "Demande introuvable.");
  if (b.geste === "effacer") { await store.effacer(cleDe(f.numero)); return { efface: true }; }
  const t = texte(b.texte, 4000);
  if (b.geste === "repondre") {
    if (t.length < 2) throw new Refus(422, "La réponse est vide.");
    f.echanges.push({ de: "equipe", le: iso(maintenant), texte: t, par: ["courriel", "whatsapp", "telephone"].includes(b.par) ? b.par : "suivi" });
    f.etat = "repondue";
    f.premiere ??= iso(maintenant);
    // Une nouvelle réponse appelle un nouvel avis ; on garde le compte de celles qui n'avaient pas suffi.
    if (f.avis && !f.avis.satisfait) { f.reprises = (f.reprises || 0) + 1; f.avis = null; }
  } else if (b.geste === "noter") {
    if (t.length < 2) throw new Refus(422, "La note est vide.");
    f.notes.push({ le: iso(maintenant), texte: t });
  } else if (b.geste === "etat" && ["recue", "en_cours", "repondue", "close"].includes(b.etat)) f.etat = b.etat;
  else if (b.geste) throw new Refus(400, "Geste inconnu.");
  if (b.geste && !(await store.ecrire(cleDe(f.numero), f, garder(maintenant)))) throw new Refus(503, "stockage");
  const { sceau: _, ...fiche } = f;
  return { demande: fiche };
}
