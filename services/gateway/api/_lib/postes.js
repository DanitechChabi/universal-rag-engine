// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les postes où Ragoria est installé (ADR-0136), pour aider vite : seulement ceux dont l'administrateur a donné son accord
// dans l'application. La liste de ce qui est accepté est écrite ici, et tout le reste est jeté : ni document, ni nom de
// fichier, ni question, ni adresse, ni nom d'utilisateur ne peut entrer, même par erreur.
import { createHash } from "node:crypto";
import { Refus, texte } from "./demandes.js";

const GARDE_S = 90 * 86400; // un poste qui ne donne plus signe disparaît de lui-même
export const finPoste = (f) => Math.floor(Date.parse(f.derniere) / 1000) + GARDE_S;
const SILENCE_S = 3 * 86400;
const iso = (s) => new Date(s * 1000).toISOString();
const cleDe = (id) => `postes/${id}`;
const ID = /^[0-9a-f]{32}$/;
/** Le même poste garde le même nom ; l'identifiant d'installation n'est pas gardé en clair. */
export const idPoste = (sujet) => createHash("sha256").update(`poste|${sujet}`).digest("hex").slice(0, 32);

const PIECES = ["base", "recherche", "lecture", "ia", "ia_locale", "ia_en_ligne", "sauvegarde", "sources", "disque", "memoire"];
const mot = (v, max = 60) => texte(v, max).replace(/\n/g, " ");
const nombre = (v, max = 1e9) => (Number.isFinite(v) && v >= 0 ? Math.min(Math.round(v * 10) / 10, max) : null);
const quand = (v) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}(?:T[\d:.]+(?:Z|[+-]\d{2}:\d{2}))?$/.test(v) ? v : null);
// Un code d'erreur est un mot du programme (« lecture.mot_de_passe »), jamais une phrase : elle pourrait citer un fichier.
const CODE = /^[a-z][a-z0-9_]{1,30}(?:\.[a-z0-9_]{1,40}){0,3}$/;
const NUMERO_LICENCE = /^[\w-]{3,60}$/;
const conforme = (v, motif) => (typeof v === "string" && motif.test(v) ? v : null);
const compte = (o, max = 20) => Object.fromEntries(Object.entries(o && typeof o === "object" && !Array.isArray(o) ? o : {}).filter(([k, v]) => CODE.test(k.replace(/-/g, "_")) && nombre(v) !== null).slice(0, max).map(([k, v]) => [k, nombre(v)]));
const liste = (v, max) => (Array.isArray(v) ? v.slice(0, max) : []);
const un = (v, choix) => (choix.includes(v) ? v : null);

/** L'état d'un poste, réduit à ce qui est attendu. */
export function etatPropre(b) {
  const p = b?.poste || {}, d = b?.documents || {}, ia = b?.ia || {}, l = b?.licence || {}, s = b?.sauvegarde || {};
  return {
    client: mot(b?.client, 120), poste: mot(p.nom, 60), forme: un(p.forme, ["windows", "serveur"]), version: conforme(p.version, /^\d+(?:\.\d+){1,3}[\w.-]{0,16}$/),
    systeme: mot(p.systeme, 60), coeurs: nombre(p.coeurs, 1024), memoire_go: nombre(p.memoire_go, 1e5), memoire_libre_go: nombre(p.memoire_libre_go, 1e5),
    disque_libre_go: nombre(p.disque_libre_go, 1e6), installe: quand(p.installe), demarre: quand(p.demarre), langue: un(p.langue, ["fr", "en"]),
    pieces: liste(b?.pieces, PIECES.length).filter((x) => PIECES.includes(x?.piece) && ["ok", "attention", "panne", "coupe"].includes(x?.etat)).map((x) => ({ piece: x.piece, etat: x.etat, code: conforme(x.code, CODE) })),
    documents: { lus: nombre(d.lus), attente: nombre(d.attente), erreurs: compte(d.erreurs), sources: compte(d.sources) },
    ia: { mode: un(ia.mode, ["en_ligne", "locale", "compte", "aucune"]), modele: mot(ia.modele, 60), questions_7j: nombre(ia.questions_7j), sans_reponse_7j: nombre(ia.sans_reponse_7j) },
    // Une session est un rôle sur un appareil : jamais un nom.
    sessions: liste(b?.sessions, 50).map((x) => ({ role: un(x?.role, ["administrateur", "gestionnaire", "utilisateur", "auditeur"]), appareil: un(x?.appareil, ["ordinateur", "telephone", "tablette"]), systeme: mot(x?.systeme, 40), depuis: quand(x?.depuis), vue: quand(x?.vue) })).filter((x) => x.role),
    personnes: { comptes: nombre(b?.personnes?.comptes, 1e6), actives_7j: nombre(b?.personnes?.actives_7j, 1e6) },
    licence: { type: mot(l.type, 30), utilisateurs: nombre(l.utilisateurs, 1e6), fin: quand(l.fin), numero: conforme(l.numero, NUMERO_LICENCE) },
    sauvegarde: { derniere: quand(s.derniere), etat: un(s.etat, ["ok", "echec", "aucune"]) },
    erreurs: liste(b?.erreurs, 30).filter((x) => conforme(x?.code, CODE) && quand(x?.le)).map((x) => ({ code: x.code, le: x.le, fois: nombre(x.fois, 1e6) || 1 })),
  };
}

