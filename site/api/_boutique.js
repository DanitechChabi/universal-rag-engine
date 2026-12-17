// Boutique Ragoria (ADR-0079) : prix, commandes, clé de signature des licences, confirmation.
// Réglages Vercel : RAGORIA_PRIX_UTILISATEUR_MOIS (FCFA, entier) ; sans prix ni clé SasPay, la
// boutique est fermée. Facultatif : BREVO_API_KEY et RAGORIA_COURRIEL_EXPEDITEUR pour envoyer la
// licence par courriel.
import crypto from "node:crypto";
import { listPage, putPrivate, readPrivateJson } from "./_blob.js";
import { detailSession, reglagesSaspay, statutSession } from "./_saspay.js";

export const DEVISE = "XOF";
export const DUREES = [1, 3, 6, 12];
export const MAX_UTILISATEURS = 1000;
const CLE = "boutique/cle-licence.json";
const COMMANDES = "boutique/commandes/";

export function reglagesBoutique(env = process.env) {
  const prix = Number.parseInt(env.RAGORIA_PRIX_UTILISATEUR_MOIS || "", 10);
  const saspay = reglagesSaspay(env);
  const prixValide = Number.isInteger(prix) && prix >= 100;
  return {
    prix: prixValide ? prix : null,
    ouvert: prixValide && Boolean(saspay.cle),
    saspay,
    brevo: env.BREVO_API_KEY || "",
    expediteur: env.RAGORIA_COURRIEL_EXPEDITEUR || "",
  };
}

// ---------- Dates (jours civils UTC, AAAA-MM-JJ) ----------

export function jour(d = new Date()) {
  return d.toISOString().slice(0, 10);
}

function versDate(j) {
  return new Date(`${j}T00:00:00Z`);
}

export function ajouterJours(j, n) {
  const d = versDate(j);
  d.setUTCDate(d.getUTCDate() + n);
  return jour(d);
}

/** Dernier jour couvert : début + n mois, moins un jour (31 janv. + 1 mois → 28 ou 29 févr.). */
export function finPeriode(debut, mois) {
  const d = versDate(debut);
  const cible = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + mois, 1));
  const dernier = new Date(Date.UTC(cible.getUTCFullYear(), cible.getUTCMonth() + 1, 0)).getUTCDate();
  cible.setUTCDate(Math.min(d.getUTCDate(), dernier));
  return ajouterJours(jour(cible), -1);
}

/** « Des jours qui se suivent » : la période commence le jour du paiement, ou le lendemain de
 * l'échéance de la licence en cours si elle court encore. */
export function periode(mois, debutDemande, aujourdhui = jour()) {
  const debut = debutDemande && debutDemande > aujourdhui ? debutDemande : aujourdhui;
  return { debut, fin: finPeriode(debut, mois) };
}

export function devis(prix, utilisateurs, mois) {
  return prix * utilisateurs * mois;
}

// ---------- Validation d'une demande d'achat ----------

const EMAIL = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[A-Za-z]{2,24}$/;
const propre = (v, n) => String(v ?? "").replace(/[\u0000-\u001f\u007f\u2028\u2029]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);

