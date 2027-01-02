// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le service client (ADR-0135, 0136) : qui peut appeler, ce qui est gardé, ce que le client et l'équipe voient.
import assert from "node:assert/strict";
import { createDecipheriv, createECDH, createHmac, generateKeyPairSync, randomBytes, sign, verify } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { aider } from "../api/_lib/aide.js";
import { connexion } from "../api/_lib/admin.js";
import { adresseValide, publiqueDe, sceller } from "../api/_lib/alertes.js";
import { dechiffrer, viderCache } from "../api/_lib/config.js";
import { numeroWhatsapp } from "../api/_lib/demandes.js";
import { alertes, demandes, postes } from "../api/_lib/equipe.js";
import { lecteurIdentite } from "../api/_lib/identite.js";
import { canonique, signerEssai } from "../api/_lib/jetons.js";
import { completer } from "../api/_lib/passerelle.js";
import { rappeler } from "../api/v1/etat.js";
import { memoire } from "./memoire.js";

const T0 = 1_796_000_000, JOUR = 86400, MDP = "un-mot-de-passe-solide";
const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const { privateKey: editeur, publicKey: clePublique } = generateKeyPairSync("ed25519");
const b64 = (o) => Buffer.from(typeof o === "string" ? o : JSON.stringify(o)).toString("base64url");
const SITE = { iss: "https://oidc.vercel.com/archivexa", aud: "https://vercel.com/archivexa", owner_id: "team_JaiynUp49wj9xbS1dMK1CcbT", project_id: "prj_ydCDR2azAS2dcb0SJXT4Zuh08KAx", environment: "production", nbf: T0 - 10, exp: T0 + 3600 };
function jeton(change = {}, tete = { alg: "RS256", kid: "k1" }) {
  const corps = `${b64(tete)}.${b64({ ...SITE, ...change })}`;
  return `${corps}.${sign("sha256", Buffer.from(corps), privateKey).toString("base64url")}`;
}
const ENV = { PASSERELLE_SECRET: "s".repeat(40), ADMIN_MOT_DE_PASSE: MDP, CLE: "gsk_x", ARCHIVEXA_CLE_PUBLIQUE: clePublique.export({ type: "spki", format: "pem" }), SITE_QUESTIONS_PAR_JOUR: "2",
  PASSERELLE_FOURNISSEURS: JSON.stringify([{ nom: "grand", url: "https://ia.exemple/v1", cle: "CLE", modele: "openai/gpt-oss-120b" }, { nom: "petit", url: "https://ia.exemple/v1", cle: "CLE", modele: "openai/gpt-oss-20b" }]) };

/** Une passerelle entière, en mémoire. `appels` : ce qui est parti sur le réseau. */
function monde(t = T0) {
  const m = { maintenant: t, appels: [], statut: 201 };
  m.store = memoire({ maintenant: () => m.maintenant });
  const fetchFn = async (url, o = {}) => {
    if (String(url).includes("jwks")) return Response.json({ keys: [{ ...publicKey.export({ format: "jwk" }), kid: "k1" }] });
    m.appels.push({ url: String(url), ...o });
    return String(url).includes("ia.exemple") ? Response.json({ choices: [{ message: { content: "Oui [1]" } }] }) : new Response(null, { status: m.statut });
  };
  const c = () => ({ env: ENV, store: m.store, fetchFn, maintenant: m.maintenant, duSite });
  const duSite = lecteurIdentite();
  m.site = (action, corps, j = jeton({ exp: m.maintenant + 3600, nbf: m.maintenant - 5 }), visiteur = "v1", entetes = {}) =>
    aider(new Request(`https://p.exemple/v1/aide/${action}`, { method: "POST", body: JSON.stringify(corps), headers: { authorization: `Bearer ${j}`, "x-ragoria-visiteur": visiteur, ...entetes } }), c());
  m.app = (action, corps, j, installation) => m.site(action, corps, j, undefined, installation ? { "x-ragoria-installation": installation } : {});
  m.equipe = async (faire, corps, { cookie = m.cookie, entete = "1" } = {}) => faire(new Request("https://p.exemple/api/admin/x", { method: corps ? "POST" : "GET", ...(corps ? { body: JSON.stringify(corps) } : {}), headers: { cookie: cookie || "", ...(entete ? { "x-ragoria-admin": entete } : {}) } }), c());
  m.entrer = async () => { m.cookie = (await connexion(new Request("https://p.exemple/x", { method: "POST", body: JSON.stringify({ mot_de_passe: MDP }) }), c())).headers.get("set-cookie").split(";")[0]; };
  m.completer = (r) => completer(r, c());
  return m;
}