/** Ce qui mérite qu'on appelle le client, du plus grave au moins grave : [{ niveau, code, cause? }]. */
export function alertesDe(e, derniere, maintenant) {
  const l = [], jours = (d) => (Date.parse(d) / 1000 - maintenant) / 86400;
  const signe = (p, niveau) => ({ niveau, code: p.piece, ...(p.code ? { cause: p.code } : {}) });
  for (const p of e.pieces) if (p.etat === "panne") l.push(signe(p, "panne"));
  if (maintenant - Date.parse(derniere) / 1000 > SILENCE_S) l.push({ niveau: "attention", code: "silence" });
  if (e.sauvegarde.etat === "echec") l.push({ niveau: "panne", code: "sauvegarde" });
  if (e.disque_libre_go !== null && e.disque_libre_go < 5) l.push({ niveau: e.disque_libre_go < 2 ? "panne" : "attention", code: "disque" });
  if (e.licence.fin && jours(e.licence.fin) < 15) l.push({ niveau: jours(e.licence.fin) < 0 ? "panne" : "attention", code: "licence" });
  const rates = Object.values(e.documents.erreurs).reduce((a, b) => a + b, 0);
  if (rates > 0 && rates > (e.documents.lus || 0) * 0.1) l.push({ niveau: "attention", code: "documents" });
  for (const p of e.pieces) if (p.etat === "attention" && !l.some((x) => x.code === p.piece)) l.push(signe(p, "attention"));
  return l.filter((x, i) => l.findIndex((y) => y.code === x.code) === i);
}

/** Le poste envoie son état. Il reçoit `vue` : le message que l'équipe a laissé pour lui, s'il y en a un. `panne` : il vient de
 *  tomber en panne, l'équipe est à prévenir. */
export async function recevoir(b, { store, maintenant, id, type, licence }) {
  if (b?.accord !== true) throw new Refus(400, "L'accord de l'administrateur est nécessaire.");
  const avant = await store.lire(cleDe(id), { sur: true }), etat = etatPropre(b), le = iso(maintenant);
  if (licence) Object.assign(etat.licence, { numero: conforme(licence.id, NUMERO_LICENCE), utilisateurs: licence.utilisateurs, fin: quand(licence.fin) }); // ce que prouve le jeton
  const versions = avant?.versions || [], jour = le.slice(0, 10), jours = (avant?.jours || []).filter((j) => j.jour !== jour);
  if (etat.version && versions[versions.length - 1]?.version !== etat.version) versions.push({ version: etat.version, le });
  const f = {
    id, type, premiere: avant?.premiere || le, derniere: le, etat, versions: versions.slice(-12), notes: avant?.notes || [], message: avant?.message || null,
    // Un trait par jour, un mois durant : on voit quand les choses ont commencé à aller mal.
    jours: [...jours, { jour, niveau: alertesDe(etat, le, maintenant)[0]?.niveau || "ok" }].slice(-31),
  };
  if (f.message && !f.message.recu) f.message.recu = le;
  if (!(await store.ecrire(cleDe(id), f, { fin: maintenant + GARDE_S }))) throw new Refus(503, "stockage");
  const casse = (x, d) => alertesDe(x, d, maintenant)[0]?.niveau === "panne";
  return { vue: { id, message: aLire(f) }, panne: casse(etat, le) && !(avant && casse(avant.etat, avant.derniere)) };
}
/** Le message de l'équipe, tant que l'administrateur ne l'a pas lu. */
const aLire = (f) => (f?.message && !f.message.lu ? { le: f.message.le, texte: f.message.texte } : null);

