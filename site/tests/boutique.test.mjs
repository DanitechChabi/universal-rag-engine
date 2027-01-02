// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Boutique (ADR-0079) : parcours complet contre un faux SasPay et un faux stockage.
// Lancer : node --test site/tests/*.test.mjs
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { fiches, repondre } from "./faux-stockage.mjs";

const saspay = { sessions: new Map(), appels: [], enveloppe: true };

function rep(corps, statut = 200) {
  return new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json" } });
}

globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  const methode = init.method || "GET";
  const garde = repondre(url, init);
  if (garde) return garde;
  if (url.startsWith("https://sandbox-api.saspay.me/api/v1")) {
    const chemin = url.slice("https://sandbox-api.saspay.me/api/v1".length);
    saspay.appels.push(`${methode} ${chemin}`);
    assert.equal(init.headers.authorization, "Bearer sk_test_faux");
    const env = (d, s = 200) => rep(saspay.enveloppe ? { success: true, data: d, code: s } : d, s);
    if (methode === "POST" && chemin === "/checkout-sessions/") {
      const b = JSON.parse(init.body);
      const id = crypto.randomUUID();
      saspay.sessions.set(id, { ...b, id, status: "PENDING", paid_at: null });
      return env({ id, status: "PENDING", checkout_url: `https://sandbox-checkout.saspay.me/checkout/${id}` }, 201);
    }
    const m = chemin.match(/^\/checkout-sessions\/([^/]+)\/(status\/)?$/);
    const s = m && saspay.sessions.get(m[1]);
    if (!s) return rep({ success: false, error: { code: "not_found", message: "?" }, code: 404 }, 404);
    if (m[2]) return env({ id: s.id, status: s.status, transaction_id: "t1", transaction_status: s.status === "PAID" ? "SUCCESS" : "PENDING", transaction_reference: "TXN-1" });
    return env(s);
  }
  throw new Error(`appel inattendu : ${url}`);
};

process.env.SASPAY_SECRET_KEY = "sk_test_faux";
process.env.SASPAY_WEBHOOK_SECRET = "secret-notif";
process.env.RAGORIA_PRIX_UTILISATEUR_MOIS = "12000";

const B = await import("../api/_boutique.js");
const achat = (await import("../api/achat.js")).POST;
const commande = (await import("../api/commande.js")).POST;
const notification = (await import("../api/saspay-notification.js")).POST;
const tarif = (await import("../api/boutique.js")).GET;

const post = (corps, entetes = {}) =>
  new Request("https://ragoria.example/api/x", { method: "POST", headers: { "content-type": "application/json", ...entetes }, body: typeof corps === "string" ? corps : JSON.stringify(corps) });
const demande = { organisation: "Cabinet Akpo", nom: "Awa Sossou", email: "awa@example.com", utilisateurs: 7, mois: 6, acheteur: "professionnel", conditions: true };

beforeEach(() => {
  fiches.clear();
  saspay.sessions.clear();
  saspay.appels.length = 0;
});

test("périodes : jours qui se suivent, fins de mois", () => {
  assert.equal(B.finPeriode("2027-01-31", 1), "2027-02-27");
  assert.equal(B.finPeriode("2027-01-01", 12), "2027-12-31");
  assert.equal(B.finPeriode("2028-02-29", 12), "2029-02-27");
  assert.deepEqual(B.periode(6, null, "2027-01-10"), { debut: "2027-01-10", fin: "2027-07-09" });
  // licence en cours jusqu'au 2027-03-31 : la suite commence le 1er avril
  assert.deepEqual(B.periode(1, "2027-04-01", "2027-03-20"), { debut: "2027-04-01", fin: "2027-04-30" });
  // échéance passée : on repart du jour du paiement
  assert.deepEqual(B.periode(1, "2027-01-01", "2027-03-20"), { debut: "2027-03-20", fin: "2027-04-19" });
});

test("tarif et boutique fermée sans prix", async () => {
  const t = await (await tarif()).json();
  assert.equal(t.ouvert, true);
  assert.equal(t.prix_utilisateur_mois, 12000);
  assert.equal(t.bac_a_sable, true);
  const r = B.reglagesBoutique({ SASPAY_SECRET_KEY: "x" });
  assert.equal(r.ouvert, false);
});

test("validation : champs, durée, adresse de retour", () => {
  assert.ok(B.validerAchat({ ...demande, mois: 2 }).erreurs.mois);
  assert.ok(B.validerAchat({ ...demande, utilisateurs: 0 }).erreurs.utilisateurs);
  assert.ok(B.validerAchat({ ...demande, retour: "javascript:alert(1)" }).erreurs.retour);
  assert.ok(B.validerAchat({ ...demande, retour: "http://pirate.example/" }).erreurs.retour);
  assert.ok(B.validerAchat({ ...demande, debut: "2027-02-30" }).erreurs.debut);
  assert.equal(B.validerAchat({ ...demande, retour: "http://localhost:5173/admin" }).valeur.retour, "http://localhost:5173/admin");
});