test("un même visiteur ne peut pas vider l'assistant à lui seul", async () => {
  const m = monde(), q = { messages: [{ role: "user", content: "?" }], stream: false };
  ENV.SITE_QUESTIONS_PAR_VISITEUR = "1";
  assert.equal((await m.site("question", q)).status, 200);
  assert.equal((await m.site("question", q)).status, 429);
  assert.equal((await m.site("question", q, undefined, "v2")).status, 200);
  delete ENV.SITE_QUESTIONS_PAR_VISITEUR;
});

const DEMANDE = { sujet: "installation", message: "Windows bloque l’installation, que faire ?", courriel: "Awa@Exemple.bj", nom: "Awa", langue: "fr", page: "/installer/" };

test("identité du site : un autre projet, une autre équipe, un jeton fini, mal signé ou sans signature ne passent pas", async () => {
  const m = monde(), q = { messages: [{ role: "user", content: "?" }], stream: false };
  assert.equal((await m.site("question", q)).status, 200);
  const [a, b] = jeton().split(".");
  for (const faux of ["", "a.b.c", jeton({ project_id: "prj_autre" }), jeton({ owner_id: "team_autre" }), jeton({ exp: T0 - 1 }), jeton({ iss: "https://oidc.exemple" }), jeton({ aud: "https://vercel.com/autre" }), jeton({ environment: "development" }), `${a}.${b}.AAAA`, `${b64({ alg: "none", kid: "k1" })}.${b}.`])
    assert.equal((await m.site("question", q, faux)).status, 401, faux.slice(0, 30));
  // Une version d'essai du site peut interroger l'IA, pas créer de demande.
  assert.equal((await m.site("question", q, jeton({ environment: "preview" }))).status, 200);
  assert.equal((await m.site("demande", DEMANDE, jeton({ environment: "preview" }))).status, 401);
});

test("assistant du site : petit modèle d'abord, plafond à part, l'IA des clients n'est pas entamée", async () => {
  viderCache();
  const m = monde(), q = { messages: [{ role: "user", content: "Combien ça coûte ?" }], stream: false, max_tokens: 9000 };
  const r = await m.site("question", q);
  assert.equal(r.headers.get("x-ragoria-fournisseur"), "petit");
  const envoi = JSON.parse(m.appels[0].body);
  assert.equal(envoi.model, "openai/gpt-oss-20b");
  assert.ok(envoi.max_tokens <= 1200);
  assert.equal((await m.site("question", q)).status, 200);
  assert.equal((await m.site("question", q)).status, 429, "le plafond du jour n'arrête pas l'assistant");
  const client = signerEssai(ENV.PASSERELLE_SECRET, "5f0c2f0e-0000-4000-8000-000000000001", T0, 7);
  const rc = await m.completer(new Request("https://p/x", { method: "POST", body: JSON.stringify(q), headers: { authorization: `Bearer ${client}` } }));
  assert.equal(rc.status, 200, "un client paie pour les visiteurs du site");
  assert.equal(rc.headers.get("x-ragoria-fournisseur"), "grand");
});

test("une demande : numéro dictable, limite à 24 heures, jeton jamais gardé, et rien d'autre ne l'ouvre", async () => {
  const m = monde(), r = await m.site("demande", DEMANDE), d = await r.json();
  assert.equal(r.status, 200);
  assert.match(d.numero, /^R-\d{6}-[A-HJKMNP-Z2-9]{5}$/);
  assert.equal(Date.parse(d.limite) / 1000, T0 + JOUR);
  const garde = JSON.stringify([...m.store.m.entries()]);
  assert.ok(!garde.includes(d.jeton), "le jeton du lien est gardé en clair");
  assert.ok(!garde.includes("awa@exemple.bj") && !garde.includes("Windows"), "la demande est gardée en clair");
  const vu = await (await m.site("suivre", d)).json();
  assert.equal(vu.etat, "recue");
  assert.equal(vu.echanges[0].texte, DEMANDE.message);
  assert.equal(vu.sceau, undefined);
  for (const faux of [{ ...d, jeton: "x" }, { ...d, numero: "R-270101-AAAAA" }, { ...d, numero: "../config/fournisseurs" }, { numero: d.numero }]) assert.equal((await m.site("suivre", faux)).status, 404);
});