/** L'administrateur demande s'il a un message, dit qu'il l'a lu, ou retire son accord : tout ce que nous gardions du
 *  poste est alors effacé. */
export async function repondrePoste(b, { store, maintenant, id }) {
  if (b.geste === "retirer") { await store.effacer(cleDe(id)); return { efface: true }; }
  const f = await store.lire(cleDe(id), { sur: true }), fait = { message: "recu", lu: "lu" }[b.geste];
  if (fait && f?.message && !f.message[fait]) { f.message[fait] = iso(maintenant); await store.ecrire(cleDe(id), f, { fin: finPoste(f) }); }
  return b.geste === "message" ? { message: aLire(f) } : { ok: true };
}

const GRAVITE = { panne: 0, attention: 1 };
function ligne(f, maintenant) {
  const e = f.etat, alertes = alertesDe(e, f.derniere, maintenant);
  return { id: f.id, client: e.client, poste: e.poste, forme: e.forme, version: e.version, systeme: e.systeme, derniere: f.derniere, sessions: e.sessions.length,
           documents: e.documents.lus, licence_fin: e.licence.fin, type: f.type, alertes, niveau: alertes[0]?.niveau || "ok", jours: f.jours };
}
/** Tous les postes : ceux qui vont mal en premier. */
export async function listerPostes(store, maintenant) {
  const l = (await store.lister("postes/")).map((x) => ligne(x.valeur, maintenant));
  l.sort((a, b) => (GRAVITE[a.niveau] ?? 2) - (GRAVITE[b.niveau] ?? 2) || b.derniere.localeCompare(a.derniere));
  const versions = {};
  for (const p of l) versions[p.version || "?"] = (versions[p.version || "?"] || 0) + 1;
  return { postes: l, resume: { total: l.length, clients: new Set(l.map((p) => (p.client || p.id).toLowerCase())).size, panne: l.filter((p) => p.niveau === "panne").length, attention: l.filter((p) => p.niveau === "attention").length,
                                actifs_24h: l.filter((p) => maintenant - Date.parse(p.derniere) / 1000 < 86400).length, versions } };
}

/** La fiche d'un poste, ou un geste de l'équipe : noter, laisser un message à l'administrateur, effacer. */
export async function traiterPoste(store, b, maintenant) {
  const f = ID.test(b.id || "") ? await store.lire(cleDe(b.id), { sur: true }) : null;
  if (!f) throw new Refus(404, "Poste introuvable.");
  if (b.geste === "effacer") { await store.effacer(cleDe(b.id)); return { efface: true }; }
  const t = texte(b.texte, 1200);
  if (b.geste === "noter" || b.geste === "message") {
    if (t.length < 2) throw new Refus(422, "Le texte est vide.");
    if (b.geste === "noter") f.notes.push({ le: iso(maintenant), texte: t });
    else f.message = { le: iso(maintenant), texte: t, recu: null, lu: null };
  } else if (b.geste === "oublier") f.message = null;
  else if (b.geste) throw new Refus(400, "Geste inconnu.");
  if (b.geste && !(await store.ecrire(cleDe(b.id), f, { fin: finPoste(f) }))) throw new Refus(503, "stockage");
  return { poste: { ...f, alertes: alertesDe(f.etat, f.derniere, maintenant) } };
}