export function validerAchat(b, aujourdhui = jour()) {
  const erreurs = {};
  const organisation = propre(b?.organisation, 120);
  const nom = propre(b?.nom, 120);
  const email = String(b?.email ?? "").trim().toLowerCase();
  const utilisateurs = Number(b?.utilisateurs);
  const mois = Number(b?.mois);
  if (organisation.length < 2) erreurs.organisation = "Indiquez le nom de l'organisation, tel qu'il apparaît dans Ragoria.";
  if (nom.length < 2) erreurs.nom = "Indiquez votre nom.";
  if (!EMAIL.test(email)) erreurs.email = "Adresse électronique invalide.";
  if (!Number.isInteger(utilisateurs) || utilisateurs < 1 || utilisateurs > MAX_UTILISATEURS)
    erreurs.utilisateurs = `Entre 1 et ${MAX_UTILISATEURS} utilisateurs.`;
  if (!DUREES.includes(mois)) erreurs.mois = `Durée possible : ${DUREES.join(", ")} mois.`;
  let debut = null;
  if (b?.debut) {
    const ok = /^\d{4}-\d{2}-\d{2}$/.test(b.debut) && jour(versDate(b.debut)) === b.debut;
    if (!ok || b.debut > ajouterJours(aujourdhui, 400)) erreurs.debut = "Date de début invalide.";
    else debut = b.debut;
  }
  let retour = null;
  if (b?.retour) {
    try {
      const u = new URL(String(b.retour));
      const local = u.protocol === "http:" && ["localhost", "127.0.0.1"].includes(u.hostname);
      if ((u.protocol !== "https:" && !local) || u.username || u.password || String(b.retour).length > 500) throw new Error();
      retour = u.toString();
    } catch {
      erreurs.retour = "Adresse de retour invalide.";
    }
  }
  const origine = b?.origine === "application" ? "application" : "site";
  if (Object.keys(erreurs).length) return { erreurs };
  return { valeur: { organisation, nom, email, utilisateurs, mois, debut, retour, origine } };
}

// ---------- Stockage ----------

async function lireFichier(chemin) {
  const b = (await listPage(chemin)).blobs?.find((x) => x.pathname === chemin);
  return b ? readPrivateJson(b.url) : null;
}

export function nouvelleCommande(maintenant = new Date()) {
  const j = jour(maintenant).replaceAll("-", "").slice(2);
  return `${j}-${crypto.randomBytes(8).toString("hex")}`;
}

export const empreinte = (jeton) => crypto.createHash("sha256").update(String(jeton)).digest("hex");