test("une demande incomplète est refusée avec le champ à corriger, dans la langue de la personne", async () => {
  const m = monde();
  for (const [change, champ] of [[{ message: "aide" }, "message"], [{ courriel: "", telephone: "" }, "courriel"], [{ courriel: "awa@" }, "courriel"], [{ courriel: "", telephone: "12" }, "telephone"]]) {
    const r = await m.site("demande", { ...DEMANDE, ...change });
    assert.deepEqual([r.status, (await r.json()).champ], [422, champ]);
  }
  assert.match((await (await m.site("demande", { ...DEMANDE, message: "", langue: "en" })).json()).message, /Tell us/);
  assert.equal(m.store.m.size, 0, "une demande refusée compte ou laisse une trace");
  assert.deepEqual(["01 53 73 62 65", "+33 6 12 34 56 78", "0022997123456", "0612345678", "bonjour"].map(numeroWhatsapp), ["2290153736265", "33612345678", "22997123456", null, null]);
});

test("les envois en série s'arrêtent, sans gêner les autres", async () => {
  const m = monde();
  for (let i = 0; i < 6; i++) assert.equal((await m.site("demande", DEMANDE)).status, 200);
  assert.equal((await m.site("demande", DEMANDE)).status, 429);
  assert.equal((await m.site("demande", DEMANDE, undefined, "v2")).status, 200);
});

test("l'équipe répond, le client le voit, insiste, puis dit s'il est satisfait ; nos notes restent chez nous", async () => {
  const m = monde(), d = await (await m.site("demande", DEMANDE)).json();
  assert.equal((await m.equipe(demandes)).status, 401);
  await m.entrer();
  assert.equal((await m.equipe(demandes, { numero: d.numero, geste: "effacer" }, { entete: "" })).status, 403, "un autre site pourrait agir à notre place");
  m.maintenant += 3600;
  await m.equipe(demandes, { numero: d.numero, geste: "noter", texte: "Ancien antivirus ?" });
  await m.equipe(demandes, { numero: d.numero, geste: "repondre", texte: "Touchez « Informations complémentaires ».", par: "courriel" });
  let vu = await (await m.site("suivre", d)).json();
  assert.equal(vu.etat, "repondue");
  assert.equal(vu.echanges.length, 2);
  assert.ok(!JSON.stringify(vu).includes("antivirus"));
  m.maintenant += 2 * JOUR;
  vu = await (await m.site("suivre", { ...d, geste: "ajouter", texte: "Le bouton n’apparaît pas." })).json();
  assert.equal(vu.etat, "recue");
  assert.equal(Date.parse(vu.limite) / 1000, m.maintenant + JOUR, "un nouveau message n'a pas sa propre limite");
  vu = await (await m.site("suivre", { ...d, geste: "avis", satisfait: true, texte: "Merci" })).json();
  assert.equal(vu.etat, "close");
  await m.entrer(); // la session d'équipe dure deux heures
  const { mesures, demandes: l } = await (await m.equipe(demandes)).json();
  assert.equal(mesures.delai_median_s, 3600);
  assert.deepEqual([mesures.a_temps, mesures.satisfaits, mesures.en_attente, l.length], [1, 1, 0, 1]);
  assert.equal(l[0].sceau, undefined);
});

test("« pas encore » relance la demande, et une nouvelle réponse redemande l'avis", async () => {
  const m = monde(), d = await (await m.site("demande", DEMANDE)).json(), dit = (b) => m.equipe(demandes, { numero: d.numero, ...b });
  await m.entrer();
  await dit({ geste: "repondre", texte: "Essayez ceci." });
  m.maintenant += 600;
  let vu = await (await m.site("suivre", { ...d, geste: "avis", satisfait: false, texte: "Toujours rien." })).json();
  assert.deepEqual([vu.etat, vu.echanges.at(-1).texte, vu.echanges.length, Date.parse(vu.limite) / 1000], ["recue", "Toujours rien.", 3, m.maintenant + JOUR]);
  const { demande } = await (await dit({ geste: "repondre", texte: "Et comme cela ?" })).json();
  assert.equal(demande.reprises, 1);
  vu = await (await m.site("suivre", d)).json();
  assert.deepEqual([vu.etat, vu.avis], ["repondue", null], "on ne redemande pas l'avis");
});