test("achat, paiement, notification signée, licence signée une seule fois", async () => {
  const r = await achat(post({ ...demande, montant: 1 }));
  assert.equal(r.status, 201);
  const a = await r.json();
  assert.equal(a.montant, 12000 * 7 * 6, "le prix vient de la boutique, jamais du navigateur");
  const session = [...saspay.sessions.values()][0];
  assert.equal(session.amount, "504000.00");
  assert.equal(session.currency, "XOF");
  assert.match(session.return_url, new RegExp(`/acheter/\\?commande=${a.commande}$`));
  const fichier = JSON.stringify(fiches.get(`boutique/commandes/${a.commande}`));
  assert.ok(!fichier.includes(a.jeton), "seule l'empreinte du jeton est gardée");

  // Mauvais jeton : rien
  assert.equal((await commande(post({ commande: a.commande, jeton: "x".repeat(32) }))).status, 404);
  // Pas encore payé
  let v = await (await commande(post({ commande: a.commande, jeton: a.jeton }))).json();
  assert.equal(v.statut, "en_attente");
  assert.equal(v.licence, null);

  // Notification falsifiée : refusée, aucune vérification
  session.status = "PAID";
  session.paid_at = "2027-01-10T09:00:00Z";
  const corps = JSON.stringify({ event: "transaction.success", data: { id: "t1", status: "SUCCESS" } });
  const ts = String(Math.floor(Date.now() / 1000));
  const sig = crypto.createHmac("sha256", "secret-notif").update(`${ts}.${corps}`).digest("hex");
  const avant = saspay.appels.length;
  assert.equal((await (await notification(post(corps, { "x-webhook-timestamp": ts, "x-webhook-signature": sig.replace(/.$/, (c) => (c === "0" ? "1" : "0")), "x-webhook-event": "transaction.success" }))).json()).recu, false);
  const vieux = String(Number(ts) - 400);
  const sigVieux = crypto.createHmac("sha256", "secret-notif").update(`${vieux}.${corps}`).digest("hex");
  assert.equal((await (await notification(post(corps, { "x-webhook-timestamp": vieux, "x-webhook-signature": sigVieux, "x-webhook-event": "transaction.success" }))).json()).recu, false);
  assert.equal(saspay.appels.length, avant);

  // Notification authentique : la boutique va vérifier et signe
  const n = await notification(post(corps, { "x-webhook-timestamp": ts, "x-webhook-signature": sig, "x-webhook-event": "transaction.success" }));
  assert.equal(n.status, 200);
  assert.equal((await n.json()).verifiees, 1);
  assert.ok(saspay.appels.some((x) => x.endsWith("/status/")));

  v = await (await commande(post({ commande: a.commande, jeton: a.jeton }))).json();
  assert.equal(v.statut, "payee");
  const p = v.licence.payload;
  assert.equal(p.license_id, `RAG-${a.commande}`);
  assert.equal(p.organization, "Cabinet Akpo");
  assert.equal(p.max_users, 7);
  assert.equal(p.starts_at, "2027-01-10");
  assert.equal(p.expires_at, "2027-07-09");
  assert.equal(p.issuer, "boutique");
  const pub = crypto.createPublicKey(fiches.get("boutique/cle-licence").publique);
  assert.ok(crypto.verify(null, Buffer.from(B.canonique(p)), pub, Buffer.from(v.licence.signature, "base64")));

  // Redemander ne resigne pas : même licence, plus d'appel à SasPay
  const n2 = saspay.appels.length;
  const v2 = await (await commande(post({ commande: a.commande, jeton: a.jeton }))).json();
  assert.deepEqual(v2.licence, v.licence);
  assert.equal(saspay.appels.length, n2);
});

test("SasPay sans enveloppe, session expirée, renouvellement qui commence après l'échéance", async () => {
  saspay.enveloppe = false;
  try {
    const debut = B.ajouterJours(B.jour(), 30);
    const a = await (await achat(post({ ...demande, mois: 1, debut, origine: "application", retour: "https://ragoria.client.bj/administration?onglet=licence" }))).json();
    assert.equal(a.debut, debut);
    const s = [...saspay.sessions.values()][0];
    assert.equal(s.return_url, "https://ragoria.client.bj/administration?onglet=licence");
    s.status = "PAID";
    s.paid_at = new Date().toISOString();
    const v = await (await commande(post({ commande: a.commande, jeton: a.jeton }))).json();
    assert.equal(v.licence.payload.starts_at, debut, "les jours déjà payés ne sont pas repayés");

    const b = await (await achat(post(demande))).json();
    [...saspay.sessions.values()][1].status = "EXPIRED";
    assert.equal((await (await commande(post({ commande: b.commande, jeton: b.jeton }))).json()).statut, "expiree");
  } finally {
    saspay.enveloppe = true;
  }
});

test("forme canonique identique au produit (clés triées, accents conservés)", () => {
  assert.equal(B.canonique({ b: 1, a: "Bénin", c: [2, { z: null, y: true }] }), '{"a":"Bénin","b":1,"c":[2,{"y":true,"z":null}]}');
});

