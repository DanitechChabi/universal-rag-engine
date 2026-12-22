// Boutique (ADR-0079) : parcours complet contre un faux SasPay et un faux Vercel Blob.
// Lancer : node --test site/tests/*.test.mjs
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { beforeEach, test } from "node:test";

const blob = new Map();
const saspay = { sessions: new Map(), appels: [], enveloppe: true };

function rep(corps, statut = 200) {
  return new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json" } });
}

globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  const methode = init.method || "GET";
  if (url.startsWith("https://vercel.com/api/blob")) {
    const u = new URL(url);
    if (methode === "PUT") {
      const chemin = u.searchParams.get("pathname");
      if (blob.has(chemin) && !init.headers["x-allow-overwrite"]) return rep({ error: "exists" }, 400);
      blob.set(chemin, String(init.body));
      return rep({ pathname: chemin });
    }
    const prefixe = u.searchParams.get("prefix");
    return rep({ blobs: [...blob.keys()].filter((k) => k.startsWith(prefixe)).map((k) => ({ pathname: k, url: `mem://${k}` })) });
  }
  if (url.startsWith("mem://")) return rep(JSON.parse(blob.get(url.slice(6))));
  if (url.startsWith("https://essai.private.blob.vercel-storage.com/")) {
    const k = decodeURIComponent(new URL(url).pathname.slice(1));
    return blob.has(k) ? rep(JSON.parse(blob.get(k))) : rep({}, 404);
  }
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

process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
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
const demande = { organisation: "Cabinet Akpo", nom: "Awa Sossou", email: "awa@example.com", utilisateurs: 7, mois: 6 };

beforeEach(() => {
  blob.clear();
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
  const fichier = blob.get(`boutique/commandes/${a.commande}.json`);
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
  const pub = crypto.createPublicKey(JSON.parse(blob.get("boutique/cle-licence.json")).publique);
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