test("le client efface sa demande : il n'en reste rien", async () => {
  const m = monde(), d = await (await m.site("demande", DEMANDE)).json();
  assert.equal((await m.site("suivre", { ...d, jeton: "x", geste: "effacer" })).status, 404);
  assert.deepEqual(await (await m.site("suivre", { ...d, geste: "effacer" })).json(), { efface: true });
  assert.ok(![...m.store.m.keys()].some((k) => k.startsWith("demandes/")));
  assert.equal((await m.site("suivre", d)).status, 404);
});

test("la liste met en haut ce qui presse le plus", async () => {
  const m = monde(), un = await (await m.site("demande", DEMANDE)).json();
  m.maintenant += 3600;
  const deux = await (await m.site("demande", DEMANDE)).json();
  await m.entrer();
  await m.equipe(demandes, { numero: un.numero, geste: "etat", etat: "close" });
  m.maintenant += 600;
  const trois = await (await m.site("demande", DEMANDE)).json();
  const { demandes: l } = await (await m.equipe(demandes)).json();
  assert.deepEqual(l.map((d) => d.numero), [deux.numero, trois.numero, un.numero]);
});

const ETAT = { accord: true, client: "Mairie de Lokossa", poste: { nom: "PC de l’accueil", forme: "windows", version: "0.5.0", systeme: "Windows 11", coeurs: 4, memoire_go: 16, disque_libre_go: 120 },
  pieces: [{ piece: "recherche", etat: "ok" }, { piece: "ia_locale", etat: "panne", code: "memoire.insuffisante" }], documents: { lus: 1240, erreurs: { mot_de_passe: 2 }, sources: { "google-drive": 1 } },
  sessions: [{ role: "administrateur", appareil: "ordinateur", depuis: "2026-11-30T08:00:00Z" }], erreurs: [{ code: "lecture.mot_de_passe", le: "2026-11-30T08:00:00Z", fois: 2 }], licence: { type: "server", utilisateurs: 10, fin: "2027-06-01" }, sauvegarde: { etat: "ok" } };
const ESSAI = (t = T0) => signerEssai(ENV.PASSERELLE_SECRET, "5f0c2f0e-0000-4000-8000-00000000000a", t, 7);

test("un poste n'entre qu'avec l'accord, et rien d'autre que l'état technique n'est gardé", async () => {
  const m = monde();
  assert.equal((await m.app("poste", { ...ETAT, accord: undefined }, ESSAI())).status, 400);
  assert.equal((await m.app("poste", ETAT, "essai.faux.jeton")).status, 401);
  assert.equal(m.store.m.size, 0);
  const indiscret = { ...ETAT, question: "SECRET", documents: { ...ETAT.documents, noms: ["SECRET.pdf"], erreurs: { mot_de_passe: 2, "SECRET contrat.pdf": 1 } }, adresse_ip: "SECRET",
    sessions: [{ ...ETAT.sessions[0], nom: "SECRET", courriel: "SECRET" }], erreurs: [{ code: "Impossible de lire SECRET.pdf", le: "2026-11-30T08:00:00Z" }, ...ETAT.erreurs], pieces: [...ETAT.pieces, { piece: "SECRET", etat: "ok" }] };
  assert.equal((await m.app("poste", indiscret, ESSAI())).status, 200);
  const [[cle, scelle]] = [...m.store.m.entries()].filter(([k]) => k.startsWith("postes/"));
  const garde = `${cle} ${JSON.stringify(dechiffrer(scelle, ENV.PASSERELLE_SECRET))}`;
  assert.ok(garde.includes("Mairie de Lokossa") && !scelle.includes("Mairie"));
  assert.ok(!garde.includes("SECRET"), garde);
  assert.ok(!garde.includes("5f0c2f0e-0000"), "l'identifiant d'installation est gardé en clair");
});