export function jetonValide(commande, jeton) {
  if (!commande || typeof jeton !== "string" || jeton.length < 20) return false;
  const a = Buffer.from(empreinte(jeton));
  const b = Buffer.from(commande.jeton_sha256 || "");
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

export const lireCommande = (id) => (/^\d{6}-[0-9a-f]{16}$/.test(id) ? lireFichier(`${COMMANDES}${id}.json`) : Promise.resolve(null));
export const ecrireCommande = (c) => putPrivate(`${COMMANDES}${c.id}.json`, JSON.stringify(c), "application/json", { remplacer: true });

/** Commandes en attente des trois derniers jours (au-delà, la session SasPay a expiré). */
export async function commandesEnAttente(maintenant = new Date(), max = 30) {
  const prefixes = [0, 1, 2].map((n) => `${COMMANDES}${ajouterJours(jour(maintenant), -n).replaceAll("-", "").slice(2)}-`);
  const trouvees = [];
  for (const p of prefixes) {
    for (const b of (await listPage(p)).blobs || []) {
      if (trouvees.length >= max) return trouvees;
      const c = await readPrivateJson(b.url);
      if (c?.statut === "en_attente") trouvees.push(c);
    }
  }
  return trouvees;
}

// ---------- Clé de signature des licences ----------

/** Paire Ed25519 tirée par le site à la première vente, gardée dans l'espace privé Blob. */
export async function cleBoutique() {
  let fiche = await lireFichier(CLE);
  if (!fiche) {
    const { privateKey, publicKey } = crypto.generateKeyPairSync("ed25519");
    const neuve = {
      prive: privateKey.export({ type: "pkcs8", format: "pem" }),
      publique: publicKey.export({ type: "spki", format: "pem" }),
      date: new Date().toISOString(),
    };
    try {
      await putPrivate(CLE, JSON.stringify(neuve)); // sans remplacement : une seule clé
      fiche = neuve;
    } catch {
      fiche = await lireFichier(CLE);
      if (!fiche) throw new Error("clé de la boutique impossible à enregistrer");
    }
  }
  return { prive: crypto.createPrivateKey(fiche.prive), publique: fiche.publique };
}

/** Même forme canonique que le produit (urag_core.licensing.canonical) : clés triées, sans espaces. */
export function canonique(v) {
  if (Array.isArray(v)) return `[${v.map(canonique).join(",")}]`;
  if (v && typeof v === "object") {
    return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonique(v[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

export function contenuLicence(c, payeLe) {
  const { debut, fin } = periode(c.mois, c.debut_demande, payeLe);
  return {
    license_id: `RAG-${c.id}`,
    organization: c.organisation,
    license_type: "server",
    issued_at: payeLe,
    starts_at: debut,
    expires_at: fin,
    max_users: c.utilisateurs,
    features: [],
    issuer: "boutique",
    order: c.id,
  };
}

export function signerLicence(payload, prive) {
  const signature = crypto.sign(null, Buffer.from(canonique(payload), "utf8"), prive).toString("base64");
  return { payload, signature };
}

// ---------- Confirmation ----------

/** Va vérifier chez SasPay ; signe la licence une seule fois quand la session est payée. */
export async function confirmer(c, reglages, maintenant = new Date()) {
  if (c.statut !== "en_attente") return c;
  const s = await statutSession(reglages.saspay, c.session_id);
  if (s?.status === "PAID") {
    let payeLe = jour(maintenant);
    try {
      const d = await detailSession(reglages.saspay, c.session_id);
      if (d?.paid_at) payeLe = jour(new Date(d.paid_at));
    } catch {
      /* date du jour à défaut */
    }
    const { prive } = await cleBoutique();
    const licence = signerLicence(contenuLicence(c, payeLe), prive);
    const payee = { ...c, statut: "payee", payee_le: payeLe, licence, transaction: s.transaction_reference || s.transaction_id || null };
    await ecrireCommande(payee);
    await envoyerLicence(payee, reglages).catch(() => {});
    return payee;
  }
  if (s?.status === "EXPIRED" || s?.status === "CANCELLED") {
    const close = { ...c, statut: s.status === "EXPIRED" ? "expiree" : "annulee" };
    await ecrireCommande(close);
    return close;
  }
  return c;
}

/** Ce que voit l'acheteur (ou l'application) : jamais le jeton ni les données de session. */
export function vueCommande(c) {
  const p = c.licence?.payload;
  return {
    commande: c.id,
    statut: c.statut,
    organisation: c.organisation,
    utilisateurs: c.utilisateurs,
    mois: c.mois,
    montant: c.montant,
    devise: c.devise,
    debut: p?.starts_at ?? null,
    fin: p?.expires_at ?? null,
    licence: c.licence ?? null,
    checkout_url: c.statut === "en_attente" ? c.checkout_url : null,
  };
}

const echapper = (s) => String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);

export async function envoyerLicence(c, reglages) {
  if (!reglages.brevo || !reglages.expediteur || !c.licence) return false;
  const p = c.licence.payload;
  const texte = [
    `Bonjour ${c.nom},`,
    "",
    `Merci pour votre paiement. Voici la licence Ragoria de « ${c.organisation} » :`,
    `${c.utilisateurs} utilisateur(s), du ${p.starts_at} au ${p.expires_at}.`,
    "",
    "Pour l'activer : Ragoria → Administration → Licence → Importer, puis choisissez le fichier joint.",
    "",
    "Archivexa — envoi automatique après votre achat sur le site Ragoria.",
  ].join("\n");
  const html = `<p>Bonjour ${echapper(c.nom)},</p><p>Merci pour votre paiement. Voici la licence Ragoria de « ${echapper(c.organisation)} » : <strong>${c.utilisateurs} utilisateur(s), du ${p.starts_at} au ${p.expires_at}</strong>.</p><p>Pour l'activer : Ragoria → Administration → Licence → Importer, puis choisissez le fichier joint.</p><p style="color:#777">Archivexa — envoi automatique après votre achat sur le site Ragoria.</p>`;
  const r = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": reglages.brevo, accept: "application/json", "content-type": "application/json" },
    body: JSON.stringify({
      sender: { name: "Ragoria", email: reglages.expediteur },
      to: [{ email: c.email, name: c.nom }],
      subject: `Votre licence Ragoria — ${c.organisation}`,
      textContent: texte,
      htmlContent: html,
      attachment: [{ name: `licence-ragoria-${c.id}.json`, content: Buffer.from(JSON.stringify(c.licence, null, 2)).toString("base64") }],
    }),
    signal: AbortSignal.timeout(10_000),
  });
  return r.ok;
}