test("sans accord aux conditions, sans dire qui achète ou quand commencer : pas de commande", async () => {
  for (const [change, champ] of [[{ conditions: undefined }, "conditions"], [{ conditions: "true" }, "conditions"], [{ acheteur: undefined }, "acheteur"], [{ acheteur: "consommateur" }, "depart"]]) {
    const r = await achat(post({ ...demande, ...change }));
    assert.equal(r.status, 422);
    assert.ok((await r.json()).champs[champ], champ);
  }
  assert.equal(saspay.appels.length, 0);
});

test("l'accord est gardé avec la commande : version, empreinte du texte, date", async () => {
  const { CONDITIONS } = await import("../api/_conditions.js");
  const texte = readFileSync(new URL(`..${CONDITIONS.texte}`, import.meta.url));
  assert.equal(crypto.createHash("sha256").update(texte).digest("hex"), CONDITIONS.empreinte);
  const a = await (await achat(post(demande))).json(), c = fiches.get(`boutique/commandes/${a.commande}`);
  assert.deepEqual([c.acheteur, c.depart, c.conditions.version, c.conditions.empreinte], ["professionnel", "tout_de_suite", CONDITIONS.version, CONDITIONS.empreinte]);
  assert.ok(Math.abs(Date.parse(c.conditions.acceptees_le) - Date.now()) < 5000);
});

test("un consommateur peut attendre la fin du délai : quinze jours ouvrables au moins", async () => {
  assert.equal(B.finRetractation("2027-01-01"), "2027-01-22"); // un vendredi : trois semaines
  assert.equal(B.finRetractation("2027-01-02"), "2027-01-22"); // un samedi
  for (let j = "2027-01-01", n = 0; n < 400; n += 1, j = B.ajouterJours(j, 1)) {
    let ouvrables = 0;
    for (let d = B.ajouterJours(j, 1); d <= B.finRetractation(j); d = B.ajouterJours(d, 1)) if (new Date(`${d}T00:00:00Z`).getUTCDay() !== 0) ouvrables += 1;
    assert.ok(ouvrables >= 15, `${j} : ${ouvrables}`);
  }
  const a = await (await achat(post({ ...demande, acheteur: "consommateur", depart: "apres_delai" }))).json();
  assert.equal(a.debut, B.ajouterJours(B.finRetractation(B.jour()), 1));
});

test("le reçu porte ce que la loi demande ; le lien perdu se retrouve avec le numéro et le courriel, pas autrement", async () => {
  const a = await (await achat(post({ ...demande, acheteur: "consommateur", depart: "tout_de_suite" }))).json();
  const s = [...saspay.sessions.values()][0];
  s.status = "PAID"; s.paid_at = "2027-01-10T09:30:00Z";
  const v = await (await commande(post({ commande: a.commande, jeton: a.jeton }))).json();
  assert.deepEqual([v.recu.paye, v.recu.prix, v.recu.reference, v.recu.nom], ["2027-01-10T09:30:00.000Z", 12000, "TXN-1", "Awa Sossou"]);
  for (const champ of ["nom", "exploitant", "rccm", "ifu", "adresse", "courriel"]) assert.ok(v.recu.vendeur[champ], champ);
  assert.equal(v.recu.renoncer_avant, B.finRetractation(B.jour()));
  for (const faux of [{ commande: a.commande, email: "autre@example.com" }, { commande: "270101-0000000000000000", email: demande.email }, { commande: "../cle-licence", email: demande.email }, { commande: a.commande, email: "" }]) assert.equal((await commande(post(faux))).status, 404);
  const r = await commande(post({ commande: ` RAG-${a.commande.toUpperCase()} `, email: " AWA@example.com " }));
  const n = await r.json();
  assert.equal(r.status, 200);
  assert.equal((await (await commande(post(n))).json()).statut, "payee");
  assert.equal((await commande(post({ commande: a.commande, jeton: a.jeton }))).status, 200, "l'ancien lien ne marche plus");
  for (let i = 0; i < 12; i += 1) await commande(post({ commande: a.commande, email: "x@example.com" }));
  assert.equal((await commande(post({ commande: a.commande, email: demande.email }))).status, 429);
});

test("en vrai, la boutique ne s'ouvre pas tant que l'adresse et le téléphone ne sont pas affichés", async () => {
  const { EDITEUR, peutVendre } = await import("../api/_editeur.js");
  const vrai = { SASPAY_SECRET_KEY: "sk_live_x", SASPAY_API: "https://api.saspay.me/api/v1", RAGORIA_PRIX_UTILISATEUR_MOIS: "12000" };
  assert.equal(B.reglagesBoutique(vrai).ouvert, peutVendre());
  assert.equal(peutVendre({ ...EDITEUR, adresse: "x", telephone: "y" }), true);
  assert.equal(peutVendre({ ...EDITEUR, adresse: "x", telephone: null }), false);
});