test("l'équipe voit qui va mal, laisse un message ; le client le lit, puis retire son accord et tout s'efface", async () => {
  const m = monde();
  await m.app("poste", ETAT, ESSAI());
  await m.entrer();
  const { postes: l, resume } = await (await m.equipe(postes)).json();
  assert.deepEqual([resume.total, resume.clients, resume.panne, l[0].niveau, l[0].alertes[0].code, l[0].alertes[0].cause], [1, 1, 1, "panne", "ia_locale", "memoire.insuffisante"]);
  const d = await (await m.app("demande", { ...DEMANDE, origine: "site" }, ESSAI())).json();
  const fiche = await (await m.equipe(postes, { id: l[0].id })).json();
  assert.deepEqual([fiche.demandes[0].numero, fiche.poste.etat.client], [d.numero, "Mairie de Lokossa"]);
  await m.equipe(postes, { id: l[0].id, geste: "message", texte: "Ajoutez 8 Go de mémoire, ou gardez l’IA en ligne." });
  const message = async () => (await (await m.equipe(postes, { id: l[0].id })).json()).poste.message;
  assert.equal((await message()).recu, null);
  assert.match((await (await m.app("poste", { geste: "message" }, ESSAI())).json()).message.texte, /8 Go/); // sans attendre l'état suivant
  assert.ok((await message()).recu && !(await message()).lu);
  assert.match((await (await m.app("poste", ETAT, ESSAI())).json()).message.texte, /8 Go/);
  await m.app("poste", { geste: "lu" }, ESSAI());
  assert.equal((await (await m.app("poste", ETAT, ESSAI())).json()).message, null);
  assert.equal((await (await m.app("poste", { geste: "message" }, ESSAI())).json()).message, null);
  await m.app("poste", { geste: "retirer" }, ESSAI());
  assert.deepEqual(await (await m.app("poste", { geste: "message" }, ESSAI())).json(), { message: null }); // poste inconnu : rien à lire, rien n'est créé
  assert.equal((await (await m.equipe(postes)).json()).resume.total, 0);
});

test("un essai ou une licence terminés ont encore droit à l'aide, pas à l'IA", async () => {
  const m = monde(T0 + 60 * JOUR), payload = { license_id: "RAG-1", expires_at: "2026-01-01" };
  const licence = `licence.${b64({ payload, signature: sign(null, Buffer.from(canonique(payload)), editeur).toString("base64") })}`;
  for (const j of [ESSAI(), licence]) {
    assert.equal((await m.app("poste", ETAT, j)).status, 200);
    assert.equal((await m.app("demande", DEMANDE, j)).status, 200);
    assert.equal((await m.completer(new Request("https://p/x", { method: "POST", body: "{}", headers: { authorization: `Bearer ${j}` } }))).status, 401);
  }
  const fausse = `licence.${b64({ payload: { ...payload, license_id: "RAG-2" }, signature: "AAAA" })}`;
  assert.equal((await m.app("poste", ETAT, fausse)).status, 401);
});

test("le même ordinateur garde sa fiche après l'achat ; une licence sur trois ordinateurs donne trois fiches", async () => {
  const m = monde(), installation = "5f0c2f0e-0000-4000-8000-00000000000a", autre = "5f0c2f0e-0000-4000-8000-00000000000b";
  const payload = { license_id: "RAG-9", max_users: 3, expires_at: "2027-09-30" };
  const licence = `licence.${b64({ payload, signature: sign(null, Buffer.from(canonique(payload)), editeur).toString("base64") })}`;
  const { id } = await (await m.app("poste", ETAT, ESSAI())).json();
  assert.equal((await (await m.app("poste", ETAT, licence, installation.toUpperCase())).json()).id, id, "l'achat a créé un deuxième poste");
  assert.notEqual((await (await m.app("poste", ETAT, licence, autre)).json()).id, id);
  await m.app("poste", ETAT, licence, "n'importe quoi"); // en-tête illisible : la licence seule
  // Avec un jeton d'essai, l'en-tête ne change rien : on n'écrit pas dans la fiche d'un autre.
  assert.equal((await (await m.app("poste", ETAT, ESSAI(), autre)).json()).id, id);
  await m.entrer();
  const { postes: l } = await (await m.equipe(postes)).json();
  assert.equal(l.length, 3);
  // La fiche d'un ordinateur mène aux autres ordinateurs du même client ; sans nom de client, on ne devine pas.
  const autres = async (i) => (await (await m.equipe(postes, { id: i })).json()).autres.map((p) => p.id).sort();
  assert.deepEqual(await autres(id), l.map((p) => p.id).filter((x) => x !== id).sort());
  await m.app("poste", { ...ETAT, client: "" }, ESSAI());
  assert.deepEqual(await autres(id), []);
  // La date de fin montrée à l'équipe vient de la licence signée, pas de ce que l'application déclare.
  assert.deepEqual([...new Set(l.filter((p) => p.type === "licence").map((p) => p.licence_fin))], ["2027-09-30"]);
});

test("un poste silencieux, sans place ou dont la licence finit est signalé", async () => {
  const m = monde();
  await m.app("poste", { ...ETAT, pieces: [], poste: { ...ETAT.poste, disque_libre_go: 3 }, licence: { ...ETAT.licence, fin: new Date((T0 + 10 * JOUR) * 1000).toISOString().slice(0, 10) } }, ESSAI());
  await m.entrer();
  const codes = async () => (await (await m.equipe(postes)).json()).postes[0].alertes.map((a) => a.code);
  assert.deepEqual(await codes(), ["disque", "licence"]);
  m.maintenant += 4 * JOUR;
  await m.entrer();
  assert.deepEqual(await codes(), ["silence", "disque", "licence"]);
});

/** Ce que fait le navigateur à la réception (RFC 8291) : écrit ici à part, pour ne pas vérifier le code avec lui-même. */
function ouvrirAlerte(corps, prive, auth) {
  const e = createECDH("prime256v1"); e.setPrivateKey(prive);
  const sel = corps.subarray(0, 16), n = corps[20], serveur = corps.subarray(21, 21 + n), scelle = corps.subarray(21 + n);
  const h = (cle, ...m) => createHmac("sha256", cle).update(Buffer.concat(m.map((x) => Buffer.from(x)))).digest(), un = Buffer.from([1]);
  const ikm = h(h(auth, e.computeSecret(serveur)), "WebPush: info\0", e.getPublicKey(), serveur, un), prk = h(sel, ikm);
  const d = createDecipheriv("aes-128-gcm", h(prk, "Content-Encoding: aes128gcm\0", un).subarray(0, 16), h(prk, "Content-Encoding: nonce\0", un).subarray(0, 12));
  d.setAuthTag(scelle.subarray(-16));
  const clair = Buffer.concat([d.update(scelle.subarray(0, -16)), d.final()]);
  assert.equal(clair.at(-1), 2);
  return clair.subarray(0, -1).toString();
}

test("le chiffrement des alertes est celui de la norme (RFC 8291, annexe A)", () => {
  const b = (x) => Buffer.from(x, "base64url");
  const scelle = sceller("When I grow up, I want to be a watermelon", { p256dh: "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", auth: "BTBZMqHH6r4Tts7J_aSIgg" },
    { sel: b("DGv6ra1nlYgDCS1FRnbzlw"), ephemere: b("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw") });
  assert.equal(scelle.toString("base64url"), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN");
});

test("un poste qui tombe en panne prévient l'équipe : une fois par jour, sans dire lequel", async () => {
  const m = monde(), fcm = "https://fcm.googleapis.com/fcm/send/abc", ancien = "https://fcm.googleapis.com/fcm/send/ancien";
  const navigateur = createECDH("prime256v1"); navigateur.generateKeys();
  const auth = randomBytes(16), cles = { p256dh: navigateur.getPublicKey("base64url"), auth: auth.toString("base64url") };
  await m.entrer();
  await m.equipe(alertes, { adresse: ancien, appareil: "Inscrit avant les clés" });
  await m.equipe(alertes, { adresse: "https://fcm.googleapis.com/fcm/send/mal", cles: { p256dh: "AAAA", auth: "AA" } });
  const { appareils } = await (await m.equipe(alertes, { adresse: fcm, cles, appareil: "Téléphone" })).json();
  assert.deepEqual(appareils.map((a) => a.complet), [true, false, false]);
  const recues = () => m.appels.filter((a) => a.url === fcm && a.body).map((a) => JSON.parse(ouvrirAlerte(Buffer.from(a.body), navigateur.getPrivateKey(), auth)).quoi);
  const bon = { ...ETAT, pieces: [{ piece: "base", etat: "ok" }] }, casse = { ...ETAT, pieces: [{ piece: "recherche", etat: "panne", code: "recherche.injoignable" }] };
  const envoyer = async (etat) => { const r = await m.app("poste", etat, ESSAI()); assert.equal(r.status, 200); return r.json(); };
  await envoyer(bon);
  assert.deepEqual(recues(), []);
  assert.deepEqual(Object.keys(await envoyer(casse)).sort(), ["id", "message"]); // rien de plus pour l'application
  assert.deepEqual(recues(), ["poste"]);
  await envoyer(casse); // toujours en panne : l'équipe le sait déjà
  await envoyer(bon);
  await envoyer(casse); // retombé le même jour
  assert.deepEqual(recues(), ["poste"]);
  m.maintenant += JOUR + 60;
  await envoyer(bon);
  await envoyer(casse);
  assert.deepEqual(recues(), ["poste", "poste"]);
  await m.site("demande", DEMANDE);
  assert.deepEqual(recues(), ["poste", "poste", "demande"]);
  // Un appareil inscrit avant les clés ne sait dire que « une demande » : il ne sonne pas pour un poste.
  assert.equal(m.appels.filter((a) => a.url === ancien).length, 1);
});

test("chaque code envoyé par l'application a son explication et son conseil sur la page de l'équipe", () => {
  const lu = (chemin) => readFileSync(new URL(chemin, import.meta.url), "utf8"), page = lu("../public/equipe/equipe.js");
  const motifs = [...lu("../../../core/src/urag_core/motifs.py").matchAll(/^\s+\("([a-z_]+)", r"/gm)].map((m) => m[1]);
  const pieces = [...lu("../../../core/src/urag_core/assistance.py").matchAll(/_piece\("([a-z_]+)", "(?:attention|panne)", "([a-z_]+)"\)/g)];
  assert.ok(motifs.length > 12 && pieces.length > 8, "les codes ne sont plus trouvés dans l'application");
  const raisons = page.slice(page.indexOf("var RAISONS"), page.indexOf("function raison"));
  for (const c of [...motifs, ...pieces.map((m) => m[2]), "autre", "injoignable", "interrompue", "refusee"]) assert.match(raisons, new RegExp(`\\b${c}: "`), c);
  const conseils = page.slice(page.indexOf("var QUOI"), page.indexOf("function quoi"));
  for (const m of pieces) assert.match(conseils, new RegExp(`\\b${m[1]}: \\[|"${m[1]}\\.${m[2]}": \\[`), `${m[1]}.${m[2]}`);
});

test("alerte sur le téléphone : vide, signée, et seulement vers les services des navigateurs", async () => {
  const m = monde(), fcm = "https://fcm.googleapis.com/fcm/send/abc";
  for (const u of ["http://fcm.googleapis.com/x", "https://fcm.googleapis.com.pirate.exemple/x", "https://127.0.0.1/", "https://a@fcm.googleapis.com/x", "fichier"]) assert.ok(!adresseValide(u), u);
  await m.entrer();
  assert.equal((await m.equipe(alertes, { adresse: "https://pirate.exemple/" })).status, 400);
  const { cle } = await (await m.equipe(alertes)).json();
  assert.equal(Buffer.from(cle, "base64url").length, 65);
  await m.equipe(alertes, { adresse: fcm, appareil: "Téléphone" });
  await m.site("demande", DEMANDE);
  const envoi = m.appels.at(-1), [, t, k] = envoi.headers.authorization.match(/^vapid t=([\w.-]+), k=([\w-]+)$/);
  assert.deepEqual([envoi.url, envoi.body, k], [fcm, undefined, cle], "l'alerte contient quelque chose");
  const [h, c, s] = t.split("."), jwk = dechiffrer(m.store.m.get("alertes/cle"), ENV.PASSERELLE_SECRET);
  assert.ok(verify("sha256", Buffer.from(`${h}.${c}`), { key: publiqueDe(jwk), dsaEncoding: "ieee-p1363" }, Buffer.from(s, "base64url")));
  assert.equal(JSON.parse(Buffer.from(c, "base64url")).aud, "https://fcm.googleapis.com");
  // Un rappel part quand une demande approche de ses 24 heures, une fois, et jamais pour rien.
  const rappel = () => rappeler(ENV, m.store, { fetchFn: async () => new Response(null, { status: 201 }), maintenant: m.maintenant });
  assert.equal(await rappel(), 0);
  m.maintenant += 18 * 3600;
  assert.deepEqual([await rappel(), await rappel()], [1, 0]);
  await m.entrer();
  m.statut = 410; // notifications coupées sur ce téléphone
  await m.site("demande", DEMANDE);
  assert.deepEqual((await (await m.equipe(alertes)).json()).appareils, []);
});
